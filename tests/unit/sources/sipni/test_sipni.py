"""SI-PNI vaccination coverage by municipality of residence, on a cut of the server file."""

from __future__ import annotations

import hashlib
import io
from decimal import Decimal
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq
import pytest
from scripts.parquet_excerpt import excerpt_parquet

import omnisus as sus
from omnisus.lake import Lake
from omnisus.sources import sipni
from omnisus.sources._base import ScopeKey
from omnisus.sources.datasus_ftp.fetch import FtpFileNotFound
from omnisus.sources.datasus_ftp.inventory import FtpEntry
from omnisus.transforms.dictionaries import load_dicionario
from tests.support.listings import serve_listings

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
EXCERPT = FIXTURES / "sipni" / "Cobertura_Residencia_excerpt.parquet"
URI = (
    "ftp://ftp.datasus.gov.br/dissemin/publicos/Dados_Abertos/SIPNIBD/Cobertura_Residencia.parquet"
)
MODIFIED = "2026-08-04T08:56"
YEARS = list(range(2015, 2027))


def _cut(municipio: str) -> bytes:
    """The excerpt's records of one municipality: real records, other bytes."""
    out = io.BytesIO()
    pq.write_table(excerpt_parquet(pq.read_table(EXCERPT), "CO_MUNICIPIO", [municipio]), out)
    return out.getvalue()


def _serve(monkeypatch: pytest.MonkeyPatch, raw: bytes) -> None:
    monkeypatch.setattr(sipni, "download", lambda: (raw, MODIFIED))


def _count(lake: Lake) -> int:
    ((rows,),) = lake.connect().execute(f"SELECT count(*) FROM lake.{sipni.TABLE}").fetchall()
    return rows


def test_download_takes_the_file_and_its_server_time_from_the_listing(monkeypatch):
    asked: list[FtpEntry] = []

    async def fetch(entry: FtpEntry) -> bytes:
        asked.append(entry)
        return EXCERPT.read_bytes()

    serve_listings(monkeypatch, {sipni.DIRECTORY: "dados_abertos_sipnibd"})
    monkeypatch.setattr(sipni, "fetch_dbc_bytes", fetch)

    raw, modified = sipni.download()

    assert (raw, modified) == (EXCERPT.read_bytes(), MODIFIED)
    (entry,) = asked
    assert f"ftp://ftp.datasus.gov.br{entry.path}" == URI
    assert entry.size_bytes == 5090134


def test_a_directory_that_does_not_list_the_file_is_an_error(monkeypatch):
    """The listing of another directory stands for one without the file."""
    serve_listings(monkeypatch, {sipni.DIRECTORY: "sinasc_prelim_dnres"})

    with pytest.raises(FtpFileNotFound, match=r"lists no Cobertura_Residencia\.parquet"):
        sipni.download()


def test_columns_are_lower_case_and_values_stay_as_published():
    frame = sipni.read_cobertura(EXCERPT.read_bytes())

    assert frame.height == 855
    assert frame.schema == pl.Schema(
        {
            "co_ano": pl.String,
            "co_uf": pl.String,
            "co_municipio": pl.String,
            "nu_imuno": pl.String,
            "qt_dose": pl.Int32,
            "nu_populacao": pl.Int32,
            "nu_taxa_cobertura": pl.Decimal(18, 2),
            "dt_carga": pl.String,
            "_source_ano": pl.Int32,
        }
    )
    declared = [f["name"] for f in load_dicionario(sipni.TABLE).fields]
    assert declared == frame.columns[:-1]
    assert frame.filter(pl.col("_source_ano").cast(pl.String) != pl.col("co_ano")).is_empty()
    assert frame["dt_carga"].unique().to_list() == ["01/07/2026"]
    # co_uf is the UF's abbreviation, not its IBGE code.
    assert frame.filter(co_municipio="351350")["co_uf"].unique().to_list() == ["SP"]


