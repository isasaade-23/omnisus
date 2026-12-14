"""The committed dictionaries are the generator's output; no CNV-bound hand map survives."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe
from omnisus.transforms.cnv import DefBinding, cnv_map, parse_cnv, parse_def, parse_def_lookups

ROOT = Path(__file__).resolve().parents[3]
CNV = ROOT / "sources/cnv"


def _load(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    script = ROOT / "scripts" / "metadados" / "gerar_decode_cnv.py"
    spec = importlib.util.spec_from_file_location("gerar_decode_cnv", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "gerar_decode_cnv", module)
    spec.loader.exec_module(module)
    return module


def test_generator_output_is_committed(monkeypatch):
    """Idempotent: generating again from the packaged members changes no byte."""
    for path, text in _load(monkeypatch).generate().items():
        assert path.read_text(encoding="utf-8") == text, path.name


def test_every_hand_map_a_def_binds_is_generated_or_excused(monkeypatch):
    """A hand x-decode survives only where no CNV binds the field (or sem_cnv says why).

    A binding whose start column is unknown (``start=None``: RD2008.DEF ``FAEC_TP``,
    ``PROC_REA``) counts as binding the field, so a hand map on such a field must be
    listed in ``campos`` or ``sem_cnv`` too; it cannot pass unnoticed. A field in
    ``sem_cnv`` may be bound at any start column: issue #137 lists a start other than 1
    as one of the reasons a binding gives no map (RD2008.DEF ``DIAS_PERM`` at 2,
    ``N_AIH`` at 5).
    """
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    for dataset, spec in vinculos["datasets"].items():
        bound = {
            b.field.lower()
            for def_path in spec["def"]
            for b in parse_def(gerar.read_def(def_path, vinculos))
            if b.start in (1, None)
        }
        doc = yaml.load(
            (ROOT / "src/omnisus/data/dicionarios" / f"{dataset}.yaml").read_text("utf-8"),
            Loader=yaml.CSafeLoader,
        )
        hand = {f["name"] for f in doc["schema"]["fields"] if f.get("x-decode")} & bound
        listed = set(spec["campos"]) | set(spec.get("sem_cnv", {}))
        assert hand <= listed, (dataset, sorted(hand - listed))
        bound_anywhere = {
            b.field.lower()
            for def_path in spec["def"]
            for b in parse_def(gerar.read_def(def_path, vinculos))
        }
        assert set(spec.get("sem_cnv", {})) <= bound_anywhere, dataset


# Issues #7 (decision 4) and #137: every field RD2008.DEF and RJ2008.DEF bind to a CNV,
# at any start column, has a map (`x-decode` or `campos`) or a reason in `sem_cnv`. Since
# #6 gave the RJ cod_idade a map, no field is left out.
# Issue #7: fields waiting for a member, with the values the fixtures publish, which
# their reasons cite. Since nat_jur and cnaer took natjurc.cnv and CNAE.CNV in the RD and
# the RJ (decisions 5 and 2), only gestor_cod of the RJ is left: the three RJ fixtures,
# whose 32 rows its reason counts. gestor_cod of the RD is related to DBF/LIBGESTOR.DBF
# (a lookup, decision 6), not bound to a CNV, so it is not here.
_RJ_FIXTURES = ("sih_rj_rr_2024_01_mini", "sih_rj_sp_2022_03_excerpt", "sih_rj_sp_2022_07_excerpt")
SIH_FIELDS_WAITING_FOR_A_MEMBER = {
    ("sih_aih_rejeitada", "gestor_cod"): (_RJ_FIXTURES, {""}),
}
# The wording of a `sem_cnv` reason; each formula is checked against the packaged DEF,
# the dataset's YAML or the fixture (issue #156):
# - "RD2008.DEF (linha N)" or "(linhas A-B, C e D)": the DEF and every line binding the field;
# - every member by name, or "a N tabelas, entre elas X.CNV e Y.CNV";
# - "X.CNV a partir da posição N" for each start other than 1;
# - "nome de campo no lugar da coluna inicial (NOME)" for lines with a field name there;
# - 'texto' in single quotes: a label the DEF writes, or a value the fixture publishes;
# - "nas N linhas": the fixture's row count;
# - "não está empacotado", "nenhum está empacotado", "nenhuma está empacotada" or
#   "não empacotado", for every mention of packaging;
# - every "aux_X" it names: exactly the foreignKeys resources of the field in the YAML;
# - "issue N", "decisão N" and "pp. N-M", not checked.
# A number outside these formulas fails the test.
# Issue #254 (decision 4): the one kind of field with a reason and a packaged member. Its
# hand map is the whole map of that table plus at least one code of another source, which
# the generator would refuse; the reason says the member is "empacotado".
HAND_MAPS_OVER_A_PACKAGED_TABLE = {"espec"}
_CITED_LINES = re.compile(r"\blinhas? ((?:\d+(?:-\d+)?(?:, | e )?)+)")
_CITED_DEFS = re.compile(r"\b\w+\.DEF\b")
_CITED_MEMBERS = re.compile(r"[\w-]+\.cnv\b", re.IGNORECASE)
_CITED_COUNT = re.compile(r"\ba (\d+) tabelas\b")
_CITED_STARTS = re.compile(r"([\w-]+\.cnv) a partir da posição (\d+)", re.IGNORECASE)
_CITED_NO_START = re.compile(r"\bnome de campo no lugar da coluna inicial \((\w+)\)")
_QUOTED = re.compile(r"'([^']+)'")
_CITED_ROWS = re.compile(r"\bnas (\d+) linhas\b")
_UNPACKED = re.compile(r"\b(?:(?:não|nenhum|nenhuma) está|não) empacotad[oa]\b")
_CITED_REFERENCES = re.compile(r"\baux_\w+")
_UNCHECKED_NUMBERS = re.compile(r"\b(?:issue|decisão) \d+\b|\bpp\. \d+-\d+\b", re.IGNORECASE)
_FORMULAS = (_QUOTED, _CITED_LINES, _CITED_COUNT, _CITED_STARTS, _CITED_ROWS, _UNCHECKED_NUMBERS)


def _cited_lines(reason: str) -> set[int]:
    """The DEF lines a reason cites, from its "linha N" and "linhas A-B, C e D" parts."""
    cited: set[int] = set()
    for group in _CITED_LINES.findall(reason):
        for first, last in re.findall(r"(\d+)(?:-(\d+))?", group):
            cited.update(range(int(first), int(last or first) + 1))
    return cited


def _numbers_outside_the_formulas(reason: str) -> list[str]:
    for formula in _FORMULAS:
        reason = formula.sub(" ", reason)
    return re.findall(r"\b\d+\b", reason)


@pytest.mark.parametrize("dataset", ["sih_aih_reduzida", "sih_aih_rejeitada"])
def test_every_field_the_sih_2008_def_binds_has_a_map_or_a_reason_true_to_the_def(
    monkeypatch, dataset
):
    """Issues #7 (decision 4), #137 and #156: no field the RD or RJ DEF binds is left
    without a map and without a word, and each reason says what the packaged DEF says,
    read line by line. A field with no map is in `sem_cnv` with a reason that cites that
    DEF and no other, exactly the lines that bind the field, every member by name (or
    their exact count, naming only real members), each start other than 1, the field
    name the DEF puts in place of a start column, only labels the DEF writes, exactly
    the references the field declares in the YAML, and no other number; every member is
    unpacked and each mention of packaging says so itself, except for a hand map over
    a packaged table (`espec`), which holds every line of that table and more. The fields
    waiting for a member also hold the values and the row count the fixture publishes."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    spec = vinculos["datasets"][dataset]
    (def_path,) = spec["def"]
    doc = yaml.load(
        (ROOT / "src/omnisus/data/dicionarios" / f"{dataset}.yaml").read_text("utf-8"),
        Loader=yaml.CSafeLoader,
    )
    fields = {f["name"]: f for f in doc["schema"]["fields"]}
    bindings: dict[str, list[tuple[int, DefBinding]]] = defaultdict(list)
    names_for_a_start: dict[str, set[str]] = defaultdict(set)
    text = gerar.read_def(def_path, vinculos)
    for number, line in enumerate(text.splitlines(), 1):
        for b in parse_def(line):
            if b.field.lower() in fields:
                bindings[b.field.lower()].append((number, b))
                if b.start is None:  # the start column holds a field name (p. 88)
                    names_for_a_start[b.field.lower()].add(line.split(",")[2].strip())
    reasons = spec.get("sem_cnv", {})
    without_word = {
        f
        for f in bindings
        if not fields[f].get("x-decode") and f not in spec["campos"] and f not in reasons
    }
    assert without_word == set(), (dataset, sorted(without_word))
    # A member of another package can have the same name: sia/CNV/natjurc.cnv is not
    # the natjurc.cnv this DEF binds (#183).
    package = Path(def_path).parent.as_posix() + "/"
    packaged = {Path(m).name.lower() for m in vinculos["membros"] if m.startswith(package)}
    for field in sorted(bindings.keys() & reasons.keys()):
        reason, where = reasons[field], (dataset, field)
        bound = [b for _, b in bindings[field]]
        members = {Path(b.table.replace("\\", "/")).name for b in bound}
        assert set(_CITED_DEFS.findall(reason)) == {Path(def_path).name}, where
        assert _cited_lines(reason) == {n for n, _ in bindings[field]}, where
        named = set(_CITED_MEMBERS.findall(reason))
        count = _CITED_COUNT.search(reason)
        if count:
            assert int(count.group(1)) == len({m.lower() for m in members}), where
            assert named and named <= members, (where, sorted(named - members))
        else:
            assert named == members, (where, sorted(named ^ members))
        starts = {
            (Path(b.table.replace("\\", "/")).name, b.start)
            for b in bound
            if b.start not in (1, None)
        }
        cited_starts = {(m, int(p)) for m, p in _CITED_STARTS.findall(reason)}
        assert cited_starts == starts, where
        assert set(_CITED_NO_START.findall(reason)) == names_for_a_start[field], where
        references = {fk["reference"]["resource"] for fk in fields[field].get("foreignKeys", [])}
        assert set(_CITED_REFERENCES.findall(reason)) == references, where
        if field in HAND_MAPS_OVER_A_PACKAGED_TABLE:
            (binding,) = bound
            table = cnv_map(
                parse_cnv(
                    gerar.read_member(
                        package + binding.table.replace("\\", "/"), vinculos["membros"]
                    )
                )
            )
            assert table.items() < fields[field]["x-decode"].items(), where
            assert re.findall(r"empacotad\w*", reason) == ["empacotado"], where
            assert not _UNPACKED.search(reason), where
        else:
            assert not {m.lower() for m in members} & packaged, where
            assert len(re.findall("empacotad", reason)) == len(_UNPACKED.findall(reason)) > 0, (
                where
            )
        assert _numbers_outside_the_formulas(reason) == [], where
        fixtures, observed = SIH_FIELDS_WAITING_FOR_A_MEMBER.get(where, ((), set()))
        quoted = set(_QUOTED.findall(reason))
        assert quoted <= {b.label for b in bound} | observed, (where, sorted(quoted))
        values = [
            value
            for fixture in fixtures
            for value in dbc_bytes_to_lazyframe(
                (ROOT / "tests/fixtures/dbc" / f"{fixture}.dbc").read_bytes(), dataset=dataset
            )
            .collect()[field]
            .to_list()
        ]
        assert set(values) == observed, where
        assert {int(n) for n in _CITED_ROWS.findall(reason)} <= {len(values)}, where
    assert {k for k in SIH_FIELDS_WAITING_FOR_A_MEMBER if k[0] == dataset} <= {
        (dataset, f) for f in reasons
    }


