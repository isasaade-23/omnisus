"""RD 1992-2007: every field the three RD.DEF bind has a map or a reason (issue #12, decision 5).

Real data: the three packaged ``RD.DEF`` (TAB_SIH of 1992-1997, 1998-2003 and 2003-2007,
SHA-256 in ``vinculos.json``), the dictionaries of the two eras and
``evidence/2026-10-01-rd-1992-2007-layouts/census.csv``.

The decision says the reasons of the fields without a map go to ``sem_cnv`` now, before the
era's CNVs are packaged. As for the RD of 2008 (#137, #156), each reason says what the
packaged DEFs say, read line by line:

- for each package whose DEF binds the field, ``<package> (linha N)`` or ``(linhas A-B, C e
  D)``: exactly the lines that bind it there;
- every member by name, or ``a N tabelas, entre elas X.CNV e Y.CNV``;
- ``X.CNV a partir da posição N`` for each start other than 1;
- that no member is packaged, and no member is, unless the reason says that a packaged
  member's map is that of the other era (``O mapa do X.CNV, ..., é o de <dataset>``), and
  that dataset binds the field to it (#306);
- every ``aux_X`` it names: exactly the field's ``foreignKeys``;
- ``decisão 4`` (a grouping table, no x-decode) only where a member is one of the tables
  the decision names; ``decisão 6`` (width changing inside the era) only where the census
  has more than one width for the field in the era.
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

import pytest

from omnisus.transforms.cnv import parse_def
from omnisus.transforms.dictionaries import load_dicionario

ROOT = Path(__file__).resolve().parents[3]
CNV = ROOT / "sources" / "cnv"
CENSUS = ROOT / "evidence/2026-10-01-rd-1992-2007-layouts/census.csv"
ERAS = {
    "sih_aih_reduzida_1992_1997": ("1992-01", "1997-12"),
    "sih_aih_reduzida_1998_2007": ("1998-01", "2007-12"),
}
# Issue #12, decision 4: "CNVs de agrupamento (UF, REGIAO, TGRUPO, CID10_3D, CID10CAP,
# CID9_CAP) não viram x-decode".
DECISION_4 = {"UF.CNV", "REGIAO.CNV", "TGRUPO.CNV", "CID10_3D.CNV", "CID10CAP.CNV", "CID9_CAP.CNV"}
_PACKAGE_LINES = re.compile(r"\b(sih_\d{6}_\d{6}) \(linhas? ([^)]+)\)")
_MEMBERS = re.compile(r"[\w-]+\.cnv\b", re.IGNORECASE)
_COUNT = re.compile(r"\ba (\d+) tabelas\b")
_STARTS = re.compile(r"([\w-]+\.cnv) a partir da posição (\d+)", re.IGNORECASE)
_UNPACKED = re.compile(r"\b(?:não|nenhum|nenhuma) está empacotad[oa]\b")
_REFERENCES = re.compile(r"\baux_\w+")
_ELSEWHERE = re.compile(
    r"O mapa do ([\w-]+\.cnv), [^.]*, é o de (sih_aih_reduzida_\d{4}_\d{4})", re.IGNORECASE
)


def _vinculos() -> dict:
    return json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))


def _lines(group: str) -> set[int]:
    out: set[int] = set()
    for first, last in re.findall(r"(\d+)(?:-(\d+))?", group):
        out.update(range(int(first), int(last or first) + 1))
    return out


def _bindings(dataset: str) -> dict[str, dict[str, list[tuple[int, object]]]]:
    """field -> package -> [(line, binding)] for the fields of the era's dictionary."""
    names = {f["name"] for f in load_dicionario(dataset).fields}
    out: dict[str, dict[str, list[tuple[int, object]]]] = defaultdict(lambda: defaultdict(list))
    for member in _vinculos()["datasets"][dataset]["def"]:
        text = (CNV / member).read_bytes().decode("latin-1")
        for number, line in enumerate(text.splitlines(), 1):
            for b in parse_def(line):
                if b.field.lower() in names:
                    out[b.field.lower()][member.split("/")[0]].append((number, b))
    return out


def _widths(dataset: str, name: str) -> set[str]:
    first, last = ERAS[dataset]
    with CENSUS.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if first <= r["month"] <= last]
    out = set()
    for row in rows:
        words = row["fields"].split(" ")
        spec = dict(zip(words[::2], words[1::2], strict=True)).get(name.upper())
        if spec:
            out.add(spec)
    return out


@pytest.mark.parametrize("dataset", sorted(ERAS))
def test_every_bound_field_has_a_map_or_a_reason(dataset) -> None:
    spec = _vinculos()["datasets"][dataset]
    fields = {f["name"]: f for f in load_dicionario(dataset).fields}
    reasons = spec.get("sem_cnv", {})
    without_word = {
        f
        for f in _bindings(dataset)
        if not fields[f].get("x-decode") and f not in spec["campos"] and f not in reasons
    }
    assert without_word == set(), sorted(without_word)
    assert not set(reasons) & set(spec["campos"])


@pytest.mark.parametrize("dataset", sorted(ERAS))
def test_each_reason_says_what_the_three_defs_say(dataset) -> None:
    vinculos = _vinculos()
    reasons = vinculos["datasets"][dataset].get("sem_cnv", {})
    assert reasons
    fields = {f["name"]: f for f in load_dicionario(dataset).fields}
    packaged = {
        Path(m).name.lower() for m in vinculos["membros"] if re.match(r"sih_\d{6}_\d{6}/", m)
    }
    bindings = _bindings(dataset)
    for field, reason in sorted(reasons.items()):
        by_package = bindings[field]
        cited = {p: _lines(g) for p, g in _PACKAGE_LINES.findall(reason)}
        assert cited == {p: {n for n, _ in v} for p, v in by_package.items()}, field
        bound = [b for v in by_package.values() for _, b in v]
        members = {Path(b.table.replace("\\", "/")).name for b in bound}
        named = set(_MEMBERS.findall(reason))
        count = _COUNT.search(reason)
        if count:
            assert int(count.group(1)) == len({m.lower() for m in members}), field
            assert named and named <= members, (field, sorted(named - members))
        else:
            assert named == members, (field, sorted(named ^ members))
        starts = {
            (Path(b.table.replace("\\", "/")).name, b.start)
            for b in bound
            if b.start not in (1, None)
        }
        assert {(m, int(p)) for m, p in _STARTS.findall(reason)} == starts, field
        elsewhere = {m.lower(): other for m, other in _ELSEWHERE.findall(reason)}
        for member, other in elsewhere.items():
            assert other in ERAS and other != dataset, field
            bound_there = vinculos["datasets"][other]["campos"].get(field, "")
            assert Path(bound_there).name.lower() == member, field
        assert {m.lower() for m in members} & packaged == set(elsewhere), field
        assert len(_UNPACKED.findall(reason)) == len(re.findall("empacotad", reason)) == 1, field
        references = {fk["reference"]["resource"] for fk in fields[field].get("foreignKeys", [])}
        assert set(_REFERENCES.findall(reason)) == references, field
        if "decisão 4" in reason:
            assert named & DECISION_4, field
        if "decisão 6" in reason:
            assert len({w.split(".")[0] for w in _widths(dataset, field)}) > 1, field
