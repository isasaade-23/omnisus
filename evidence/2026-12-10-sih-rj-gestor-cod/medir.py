"""How full GESTOR_COD is in RJ files (``sih_aih_rejeitada``), for issue #305.

    uv run --locked python evidence/2026-12-10-sih-rj-gestor-cod/medir.py RJSP2401.dbc RJSP2512.dbc

Each file comes from ``SIHSUS/200801_/Dados`` of the DATASUS server. Writes ``arquivos.csv``
next to itself: each file with its SHA-256, bytes, records and filled ``gestor_cod``.
"""

from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

import polars as pl

from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe

HERE = Path(__file__).parent


def main(paths: list[str]) -> None:
    rows = []
    for path in sorted(paths):
        raw = Path(path).read_bytes()
        frame = dbc_bytes_to_lazyframe(raw, dataset="sih_aih_rejeitada").collect()
        text = frame["gestor_cod"].cast(pl.String).str.strip_chars()
        rows.append(
            {
                "arquivo": Path(path).name,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
                "registros": frame.height,
                "gestor_cod_preenchidos": int((text.is_not_null() & (text != "")).sum()),
            }
        )
    with (HERE / "arquivos.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1:])
