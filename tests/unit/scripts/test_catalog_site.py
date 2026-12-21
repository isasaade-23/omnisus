"""The published catalog matches the recorded FTP scopes and dictionaries."""

import gzip
import json
import re
from pathlib import Path

import polars as pl
from scripts import mkdocs_hooks

import omnisus as sus
from omnisus.sources import sipni
from omnisus.transforms.dictionaries import load_dicionario

ROOT = Path(__file__).resolve().parents[3]
_CNV_SENTINEL = re.compile(r"(?:^|\s)-|-(?:\s|$)")


def test_catalog_build(tmp_path):
    mkdocs_hooks.on_post_build({"site_dir": str(tmp_path)})
    catalog = tmp_path / "catalogo"
    index = json.loads((catalog / "index.json").read_text(encoding="utf8"))
    with gzip.open(ROOT / "evidence/catalogo.json.gz") as f:
        evidence = json.load(f)
    assert index["date"] == evidence["date"]
    assert index["version"] == sus.__version__
    assert set(index["datasets"]) == set(evidence["scopes"]) | {sipni.TABLE}
    assert set(index["meta"]) == set(index["datasets"])
    for name in index["datasets"]:
        meta = index["meta"][name]
        assert meta["category"]
        assert meta["geography"] in {"state", "national"}
        assert meta["cadence"] in {"yearly", "monthly"}
        assert len(meta["years"]) == 2 and meta["years"][0] <= meta["years"][1]
        assert isinstance(meta["prelim"], bool)
        assert isinstance(meta["single_file"], bool)
        data = json.loads((catalog / f"{name}.json").read_text(encoding="utf8"))
        dicionario = load_dicionario(name)
        assert isinstance(data["description"], str) and data["description"].strip()
        assert list(data["fields"]) == [f["name"] for f in dicionario.fields]
        assert meta["fields"] == len(data["fields"])
        assert meta["coded"] == len(data["codes"])
        for col, code_map in data["codes"].items():
            assert 0 < len(code_map) <= 100
            for code in code_map:
                assert not _CNV_SENTINEL.search(code), (
                    f"CNV sentinel leaked: {name}.{col}={code!r}"
                )
                assert code == code.strip(), f"Unstripped code leaked: {name}.{col}={code!r}"
        if (ROOT / "docs/sources" / f"{name}.md").exists():
            assert data["source"] == f"../sources/{name}/"
        if name == sipni.TABLE:
            assert meta["single_file"] is True
            assert sum(r[-1] for r in data["rows"]) == 1088479
            assert data["bytes"] == 5090134
        else:
            assert meta["single_file"] is False
            assert data["rows"] == evidence["scopes"][name]

    sim = json.loads((catalog / "sim_obitos.json").read_text(encoding="utf8"))
    assert sim["formats"]["dtobito"] == "ddMMyyyy"
    assert sim["refs"]["causabas"] == "aux_cid10"
    assert sim["refs"]["codmunres"] == "aux_municipios"

    sih = json.loads((catalog / "sih_aih_reduzida.json").read_text(encoding="utf8"))
    assert "etnia" in sih["large_codes"] and sih["large_codes"]["etnia"] > 100
    assert " 1" not in sih["codes"].get("fonte_orc", {})


def test_colab_installs_published_version_and_accepts_query():
    book = json.loads((ROOT / "notebooks/catalogo.ipynb").read_text(encoding="utf8"))
    code = ["".join(c["source"]) for c in book["cells"] if c["cell_type"] == "code"]
    assert f"omnisus[colab]=={sus.__version__}" in code[0]
    assert "Cole" in code[1]

    shown: list[pl.DataFrame] = []
    # Single dataset
    ns_single = {"dados": pl.DataFrame({"a": [1, 2]}), "display": shown.append}
    exec(code[2], ns_single)
    assert len(shown) == 1
    # Multi-base dict
    shown.clear()
    ns_multi = {
        "dados": {
            "sim_obitos": pl.DataFrame({"a": [1]}),
            "sih_aih_reduzida": pl.DataFrame({"b": [2]}),
        },
        "display": shown.append,
    }
    exec(code[2], ns_multi)
    assert len(shown) == 2
    # Before user pastes query
    ns_empty = {"display": shown.append}
    exec(code[2], ns_empty)