def test_the_listed_out_of_layout_def_lines_are_the_only_ones_dropped(monkeypatch):
    """APAC_Quimioterapia.DEF line 343, Servico_Especializado_200803_.def lines 56 and 81
    and APAC_Radioterapia.DEF line 330 lack the comma between description and field. Each
    raw member fails on its first listed line; with the listed exclusions it parses.
    RD2008.DEF lines 389 to 406 relate DIAGSEC1-9 to two DBF columns at once (#305): the
    raw member fails on line 389 when its DBF lines are read; without them it reads."""
    from omnisus.transforms.cnv import CnvFormatError

    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    entries = vinculos["linhas_fora_do_layout"]
    assert [(e["membro"], e["linha"]) for e in entries] == [
        ("sia/APAC_Quimioterapia.DEF", 343),
        ("cnes/Servico_Especializado_200803_.def", 56),
        ("cnes/Servico_Especializado_200803_.def", 81),
        ("sia/APAC_Radioterapia.DEF", 330),
        *[("sih/RD2008.DEF", n) for n in range(389, 407)],
    ]
    rd = "sih/RD2008.DEF"
    with pytest.raises(CnvFormatError, match="DEF line 389 names a DBF"):
        parse_def_lookups((CNV / rd).read_bytes().decode("latin-1"))
    lookups = parse_def_lookups(gerar.read_def(rd, vinculos))
    assert [b.table for b in lookups if b.field == "GESTOR_COD"] == ["DBF\\LIBGESTOR.DBF"]
    firsts = [(e["membro"], e["linha"]) for e in entries if e["linha"] != 81 and e["membro"] != rd]
    for member, first in firsts:
        raw = (CNV / member).read_bytes().decode("latin-1")
        with pytest.raises(CnvFormatError, match=f"DEF line {first} "):
            parse_def(raw)
        parse_def(gerar.read_def(member, vinculos))
    entry = entries[0]
    bindings = parse_def(gerar.read_def(entry["membro"], vinculos))
    assert [
        (b.kind, b.start)
        for b in bindings
        if (b.field, b.table) == ("AP_UFMUN", "CNV/BR_MICIBGE.CNV")
    ] == [("L", 1), ("C", 1)]


