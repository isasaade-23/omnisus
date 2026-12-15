"""Every date of every dictionary against every DBC fixture, and the dates of RJ, SP and ER (#9).

Real data: every DBC fixture of ``tests/fixtures/FIXTURES.md`` whose source is a DATASUS
file, matched to its dataset by the importer's own name reading (``parse_name`` on the
row's directory), so no second table says which fixture belongs to which dictionary (#280).
``sih_rj_rr_2024_01_mini.dbc`` (RJRR2401, 30 records), ``sih_sp_rr_2024_01_mini.dbc``
(SPRR2401, 35.669) and ``sih_er_rr_2024_01_mini.dbc`` (ERRR2401, 31) are also read back
through ``sus.load``. The dates of the APAC de Nefrologia (#183) are read from
``sia_an_pa_2014_10_mini.dbc`` (ANPA1410, 2 records).
"""

from __future__ import annotations

import csv
import re
import warnings
from datetime import date
from functools import cache
from pathlib import Path
from urllib.parse import urlparse

import polars as pl
import pytest

import omnisus as sus
from omnisus.sources.datasus_ftp.datasets import REGISTRY, release_of
from omnisus.sources.datasus_ftp.filenames import parse_name
from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe
from omnisus.transforms.cnv import parse_def
from omnisus.transforms.dictionaries import DATE_FORMATS, load_dicionario
from tests.support.lake_rows import load_fixture
from tests.unit.test_fixture_provenance import load_fixture_rows
from tests.unit.test_public_api import _FIXTURE_FOR

ROOT = Path(__file__).resolve().parents[3]
DICIONARIOS = Path(sus.__file__).parent / "data" / "dicionarios"
EARLIEST = date(1900, 1, 1)
# The one dictionary issue that lets a date fall outside EARLIEST..the file's server date.
OUT_OF_BOUNDS = "data-implausivel"
# The issues that say why a field whose values look like dates stays a string (#279).
STRING_DATE = {"data-incompleta", "data-aammdd-sem-seculo"}


def _dataset_of(source: str) -> str:
    directory, name = urlparse(source).path.rsplit("/", 1)
    (dataset,) = [
        d.name for d in REGISTRY.values() if release_of(d, directory) and parse_name(d, name)
    ]
    return dataset


def _fixtures_by_dataset() -> dict[str, list[tuple[str, date]]]:
    """dataset -> [(fixture, server date of its file)], in the order of FIXTURES.md."""
    out: dict[str, list[tuple[str, date]]] = {}
    for row in load_fixture_rows():
        if row["file"].startswith("dbc/") and row["source"].startswith("ftp://"):
            fixture = row["file"].removeprefix("dbc/").removesuffix(".dbc")
            modified = date.fromisoformat(row["server_modified"][:10])
            out.setdefault(_dataset_of(row["source"]), []).append((fixture, modified))
    return out


FIXTURES_OF = _fixtures_by_dataset()
DBC_CASES = [(dataset, fixture) for dataset, rows in FIXTURES_OF.items() for fixture, _ in rows]
RJ_DATES = ("nasc", "dt_inter", "dt_saida")
SP_DATES = ("sp_dtinter", "sp_dtsaida")
ER = "sih_aih_rejeitada_erro"
ER_DATES = ("dt_inter", "dt_saida")
ER_CENSUS = ROOT / "evidence/2026-11-29-er-datas/census.csv"
AN = "sia_apac_nefrologia"
AN_DEF_DATES = {"ap_dtinic": 66, "ap_dtfim": 68, "ap_dtsolic": 81, "ap_dtaut": 83}
AN_DATES = (*AN_DEF_DATES, "an_dtpdr")
CNV = ROOT / "sources" / "cnv"


@pytest.fixture(scope="module")
def frames(tmp_path_factory) -> dict[str, pl.DataFrame]:
    out = {}
    for dataset in {"sih_aih_rejeitada", "sih_servicos_profissionais", ER, AN}:
        fixture, scope = _FIXTURE_FOR[dataset]
        out[dataset] = load_fixture(dataset, fixture, scope, tmp_path_factory.mktemp(dataset))
    return out


def _field(dataset: str, name: str) -> dict:
    return next(f for f in load_dicionario(dataset).raw["schema"]["fields"] if f["name"] == name)


