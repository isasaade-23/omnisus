"""MkDocs hook: the site names the package version it documents.

The version has one home, ``src/omnisus/_version.py``; the header and footer read it
at build time, so a release never needs a docs edit to say which version it is.
"""

from __future__ import annotations

import runpy
from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parents[1] / "src" / "omnisus" / "_version.py"


def on_config(config):
    version = runpy.run_path(str(VERSION_FILE))["__version__"]
    config["site_name"] = f"omnisus {version}"
    config["copyright"] = f"omnisus {version} · MIT · (c) 2026 Raphael Federicci"
    return config


def _source_summary(root: Path, slug: str) -> str | None:
    import re

    path = root / "docs/sources" / f"{slug}.md"
    if not path.exists():
        return None
    match = re.search(
        r"## Em uma frase\s*\n\s*(.+?)(?:\n\n|\Z)", path.read_text(encoding="utf8"), re.S
    )
    if not match:
        return None
    return " ".join(match.group(1).replace("`", "").split())


def _source_slug(root: Path, name: str) -> str | None:
    if (root / "docs/sources" / f"{name}.md").exists():
        return name
    if name == "sia_apac_medicamentos":
        return "medicamentos"
    if name.startswith("sia_"):
        return "sia"
    if name.startswith("sinan_dengue_"):
        return "sinan_dengue"
    return None


def _description(
    root: Path, name: str, row: dict | None, fields_count: int, labelled_count: int
) -> str:
    summary = _source_summary(root, name)
    if summary:
        return summary
    assert row is not None
    where = "nacional (Brasil)" if row["geography"] == "national" else "por UF"
    cadence = "mensal" if row["cadence"] == "monthly" else "anual"
    window = (
        f"{row['coverage_start']} em diante"
        if row["coverage_end"] is None
        else f"{row['coverage_start']} a {row['coverage_end']}"
    )
    if row["prelim_dir"]:
        window += ", com arquivos preliminares"
    labelled_note = f", {labelled_count} com códigos no dicionário" if labelled_count else ""
    return (
        f"{row['title']}. Publicação {where}, {cadence}, prefixo {row['prefix']} "
        f"(cobertura declarada: {window}). {fields_count} colunas{labelled_note}."
    )


def on_post_build(config):
    """Ship one small index and lazy-load the dictionary and inventory per dataset."""
    import gzip
    import json

    import omnisus as sus
    from omnisus.sources import sipni
    from omnisus.transforms.dictionaries import load_dicionario

    root = VERSION_FILE.parents[2]
    target = Path(config["site_dir"]) / "catalogo"
    target.mkdir(exist_ok=True)
    with gzip.open(root / "evidence/catalogo.json.gz") as f:
        evidence = json.load(f)
    meta_by_name = {row["name"]: row for row in sus.describe_datasets().to_dicts()}
    titles = {sipni.TABLE: load_dicionario(sipni.TABLE).raw["title"]}
    titles.update({name: row["title"] for name, row in meta_by_name.items()})

    def write(name, data):
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        (target / f"{name}.json").write_text(body, encoding="utf8")

    write("index", {"version": sus.__version__, "date": evidence["date"], "datasets": titles})
    for name in titles:
        dicionario = load_dicionario(name)
        fields = {
            f["name"]: f.get("label") or f.get("description") or f["name"]
            for f in dicionario.fields
        }
        codes = {
            f["name"]: f["x-decode"]
            for f in dicionario.fields
            if isinstance(f.get("x-decode"), dict) and 0 < len(f["x-decode"]) <= 100
        }
        row = meta_by_name.get(name)
        slug = _source_slug(root, name)
        payload = {
            "description": _description(
                root,
                name,
                row,
                len(fields),
                row["labelled_fields"] if row else 0,
            ),
            "fields": fields,
            "codes": codes,
        }
        if slug:
            payload["source"] = f"../sources/{slug}/"
        if name == sipni.TABLE:
            payload["rows"] = evidence["sipni_rows"]
            payload["bytes"] = evidence["sipni_bytes"]
        else:
            payload["rows"] = evidence["scopes"][name]
        write(name, payload)
