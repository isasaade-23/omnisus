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


def on_post_build(config):
    """Ship one small index and lazy-load the dictionary and inventory per dataset."""
    import gzip
    import json

    import omnisus as sus
    from omnisus.sources import sipni
    from omnisus.transforms.dictionaries import load_dicionario

    target = Path(config["site_dir"]) / "catalogo"
    target.mkdir(exist_ok=True)
    with gzip.open(VERSION_FILE.parents[2] / "evidence/catalogo.json.gz") as f:
        evidence = json.load(f)
    titles = {sipni.TABLE: load_dicionario(sipni.TABLE).raw["title"]}
    titles.update({row["name"]: row["title"] for row in sus.describe_datasets().to_dicts()})

    def write(name, data):
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        (target / f"{name}.json").write_text(body, encoding="utf8")

    write("index", {"version": sus.__version__, "date": evidence["date"], "datasets": titles})
    for name in titles:
        fields = {
            f["name"]: f.get("label") or f.get("description") or f["name"]
            for f in load_dicionario(name).fields
        }
        if name == sipni.TABLE:
            write(
                name,
                {
                    "fields": fields,
                    "rows": evidence["sipni_rows"],
                    "bytes": evidence["sipni_bytes"],
                },
            )
        else:
            write(name, {"fields": fields, "rows": evidence["scopes"][name]})