def _filled(frame: pl.DataFrame, name: str) -> pl.Series:
    values = frame[name].cast(pl.String).str.strip_chars()
    return values.filter(values.is_not_null() & (values != ""))


def _open_issues(field: dict) -> set[str]:
    issues = field.get("x-metadata", {}).get("issues", [])
    return {i["id"] for i in issues if i["status"] == "open"}


@cache
def _read(dataset: str, fixture: str) -> pl.DataFrame:
    """The fixture as the import stages it: a DBF ``D`` field arrives as ``Date``."""
    path = ROOT / "tests" / "fixtures" / "dbc" / f"{fixture}.dbc"
    return dbc_bytes_to_lazyframe(path.read_bytes(), dataset=dataset).collect()


def _dates(field: dict, column: pl.Series, where: str) -> pl.Series:
    """The filled values of a ``date`` field, read without loss, or the test fails.

    A DBF ``D`` field needs no check: the reader refuses a value that is neither blank
    nor a calendar date. A text field needs its ``x-format``, eight digits and a date
    of that pattern in every filled value."""
    if column.dtype == pl.Date:
        return column.drop_nulls()
    assert field.get("x-format"), f"{where}: a date read as {column.dtype} needs an x-format"
    values = column.cast(pl.String).str.strip_chars()
    values = values.filter(values.is_not_null() & (values != ""))
    assert values.str.contains(r"^\d{8}$").all(), where
    dates = values.str.strptime(pl.Date, DATE_FORMATS[field["x-format"]], strict=False)
    assert dates.null_count() == 0, where
    return dates


@cache
def _outside(dataset: str, fixture: str) -> dict[str, str]:
    """Each ``date`` field of the dictionary with filled values before 1900 or after the
    day the server dated the fixture's file -> how many, and their range."""
    frame, upper = _read(dataset, fixture), dict(FIXTURES_OF[dataset])[fixture]
    out = {}
    for field in load_dicionario(dataset).raw["schema"]["fields"]:
        if field["type"] != "date" or field["name"] not in frame.columns:
            continue
        dates = _dates(field, frame[field["name"]], f"{dataset}.{field['name']} in {fixture}")
        bad = dates.filter((dates < EARLIEST) | (dates > upper))
        if bad.len():
            out[field["name"]] = f"{bad.len()} of {dates.len()}, {bad.min()}..{bad.max()}"
    return out


def _whole_dates(column: pl.Series, upper: date) -> bool:
    """Every filled value is eight digits and a date of one pattern from 1900 to ``upper``.

    The bounds keep out codes that merely parse: a CEP such as ``15160415`` reads as
    ddMMyyyy only with the year 1516."""
    values = column.cast(pl.String).str.strip_chars()
    values = values.filter(values.is_not_null() & (values != ""))
    if not values.len() or not values.str.contains(r"^\d{8}$").all():
        return False
    for pattern in DATE_FORMATS.values():
        dates = values.str.strptime(pl.Date, pattern, strict=False)
        if not dates.null_count() and dates.min() >= EARLIEST and dates.max() <= upper:
            return True
    return False


@pytest.mark.parametrize(("dataset", "fixture"), DBC_CASES)
def test_every_date_reads_every_fixture_strictly(dataset, fixture) -> None:
    """Every DBC fixture of every dictionary (#280). A ``date`` field reads without loss
    (``_dates``) and falls from 1900 to the day the server dated the file
    (``server_modified`` in FIXTURES.md), unless the field declares the open issue
    ``data-implausivel``: the values stay as published (AGENTS.md rule 1), and the
    dictionary says so. A ``string`` field whose filled values are all whole dates in those
    bounds is a date declared as text (#279), unless an issue says why it stays text. A
    value the other pattern also reads is reported, since the format claim then rests on
    more than the parse."""
    frame, upper = _read(dataset, fixture), dict(FIXTURES_OF[dataset])[fixture]
    fields = {f["name"]: f for f in load_dicionario(dataset).raw["schema"]["fields"]}
    outside = {
        name: found
        for name, found in _outside(dataset, fixture).items()
        if OUT_OF_BOUNDS not in _open_issues(fields[name])
    }
    assert outside == {}, f"{dataset} in {fixture} (file of {upper})"
    as_text = [
        name
        for name, field in fields.items()
        if field["type"] == "string"
        and name in frame.columns
        and not STRING_DATE & _open_issues(field)
        and _whole_dates(frame[name], upper)
    ]
    assert as_text == [], f"{dataset} in {fixture}: dates declared string"
    for name, field in fields.items():
        if field.get("x-format") and name in frame.columns:
            values = _filled(frame, name)
            other = DATE_FORMATS["ddMMyyyy" if field["x-format"] == "yyyyMMdd" else "yyyyMMdd"]
            both = values.str.strptime(pl.Date, other, strict=False).drop_nulls().len()
            if both:
                where = f"{dataset}.{name} in {fixture}"
                warnings.warn(
                    f"{where}: {both} of {values.len()} also read as {other}", stacklevel=1
                )