def test_the_rate_is_a_truncated_proportion_not_a_percentage():
    frame = sipni.read_cobertura(EXCERPT.read_bytes())

    # 815 / 1304 = 0.625: published 0.62, neither 0.63 nor 62.
    (row,) = frame.filter(co_ano="2023", co_municipio="351350", nu_imuno="dTpa Adulto").to_dicts()
    assert (row["qt_dose"], row["nu_populacao"]) == (815, 1304)
    assert row["nu_taxa_cobertura"] == Decimal("0.62")
    # The file's largest rate: 261 doses over a population of 2.
    (top,) = frame.filter(co_ano="2017", co_municipio="150475", nu_imuno="BCG").to_dicts()
    assert (top["qt_dose"], top["nu_populacao"]) == (261, 2)
    assert top["nu_taxa_cobertura"] == frame["nu_taxa_cobertura"].max() == Decimal("130.50")
    # A population of zero is published with rate 0.00, whatever the doses.
    zero = frame.filter(pl.col("nu_populacao") == 0)
    assert zero.height == 109 and zero["qt_dose"].max() == 642
    assert zero["nu_taxa_cobertura"].unique().to_list() == [Decimal("0.00")]


def test_vaccine_names_are_not_merged():
    frame = sipni.read_cobertura(EXCERPT.read_bytes())
    years = {
        name: sorted(group["_source_ano"].unique())
        for (name,), group in frame.partition_by("nu_imuno", as_dict=True).items()
    }

    assert len(years) == 36
    assert years["Hepatite B (< 30 dias)"] == list(range(2015, 2023))
    assert years["Hepatite B (< 30 Dias)"] == [2023]
    assert years["Hepatite B (<= 30 dias)"] == [2024, 2025, 2026]
    assert years["Polio Injetável (VIP)"] == list(range(2015, 2024))
    assert years["Poliomielite"] == [2024, 2025, 2026]


def test_one_file_becomes_one_national_scope_per_year_in_one_snapshot(tmp_path, monkeypatch):
    raw = EXCERPT.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    _serve(monkeypatch, raw)
    with Lake.local(f"ducklake:{tmp_path}/x.ducklake") as lake:
        first = sipni.import_cobertura_residencia(lake=lake)
        again = sipni.import_cobertura_residencia(lake=lake)
        rows = (
            lake.connect()
            .execute(f"SELECT _source_ano, count(*) FROM lake.{sipni.TABLE} GROUP BY 1 ORDER BY 1")
            .fetchall()
        )
        (stored,) = (
            lake.connect()
            .execute(
                f"SELECT nu_taxa_cobertura, typeof(nu_taxa_cobertura) FROM lake.{sipni.TABLE} "
                "WHERE co_ano = '2023' AND co_municipio = '351350' AND nu_imuno = 'dTpa Adulto'"
            )
            .fetchall()
        )
        publications = [p for p in lake.publications() if p["dataset"] == sipni.TABLE]
        citation = sus.cite(lake, dataset=sipni.TABLE)

    assert [(o.scope, o.status) for o in first.outcomes] == [
        (ScopeKey(None, year), "ok") for year in YEARS
    ]
    assert first.rows == 855 == sum(count for _, count in rows)
    assert [year for year, _ in rows] == YEARS
    assert dict(rows)[2026] == 125
    assert stored == (Decimal("0.62"), "DECIMAL(18,2)")
    results = [o.result for o in first.outcomes if o.result is not None]
    assert len({r.snapshot_id for r in results}) == 1 and results[0].snapshot_id is not None
    assert {r.run_id for r in results} == {first.run_id}
    assert [(o.status, o.code) for o in again.outcomes] == [("skipped", "unchanged")] * 12
    # Every publication points to the same whole file.
    assert sorted(p["scope"].ano for p in publications) == YEARS
    assert {p["scope"].uf for p in publications} == {None}
    assert {p["source_uri"] for p in publications} == {URI}
    assert {p["source_sha256"] for p in publications} == {digest}
    assert {p["run_id"] for p in publications} == {first.run_id}
    for publication in publications:
        (file,) = publication["sources"]
        assert (
            file["source_uri"],
            file["source_sha256"],
            file["source_bytes"],
            file["source_modified"],
        ) == (URI, digest, len(raw), MODIFIED)
    assert citation.text.startswith("SI-PNI — Cobertura vacinal por município de residência")
    assert "Cobertura_Residencia.parquet" in citation.text


