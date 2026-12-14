"""RD 1998-2007: gestor_cod takes the AUTORIZ.CNV of the era; cod_idade stays without a map.

Decisions of issue #306 (maintainer, 2026-12-11): AUTORIZ.CNV labels the two-character
codes; the three-character codes the files write from 2006-04 stay unlabeled, and the
LIBGESTOR.dbf of 2008 does not enter the era. IDADEBAS.CNV stays out: like the other three
age CNVs, it compares three characters from COD_IDADE, which has one, as for RD2008.DEF
(issue 6).

Real data: ``sih_199201_199712/AUTORIZ.CNV``, byte-identical in the three era packages
(``evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv``); the three packaged RD.DEF,
which bind GESTOR_COD to it at position 1; the census
(``evidence/2026-10-01-rd-1992-2007-layouts/census.csv``); and the fixtures
``sih_rd_rr_2004_07_excerpt`` (C2, ``00``) and ``sih_rd_rr_2007_12_mini`` (C3, ``000``,
``001``, ``002``).
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe
from omnisus.transforms.cnv import cnv_map, parse_cnv
from omnisus.transforms.dictionaries import load_dicionario

ROOT = Path(__file__).resolve().parents[3]
CNV = ROOT / "sources" / "cnv"
EVIDENCE = ROOT / "evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv"
CENSUS = ROOT / "evidence/2026-10-01-rd-1992-2007-layouts/census.csv"
ERA2 = "sih_aih_reduzida_1998_2007"
MEMBER = "sih_199201_199712/AUTORIZ.CNV"
PACKAGES = ("sih_199201_199712", "sih_199801_200307", "sih_200308_200712")
ISSUE = "gestor_cod-tres-caracteres-sem-rotulo"


def _field(dataset: str, name: str) -> dict:
    fields = load_dicionario(dataset).raw["schema"]["fields"]
    return next(f for f in fields if f["name"] == name)


def _widths(name: str) -> dict[str, tuple[str, str]]:
    """Width of `name` in the census -> (first month, last month)."""
    out: dict[str, tuple[str, str]] = {}
    with CENSUS.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            words = row["fields"].split(" ")
            spec = dict(zip(words[::2], words[1::2], strict=True)).get(name)
            if spec:
                first, last = out.get(spec, (row["month"], row["month"]))
                out[spec] = (min(first, row["month"]), max(last, row["month"]))
    return out


def _values(dbc_fixture, fixture: str) -> set[str]:
    raw = dbc_fixture(fixture).read_bytes()
    return set(dbc_bytes_to_lazyframe(raw, dataset=ERA2).collect()["gestor_cod"])


def test_the_packaged_autoriz_has_the_bytes_the_three_packages_publish() -> None:
    digest = hashlib.sha256((CNV / MEMBER).read_bytes()).hexdigest()
    with EVIDENCE.open(encoding="utf-8", newline="") as f:
        recorded = {r["sha256"] for r in csv.DictReader(f) if r["member"] == "AUTORIZ.CNV"}
    assert recorded == {digest}
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    for package in PACKAGES:
        assert membros[f"{package}/AUTORIZ.CNV"]["sha256"] == digest


def test_gestor_cod_of_1998_2007_is_the_map_of_autoriz_cnv() -> None:
    field = _field(ERA2, "gestor_cod")
    table = cnv_map(parse_cnv((CNV / MEMBER).read_bytes().decode("latin-1")))
    assert field["x-decode"] == table
    assert {len(k) for k in table} == {2}
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/codes"]
    assert claim["method"] == "cnv-parse"
    assert [e["source_id"] for e in claim["evidence"]] == [
        "sih-tab-b433310785e0",
        "sih-tab-171271844c06",
        "sih-tab-80582969071f",
    ]


def test_the_two_character_codes_have_a_label_and_the_three_character_ones_an_issue(
    dbc_fixture,
) -> None:
    assert _widths("GESTOR_COD") == {
        "C2.0": ("2002-08", "2006-03"),
        "C3.0": ("2006-04", "2007-12"),
    }
    field = _field(ERA2, "gestor_cod")
    assert _values(dbc_fixture, "sih_rd_rr_2004_07_excerpt") <= set(field["x-decode"])
    three = _values(dbc_fixture, "sih_rd_rr_2007_12_mini")
    assert three == {"000", "001", "002"} and not three & set(field["x-decode"])
    (issue,) = [i for i in field["x-metadata"]["issues"] if i["id"] == ISSUE]
    assert issue["status"] == "open"
    for needed in ("2006-04", "2007-12", "AUTORIZ.CNV", "LIBGESTOR", "#306"):
        assert needed in issue["description"], needed


def test_cod_idade_stays_without_a_map_and_says_why() -> None:
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    for dataset in ("sih_aih_reduzida_1992_1997", ERA2):
        spec = vinculos["datasets"][dataset]
        assert "cod_idade" not in spec["campos"]
        reason = spec["sem_cnv"]["cod_idade"]
        assert "decisão 5" not in reason
        assert "comparam três caracteres a partir de COD_IDADE, que tem um" in reason
        assert "issue 306" in reason
    assert not any(m.endswith("IDADEBAS.CNV") for m in vinculos["membros"])
