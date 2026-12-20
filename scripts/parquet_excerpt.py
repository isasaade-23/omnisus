"""Cut a real DATASUS Parquet file down to chosen records, as a Parquet file.

The Parquet counterpart of ``scripts/dbc_excerpt.py``, for files such as
``Cobertura_Residencia.parquet`` in ``Dados_Abertos/SIPNIBD``. The output keeps the
file's columns and types and every record whose ``--where`` column holds one of the
values, in file order, and stops if a value is in no record. Record every excerpt in
tests/fixtures/FIXTURES.md.

    uv run python scripts/parquet_excerpt.py Cobertura_Residencia.parquet OUT.parquet \\
        --where CO_MUNICIPIO=150475,510183
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq


def excerpt_parquet(table: pa.Table, column: str, values: list[str]) -> pa.Table:
    """The records of ``table`` whose ``column`` is in ``values``, in file order."""
    present = set(pc.unique(table[column]).to_pylist())
    if missing := [value for value in values if value not in present]:
        raise ValueError(f"no record with {column} {', '.join(missing)}")
    return table.filter(pc.is_in(table[column], value_set=pa.array(values)))


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--where", required=True, help="COLUMN=V1,V2: the records to keep")
    args = parser.parse_args()
    column, _, values = args.where.partition("=")
    kept = excerpt_parquet(pq.read_table(args.source), column, values.split(","))
    pq.write_table(kept, args.output, compression="zstd")
    print(f"wrote {args.output} ({kept.num_rows} records)")


if __name__ == "__main__":
    main()
