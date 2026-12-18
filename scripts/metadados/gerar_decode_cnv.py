"""Escreve o `x-decode` dos campos que uma tabela CNV do TabWin decodifica.

Um campo ligado a um DBF relacionado (a segunda forma de linha do DEF, TabWin.pdf p. 88)
é escrito do mesmo jeito, com `method: dbf-parse`: a chave é o campo de mesmo nome do DBF
ou, sem ele, o primeiro campo; o rótulo é a coluna que o DEF nomeia. `largura`, se o
dataset a declara para o campo, guarda só os códigos com esse número de caracteres.

Entrada: `sources/cnv/vinculos.json`, que nomeia, por
dataset, o DEF e o CNV de cada campo, e os membros com o SHA-256 lido do arquivo
oficial. Um membro com `mesmo_que` não tem arquivo: seus bytes são os do membro que ele
nomeia, conferidos contra o seu próprio SHA-256. `def` é a lista dos DEF, um por pacote
que publica os mesmos vínculos (um campo ligado a DBF aceita um DEF só). Para cada campo o script confere o hash do
membro, confere que cada DEF liga o campo, na posição 1, ao membro de mesmo caminho
relativo e mesmo SHA-256, escreve o mapa do CNV e uma claim `/field/codes` com
`method: cnv-parse` e uma evidência por DEF. Um mapa anterior sem claim de códigos que
discorda vira claim `conflicting` e um issue com o rótulo anterior de cada código. Uma
claim de códigos existente nunca é substituída: de outro método, ou `cnv-parse` com mapa
diferente, o script para e pede revisão; com o mesmo mapa, só a evidência e o
`checked_at` são reescritos, se diferem dos gerados. Uma linha de DEF fora
do layout só é ignorada se `linhas_fora_do_layout` a lista com o texto exato. Uma linha
que traz um nome de campo no lugar da coluna inicial só liga o campo se `inicio_revisto`
a lista, com o motivo da revisão. `def_do_campo`, se
o dataset o declara para um campo de `campos` ligado a CNV, nomeia o DEF que liga esse campo
quando nenhum DEF do dataset o liga pelo nome que os arquivos publicam
(APAC_Dados_Comuns.DEF liga AP_NATJUR; o DEF de cada APAC escreve AP_NAT_JUR ou não tem a
linha): a evidência do campo é a linha desse DEF, e o gerador recusa o vínculo se um DEF do
dataset liga o campo. Um campo de `campos` pode nomear uma lista de dois ou mais CNV que
o DEF liga ao mesmo campo (ESPECIAL1D.CNV e ESPECIAL.CNV no RD de 1998-2007): o mapa é a
união dos mapas, que não podem ter chave em comum, e a claim cita as linhas de cada um.
`fora_do_pacote` lista, com o motivo, o membro que o pacote de um DEF não publica, embora
o DEF o ligue (COBRDETS.CNV no TAB_SIH_200308-200712.zip): esse DEF não é citado para o
campo, e o gerador recusa a entrada que `membros` também lista ou que nenhum vínculo usa
(#306). Rodar de novo não muda nada; `--check` falha se algum dicionário mudaria.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

from omnisus.metadata import canonical_json, resolved_codes, sources_registry
from omnisus.transforms.cnv import (
    CnvFormatError,
    cnv_map,
    dbf_lookup_map,
    parse_cnv,
    parse_def,
    parse_def_lookups,
)

ROOT = Path(__file__).resolve().parents[2]
DICIONARIOS = ROOT / "src/omnisus/data/dicionarios"
CNV = ROOT / "sources/cnv"
METHOD = "cnv-parse"
DBF_METHOD = "dbf-parse"
REVIEWER = "scripts/metadados/gerar_decode_cnv.py"
ISSUE = "cnv-difere-do-mapa-anterior"


class _Dumper(yaml.SafeDumper):
    """Writes codes such as ``09`` and ``""`` quoted, so no YAML reader turns them into numbers."""


def _str(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "'" if value == "" or value.isdigit() else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _str)


def _member_bytes(path: str, membros: dict[str, Any]) -> bytes:
    """The bytes of a member, which must hash to its own `sha256`.

    A member with `mesmo_que` has no packaged file: its bytes are read from the file of
    the member it names, which must have a file of its own.
    """
    stored = membros[path].get("mesmo_que", path)
    if "mesmo_que" in membros[stored]:
        raise ValueError(f"{path}: mesmo_que names {stored}, which has no file of its own")
    raw = (CNV / stored).read_bytes()
    if hashlib.sha256(raw).hexdigest() != membros[path]["sha256"]:
        raise ValueError(f"{path}: bytes differ from the archived member")
    return raw


def read_member(path: str, membros: dict[str, Any]) -> str:
    raw = _member_bytes(path, membros)
    if any(0x80 <= byte <= 0x9F for byte in raw):
        raise CnvFormatError(f"{path}: C1 byte; not latin-1 text")
    return raw.decode("latin-1")


def members_of(value: str | list[str]) -> list[str]:
    """The members a `campos` entry names: one table, or a list of two or more CNV."""
    if isinstance(value, str):
        return [value]
    if len(value) < 2:
        raise ValueError(f"a list of members holds two or more CNV: {value}")
    if any(not m.lower().endswith(".cnv") for m in value):
        raise ValueError(f"a list of members holds only CNV tables: {value}")
    return list(value)


def labels_for(members: list[str], membros: dict[str, Any]) -> dict[str, str]:
    """The union of the maps of two or more CNV, which must not share a key."""
    members_of(members)
    out: dict[str, str] = {}
    for member in members:
        table = cnv_map(parse_cnv(read_member(member, membros)))
        shared = sorted(out.keys() & table.keys())
        if shared:
            raise ValueError(f"{member} and {members[0]} share keys: {shared[:5]}")
        out.update(table)
    return out


def read_dbf_labels(
    path: str, membros: dict[str, Any], field: str, column: str, width: int | None
) -> dict[str, str]:
    """Code -> label from a related DBF member, whose bytes must be the archived ones.

    `width`, from `largura` in vinculos.json, keeps only codes of that many characters:
    MOTERRO.dbf holds a 4-character series whose text is CP850, and ER publishes only
    the 6-character one.
    """
    raw = _member_bytes(path, membros)
    labels = dbf_lookup_map(raw, field.upper(), column)
    if width is not None:
        labels = {code: label for code, label in labels.items() if len(code) == width}
    if any(0x80 <= ord(c) <= 0x9F for text in labels.items() for part in text for c in part):
        raise CnvFormatError(f"{path}: C1 character; not latin-1 text")
    return labels


def read_def(path: str, vinculos: dict[str, Any]) -> str:
    """The DEF member's text with each reviewed `linhas_fora_do_layout` line blanked.

    Only a listed line is dropped, and only if its text matches exactly; a mismatch
    raises. Blanking (not deleting) keeps the line numbers of `parse_def` errors.
    """
    lines = read_member(path, vinculos["membros"]).splitlines(keepends=True)
    for entry in vinculos.get("linhas_fora_do_layout", []):
        if entry["membro"] != path:
            continue
        n = entry["linha"]
        found = lines[n - 1].rstrip("\r\n") if 0 < n <= len(lines) else None
        if found != entry["texto"]:
            raise ValueError(f"{path} line {n} is {found!r}, not {entry['texto']!r}")
        lines[n - 1] = lines[n - 1][len(found) :]
    return "".join(lines)


def binding_for(
    def_path: str, text: str, field: str, member: str, reviewed: Sequence[dict[str, Any]] = ()
) -> str:
    """The DEF line that binds `field` at position 1 to `member`, as a locator.

    A binding with an unknown start column (``start=None``, a field name where the
    column goes; TabWin.pdf pp. 87-88 documents no such form) is refused by name,
    unless `reviewed` (`inicio_revisto` of vinculos.json) lists this DEF, field and
    table with `inicio` 1 and, in `escrito`, what the line writes there: then the
    locator quotes the line and says the start was reviewed. Without that entry such
    a field belongs in `sem_cnv`.
    """
    folder = Path(def_path).parent
    written = {
        e["escrito"]
        for e in reviewed
        if (e["membro"], e["campo"], e["tabela"].lower(), e["inicio"])
        == (def_path, field.lower(), member.lower(), 1)
    }
    unknown = False
    for b in parse_def(text):
        target = (folder / b.table.replace("\\", "/")).as_posix()
        if b.field != field.upper() or target.lower() != member.lower():
            continue
        if b.start == 1:
            return f"{Path(def_path).name}: {b.kind}{b.label}, {b.field}, {b.start}, {b.table}"
        if b.start is None and b.written_start in written:
            line = f"{b.kind}{b.label}, {b.field}, {b.written_start}, {b.table}"
            return f"{Path(def_path).name}: {line} (lida na posição 1: inicio_revisto)"
        unknown = unknown or b.start is None
    if unknown:
        raise ValueError(f"{def_path} binds {field} to {member} with an unknown start column")
    raise ValueError(f"{def_path} does not bind {field} to {member} at position 1")


def lookup_for(def_path: str, text: str, field: str, member: str) -> tuple[str, str]:
    """The DEF line relating `field` to the DBF `member` (p. 88), as a locator, and the
    column that holds the description."""
    folder = Path(def_path).parent
    for b in parse_def_lookups(text):
        target = (folder / b.table.replace("\\", "/")).as_posix()
        if b.field == field.upper() and target.lower() == member.lower():
            locator = f"{Path(def_path).name}: {b.kind}{b.label}, {b.field}, {b.column}, {b.table}"
            return locator, b.column
    raise ValueError(f"{def_path} does not relate {field} to {member}")


def regenerate(
    dataset: str,
    definition: dict[str, Any],
    decode: dict[str, str],
    evidence: list[dict[str, Any]],
    checked_at: str,
    method: str = METHOD,
) -> dict[str, Any]:
    """The field with the table's map, or the field itself if its claim of `method` is current.

    A field with no `/field/codes` claim gets the map and a new claim. An existing claim
    of another method, or a claim of `method` whose map differs from `decode`, raises for
    review. A claim of `method` with the same map keeps every key except `evidence` and
    `checked_at`, which the generator owns: a hand edit of them is rewritten.
    """
    where = f"{dataset}.{definition['name']}"
    meta = definition.get("x-metadata", {})
    claims = list(meta.get("claims", []))
    current = next((c for c in claims if c["target"] == "/field/codes"), None)
    previous = {str(k): str(v) for k, v in definition.get("x-decode", {}).items()}
    if current is not None:
        if current["method"] != method:
            raise ValueError(
                f"{where}: /field/codes claim has method {current['method']!r} "
                f"(evidence {current.get('evidence')!r}); review it by hand before "
                "the table's map may replace it"
            )
        changed = sorted(
            c for c in previous.keys() | decode.keys() if previous.get(c) != decode.get(c)
        )
        if changed:
            raise ValueError(
                f"{where}: the table's map differs from the {method} map in codes {changed}; "
                "review the republished table and update the field by hand"
            )
        if (current["evidence"], current["checked_at"]) == (evidence, checked_at):
            return definition
        rewritten = {**current, "evidence": evidence, "checked_at": checked_at}
        claims = [rewritten if c is current else c for c in claims]
        return {**definition, "x-metadata": {**meta, "claims": claims}}
    digest = hashlib.sha256(
        canonical_json(resolved_codes({**definition, "x-decode": decode}))
    ).hexdigest()
    disagree = {code: label for code, label in previous.items() if decode.get(code) != label}
    table = "CNV" if method == METHOD else "DBF relacionado"
    claims.append(
        {
            "target": "/field/codes",
            "value_sha256": digest,
            "status": "conflicting" if disagree else "verified_in_source",
            "checked_at": checked_at,
            "method": method,
            "reviewer": REVIEWER,
            "evidence": evidence,
            "note": f"Mapa do {table}; o mapa anterior está no issue {ISSUE}."
            if disagree
            else f"Mapa do {table}.",
        }
    )
    issues = list(meta.get("issues", []))
    if disagree:
        issues.append(
            {
                "id": ISSUE,
                "status": "open",
                "description": "Mapa anterior sem fonte substituído pelo CNV: "
                + "; ".join(
                    f"{code!r} era {label!r}, CNV "
                    + (repr(decode[code]) if code in decode else "não lista")
                    for code, label in disagree.items()
                ),
            }
        )
    new_meta = {**meta, "claims": claims}
    if issues:
        new_meta["issues"] = issues
    return {**definition, "x-decode": decode, "x-metadata": new_meta}


def replace_field(text: str, name: str, definition: dict[str, Any]) -> str:
    """Swap the one `- name: <name>` entry of the fields list for `definition`.

    The entry keeps its indentation: `    - name:` in most dictionaries, `  - name:`
    in the SINAN ones. A name found twice, or not at all, raises.
    """
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.lstrip(" ") == f"- name: {name}\n"]
    if len(starts) != 1:
        raise ValueError(f"{name}: {len(starts)} field entries with this name")
    start = starts[0]
    indent = lines[start][: len(lines[start]) - len(lines[start].lstrip(" "))]
    end = start + 1
    while end < len(lines) and (not lines[end].strip() or lines[end].startswith(indent + "  ")):
        end += 1
    while not lines[end - 1].strip():
        end -= 1
    dumped = yaml.dump(
        [definition], Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100
    )
    block = "".join(indent + line if line.strip() else line for line in dumped.splitlines(True))
    return "".join(lines[:start]) + block + "".join(lines[end:])


def _package_key(def_path: str, first_def: str, member: str) -> str:
    """`member`, which sits under the folder of `first_def`, at the same place under the
    folder of `def_path`."""
    relative = Path(member).relative_to(Path(first_def).parent)
    return (Path(def_path).parent / relative).as_posix()


def cited_defs(defs: list[str], member: str, vinculos: dict[str, Any]) -> list[str]:
    """`defs` without those whose package `fora_do_pacote` says lacks `member`."""
    absent = vinculos.get("fora_do_pacote", {})
    out = []
    for def_path in defs:
        key = _package_key(def_path, defs[0], member)
        if key not in absent:
            out.append(def_path)
        elif key in vinculos["membros"]:
            raise ValueError(f"fora_do_pacote lists {key}, which membros lists too")
    return out


def evidence_for(
    defs: list[str], field: str, member: str, vinculos: dict[str, Any]
) -> list[dict[str, Any]]:
    """One evidence entry per DEF in `defs`, in that order, for `field` bound to `member`.

    `member` sits under the folder of the first DEF. For each other DEF the member at the
    same place under its own folder must be in `membros` with the same SHA-256 (same
    bytes, same map), and that DEF must bind the field to it, unless `fora_do_pacote`
    says that DEF's package does not publish the member: then it is not cited.
    """
    membros = vinculos["membros"]
    if member.lower().endswith(".dbf") and len(defs) > 1:
        raise ValueError(f"DBF member {member}: the description column is read from one DEF")
    evidence = []
    for def_path in cited_defs(defs, member, vinculos):
        key = _package_key(def_path, defs[0], member)
        if key not in membros or membros[key]["sha256"] != membros[member]["sha256"]:
            raise ValueError(f"{def_path}: {key} is not a member with the bytes of {member}")
        text = read_def(def_path, vinculos)
        if key.lower().endswith(".dbf"):
            line = lookup_for(def_path, text, field, key)[0]
        else:
            line = binding_for(def_path, text, field, key, vinculos.get("inicio_revisto", []))
        evidence.append(
            {
                "source_id": membros[key]["fonte"],
                "pages": [],
                "locator": f"{line}; {membros[key]['membro']}",
            }
        )
    return evidence


def check_reviewed_starts(vinculos: dict[str, Any]) -> None:
    """Every `inicio_revisto` entry reads position 1 for a binding some dataset uses.

    An entry with another `inicio`, or one whose DEF, field and table are not a
    `campos` binding of a dataset with that DEF, raises: a stale entry would otherwise
    stay in the file and excuse nothing.
    """
    for entry in vinculos.get("inicio_revisto", []):
        if entry["inicio"] != 1:
            raise ValueError(f"inicio_revisto: {entry['campo']}: only position 1 is read")
        used = any(
            entry["membro"] in spec["def"]
            and entry["campo"] in spec["campos"]
            and entry["tabela"] in members_of(spec["campos"][entry["campo"]])
            for spec in vinculos["datasets"].values()
        )
        if not used:
            raise ValueError(
                f"inicio_revisto: {entry['campo']} of {entry['membro']} binds nothing"
            )


def defs_for(spec: dict[str, Any], field: str, vinculos: dict[str, Any]) -> list[str]:
    """The DEF files whose line is the evidence of `field`: the dataset's, or the one
    `def_do_campo` names.

    `def_do_campo` is for a CNV field no DEF of the dataset binds by its published name.
    A field one of them does bind, or a DBF member (whose description column is read from
    the dataset's DEF), raises.
    """
    override = spec.get("def_do_campo", {}).get(field)
    if override is None:
        return spec["def"]
    if any(m.lower().endswith(".dbf") for m in members_of(spec["campos"][field])):
        raise ValueError(f"def_do_campo names a DEF for {field}, bound to a DBF member")
    for def_path in spec["def"]:
        if any(b.field == field.upper() for b in parse_def(read_def(def_path, vinculos))):
            raise ValueError(f"def_do_campo names a DEF for {field}, which {def_path} binds")
    return [override]


def generate(vinculos: dict[str, Any] | None = None) -> dict[Path, str]:
    """New text of every dictionary the bindings touch (`vinculos`: the committed file)."""
    if vinculos is None:
        vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    absent = vinculos.get("fora_do_pacote", {})
    used: set[str] = set()
    check_reviewed_starts(vinculos)
    membros = vinculos["membros"]
    registry = {s["id"]: s for s in sources_registry()["sources"]}
    out = {}
    for dataset, spec in vinculos["datasets"].items():
        path = DICIONARIOS / f"{dataset}.yaml"
        text = path.read_text(encoding="utf-8")
        fields = {
            f["name"]: f for f in yaml.load(text, Loader=yaml.CSafeLoader)["schema"]["fields"]
        }
        defs = spec["def"]
        unknown = set(spec.get("def_do_campo", {})) - set(spec["campos"])
        if unknown:
            raise ValueError(
                f"{dataset}: def_do_campo names fields outside campos: {sorted(unknown)}"
            )
        def_text = read_def(defs[0], vinculos)
        for field, value in spec["campos"].items():
            members = members_of(value)
            member = members[0]
            if member.lower().endswith(".dbf"):
                _, column = lookup_for(defs[0], def_text, field, member)
                width = spec.get("largura", {}).get(field)
                labels = read_dbf_labels(member, membros, field, column, width)
                method = DBF_METHOD
            elif len(members) > 1:
                labels = labels_for(members, membros)
                method = METHOD
            else:
                labels = cnv_map(parse_cnv(read_member(member, membros)))
                method = METHOD
            field_defs = defs_for(spec, field, vinculos)
            evidence = []
            for each in members:
                evidence += evidence_for(field_defs, field, each, vinculos)
                keys = {_package_key(d, field_defs[0], each) for d in field_defs}
                used |= keys & set(absent)
            checked_at = max(registry[e["source_id"]]["retrieved_on"] for e in evidence)
            decode = dict(sorted(labels.items()))
            new = regenerate(dataset, fields[field], decode, evidence, checked_at, method)
            if new is not fields[field]:
                text = replace_field(text, field, new)
        out[path] = text
    unused = sorted(set(absent) - used)
    if unused:
        raise ValueError(f"fora_do_pacote: {unused[0]} is a member no binding reaches")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="falha se algo mudaria")
    args = parser.parse_args()
    generated = generate()
    changed = [p for p, t in generated.items() if p.read_text(encoding="utf-8") != t]
    if args.check:
        for p in changed:
            print(f"desatualizado: {p.relative_to(ROOT)}")
        return 1 if changed else 0
    for p in changed:
        p.write_text(generated[p], encoding="utf-8")
    print(f"{len(changed)} dicionários atualizados")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