DECLARED_OUT_OF_BOUNDS = sorted(
    (dataset, field["name"])
    for dataset in FIXTURES_OF
    for field in load_dicionario(dataset).raw["schema"]["fields"]
    if field["type"] == "date" and OUT_OF_BOUNDS in _open_issues(field)
)


@pytest.mark.parametrize(("dataset", "name"), DECLARED_OUT_OF_BOUNDS)
def test_a_declared_out_of_bounds_date_rests_on_a_fixture_or_on_evidence(dataset, name) -> None:
    """An exception does not outlive its reason: a fixture of the dictionary holds a value
    of the field outside the bounds, or the issue cites a file of ``evidence/`` that
    exists (``sia_apac_nefrologia.ap_dtsolic`` rests on the census of every AN file)."""
    shown = [f for f, _ in FIXTURES_OF[dataset] if name in _outside(dataset, f)]
    (issue,) = [
        i for i in _field(dataset, name)["x-metadata"]["issues"] if i["id"] == OUT_OF_BOUNDS
    ]
    cited = [
        path
        for path in re.findall(r"evidence/[\w./-]*\w", issue["description"])
        if (ROOT / path).is_file()
    ]
    assert shown or cited, f"{dataset}.{name}"


@pytest.mark.parametrize(
    ("dataset", "names"),
    [
        ("sih_aih_rejeitada", RJ_DATES),
        ("sih_servicos_profissionais", SP_DATES),
        (ER, ER_DATES),
        (AN, AN_DEF_DATES),
    ],
)
def test_rj_sp_and_an_dates_declare_the_format_the_fixtures_show(dataset, names) -> None:
    for name in names:
        field = _field(dataset, name)
        assert field["type"] == "date" and field["x-format"] == "yyyyMMdd", name
        claim = next(c for c in field["x-metadata"]["claims"] if c["target"] == "/field/format")
        assert claim["status"] == "unreviewed" and claim["reviewer"] is None, name
        assert claim["method"] == "fixture-measure", name
        issue = next(
            i for i in field["x-metadata"]["issues"] if i["id"] == "formato-sem-documento"
        )
        assert issue["status"] == "open", name


@pytest.mark.parametrize(
    ("dataset", "fixture", "uf", "names"),
    [
        ("sih_aih_rejeitada", "sih_rj_rr_2024_01_mini", "RR", RJ_DATES),
        ("sih_servicos_profissionais", "sih_sp_rr_2024_01_mini", "RR", SP_DATES),
        (ER, "sih_er_rr_2024_01_mini", "RR", ER_DATES),
        (AN, "sia_an_pa_2014_10_mini", "PA", AN_DATES),
    ],
)
def test_the_observation_names_the_server_file_and_what_the_fixture_shows(
    dataset, fixture, uf, names, frames
) -> None:
    row = next(r for r in load_fixture_rows() if r["file"] == f"dbc/{fixture}.dbc")
    for name in names:
        (observation,) = _field(dataset, name)["x-metadata"]["observations"]
        assert observation["sha256"] == row["source_sha256"], name
        assert observation["url"] == row["source"], name
        assert observation["file"] == row["source"].rsplit("/", 1)[1], name
        assert observation["field_name"] == name and observation["uf"] == uf
        values = _filled(frames[dataset], name)
        observed = observation["observed"]
        assert observed["pattern"] == "yyyyMMdd"
        assert observed["filled"] == values.len() == observed["valid"], name
        parsed = values.str.strptime(pl.Date, "%Y%m%d")
        assert observed["valid_min"] == parsed.min().isoformat(), name
        assert observed["valid_max"] == parsed.max().isoformat(), name
        both = values.str.strptime(pl.Date, "%d%m%Y", strict=False).drop_nulls().len()
        assert observed["also_valid_as_ddMMyyyy"] == both, name


