"""RD 1992-1997: espec takes the map of the era's ESPECIAL1D.CNV (issue #306).

Real data: ``sih_199201_199712/ESPECIAL1D.CNV``, read from TAB_SIH_199201-199712.zip and
byte-identical in the two other era packages
(``evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv``); the three packaged RD.DEF,
which bind ESPEC to it at position 1 ("Especialidad(<=99)"); the census
(``evidence/2026-10-01-rd-1992-2007-layouts/census.csv``), C1 in every file of 1992-01 to
1997-12; and the four RR fixtures of the era.

ESPEC is C1 in every file of this dataset, so the map's one width does not depend on
decision 6 of issue #12 (a map with keys of two widths), decided for 1998-2007 in #306
(``test_sih_rd_eras_cobranca_larguras.py``).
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
ERA1 = "sih_aih_reduzida_1992_1997"
MEMBER = "sih_199201_199712/ESPECIAL1D.CNV"
PACKAGES = {
    "TAB_SIH_199201-199712.zip": "sih_199201_199712",
    "TAB_SIH_199801-200307.zip": "sih_199801_200307",
    "TAB_SIH_200308-200712.zip": "sih_200308_200712",
}
FIXTURES = (
    "sih_rd_rr_1994_12_mini",
    "sih_rd_rr_1996_02_mini",
    "sih_rd_rr_1996_03_excerpt",
    "sih_rd_rr_1997_09_mini",
)


def _field() -> dict:
    return next(f for f in load_dicionario(ERA1).raw["schema"]["fields"] if f["name"] == "espec")


def test_the_packaged_member_has_the_bytes_the_three_packages_publish() -> None:
    raw = (CNV / MEMBER).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    with EVIDENCE.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["member"] == "ESPECIAL1D.CNV"]
    assert {r["zip"] for r in rows} == set(PACKAGES)
    assert {r["sha256"] for r in rows} == {digest}
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    for package in PACKAGES.values():
        assert membros[f"{package}/ESPECIAL1D.CNV"]["sha256"] == digest


def test_espec_of_1992_1997_is_the_map_of_especial1d_cnv() -> None:
    field = _field()
    table = cnv_map(parse_cnv((CNV / MEMBER).read_bytes().decode("latin-1")))
    assert field["x-decode"] == table
    assert field["x-decode"]["2"] == "Obstetrícia"
    (claim,) = field["x-metadata"]["claims"]
    assert (claim["target"], claim["method"]) == ("/field/codes", "cnv-parse")
    assert [e["source_id"] for e in claim["evidence"]] == [
        "sih-tab-b433310785e0",
        "sih-tab-171271844c06",
        "sih-tab-80582969071f",
    ]


def test_every_espec_of_the_era_fixtures_has_a_label_and_one_character(dbc_fixture) -> None:
    with (ROOT / "evidence/2026-10-01-rd-1992-2007-layouts/census.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        specs = set()
        for row in csv.DictReader(f):
            if row["month"] <= "1997-12":
                words = row["fields"].split(" ")
                specs.add(dict(zip(words[::2], words[1::2], strict=True))["ESPEC"])
    assert specs == {"C1.0"}
    labels = _field()["x-decode"]
    for fixture in FIXTURES:
        raw = dbc_fixture(fixture).read_bytes()
        values = set(dbc_bytes_to_lazyframe(raw, dataset=ERA1).collect()["espec"])
        assert values <= set(labels), fixture
