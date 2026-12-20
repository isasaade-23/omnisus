"""Export real coverage records only, from one pinned SI-PNI publication per year."""

import json
from hashlib import sha256

import polars as pl
import pytest
from polars.testing import assert_frame_equal

import omnisus as sus
from omnisus.distribution.export import export_sipni
from omnisus.sources import sipni
from tests.unit.sources.sipni.test_sipni import EXCERPT, YEARS, _cut, _serve


@pytest.fixture
def imported(tmp_path, monkeypatch):
    target = f"ducklake:{tmp_path}/x.ducklake"
    _serve(monkeypatch, EXCERPT.read_bytes())
    report = sus.import_sipni_cobertura_residencia(target=target)
    return target, report.outcomes[0].result.snapshot_id


def test_history_is_immutable_and_reads_the_requested_snapshot(imported, tmp_path, monkeypatch):
    target, first = imported
    directory = tmp_path / "with ' quote"
    _serve(monkeypatch, _cut("150475"))
    sus.import_sipni_cobertura_residencia(target=target, policy="replace")
    manifest = export_sipni(directory, target=target, snapshot_id=first)
    original = manifest.read_bytes()
    latest = export_sipni(directory, target=target)
    assert latest.parent != manifest.parent
    assert manifest.read_bytes() == original
    assert sum(pl.read_parquet(f).height for f in manifest.parent.glob("*.parquet")) == 855
    assert sum(pl.read_parquet(f).height for f in latest.parent.glob("*.parquet")) == 196
    assert export_sipni(directory, target=target, snapshot_id=first) == manifest


@pytest.mark.parametrize("change", ["append", "mixed", "delete"])
def test_refuses_ambiguous_or_incomplete_publications(imported, tmp_path, monkeypatch, change):
    target, _ = imported
    if change == "append":
        sus.import_sipni_cobertura_residencia(target=target, policy="append")
    elif change == "mixed":
        _serve(monkeypatch, _cut("510183"))
        sus.import_sipni_cobertura_residencia(target=target, policy="replace")
    else:
        with sus.Lake.local(target) as lake:
            lake.connect().execute(f"DELETE FROM lake.{sipni.TABLE} WHERE co_municipio='150475'")
    directory = tmp_path / "out"
    with pytest.raises(ValueError):
        export_sipni(directory, target=target)
    assert not list(directory.rglob("*"))


def test_manifest_links_real_records_to_their_citation_and_hashes(imported, tmp_path):
    target, snapshot = imported
    out = tmp_path / "out"
    path = export_sipni(out, target=target)
    assert path == out / sha256(path.read_bytes()).hexdigest() / "manifest.json"
    data = json.loads(path.read_bytes())
    with sus.LakeReader(target, snapshot_id=snapshot) as reader:
        assert data["citation"] == sus.cite(reader, dataset=sipni.TABLE).text
        assert data["citation"].count("Cobertura_Residencia.parquet (") == 1
        pubs = {p["scope"].ano: p for p in reader.publications()}
    assert data["snapshot_id"] == snapshot
    assert data["format"] == 1
    assert data["dictionary_version"] == sipni.load_dicionario(sipni.TABLE).version
    assert data["dataset"] == sipni.TABLE
    assert [f["year"] for f in data["files"]] == YEARS
    expected = sipni.read_cobertura(EXCERPT.read_bytes())
    for f in data["files"]:
        year = f["year"]
        assert f["path"] == f"{year}.parquet"
        file = path.parent / f["path"]
        assert f["sha256"] == sha256(file.read_bytes()).hexdigest()
        assert f["bytes"] == file.stat().st_size
        for key in (
            "source_uri",
            "source_sha256",
            "publication_id",
            "run_id",
            "published_at",
            "parser_version",
        ):
            assert f[key] == pubs[year][key]
        frame = pl.read_parquet(file)
        assert frame.height == f["rows"]
        assert_frame_equal(
            frame, expected.filter(_source_ano=year).sort("co_uf", "co_municipio", "nu_imuno")
        )

    # Missing data must not be silently accepted or replaced under the old version.
    file.unlink()
    with pytest.raises(FileExistsError):
        export_sipni(out, target=target)
    assert not file.exists()