@pytest.mark.parametrize(
    ("dataset", "name", "member", "line"),
    [
        ("sih_aih_rejeitada", "dt_inter", "sih/RJ2008.DEF", 242),
        ("sih_aih_rejeitada", "dt_saida", "sih/RJ2008.DEF", 247),
        ("sih_servicos_profissionais", "sp_dtinter", "sih/SP2008.DEF", 20),
    ],
)
def test_the_def_places_the_year_and_the_month_of_three_dates_and_no_day(
    dataset, name, member, line
) -> None:
    """The packaged DEF (TAB_SIH.zip, hash in ``vinculos.json``) binds the field at
    position 1 to ANO.CNV and at position 5 to MESES.CNV, on the two lines the claim
    cites; no line of it starts anywhere else, so the day is still only measured."""
    text = (CNV / member).read_bytes().decode("latin-1")
    year, month = (parse_def(text.splitlines()[n - 1])[0] for n in (line, line + 1))
    assert (year.field, year.start, year.table[4:]) == (name.upper(), 1, "ANO.CNV")
    assert (month.field, month.start, month.table[4:]) == (name.upper(), 5, "MESES.CNV")
    assert {b.start for b in parse_def(text) if b.field == name.upper()} == {1, 5}
    claim = next(
        c for c in _field(dataset, name)["x-metadata"]["claims"] if c["target"] == "/field/format"
    )
    cited = "; ".join(f"{b.kind}{b.label}, {b.field}, {b.start}, {b.table}" for b in (year, month))
    assert claim["evidence"] == [
        {
            "source_id": "sih-tab-f05b32f32908",
            "pages": [],
            "locator": f"{member[4:]}, linhas {line}-{line + 1}: {cited}",
        }
    ]


@pytest.mark.parametrize(
    ("dataset", "name", "member"),
    [
        ("sih_aih_rejeitada", "nasc", "sih/RJ2008.DEF"),
        ("sih_servicos_profissionais", "sp_dtsaida", "sih/SP2008.DEF"),
        (ER, "dt_inter", "sih/Motivo_de_Erro.DEF"),
        (ER, "dt_saida", "sih/Motivo_de_Erro.DEF"),
    ],
)
def test_the_def_has_no_line_for_the_two_other_dates(dataset, name, member) -> None:
    text = (CNV / member).read_bytes().decode("latin-1")
    assert not [b for b in parse_def(text) if b.field == name.upper()]
    claim = next(
        c for c in _field(dataset, name)["x-metadata"]["claims"] if c["target"] == "/field/format"
    )
    assert claim["evidence"] == []


def test_rj_gestor_dt_stays_a_string_because_no_fixture_fills_it(frames) -> None:
    field = _field("sih_aih_rejeitada", "gestor_dt")
    assert field["type"] == "string" and "x-format" not in field
    assert _filled(frames["sih_aih_rejeitada"], "gestor_dt").len() == 0
    assert {i["id"] for i in field["x-metadata"]["issues"]} == {"formato-sem-valor"}


@pytest.mark.parametrize(("name", "line"), sorted({**AN_DEF_DATES, "ap_dtocor": 79}.items()))
def test_the_an_def_places_the_year_and_the_year_month_at_1_and_no_day(name, line) -> None:
    """APAC_Nefrologia.DEF (TAB_SIA.zip, hash in ``vinculos.json``) binds the field at
    position 1 to ANOMES2008.CNV and to ANO_2008.CNV, on the two lines the claim cites; no
    line starts anywhere else, so the day is still only measured."""
    text = (CNV / "sia/APAC_Nefrologia.DEF").read_bytes().decode("latin-1")
    year_month, year = (parse_def(text.splitlines()[n - 1])[0] for n in (line, line + 1))
    assert (year_month.field, year_month.start) == (name.upper(), 1)
    assert (year.field, year.start) == (name.upper(), 1)
    assert (year_month.table, year.table) == ("CNV/ANOMES2008.CNV", "CNV/ANO_2008.CNV")
    assert {b.start for b in parse_def(text) if b.field == name.upper()} == {1}
    claim = next(
        c for c in _field(AN, name)["x-metadata"]["claims"] if c["target"] == "/field/format"
    )
    cited = "; ".join(
        f"{b.kind}{b.label}, {b.field}, {b.start}, {b.table}" for b in (year_month, year)
    )
    assert claim["evidence"] == [
        {
            "source_id": "sia-tab-e5812b51d802",
            "pages": [],
            "locator": f"APAC_Nefrologia.DEF, linhas {line}-{line + 1}: {cited}",
        }
    ]


