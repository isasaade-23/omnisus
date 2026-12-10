"""The X lines of the TabWin DEFs, which bind most field -> CNV links (#210).

TabWin.pdf (p. 87) lists the line functions A, R, S, L, C, Q, D, T, I and G; ``X`` is not
among them. ``evidence/2026-12-06-def-linha-x/`` counts, from committed files only, the
initial of every line of the DEFs in ``sources/cnv/``, the line each link of
``vinculos.json`` comes from, and, for the links on an ``X`` or ``x`` line, whether the
values of the DBC fixtures and of the #184 count are keys of the linked map. The tests
below fail when a table no longer matches what it counts, and when
``docs/dicionario/manutencao.md`` stops citing it.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from omnisus.transforms.dictionaries import load_dicionario
from tests.unit.test_sim_valores_medidos import NOT_IN_THE_MAP
from tests.unit.transforms.test_decode_coverage import REMAINING

ROOT = Path(__file__).resolve().parents[2]
FOLDER = "evidence/2026-12-06-def-linha-x"
EVIDENCE = ROOT / FOLDER
CNV = ROOT / "sources/cnv"
VINCULOS = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
SIM_SUBSETS = ("sim_obitos_externos", "sim_obitos_infantis", "sim_obitos_maternos")


def _rows(name: str) -> list[dict[str, str]]:
    with (EVIDENCE / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _x_links() -> dict[str, set[str]]:
    """Dataset -> fields linked on an X or x line, the SIM subsets taking sim_obitos'."""
    found: dict[str, set[str]] = {}
    for row in _rows("vinculos.csv"):
        if row["inicial"] in ("X", "x"):
            found.setdefault(row["dataset"], set()).add(row["campo"])
    return {**found, **dict.fromkeys(SIM_SUBSETS, found["sim_obitos"])}


def test_the_line_counts_are_those_of_the_committed_defs() -> None:
    recount = {}
    for path in CNV.rglob("*"):
        if path.suffix.lower() != ".def":
            continue
        member = path.relative_to(CNV).as_posix()
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == VINCULOS["membros"][member]["sha256"]
        for initial, n in Counter(x[:1] for x in raw.decode("latin-1").splitlines()).items():
            recount[member, VINCULOS["membros"][member]["sha256"], initial] = n
    recorded = {
        (r["def"], r["sha256"], r["inicial"]): int(r["linhas"]) for r in _rows("linhas.csv")
    }
    assert recorded == recount
    assert len({member for member, _, _ in recount}) == 39
    lines: Counter[str] = Counter()
    sim: Counter[str] = Counter()
    for (member, _, initial), n in recount.items():
        lines[initial] += n
        if member == "sim/Obito_1996_CID10.def":
            sim[initial] += n
    assert (lines["X"], lines["x"]) == (2243, 78)
    # The DEF of issue #210: 145 lines start with X and 16 with x.
    assert (sim["X"], sim["x"]) == (145, 16)


def test_each_link_comes_from_the_line_its_claim_cites() -> None:
    """Every field of vinculos.json is listed, with the initial of the DEF line that the
    `/field/codes` claim the generator wrote quotes (`<DEF>: <line>; <member>`)."""
    rows = _rows("vinculos.csv")
    assert {(r["dataset"], r["campo"]) for r in rows} == {
        (dataset, field)
        for dataset, spec in VINCULOS["datasets"].items()
        for field in spec["campos"]
    }
    for row in rows:
        definition = load_dicionario(row["dataset"]).field_def(row["campo"])
        (claim,) = [c for c in definition["x-metadata"]["claims"] if c["target"] == "/field/codes"]
        prefix = f"{Path(row['def']).name}: {row['inicial']}"
        assert any(e["locator"].startswith(prefix) for e in claim["evidence"]), row
    # The RD of 1992 to 2007 cite three DEFs per field, all on lines of the same letter.
    initials = Counter(i for _, _, i in {(r["dataset"], r["campo"], r["inicial"]) for r in rows})
    assert initials == {"X": 335, "L": 41, "T": 20, "C": 12, "D": 5, "x": 4, "S": 1}
    sim = Counter(r["inicial"] for r in rows if r["dataset"] == "sim_obitos")
    assert sim == {"X": 28, "x": 2}


def test_the_fixtures_hold_only_known_gaps_in_the_x_line_fields() -> None:
    """Every fixture test_decode_coverage reads for a dataset with an X-line link is
    measured, and the non-blank values outside the map are those REMAINING pins."""
    links = _x_links()
    rows = _rows("fixtures.csv")
    measured = {(r["dataset"], r["fixture"]) for r in rows}
    assert {pair for pair in REMAINING if pair[0] in links} <= measured
    for dataset, fixture in measured & set(REMAINING):
        expected = {
            (field, value, n)
            for field, value, n in REMAINING[dataset, fixture]
            if field in links[dataset] and value.strip()
        }
        found = {
            (r["campo"], value, int(n))
            for r in rows
            if (r["dataset"], r["fixture"]) == (dataset, fixture) and r["valores_fora"]
            for value, n in (item.rsplit(":", 1) for item in r["valores_fora"].split(" "))
        }
        assert found == expected, (dataset, fixture)
    filled = sum(int(r["preenchidos"]) for r in rows)
    outside = sum(int(r["fora_do_mapa"]) for r in rows)
    assert (filled, outside) == (975_318, 3_397)


def test_the_sim_count_of_184_matches_its_own_list() -> None:
    """The values outside the map in the X-line fields of sim_obitos are those
    test_sim_valores_medidos lists for the same fields."""
    rows = _rows("sim_valores_do.csv")
    assert {r["campo"] for r in rows} == _x_links()["sim_obitos"]
    found = {
        r["campo"]: {
            v: int(n) for v, n in (i.rsplit(":", 1) for i in r["valores_fora"].split(" "))
        }
        for r in rows
        if r["valores_fora"]
    }
    fields = {r["campo"] for r in rows}
    assert found == {f: v for f, v in NOT_IN_THE_MAP.items() if f in fields}
    assert sum(int(r["preenchidos"]) for r in rows) == 28_630_246
    assert sum(int(r["fora_do_mapa"]) for r in rows) == 18_368


def test_the_maintenance_guide_says_what_an_x_line_rests_on() -> None:
    text = (ROOT / "docs/dicionario/manutencao.md").read_text(encoding="utf-8")
    section = text.split("## Linhas X do DEF", 1)[1].split("\n## ", 1)[0]
    assert FOLDER in section and "evidence/2026-11-18-sim-valores-do" in section
    assert "p. 87" in section and "#210" in section
    assert "339" in section and "418" in section