def test_a_listed_def_line_whose_text_differs_from_the_member_is_refused(monkeypatch):
    """The exclusion names the exact text of line 343; if the member no longer has that
    text there, the generator refuses instead of blanking whatever line is now 343."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    entry = vinculos["linhas_fora_do_layout"][0]
    entry["texto"] = entry["texto"].replace("AP_UFMUN        ,", "AP_UFMUN,")
    with pytest.raises(ValueError, match=r"APAC_Quimioterapia\.DEF line 343 is 'SMicro IBGE"):
        gerar.read_def(entry["membro"], vinculos)


def test_a_binding_with_unknown_start_needs_a_reviewed_start(monkeypatch, dbc_fixture):
    """RD2008.DEF and RJ2008.DEF bind FAEC_TP to TP_FINAN.CNV, and RD2008.DEF binds
    PROC_REA to PROCOBS2b.CNV, with a field name where the start column goes (TabWin.pdf
    pp. 87-88 documents no such form). The generator refuses such a binding unless
    `inicio_revisto` of vinculos.json lists it, with what the line writes there; an entry
    for another position, or one that binds nothing, raises. It lists FAEC_TP of both DEF,
    at 1 (#182):
    the field is C(6) in the DBF headers of RDRR2401 and RJRR2401 and the table's codes
    have 6 characters, so no other start fits. PROC_REA is not listed and stays refused."""
    from omnisus.sources.datasus_ftp.dbc import decompress_bytes
    from omnisus.sources.datasus_ftp.dbf_contract import _read_field_descriptors

    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    reviewed = vinculos["inicio_revisto"]
    listed = [(e["membro"], e["campo"], e["tabela"], e["inicio"], e["escrito"]) for e in reviewed]
    assert listed == [
        ("sih/RD2008.DEF", "faec_tp", "sih/CNV/TP_FINAN.CNV", 1, "DS_TPFIN"),
        ("sih/RJ2008.DEF", "faec_tp", "sih/CNV/TP_FINAN.CNV", 1, "DS_TPFIN"),
    ]
    for entry in reviewed:  # the reason names what was weighed
        for cited in ("DBF/TP_FINAN.dbf", "C(6)", "6 caracteres", "issue 182"):
            assert cited in entry["motivo"]
    gerar.check_reviewed_starts(vinculos)
    with pytest.raises(ValueError, match="only position 1 is read"):
        gerar.check_reviewed_starts({**vinculos, "inicio_revisto": [{**reviewed[0], "inicio": 2}]})
    with pytest.raises(ValueError, match="binds nothing"):
        gerar.check_reviewed_starts(
            {**vinculos, "inicio_revisto": [{**reviewed[0], "campo": "proc_rea"}]}
        )
    table_width = int((CNV / "sih/CNV/TP_FINAN.CNV").read_bytes().split(b"\r\n")[0].split()[2])
    for entry, fixture in zip(
        reviewed, ("sih_rr_2024_01_mini", "sih_rj_rr_2024_01_mini"), strict=True
    ):
        text = (CNV / entry["membro"]).read_bytes().decode("latin-1")
        unknown = {b.field for b in parse_def(text) if b.start is None}
        assert "FAEC_TP" in unknown
        with pytest.raises(ValueError, match="unknown start column"):
            gerar.binding_for(entry["membro"], text, "faec_tp", entry["tabela"])
        locator = gerar.binding_for(entry["membro"], text, "faec_tp", entry["tabela"], reviewed)
        assert locator.endswith(
            "LSubTp FAEC, FAEC_TP, DS_TPFIN, CNV\\TP_FINAN.CNV (lida na posição 1: inicio_revisto)"
        )
        other = [{**entry, "escrito": "IP_DSCR"}]  # the entry pins what the line writes
        with pytest.raises(ValueError, match="unknown start column"):
            gerar.binding_for(entry["membro"], text, "faec_tp", entry["tabela"], other)
        header = _read_field_descriptors(decompress_bytes(dbc_fixture(fixture).read_bytes()))
        (field_width,) = (f.width for f in header if f.name.strip() == "FAEC_TP")
        assert field_width == table_width == 6
    text = (CNV / "sih/RD2008.DEF").read_bytes().decode("latin-1")
    assert {b.field for b in parse_def(text) if b.start is None} == {"FAEC_TP", "PROC_REA"}
    with pytest.raises(ValueError, match="unknown start column"):
        gerar.binding_for("sih/RD2008.DEF", text, "proc_rea", "sih/CNV/PROCOBS2b.CNV", reviewed)


@pytest.mark.parametrize(
    ("field", "member", "labels"),
    [
        ("complex", "sih/CNV/COMPLEX2.CNV", {"01": "Atenção Básica", "05": "Não se aplica"}),
        ("ident", "sih/CNV/IDENT.CNV", {"1": "Normal", "3": "Outras/ignorado"}),
        ("instru", "sih/CNV/INSTRU.CNV", {"1": "Analfabeto", "0": "Ignorado/não se aplica"}),
        ("natureza", "sih/CNV/NATUREZA.CNV", {"10": "Próprio", "00": "Ignorado"}),
        ("raca_cor", "sih/CNV/RACACOR.CNV", {"01": "Branca", "99": "Sem informação"}),
        ("sexo", "sih/CNV/SEXO.CNV", {"3": "Feminino", "9": "Ignorado"}),
        ("vincprev", "sih/CNV/VINCPREV.CNV", {"1": "Autônomo", "0": "Não classificado"}),
    ],
)
def test_sih_fields_with_a_fallback_range_take_the_cnv_map(field, member, labels):
    """ManualTabnet.pdf p. 21: a code listed again takes the later line. These CNVs open
    with a fallback range, so they left `sem_cnv` for `campos`."""
    from omnisus.transforms.dictionaries import load_dicionario

    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    sih = vinculos["datasets"]["sih_aih_reduzida"]
    assert sih["campos"][field] == member
    assert field not in sih["sem_cnv"]
    decode = load_dicionario("sih_aih_reduzida").field_def(field)["x-decode"]
    assert decode == cnv_map(parse_cnv((CNV / member).read_bytes().decode("latin-1")))
    assert {code: decode[code] for code in labels} == labels


def test_rd_cnv_maps_are_verified_and_the_hand_maps_they_replaced_resolved():
    """RD's hand maps had no source, so the TAB_SIH CNV settles them: every RD cnv-parse
    claim is verified, and each issue cnv-difere-do-mapa-anterior is resolved with the old
    labels kept in its text. A field RJ2008.DEF binds to the same CNV has the same map in
    RJ, where no hand map ever existed and the claim was verified from the start."""
    from omnisus.transforms.dictionaries import load_dicionario

    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    # GESTOR_COD is bound to the related DBF LIBGESTOR.dbf (dbf-parse, #305), not to a CNV.
    rd = {
        f: m
        for f, m in vinculos["datasets"]["sih_aih_reduzida"]["campos"].items()
        if not m.lower().endswith(".dbf")
    }
    rj = vinculos["datasets"]["sih_aih_rejeitada"]["campos"]
    shared = {f for f in rd if rj.get(f) == rd[f]}
    # RJ has no tpdisec fields (RJ2008.DEF binds none to TP_DIAGSEC.CNV), and RJ2008.DEF
    # does not cite FONTE_ORC.
    assert set(rd) - shared == {"fonte_orc", "marca_uci", *(f"tpdisec{n}" for n in range(1, 10))}
    for name in rd:
        field = load_dicionario("sih_aih_reduzida").field_def(name)
        (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/codes"]
        assert (claim["method"], claim["status"]) == ("cnv-parse", "verified_in_source"), name
        for issue in field["x-metadata"].get("issues", []):
            if issue["id"] == "cnv-difere-do-mapa-anterior":
                assert issue["status"] == "resolved", name
                assert " era " in issue["description"], name
        if name in shared:
            assert (
                field["x-decode"]
                == (load_dicionario("sih_aih_rejeitada").field_def(name)["x-decode"])
            ), name


def _marca_uti(gerar: ModuleType) -> tuple[dict[str, Any], dict[str, str]]:
    """The committed sih marca_uti field and the map its packaged MARCAUTI.CNV yields."""
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    doc = yaml.load(
        (ROOT / "src/omnisus/data/dicionarios/sih_aih_reduzida.yaml").read_text("utf-8"),
        Loader=yaml.CSafeLoader,
    )
    field = next(f for f in doc["schema"]["fields"] if f["name"] == "marca_uti")
    text = gerar.read_member("sih/CNV/MARCAUTI.CNV", vinculos["membros"])
    return field, dict(sorted(cnv_map(parse_cnv(text)).items()))


def _regenerate(gerar: ModuleType, field: dict[str, Any], decode: dict[str, str]) -> Any:
    """Regenerate with the committed claim's own evidence and checked_at."""
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/codes"]
    return gerar.regenerate(
        "sih_aih_reduzida", field, decode, claim["evidence"], claim["checked_at"]
    )


def test_an_unchanged_cnv_parse_map_is_left_as_is(monkeypatch):
    """Same CNV map and evidence over a cnv-parse claim: the field, its claim and its
    issue stay put."""
    gerar = _load(monkeypatch)
    field, decode = _marca_uti(gerar)
    assert _regenerate(gerar, field, decode) is field


def test_a_codes_claim_from_another_method_is_never_replaced(monkeypatch):
    """A /field/codes claim the generator did not write (e.g. read from a page) is
    reviewed evidence; the generator refuses and names it instead of dropping it."""
    gerar = _load(monkeypatch)
    field, decode = _marca_uti(gerar)
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/codes"]
    claim["method"] = "page-read"
    claim["evidence"] = [{"source_id": "sih-dicionario", "pages": [7], "locator": "Tabela 3"}]
    with pytest.raises(
        ValueError, match=r"sih_aih_reduzida\.marca_uti.*'page-read'.*sih-dicionario.*review"
    ):
        _regenerate(gerar, field, decode)


def test_a_changed_cnv_map_over_a_cnv_parse_claim_needs_review(monkeypatch):
    """A republished CNV that relabels, drops or adds codes is refused with those codes;
    the claim and the issue holding the original hand labels are not rewritten."""
    gerar = _load(monkeypatch)
    field, decode = _marca_uti(gerar)
    decode["01"] = "Outro rótulo"
    del decode["99"]
    decode["98"] = "Novo"
    with pytest.raises(
        ValueError, match=r"sih_aih_reduzida\.marca_uti.*\['01', '98', '99'\].*review"
    ):
        _regenerate(gerar, field, decode)


def test_replace_field_keeps_the_entry_indentation(monkeypatch):
    """SINAN dictionaries write `  - name:`; the swap keeps it and touches no other field."""
    gerar = _load(monkeypatch)
    text = (ROOT / "src/omnisus/data/dicionarios/sinan_hanseniase.yaml").read_text("utf-8")
    new = gerar.replace_field(
        text, "nu_lesoes", {"name": "nu_lesoes", "type": "integer", "label": "x"}
    )
    assert "  - name: nu_lesoes\n    type: integer\n    label: x\n  - name: formaclini\n" in new
    before = [
        f
        for f in yaml.load(text, Loader=yaml.CSafeLoader)["schema"]["fields"]
        if f["name"] != "nu_lesoes"
    ]
    after = [
        f
        for f in yaml.load(new, Loader=yaml.CSafeLoader)["schema"]["fields"]
        if f["name"] != "nu_lesoes"
    ]
    assert after == before
    with pytest.raises(ValueError, match="nu_lesao: 0 field entries"):
        gerar.replace_field(text, "nu_lesao", {"name": "nu_lesao"})


@pytest.mark.parametrize(
    "path", sorted((ROOT / "src/omnisus/data/dicionarios").glob("*.yaml")), ids=lambda p: p.stem
)
def test_replace_field_on_the_last_field_keeps_what_follows(monkeypatch, path):
    """The last entry of every packaged fields list: only that field changes, and the
    keys after the list (primaryKey, x-analytics, ...) survive (pendência 5)."""
    gerar = _load(monkeypatch)
    text = path.read_text(encoding="utf-8")
    doc = yaml.load(text, Loader=yaml.CSafeLoader)
    last = doc["schema"]["fields"][-1]
    changed = dict(last, description="replaced by the test")
    after = yaml.load(gerar.replace_field(text, last["name"], changed), Loader=yaml.CSafeLoader)
    doc["schema"]["fields"][-1] = changed
    assert after == doc


def test_a_mesmo_que_member_is_read_from_the_stored_copy(monkeypatch):
    """TAB_SIH_199201-199712.zip publishes IDENT.CNV with the bytes of TAB_SIH.zip's
    CNV/IDENT.CNV: no second file is packaged, and reading the 1992 member returns the
    stored copy's text, checked against the 1992 member's own SHA-256 (issue #28)."""
    gerar = _load(monkeypatch)
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    entry = membros["sih_199201_199712/IDENT.CNV"]
    assert entry["mesmo_que"] == "sih/CNV/IDENT.CNV"
    assert not (CNV / "sih_199201_199712/IDENT.CNV").exists()
    assert gerar.read_member("sih_199201_199712/IDENT.CNV", membros) == gerar.read_member(
        "sih/CNV/IDENT.CNV", membros
    )


def test_a_mesmo_que_member_whose_sha256_differs_from_the_copy_is_refused(monkeypatch):
    """MORTES.CNV of TAB_SIH_199201-199712.zip is not the bytes of TAB_SIH.zip's
    CNV/MORTES.CNV. Pointing the first at the second must fail on the hash, not decode
    the newer table as if it were the old one."""
    gerar = _load(monkeypatch)
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    membros["sih_199201_199712/MORTES.CNV"]["mesmo_que"] = "sih/CNV/MORTES.CNV"
    with pytest.raises(ValueError, match=r"sih_199201_199712/MORTES\.CNV: bytes differ"):
        gerar.read_member("sih_199201_199712/MORTES.CNV", membros)


RD_ERAS = {
    "sih_aih_reduzida_1992_1997": ["ident", "sexo", "morte", "natureza"],
    "sih_aih_reduzida_1998_2007": [
        "ident",
        "sexo",
        "morte",
        "natureza",
        "gestao",
        "instru",
        "vincprev",
    ],
}


@pytest.mark.parametrize("dataset", sorted(RD_ERAS))
def test_the_rd_era_claims_are_the_generator_output(monkeypatch, tmp_path, dataset):
    """Each of the three era packages (TAB_SIH_199201-199712, 199801-200307, 200308-200712)
    binds these fields in its own RD.DEF to the same CNV bytes. Dropping the committed
    claim and map and generating again gives the committed field: one evidence entry per
    package, in the order of `def`, and checked_at the latest retrieval (issue #28)."""
    gerar = _load(monkeypatch)
    dicionarios = ROOT / "src/omnisus/data/dicionarios"
    for path in dicionarios.glob("*.yaml"):
        (tmp_path / path.name).write_text(path.read_text("utf-8"), encoding="utf-8")
    target = tmp_path / f"{dataset}.yaml"
    text = target.read_text("utf-8")
    committed = {
        f["name"]: f for f in yaml.load(text, Loader=yaml.CSafeLoader)["schema"]["fields"]
    }
    for name in RD_ERAS[dataset]:
        field = dict(committed[name])
        del field["x-decode"]
        meta = field["x-metadata"]
        claims = [c for c in meta["claims"] if c["target"] != "/field/codes"]
        field["x-metadata"] = {**meta, "claims": claims}
        text = gerar.replace_field(text, name, field)
    target.write_text(text, encoding="utf-8")
    monkeypatch.setattr(gerar, "DICIONARIOS", tmp_path)
    generated = yaml.load(gerar.generate()[target], Loader=yaml.CSafeLoader)["schema"]["fields"]
    for field in generated:
        if field["name"] in RD_ERAS[dataset]:
            assert field == committed[field["name"]], field["name"]
            (claim,) = field["x-metadata"]["claims"]
            assert [e["source_id"] for e in claim["evidence"]] == [
                "sih-tab-b433310785e0",
                "sih-tab-171271844c06",
                "sih-tab-80582969071f",
            ]


def test_a_def_in_the_list_that_does_not_bind_the_field_is_refused(monkeypatch):
    """RD2008.DEF binds TPDISEC1 to CNV/TP_DIAGSEC.CNV; RJ2008.DEF, in the same package
    folder, binds no field to that table. Listing RJ2008.DEF as a second DEF for the field
    must fail instead of citing a package that does not bind it."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    defs = ["sih/RD2008.DEF", "sih/RJ2008.DEF"]
    with pytest.raises(ValueError, match=r"sih/RJ2008\.DEF does not bind tpdisec1"):
        gerar.evidence_for(defs, "tpdisec1", "sih/CNV/TP_DIAGSEC.CNV", vinculos)


def test_a_mesmo_que_chain_is_refused(monkeypatch):
    """sih_199201_199712/IDENT.CNV has no file of its own; a member that names it must
    name the stored copy instead, so a reader never follows a chain."""
    gerar = _load(monkeypatch)
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    membros["sih_199801_200307/IDENT.CNV"]["mesmo_que"] = "sih_199201_199712/IDENT.CNV"
    with pytest.raises(ValueError, match="has no file of its own"):
        gerar.read_member("sih_199801_200307/IDENT.CNV", membros)


def test_a_def_in_the_list_without_the_member_is_refused(monkeypatch):
    """TAB_SIH_199801-200307.zip publishes MORTES.CNV; without its member in `membros`
    the generator cannot check that it holds the bytes of the 1992 MORTES.CNV, and
    refuses to cite that package."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    del vinculos["membros"]["sih_199801_200307/MORTES.CNV"]
    defs = vinculos["datasets"]["sih_aih_reduzida_1998_2007"]["def"]
    with pytest.raises(ValueError, match=r"sih_199801_200307/MORTES\.CNV is not a member"):
        gerar.evidence_for(defs, "morte", "sih_199201_199712/MORTES.CNV", vinculos)


def test_every_dataset_lists_its_defs():
    """`def` has one shape: a list of DEF members, one per package publishing the
    bindings (AGENTS.md rule 5: one mechanism, not a string or a list)."""
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    for dataset, spec in vinculos["datasets"].items():
        assert isinstance(spec["def"], list) and spec["def"], dataset
        assert all(d in vinculos["membros"] for d in spec["def"]), dataset


def test_a_def_in_the_list_whose_member_has_other_bytes_is_refused(monkeypatch):
    """MORTES.CNV of TAB_SIH.zip (sih/CNV/MORTES.CNV) is not the bytes of the 1992
    MORTES.CNV. If the 1998 package's member recorded those bytes, its RD.DEF would
    bind MORTE to a different map: the generator must refuse to cite it."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    membros = vinculos["membros"]
    other = membros["sih/CNV/MORTES.CNV"]["sha256"]
    assert other != membros["sih_199201_199712/MORTES.CNV"]["sha256"]
    membros["sih_199801_200307/MORTES.CNV"]["sha256"] = other
    defs = vinculos["datasets"]["sih_aih_reduzida_1998_2007"]["def"]
    with pytest.raises(ValueError, match=r"sih_199801_200307/MORTES\.CNV is not a member"):
        gerar.evidence_for(defs, "morte", "sih_199201_199712/MORTES.CNV", vinculos)


def test_a_hand_edited_evidence_of_a_current_claim_is_rewritten(monkeypatch, tmp_path):
    """The generator owns the evidence and checked_at of its own claims: a hand edit of
    the locator or date of sih_aih_reduzida.marca_uti (same map) comes back as generated,
    so `--check` fails on it (issue #28: hand-written evidence went unnoticed)."""
    gerar = _load(monkeypatch)
    dicionarios = ROOT / "src/omnisus/data/dicionarios"
    for path in dicionarios.glob("*.yaml"):
        (tmp_path / path.name).write_text(path.read_text("utf-8"), encoding="utf-8")
    target = tmp_path / "sih_aih_reduzida.yaml"
    text = target.read_text("utf-8")
    committed = next(
        f
        for f in yaml.load(text, Loader=yaml.CSafeLoader)["schema"]["fields"]
        if f["name"] == "marca_uti"
    )
    edited = json.loads(json.dumps(committed))
    (claim,) = [c for c in edited["x-metadata"]["claims"] if c["target"] == "/field/codes"]
    claim["evidence"][0]["locator"] = "escrito à mão"
    claim["checked_at"] = "2026-01-01"
    target.write_text(gerar.replace_field(text, "marca_uti", edited), encoding="utf-8")
    monkeypatch.setattr(gerar, "DICIONARIOS", tmp_path)
    generated = yaml.load(gerar.generate()[target], Loader=yaml.CSafeLoader)["schema"]["fields"]
    assert next(f for f in generated if f["name"] == "marca_uti") == committed


def test_a_dbf_field_with_several_defs_is_refused(monkeypatch):
    """Motivo_de_Erro.DEF relates CO_ERRO to DBF/MOTERRO.dbf and names the description
    column. No dataset lists two DEFs for a DBF field, so the test lists the real
    Motivo_de_Erro.DEF twice: the generator reads the column from one DEF only, and
    must refuse rather than cite DEFs whose column it never read."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    defs = ["sih/Motivo_de_Erro.DEF", "sih/Motivo_de_Erro.DEF"]
    with pytest.raises(ValueError, match=r"DBF member .* one DEF"):
        gerar.evidence_for(defs, "co_erro", "sih/DBF/MOTERRO.dbf", vinculos)


def test_a_bare_cnv_name_resolves_beside_the_def_not_in_its_cnv_folder(monkeypatch):
    """APAC_Pos_Cirurgia_Bariatica.def line 241 binds AP_MN_IND to `MANT_IND.CNV`, with no
    `CNV/` folder; the eight other APAC DEFs, AB's among them, name `CNV/MANT_IND.CNV`.
    The generator resolves a table path from the DEF's folder, so that line names
    `sia/MANT_IND.CNV`, which is not a packaged member, and not `sia/CNV/MANT_IND.CNV`.
    ABO's AP_MN_IND stays without a map, listed in `sem_cnv`; AB's takes the CNV."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    pos = "sia/APAC_Pos_Cirurgia_Bariatica.def"
    text = gerar.read_def(pos, vinculos)
    assert text.splitlines()[240].split(",")[-1].strip() == "MANT_IND.CNV"
    with pytest.raises(ValueError, match="does not bind ap_mn_ind"):
        gerar.binding_for(pos, text, "ap_mn_ind", "sia/CNV/MANT_IND.CNV")
    assert "sia/MANT_IND.CNV" not in vinculos["membros"]
    abo = vinculos["datasets"]["sia_apac_cirurgia_bariatrica"]
    assert "ap_mn_ind" not in abo["campos"] and "ap_mn_ind" in abo["sem_cnv"]
    ab = vinculos["datasets"]["sia_apac_acompanhamento_bariatrica"]
    assert ab["campos"]["ap_mn_ind"] == "sia/CNV/MANT_IND.CNV"


ERA_DEFS = ["sih_199201_199712/RD.DEF", "sih_199801_200307/RD.DEF", "sih_200308_200712/RD.DEF"]
COBRDETS_SHA = "379d0efb619e699cf1e07efb2a6e45bac90dfff8c0f38e1b84ad740cf5b73227"


def _vinculos_with_cobrdets() -> dict[str, Any]:
    """vinculos.json with COBRDETS.CNV as a member of the two era packages that publish it
    (evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv) and with the third package's
    key in `fora_do_pacote`, whatever the committed file already holds."""
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    membros = vinculos["membros"]
    membros["sih_199201_199712/COBRDETS.CNV"] = {
        "fonte": "sih-tab-b433310785e0",
        "membro": "COBRDETS.CNV",
        "sha256": COBRDETS_SHA,
    }
    membros["sih_199801_200307/COBRDETS.CNV"] = {
        "fonte": "sih-tab-171271844c06",
        "membro": "COBRDETS.CNV",
        "sha256": COBRDETS_SHA,
        "mesmo_que": "sih_199201_199712/COBRDETS.CNV",
    }
    vinculos.setdefault("fora_do_pacote", {})["sih_200308_200712/COBRDETS.CNV"] = "motivo"
    return vinculos


def test_a_def_whose_package_lacks_the_member_is_skipped_only_if_listed(monkeypatch):
    """TAB_SIH_200308-200712.zip has no COBRDETS.CNV, though its RD.DEF binds COBRANCA to it
    (lines 247-248). Listed in `fora_do_pacote`, that package's DEF is not cited, and the
    two packages that publish the member are (decision of #306); unlisted, the generator
    refuses, as for any DEF whose member is missing."""
    gerar = _load(monkeypatch)
    vinculos = _vinculos_with_cobrdets()
    member = "sih_199201_199712/COBRDETS.CNV"
    evidence = gerar.evidence_for(ERA_DEFS, "cobranca", member, vinculos)
    assert [e["source_id"] for e in evidence] == ["sih-tab-b433310785e0", "sih-tab-171271844c06"]
    assert gerar.cited_defs(ERA_DEFS, member, vinculos) == ERA_DEFS[:2]
    del vinculos["fora_do_pacote"]["sih_200308_200712/COBRDETS.CNV"]
    with pytest.raises(ValueError, match=r"sih_200308_200712/COBRDETS\.CNV is not a member"):
        gerar.evidence_for(ERA_DEFS, "cobranca", member, vinculos)


def test_an_absence_whose_member_is_registered_is_refused(monkeypatch):
    """`fora_do_pacote` says a package lacks a member; a key that `membros` also lists
    contradicts it."""
    gerar = _load(monkeypatch)
    vinculos = _vinculos_with_cobrdets()
    membros = vinculos["membros"]
    membros["sih_200308_200712/COBRDETS.CNV"] = dict(membros["sih_199801_200307/COBRDETS.CNV"])
    with pytest.raises(ValueError, match=r"fora_do_pacote lists sih_200308_200712/COBRDETS"):
        gerar.evidence_for(ERA_DEFS, "cobranca", "sih_199201_199712/COBRDETS.CNV", vinculos)


def test_an_unused_absence_is_refused(monkeypatch):
    """An entry of `fora_do_pacote` that no binding reaches excuses nothing."""
    gerar = _load(monkeypatch)
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    vinculos.setdefault("fora_do_pacote", {})["sih_200308_200712/NADA.CNV"] = "motivo"
    with pytest.raises(ValueError, match=r"fora_do_pacote: sih_200308_200712/NADA\.CNV"):
        gerar.generate(vinculos)


def test_a_field_bound_to_two_cnvs_takes_the_union_of_their_maps(monkeypatch):
    """The era's RD.DEF binds ESPEC to ESPECIAL1D.CNV (one character) and ESPECIAL.CNV
    (two): their keys do not collide, so one map labels both widths (decision of #306)."""
    gerar = _load(monkeypatch)
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    one, two = "sih_199201_199712/ESPECIAL1D.CNV", "sih_199201_199712/ESPECIAL.CNV"
    labels = gerar.labels_for([one, two], membros)
    first = cnv_map(parse_cnv((CNV / one).read_bytes().decode("latin-1")))
    second = cnv_map(parse_cnv((CNV / two).read_bytes().decode("latin-1")))
    assert labels == first | second and len(labels) == len(first) + len(second)
    assert {len(k) for k in first} == {1} and {len(k) for k in second} == {2}


def test_two_cnvs_with_a_shared_key_are_refused(monkeypatch):
    """A key in both tables would get one of two labels; the generator refuses. The same
    ESPECIAL1D.CNV, read from two packages, shares every key with itself."""
    gerar = _load(monkeypatch)
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    pair = ["sih_199201_199712/ESPECIAL1D.CNV", "sih_199801_200307/ESPECIAL1D.CNV"]
    with pytest.raises(ValueError, match="share keys"):
        gerar.labels_for(pair, membros)


def test_a_list_of_members_holds_two_or_more_cnvs(monkeypatch):
    """A field bound to one table names it as a string; a list is for two or more CNVs
    (AGENTS.md rule 5: the list is not a second way to write one member)."""
    gerar = _load(monkeypatch)
    membros = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))["membros"]
    with pytest.raises(ValueError, match="two or more"):
        gerar.labels_for(["sih_199201_199712/ESPECIAL1D.CNV"], membros)
    with pytest.raises(ValueError, match="two or more"):
        gerar.members_of(["sih_199201_199712/ESPECIAL1D.CNV"])
    with pytest.raises(ValueError, match="CNV"):
        gerar.members_of(["sih/DBF/MOTERRO.dbf", "sih_199201_199712/ESPECIAL1D.CNV"])
