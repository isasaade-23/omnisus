"""Catalog examples against the SIM, SIH, SINAN and SI-PNI excerpts in FIXTURES.md."""

from hashlib import sha256

import pytest

import omnisus as sus
from omnisus.catalog import consultar
from omnisus.sources import sipni
from omnisus.sources.datasus_ftp import _runner, inventory
from tests.support import fake_datasus
from tests.unit.sources.sipni.test_sipni import EXCERPT, _serve


@pytest.fixture(autouse=True)
def local(monkeypatch, tmp_path):
    monkeypatch.setenv("OMNISUS_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(inventory, "list_sources", lambda d, **kw: _runner.list_sources(d, **kw))


def test_annual_scope_subset_reuses_and_cites_only_selected_year(monkeypatch, dbc_fixture):
    files = {
        sus.ScopeKey("RR", year): dbc_fixture(f"sim_rr_{year}_mini").read_bytes()
        for year in (2022, 2023)
    }
    fetched = fake_datasus.serve(monkeypatch, "sim_obitos", files)
    rows, both = consultar("sim_obitos", years=[2022, 2023], ufs=["RR"])
    assert rows.height == 3246 + 3311
    assert all(sha256(raw).hexdigest() in both for raw in files.values())
    rows, one = consultar("sim_obitos", years=[2023], ufs=["RR"], columns=["sexo", "idade"])
    assert rows.shape == (3311, 2)
    assert rows.columns == ["sexo", "idade"]
    assert "DORR2023" in one and "DORR2022" not in one
    with sus.LakeReader() as lake:
        assert f"lake snapshot {sus.latest_snapshot_id(lake)}," in one
    assert len(fetched) == 2


def test_multi_month_uses_listed_scopes(monkeypatch, dbc_fixture):
    files = {
        sus.ScopeKey("RR", 2025, month): dbc_fixture(
            f"sih_rd_rr_2025_{month:02d}_excerpt"
        ).read_bytes()
        for month in (1, 3)
    }
    fake_datasus.serve(monkeypatch, "sih_aih_reduzida", files)
    rows, citation = consultar(
        "sih_aih_reduzida", years=[2025], months=[1, 2, 3], ufs=["RR", "SP"], columns=["ano_cmpt"]
    )
    assert rows.shape == (32, 1)
    assert "RDRR2501" in citation and "RDRR2503" in citation
    with pytest.raises(LookupError):
        consultar("sih_aih_reduzida", years=[2025], ufs=["RR"], months=[2])


def test_national(monkeypatch, dbc_fixture):
    raw = dbc_fixture("sinan_chagas_br_2023").read_bytes()
    fake_datasus.serve(
        monkeypatch, "sinan_chagas", {sus.ScopeKey(None, 2023): raw}, release="prelim"
    )
    rows, citation = consultar("sinan_chagas", years=[2023])
    assert rows.height == 6253
    assert sha256(raw).hexdigest() in citation


def test_coverage_filters_records_before_projection(monkeypatch):
    _serve(monkeypatch, EXCERPT.read_bytes())
    rows, citation = consultar(
        sipni.TABLE, years=[2023, 2024], ufs=["SP", "PA"], columns=["co_ano", "co_uf"]
    )
    expected = sipni.read_cobertura(EXCERPT.read_bytes())
    assert (
        rows.height
        == expected.filter(
            expected["co_uf"].is_in(["SP", "PA"]) & expected["_source_ano"].is_in([2023, 2024])
        ).height
    )
    assert set(rows["co_uf"]) == {"SP", "PA"}
    assert set(rows["co_ano"]) == {"2023", "2024"}
    assert citation.count(sha256(EXCERPT.read_bytes()).hexdigest()) == 1


@pytest.mark.parametrize("columns", [[], ["sexo", "sexo"], ["not_a_field"]])
def test_reject_unknown_or_ambiguous_columns_before_network(columns):
    with pytest.raises(ValueError, match="columns"):
        consultar("sim_obitos", years=[2023], ufs=["RR"], columns=columns)


def test_filters_combine_fields_and_keep_leading_zeroes(monkeypatch, dbc_fixture):
    raw = dbc_fixture("sim_rr_2023_mini").read_bytes()
    fake_datasus.serve(monkeypatch, "sim_obitos", {sus.ScopeKey("RR", 2023): raw})
    options = dict(years=[2023], ufs=["RR"], columns=["sexo", "idade"])
    all_rows, citation = consultar("sim_obitos", years=[2023], ufs=["RR"])
    filters = {"dtobito": ["01012023", "02012023"], "sexo": ["2"]}
    rows, filtered_citation = consultar("sim_obitos", **options, filters=filters)
    expected = all_rows.filter(
        all_rows["dtobito"].is_in(filters["dtobito"]) & (all_rows["sexo"] == "2")
    )
    assert set(expected["dtobito"]) == set(filters["dtobito"])
    assert rows.sort("idade").equals(expected.select("sexo", "idade").sort("idade"))
    assert filtered_citation == citation
    no_rows, _ = consultar("sim_obitos", **options, filters={"dtobito": ["1012023"]})
    assert no_rows.is_empty()


def test_coverage_filters_numeric_and_text_values_alongside_uf(monkeypatch):
    _serve(monkeypatch, EXCERPT.read_bytes())
    options = dict(years=[2023], ufs=["SP"], columns=["co_municipio"])
    rows, _ = consultar(
        sipni.TABLE, **options, filters={"qt_dose": ["815"], "nu_imuno": ["dTpa Adulto"]}
    )
    assert rows.rows() == [("351350",)]
    for value in ["dtpa adulto", "dTpa Adulto' OR 1=1 --"]:
        result, _ = consultar(sipni.TABLE, **options, filters={"nu_imuno": [value]})
        assert result.is_empty()
    result, _ = consultar(sipni.TABLE, **options, filters={"co_uf": ["PA"]})
    assert result.is_empty()


@pytest.mark.parametrize(
    "filters", [{"not_a_field": ["1"]}, {"sexo": []}, {"sexo": "2"}, {"sexo": [2]}]
)
def test_bad_filters_are_rejected_before_network(filters):
    with pytest.raises(ValueError, match="filters"):
        consultar("sim_obitos", years=[2023], ufs=["RR"], filters=filters)


def test_reject_ufs_on_national_dataset_before_network(monkeypatch):
    monkeypatch.setattr(
        sus, "available", lambda *a, **kw: pytest.fail("should reject before network")
    )
    with pytest.raises(ValueError, match="national"):
        consultar("sinan_chagas", years=[2023], ufs=["SP"])


def test_filters_match_space_padded_dbf_codes(monkeypatch, dbc_fixture):
    raw = dbc_fixture("sinan_tuberculose_br_2019_excerpt").read_bytes()
    fake_datasus.serve(monkeypatch, "sinan_tuberculose", {sus.ScopeKey(None, 2019): raw})
    rows, citation = consultar(
        "sinan_tuberculose",
        years=[2019],
        columns=["situa_ence"],
        filters={"situa_ence": ["1"]},
    )
    assert rows.height == 113
    assert set(rows["situa_ence"]) == {" 1"}
    assert sha256(raw).hexdigest() in citation
    padded, _ = consultar(
        "sinan_tuberculose",
        years=[2019],
        columns=["situa_ence"],
        filters={"situa_ence": [" 1"]},
    )
    assert padded.height == 113


def test_missing_dictionary_columns_project_null_and_filter_empty(monkeypatch, dbc_fixture):
    raw = dbc_fixture("sim_rr_2023_mini").read_bytes()
    fake_datasus.serve(monkeypatch, "sim_obitos", {sus.ScopeKey("RR", 2023): raw})
    rows, citation = consultar(
        "sim_obitos", years=[2023], ufs=["RR"], columns=["sexo", "numerodo"]
    )
    assert rows.shape == (3311, 2)
    assert rows.columns == ["sexo", "numerodo"]
    assert rows["numerodo"].null_count() == 3311
    assert "DORR2023" in citation

    filtered, filtered_citation = consultar(
        "sim_obitos",
        years=[2023],
        ufs=["RR"],
        columns=["sexo", "numerodo"],
        filters={"numerodo": ["123"]},
    )
    assert filtered.is_empty()
    assert filtered.columns == ["sexo", "numerodo"]
    assert filtered_citation == citation
