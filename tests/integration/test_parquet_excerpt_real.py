"""The SI-PNI fixture is cut again from the server's file and comes out the same (#344).

Downloads ``Cobertura_Residencia.parquet`` (5 MB) from the DATASUS FTP with the
importer's own ``download``, checks it is the file FIXTURES.md names, and cuts it with
``scripts/parquet_excerpt.py`` by the municipalities of its row. It fails when DATASUS
republishes the file: cut the fixture again and update its row.

Run with: uv run pytest tests/integration/test_parquet_excerpt_real.py -m integration
"""

from __future__ import annotations

import hashlib
import io

import pyarrow.parquet as pq
import pytest
from scripts.parquet_excerpt import excerpt_parquet

from omnisus.sources import sipni
from tests.unit.scripts.test_parquet_excerpt import EXCERPT, fixture_row, note_codes

pytestmark = [pytest.mark.integration, pytest.mark.e2e]


def test_the_sipni_fixture_is_the_cut_of_the_server_file() -> None:
    row = fixture_row()

    raw, modified = sipni.download()

    assert hashlib.sha256(raw).hexdigest() == row["source_sha256"]
    assert modified == row["server_modified"]
    cut = excerpt_parquet(pq.read_table(io.BytesIO(raw)), "CO_MUNICIPIO", note_codes())
    assert cut.equals(pq.read_table(EXCERPT))
    assert sipni.read_cobertura(raw).height == 1088479
