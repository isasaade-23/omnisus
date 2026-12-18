"""ABO: ap_cid_c1 to ap_cid_c5 take the map of CID_COM.CNV, which the DEF binds (#312).

APAC_Pos_Cirurgia_Bariatica.def (lines 40 to 44) binds each comorbidity field to
CNV/CID_COM.CNV and names its code in the line's title: I10 Hipertensão Arterial,
O24.3 Diabetes Mellitus, E78.0 Dispidemia, M19.9 Artrose and G47.3 Apnéia.

Real data: CID_COM.CNV, read from TAB_SIA.zip (``evidence/2026-11-28-tab-sia-republicado/
members.csv``); and every ABO and AMP file of SIASUS/200801_/Dados/ on 2026-12-15
(``evidence/2026-12-15-sia-abo-amp-cid/``: 1,635 ABO files, 557,210 records, 2014 to
2026; 917 AMP files, 211,313 records, 2016 to 2026).
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import pytest

from omnisus.transforms.cnv import cnv_map, parse_cnv
from omnisus.transforms.dictionaries import load_dicionario

ROOT = Path(__file__).resolve().parents[3]
CNV = ROOT / "sources" / "cnv"
CENSUS = ROOT / "evidence/2026-12-15-sia-abo-amp-cid"
ABO = "sia_apac_cirurgia_bariatrica"
AMP = "sia_apac_acompanhamento_multiprofissional"
MEMBER = "sia/CNV/CID_COM.CNV"
CODES = {
    "ap_cid_c1": "I10",
    "ap_cid_c2": "O243",
    "ap_cid_c3": "E780",
    "ap_cid_c4": "M199",
    "ap_cid_c5": "G473",
}


def _field(name: str) -> dict:
    return next(f for f in load_dicionario(ABO).raw["schema"]["fields"] if f["name"] == name)


def _read(name: str) -> list[dict[str, str]]:
    with (CENSUS / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_the_packaged_cid_com_has_the_bytes_tab_sia_publishes() -> None:
    digest = hashlib.sha256((CNV / MEMBER).read_bytes()).hexdigest()
    with (ROOT / "evidence/2026-11-28-tab-sia-republicado/members.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        (row,) = [r for r in csv.DictReader(handle) if r["member"] == "CNV/CID_COM.CNV"]
    assert row["sha256"] == digest
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    assert membros[MEMBER] == {
        "fonte": "sia-tab-1ce232b217c6",
        "membro": "CNV/CID_COM.CNV",
        "sha256": digest,
    }


@pytest.mark.parametrize("name", sorted(CODES))
def test_each_comorbidity_field_is_the_map_of_cid_com(name) -> None:
    field = _field(name)
    table = cnv_map(parse_cnv((CNV / MEMBER).read_bytes().decode("latin-1")))
    assert field["x-decode"] == table
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/codes"]
    (evidence,) = claim["evidence"]
    assert name.upper() in evidence["locator"] and "CID_COM.CNV" in evidence["locator"]


def test_each_comorbidity_field_holds_only_its_own_code() -> None:
    """Over every ABO file, a field is blank or holds the one code its DEF line names."""
    held = defaultdict(set)
    for row in _read("comorbidades.csv"):
        held[row["field"]].add(row["value"])
    assert {name: held[name] for name in CODES} == {n: {c} for n, c in CODES.items()}


def test_the_diabetes_field_says_its_code_is_of_chapter_xv() -> None:
    """O24.3 is pre-existing diabetes in pregnancy (chapter XV of the ICD-10); ABO writes it
    for diabetes, men included."""
    men = sum(
        int(r["records"])
        for r in _read("comorbidades.csv")
        if r["field"] == "ap_cid_c2" and r["ap_sexo"] == "M"
    )
    assert men == 2424
    (issue,) = [
        i
        for i in _field("ap_cid_c2")["x-metadata"]["issues"]
        if i["id"] == "ap_cid_c2-o243-capitulo-xv"
    ]
    assert issue["status"] == "open"
    for needed in ("O24.3", "capítulo XV", "2.424", "#312"):
        assert needed in issue["description"], needed


def test_the_census_read_every_listed_file() -> None:
    rows = _read("files.csv")
    assert sum(r["file"].startswith("ABO") for r in rows) == 1635
    assert sum(r["file"].startswith("AMP") for r in rows) == 917
    assert sum(int(r["records"]) for r in rows if r["file"].startswith("ABO")) == 557210


@pytest.mark.parametrize(
    ("dataset", "name"),
    [(ABO, "co_cidprim"), (ABO, "co_cidsec"), (AMP, "ap_cidpri"), (AMP, "ap_cidsec")],
)
def test_fields_left_without_reference_hold_0000_in_every_record(dataset, name) -> None:
    rows = [r for r in _read("cid.csv") if r["dataset"] == dataset and r["field"] == name]
    assert rows
    for row in rows:
        assert row["resolved"] == "0" and row["filled"] == row["records"], row
        assert row["without_row"] == f"0000:{row['records']}", row
