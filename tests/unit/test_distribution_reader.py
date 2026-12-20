"""HTTP reads of the real SI-PNI excerpt (tests/fixtures/FIXTURES.md)."""

import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import polars as pl
import pytest
from polars.testing import assert_frame_equal

import omnisus as sus
from omnisus.distribution.reader import fetch_manifest, read_sipni
from omnisus.sources import sipni
from tests.unit.sources.sipni.test_sipni import EXCERPT, MODIFIED


@pytest.fixture
def edition(tmp_path, monkeypatch):
    from omnisus.distribution.export import export_sipni

    target = f"ducklake:{tmp_path}/local.ducklake"
    monkeypatch.setattr(sipni, "download", lambda: (EXCERPT.read_bytes(), MODIFIED))
    sus.import_sipni_cobertura_residencia(target=target)
    manifest = export_sipni(tmp_path / "public", target=target)
    files = {p.name: p.read_bytes() for p in manifest.parent.iterdir()}
    requests = []

    class Server(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.serve(False)

        def do_GET(self):
            self.serve(True)

        def serve(self, send):
            name = Path(self.path).name
            data = files[name]
            region = self.headers.get("Range")
            requests.append((name, region))
            if region:
                start, end = region.removeprefix("bytes=").split("-")
                first, last = int(start), int(end or len(data) - 1)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {first}-{last}/{len(data)}")
                data = data[first : last + 1]
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            if send:
                self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Server) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield (
                f"http://127.0.0.1:{server.server_port}/{manifest.parent.name}/{manifest.name}",
                files,
                requests,
            )
        finally:
            server.shutdown()


def test_only_selected_year_is_requested_and_uf_is_filtered(edition):
    url, _, requests = edition
    expected = sipni.read_cobertura(EXCERPT.read_bytes()).filter(
        (pl.col("_source_ano") == 2023) & (pl.col("co_uf") == "SP")
    )
    assert expected.height
    actual = read_sipni(url, years=[2023], ufs=["SP"])
    assert_frame_equal(actual, expected, check_row_order=False)
    assert {name for name, _ in requests} == {"manifest.json", "2023.parquet"}
    assert any(region for _, region in requests)
    assert fetch_manifest(url)["citation"]


def test_cache_reuses_only_verified_parquet(edition, tmp_path):
    url, files, requests = edition
    cache = tmp_path / "cache"
    result = read_sipni(url, years=[2024], cache=cache)
    requests.clear()
    assert read_sipni(url, years=[2024], cache=cache).equals(result)
    assert requests == [("manifest.json", None)]
    (cached,) = cache.glob("*.parquet")
    cached.write_bytes(files["2023.parquet"])
    files["2024.parquet"] = files["2023.parquet"]
    with pytest.raises(ValueError, match="SHA-256"):
        read_sipni(url, years=[2024], cache=cache)


def test_manifest_hash_and_unknown_scopes(edition):
    url, files, _ = edition
    with pytest.raises(ValueError, match="year"):
        read_sipni(url, years=[1900])
    with pytest.raises(ValueError, match="UF"):
        read_sipni(url, ufs=["XX"])
    files["manifest.json"] = files["2023.parquet"]
    with pytest.raises(ValueError, match="SHA-256"):
        fetch_manifest(url)


@pytest.mark.parametrize("base", ["http://example.org", "file:///tmp", "https://user@example.org"])
def test_requires_https_without_credentials(base):
    digest = hashlib.sha256(EXCERPT.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="URL"):
        fetch_manifest(f"{base}/{digest}/manifest.json")


def test_rejects_mixed_sources_and_unexpected_origin(edition):
    url, files, _ = edition
    original = files["manifest.json"]
    for field, value in [
        ("source_sha256", hashlib.sha256(files["2023.parquet"]).hexdigest()),
        ("source_uri", url),
        ("path", "../2023.parquet"),
    ]:
        manifest = json.loads(original)
        manifest["files"][0][field] = value
        files["manifest.json"] = raw = json.dumps(manifest).encode()
        pinned = url.replace(hashlib.sha256(original).hexdigest(), hashlib.sha256(raw).hexdigest())
        with pytest.raises(ValueError, match="Invalid SI-PNI manifest"):
            fetch_manifest(pinned)


def test_range_read_refuses_swapped_year(edition):
    url, files, _ = edition
    files["2024.parquet"] = files["2023.parquet"]
    with pytest.raises(ValueError, match="year"):
        read_sipni(url, years=[2023, 2024])