def test_a_republished_file_is_refused_until_replace_is_requested(tmp_path, monkeypatch):
    with Lake.local(f"ducklake:{tmp_path}/x.ducklake") as lake:
        _serve(monkeypatch, EXCERPT.read_bytes())
        sipni.import_cobertura_residencia(lake=lake)
        _serve(monkeypatch, _cut("150475"))
        with pytest.raises(ValueError, match="request replace explicitly"):
            sipni.import_cobertura_residencia(lake=lake)
        assert _count(lake) == 855
        replaced = sipni.import_cobertura_residencia(lake=lake, policy="replace")
        assert _count(lake) == 196
        active = [p for p in lake.publications() if p["dataset"] == sipni.TABLE and p["active"]]

    assert [o.status for o in replaced.outcomes] == ["ok"] * 12
    assert {p["run_id"] for p in active} == {replaced.run_id}


def test_a_year_that_fails_leaves_no_year_of_the_file_behind(tmp_path, monkeypatch):
    """510183 has records only from 2023 on: publishing the whole excerpt after it with
    ``error_if_exists`` succeeds for 2015-2022 and fails at 2023, and nothing stays."""
    with Lake.local(f"ducklake:{tmp_path}/x.ducklake") as lake:
        _serve(monkeypatch, _cut("510183"))
        first = sipni.import_cobertura_residencia(lake=lake)
        _serve(monkeypatch, EXCERPT.read_bytes())
        with pytest.raises(ValueError, match="already exists"):
            sipni.import_cobertura_residencia(lake=lake, policy="error_if_exists")
        years = (
            lake.connect()
            .execute(f"SELECT DISTINCT _source_ano FROM lake.{sipni.TABLE} ORDER BY 1")
            .fetchall()
        )
        publications = [p for p in lake.publications() if p["dataset"] == sipni.TABLE]
        assert _count(lake) == 73

    assert [o.scope.ano for o in first.outcomes] == [2023, 2024, 2025, 2026]
    assert years == [(2023,), (2024,), (2025,), (2026,)]
    assert len(publications) == 4


def test_a_file_with_another_layout_is_refused():
    """Malformed input, made here (AGENTS.md rule 2): the excerpt without one column."""
    out = io.BytesIO()
    pq.write_table(pq.read_table(EXCERPT).drop_columns(["DT_CARGA"]), out)

    with pytest.raises(ValueError, match="DT_CARGA"):
        sipni.read_cobertura(out.getvalue())


@pytest.mark.parametrize("ano", ["15", None])
def test_a_year_that_is_not_four_digits_is_refused(ano):
    """Malformed input, made here (AGENTS.md rule 2): the excerpt with another CO_ANO."""
    out = io.BytesIO()
    pl.read_parquet(EXCERPT).with_columns(pl.lit(ano, pl.String).alias("CO_ANO")).write_parquet(
        out
    )

    with pytest.raises(ValueError, match="CO_ANO that is not four digits"):
        sipni.read_cobertura(out.getvalue())


def test_the_public_function_imports_under_one_run(tmp_path, monkeypatch):
    _serve(monkeypatch, EXCERPT.read_bytes())
    target = f"ducklake:{tmp_path}/x.ducklake"

    report = sus.import_sipni_cobertura_residencia(target=target)

    assert report.rows == 855 and len(report.ok) == 12
    # The product says an interrupted run is reconciled by run_id: the run finds its years.
    with sus.LakeReader(target) as lake:
        found = lake.publications(run_id=report.run_id)
    assert [p["dataset"] for p in found] == [sipni.TABLE] * 12