def test_an_dtpdr_takes_the_format_the_informe_gives_and_the_def_has_no_line_for_it() -> None:
    """Informe Técnico SIASUS 2019-07, p. 8, layout of ANUFAAMM.DBF: AN_DTPDR is the only
    date whose format the AN layout writes. A person compared the claim with the page
    (#310); the document is not packaged, and the fixture is what this test reads."""
    field = _field(AN, "an_dtpdr")
    assert field["type"] == "date" and field["x-format"] == "yyyyMMdd"
    text = (CNV / "sia/APAC_Nefrologia.DEF").read_bytes().decode("latin-1")
    assert not [b for b in parse_def(text) if b.field == "AN_DTPDR"]
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/format"]
    assert claim["status"] == "verified_in_source" and claim["reviewer"] == "marcelaqs"
    assert claim["method"] != "fixture-measure"
    assert claim["evidence"] == [
        {
            "source_id": "siasus-70fe69dbd4cf",
            "pages": [8],
            "locator": 'AN_DTPDR CHAR (8): "Data (AAAAMMDD) da PRIMEIRA diálise realizada"',
        }
    ]
    assert {i["id"] for i in field["x-metadata"]["issues"]} == {"data-implausivel"}


@pytest.mark.parametrize("name", [*AN_DEF_DATES, "ap_dtocor"])
def test_the_an_layout_of_the_informe_gives_no_format_to_the_ap_dates(name) -> None:
    """Same page: the AN layout describes the five AP_DT* without a format, so the field
    issue names the page and says so."""
    (issue,) = [
        i for i in _field(AN, name)["x-metadata"]["issues"] if i["id"].startswith("formato")
    ]
    assert "siasus-70fe69dbd4cf), p. 8" in issue["description"]
    assert "não foi conferido" not in issue["description"]


def test_an_ap_dtocor_takes_the_format_the_one_filled_record_of_anrr1401_shows(
    frames, dbc_fixture
) -> None:
    """ANPA1410 leaves AP_DTOCOR blank in its 2 records; ANRR1401 fills it in 1 of 162."""
    assert _filled(frames[AN], "ap_dtocor").len() == 0
    fixture = "sia_an_rr_2014_01_mini"
    frame = dbc_bytes_to_lazyframe(dbc_fixture(fixture).read_bytes(), dataset=AN).collect()
    values = _filled(frame, "ap_dtocor")
    assert frame.height == 162 and values.to_list() == ["20140129"]
    field = _field(AN, "ap_dtocor")
    assert field["type"] == "date" and field["x-format"] == "yyyyMMdd"
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/format"]
    assert (claim["method"], claim["status"], claim["reviewer"]) == (
        "fixture-measure",
        "unreviewed",
        None,
    )
    row = next(r for r in load_fixture_rows() if r["file"] == f"dbc/{fixture}.dbc")
    (observation,) = field["x-metadata"]["observations"]
    assert (observation["sha256"], observation["url"]) == (row["source_sha256"], row["source"])
    assert (observation["file"], observation["uf"]) == ("ANRR1401.dbc", "RR")
    assert observation["observed"] == {
        "pattern": "yyyyMMdd",
        "filled": 1,
        "valid": 1,
        "valid_min": "2014-01-29",
        "valid_max": "2014-01-29",
        "also_valid_as_ddMMyyyy": 0,
    }
    assert {i["id"] for i in field["x-metadata"]["issues"]} == {"formato-sem-documento"}


