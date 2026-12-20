"""Refresh evidence/catalogo.json.gz with uv run python scripts/catalog_inventory.py.

One LIST per directory, no DBC downloads. Each sources digest is SHA-256 of
the parsed listing in server order, encoded as compact UTF-8 JSON of arrays
[name, is_dir, size_bytes, modified.isoformat()]. These are listing hashes,
not file hashes. Each scope stores [year, month or 0, UF or "", total bytes].
SI-PNI has one whole-file download regardless of the selected years and UFs.
Hash its Parquet bytes and count rows as [year, 0, UF, count].
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from omnisus._loop import run_sync
from omnisus.sources import sipni
from omnisus.sources.datasus_ftp._ftp import ftp_host
from omnisus.sources.datasus_ftp.datasets import REGISTRY, Dataset
from omnisus.sources.datasus_ftp.fetch import fetch_dbc_bytes
from omnisus.sources.datasus_ftp.inventory import list_dir, sources_for


def collect(datasets: Iterable[Dataset]) -> dict:
    datasets = list(datasets)
    paths = {path for d in datasets for path in d.directories().values()}
    listings = {}
    digests = {}
    for path in sorted(paths | {sipni.DIRECTORY}):
        listing = list_dir(path)
        if listing.skipped or not listing.files:
            raise ValueError(f"Incomplete listing for {path}")
        listings[path] = listing
        rows = [[e.name, e.is_dir, e.size_bytes, e.modified.isoformat()] for e in listing.entries]
        raw = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
        digests[path] = hashlib.sha256(raw).hexdigest()

    scopes = {}
    for d in datasets:
        resolved = sources_for(d, {r: listings[path] for r, path in d.directories().items()})
        scopes[d.name] = [
            [s.ano, s.mes or 0, s.uf or "", sum(e.size_bytes for e in source.files)]
            for s, source in resolved.items()
        ]
    (coverage,) = (e for e in listings[sipni.DIRECTORY].files if e.name == sipni.FILE)
    raw = run_sync(lambda: fetch_dbc_bytes(coverage))
    counts = sipni.read_cobertura(raw).group_by("_source_ano", "co_uf").len()
    return {
        "sipni_sha256": hashlib.sha256(raw).hexdigest(),
        "sipni_rows": [[year, 0, uf, n] for year, uf, n in sorted(counts.iter_rows())],
        "date": datetime.now(UTC).date().isoformat(),
        "host": ftp_host(),
        "sources": digests,
        "scopes": scopes,
        "sipni_bytes": coverage.size_bytes,
    }


if __name__ == "__main__":
    data = json.dumps(collect(REGISTRY.values()), separators=(",", ":")).encode()
    output = Path(__file__).resolve().parents[1] / "evidence" / "catalogo.json.gz"
    output.write_bytes(gzip.compress(data, mtime=0))
