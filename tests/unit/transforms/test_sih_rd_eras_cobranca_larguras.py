"""RD 1992-2007: cobranca takes COBRDETS.CNV; espec and car_int of 1998-2007 take both widths.

Decisions of issue #306 (maintainer, 2026-12-11): COBRDETS.CNV for cobranca, citing only
the DEF of the packages that publish it, with an issue for its duplicated 54 and missing
44; for espec and car_int of 1998-2007, one map uniting the one-character and the
two-character CNV the era's RD.DEF binds, since their keys do not collide.

Real data: the CNVs, read from the three era packages and recorded in
``evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv``; the three packaged RD.DEF;
the census (``evidence/2026-10-01-rd-1992-2007-layouts/census.csv``); and the six RR
fixtures of the era.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe
from omnisus.transforms.cnv import cnv_map, parse_cnv
from omnisus.transforms.dictionaries import load_dicionario

ROOT = Path(__file__).resolve().parents[3]
CNV = ROOT / "sources" / "cnv"
EVIDENCE = ROOT / "evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv"
CENSUS = ROOT / "evidence/2026-10-01-rd-1992-2007-layouts/census.csv"
ERA1, ERA2 = "sih_aih_reduzida_1992_1997", "sih_aih_reduzida_1998_2007"
ZIPS = {
    "TAB_SIH_199201-199712.zip": "sih-tab-b433310785e0",
    "TAB_SIH_199801-200307.zip": "sih-tab-171271844c06",
    "TAB_SIH_200308-200712.zip": "sih-tab-80582969071f",
}
FIXTURES = {
    ERA1: (
        "sih_rd_rr_1994_12_mini",
        "sih_rd_rr_1996_02_mini",
        "sih_rd_rr_1996_03_excerpt",
        "sih_rd_rr_1997_09_mini",
    ),
    ERA2: ("sih_rd_rr_2004_07_excerpt", "sih_rd_rr_2007_12_mini"),
}
PAIRS = {"espec": ("ESPECIAL1D.CNV", "ESPECIAL.CNV"), "car_int": ("CARINT1D.CNV", "CARINT.CNV")}


def _field(dataset: str, name: str) -> dict:
    fields = load_dicionario(dataset).raw["schema"]["fields"]
    return next(f for f in fields if f["name"] == name)


def _recorded() -> dict[str, dict[str, str]]:
    """member -> zip -> sha256, as members.csv records them."""
    out: dict[str, dict[str, str]] = {}
    with EVIDENCE.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            out.setdefault(row["member"], {})[row["zip"]] = row["sha256"]
    return out


def _map(name: str) -> dict[str, str]:
    return cnv_map(parse_cnv((CNV / "sih_199201_199712" / name).read_bytes().decode("latin-1")))


def _codes_claim(field: dict) -> dict:
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/codes"]
    return claim


@pytest.mark.parametrize("name", ["ESPECIAL.CNV", "CARINT.CNV", "CARINT1D.CNV", "COBRDETS.CNV"])
def test_each_packaged_cnv_has_the_bytes_members_csv_records(name) -> None:
    digest = hashlib.sha256((CNV / "sih_199201_199712" / name).read_bytes()).hexdigest()
    assert set(_recorded()[name].values()) == {digest}


def test_cobrdets_is_missing_from_the_last_package_only() -> None:
    assert set(_recorded()["COBRDETS.CNV"]) == set(ZIPS) - {"TAB_SIH_200308-200712.zip"}
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    assert set(vinculos["fora_do_pacote"]) == {"sih_200308_200712/COBRDETS.CNV"}
    assert "sih_200308_200712/COBRDETS.CNV" not in vinculos["membros"]


@pytest.mark.parametrize("dataset", [ERA1, ERA2])
def test_cobranca_is_the_map_of_cobrdets_with_an_issue_for_44(dataset) -> None:
    field = _field(dataset, "cobranca")
    assert field["x-decode"] == _map("COBRDETS.CNV")
    assert "44" not in field["x-decode"]
    assert field["x-decode"]["54"] == "Óbitos s/necrópsia - do parturiente, perm RN"
    sources = [e["source_id"] for e in _codes_claim(field)["evidence"]]
    assert sources == [ZIPS["TAB_SIH_199201-199712.zip"], ZIPS["TAB_SIH_199801-200307.zip"]]
    (issue,) = [i for i in field["x-metadata"]["issues"] if i["id"] == "cobrdets-44-sem-rotulo"]
    assert issue["status"] == "open" and "#306" in issue["description"]


@pytest.mark.parametrize("name", sorted(PAIRS))
def test_espec_and_car_int_of_1998_2007_unite_the_two_widths(name) -> None:
    one, two = (_map(m) for m in PAIRS[name])
    assert {len(k) for k in one} == {1} and {len(k) for k in two} == {2}
    field = _field(ERA2, name)
    assert field["x-decode"] == one | two
    assert len(_codes_claim(field)["evidence"]) == 6
    with CENSUS.open(encoding="utf-8", newline="") as f:
        widths = set()
        for row in csv.DictReader(f):
            if row["month"] >= "1998-01":
                words = row["fields"].split(" ")
                widths.add(dict(zip(words[::2], words[1::2], strict=True)).get(name.upper()))
    assert widths - {None} == {"C1.0", "C2.0"}


@pytest.mark.parametrize(
    ("dataset", "fixture"), [(d, f) for d, fs in FIXTURES.items() for f in fs]
)
def test_every_value_of_the_era_fixtures_has_a_label(dbc_fixture, dataset, fixture) -> None:
    frame = dbc_bytes_to_lazyframe(dbc_fixture(fixture).read_bytes(), dataset=dataset).collect()
    names = ("cobranca",) if dataset == ERA1 else ("cobranca", "espec", "car_int")
    for name in names:
        assert set(frame[name]) <= set(_field(dataset, name)["x-decode"]), (fixture, name)