def test_anrr1401_reads_the_five_other_an_dates_as_yyyymmdd_and_holds_two_implausible_ones(
    dbc_fixture,
) -> None:
    """The 162 records fill the five dates with 8 digits that are valid yyyyMMdd dates, none
    of them a ddMMyyyy date. Two values are valid and implausible for a file of 2014-01: an
    authorization in 2043 and a first dialysis in 2016-11. Each field says so in an issue."""
    raw = dbc_fixture("sia_an_rr_2014_01_mini").read_bytes()
    frame = dbc_bytes_to_lazyframe(raw, dataset=AN).collect()
    for name in AN_DATES:
        values = _filled(frame, name)
        assert values.len() == 162 and values.str.contains(r"^\d{8}$").all(), name
        assert values.str.strptime(pl.Date, "%Y%m%d", strict=False).null_count() == 0, name
        assert values.str.strptime(pl.Date, "%d%m%Y", strict=False).drop_nulls().len() == 0, name
    after = {name: sorted(v for v in _filled(frame, name) if v > "20140228") for name in AN_DATES}
    assert after == {
        "ap_dtinic": [],
        "ap_dtfim": ["20140331"] * 97,
        "ap_dtsolic": [],
        "ap_dtaut": ["20430101"],
        "an_dtpdr": ["20161101"],
    }
    for name in ("ap_dtaut", "an_dtpdr"):
        (issue,) = [
            i for i in _field(AN, name)["x-metadata"]["issues"] if i["id"] == "data-implausivel"
        ]
        assert issue["status"] == "open" and after[name][0] in issue["description"], name


def test_check_columns_now_checks_the_rj_sp_and_an_dates(frames) -> None:
    for dataset, names in (
        ("sih_aih_rejeitada", RJ_DATES),
        ("sih_servicos_profissionais", SP_DATES),
        (AN, AN_DATES),
    ):
        report = sus.check_columns(dataset, frames[dataset]).rows_by_key(
            "column", named=True, unique=True
        )
        for name in names:
            assert report[name]["pct_invalid_dates"] == 0.0, name
            assert report[name]["date_min"] is not None, name


def test_check_columns_and_the_harmonisation_share_the_eight_digit_guard() -> None:
    """Synthetic (AGENTS.md rule 2): malformed input the fixtures do not hold, since
    ``test_every_date_reads_every_fixture_strictly`` finds eight digits in every value it
    reads. ``'1012023'`` (the 0 of the day lost) parses with a non-strict pattern; the
    guard of ``analytical_projection`` calls it invalid, and so must ``check_columns``."""
    frame = pl.DataFrame({"dtobito": ["01012023", "1012023", " 02012023 ", "0101202"]})
    report = sus.check_columns("sim_obitos", frame).rows_by_key("column", named=True, unique=True)
    assert report["dtobito"]["pct_invalid_dates"] == 50.0


def _br(number: int) -> str:
    return f"{number:,}".replace(",", ".")


@pytest.mark.parametrize("name", ER_DATES)
def test_the_er_issue_quotes_the_census_of_every_er_file(name) -> None:
    """``evidence/2026-11-29-er-datas/census.csv`` read every ER file the server listed: each
    that has the field publishes it as C(10), and every value is a yyyyMMdd date. The issue
    of the field quotes those counts; this test cannot tell whether they are right, which is
    what running ``census.py`` again is for."""
    with ER_CENSUS.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    absent = [r for r in rows if r[f"{name}_layout"] == "absent"]
    present = [r for r in rows if r[f"{name}_layout"] != "absent"]
    assert {r[f"{name}_layout"] for r in present} == {"C10"}
    assert sum(int(r[f"{name}_blank"]) + int(r[f"{name}_other"]) for r in present) == 0
    issue = next(
        i["description"]
        for i in _field(ER, name)["x-metadata"]["issues"]
        if i["id"] == "formato-sem-documento"
    )
    counts = (
        len(rows),
        sum(int(r["records"]) for r in rows),
        len(absent),
        sum(int(r["records"]) for r in absent),
        len(present),
        sum(int(r[f"{name}_yyyymmdd"]) for r in present),
        sum(int(r[f"{name}_also_ddmmyyyy"]) for r in present),
    )
    for count in counts:
        assert _br(count) in issue, (name, count)
    assert {r["file"][:6] for r in absent} == {"ERAP11"}
    early = {r["file"].removesuffix(".dbc") for r in present if r[f"{name}_min"] < "1900"}
    assert all(file in issue for file in early) and (len(early) == 3) == (name == "dt_inter")
