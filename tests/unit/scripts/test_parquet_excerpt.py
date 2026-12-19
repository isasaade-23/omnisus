"""parquet_excerpt cuts a DATASUS Parquet file down to chosen records (#344).

The input is the committed excerpt of Cobertura_Residencia.parquet
(tests/fixtures/FIXTURES.md, sipni/); tests/integration/test_parquet_excerpt_real.py
cuts the server's whole file.
"""

from __future__ import annotations

import re
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from scripts.parquet_excerpt import excerpt_parquet

from tests.unit.test_fixture_provenance import load_fixture_rows

FILE = "sipni/Cobertura_Residencia_excerpt.parquet"
EXCERPT = Path(__file__).resolve().parents[2] / "fixtures" / FILE


def fixture_row() -> dict[str, str]:
    (row,) = [r for r in load_fixture_rows() if r["file"] == FILE]
    return row


def note_codes() -> list[str]:
    """The CO_MUNICIPIO values the fixture's row in FIXTURES.md names."""
    return re.findall(r"\b\d{6}\b", fixture_row()["note"].split(";")[1])


def test_cutting_the_excerpt_again_by_its_note_changes_nothing() -> None:
    table = pq.read_table(EXCERPT)
    codes = note_codes()

    assert len(codes) == 5
    assert set(table["CO_MUNICIPIO"].to_pylist()) == set(codes)
    assert excerpt_parquet(table, "CO_MUNICIPIO", codes).equals(table)
    assert table.num_rows == int(fixture_row()["records"])


def test_the_chosen_records_keep_their_columns_types_and_file_order() -> None:
    table = pq.read_table(EXCERPT)

    got = excerpt_parquet(table, "CO_MUNICIPIO", ["510183", "150475"])

    assert got.schema.equals(table.schema)
    assert got.num_rows == 73 + 196
    kept = [r for r in table.to_pylist() if r["CO_MUNICIPIO"] in ("150475", "510183")]
    assert got.to_pylist() == kept


def test_a_value_in_no_record_stops_the_cut() -> None:
    with pytest.raises(ValueError, match="no record with CO_MUNICIPIO 999999"):
        excerpt_parquet(pq.read_table(EXCERPT), "CO_MUNICIPIO", ["150475", "999999"])
