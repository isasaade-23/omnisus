"""The published catalog matches the recorded FTP scopes and dictionaries."""

import gzip
import json
from pathlib import Path

from scripts import mkdocs_hooks

import omnisus as sus
from omnisus.sources import sipni
from omnisus.transforms.dictionaries import load_dicionario

ROOT = Path(__file__).resolve().parents[3]


def test_catalog_build(tmp_path):
    mkdocs_hooks.on_post_build({"site_dir": str(tmp_path)})
    catalog = tmp_path / "catalogo"
    index = json.loads((catalog / "index.json").read_text(encoding="utf8"))
    with gzip.open(ROOT / "evidence/catalogo.json.gz") as f:
        evidence = json.load(f)
    assert index["date"] == evidence["date"]
    assert index["version"] == sus.__version__
    assert set(index["datasets"]) == set(evidence["scopes"]) | {sipni.TABLE}
    for name in index["datasets"]:
        data = json.loads((catalog / f"{name}.json").read_text(encoding="utf8"))
        assert list(data["fields"]) == [f["name"] for f in load_dicionario(name).fields]
        if name == sipni.TABLE:
            assert sum(r[-1] for r in data["rows"]) == 1088479
            assert data["bytes"] == 5090134
        else:
            assert data["rows"] == evidence["scopes"][name]


def test_colab_installs_published_version_and_accepts_query():
    book = json.loads((ROOT / "notebooks/catalogo.ipynb").read_text(encoding="utf8"))
    code = ["".join(c["source"]) for c in book["cells"] if c["cell_type"] == "code"]
    assert f"omnisus[colab]=={sus.__version__}" in code[0]
    assert "Cole" in code[1]
