"""PostgreSQL public API checks using DORR2022.dbc (tests/fixtures/FIXTURES.md).

OMNISUS_TEST_POSTGRES_URL must allow CREATE DATABASE. Each case creates and drops
only its own UUID-named database; no existing catalog or source data is used.
"""

import hashlib
import os
import shutil
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

import pytest

import omnisus as sus
from omnisus import DeletionResult, Lake, LakeReader, ScopeKey, StorageMismatchError
from omnisus.lake.connection import close_connection, make_connection
from omnisus.sources.datasus_ftp._runner import parser_version
from omnisus.sources.datasus_ftp.datasets import resolve
from omnisus.sources.datasus_ftp.staging import dbc_bytes_to_parquet
from tests.support import fake_datasus

pytestmark = pytest.mark.integration


@pytest.fixture
def postgres_catalog():
    url = os.environ.get("OMNISUS_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("set OMNISUS_TEST_POSTGRES_URL to a disposable PostgreSQL server")
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict

    name = "omnisus_selector_" + uuid4().hex
    info = conninfo_to_dict(url)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            info["dbname"] = name
            # Percent-encode spaces as %20: libpq does not decode form-style '+'.
            yield "postgresql:///?" + urlencode(info).replace("+", "%20")
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.mark.parametrize("scheme", ["postgresql", "postgres"])
def test_cloud_managed_publication(postgres_catalog, tmp_path, scheme):
    catalog = postgres_catalog.replace("postgresql:", scheme + ":", 1)
    storage = str(tmp_path / "storage")
    staging = tmp_path / "sim_obitos.parquet"
    raw = SIM_RR_2022.read_bytes()
    scope = ScopeKey(uf="RR", ano=2022)
    dbc_bytes_to_parquet(raw, staging, dataset="sim_obitos", ano=scope.ano, uf=scope.uf)
    publication = dict(
        scope=scope,
        source_uri="ftp://ftp.datasus.gov.br/dissemin/publicos/SIM/CID10/DORES/DORR2022.dbc",
        source_sha256=hashlib.sha256(raw).hexdigest(),
        parser_version=parser_version(resolve("sim_obitos")),
        run_id="selector-gate",
    )
    count_rows = "SELECT count(*) FROM lake.sim_obitos"
    with Lake.cloud(catalog=catalog, storage=storage) as lake:
        before = lake.snapshots()
        result = lake.publish_scope("sim_obitos", staging, **publication)
        assert result is not None
        assert result.rows == 3246
        assert result.publication_id
        assert result.snapshot_id is not None
        snapshots = lake.snapshots()
        assert len(snapshots) == len(before) + 1
        assert result.snapshot_id == snapshots[-1]["snapshot_id"]
        records = lake.publications(run_id="selector-gate")
        assert len(records) == 1
        assert records[0]["publication_id"] == result.publication_id
        assert records[0]["source_sha256"] == publication["source_sha256"]
        assert lake.connect().execute(
            "SELECT tpresginfo FROM lake.sim_obitos WHERE tpresginfo = '3'"
        ).fetchall() == [("3",), ("3",)]
        assert lake.publish_scope("sim_obitos", staging, policy="skip_same", **publication) is None
        assert lake.snapshots() == snapshots
        assert lake.publications(run_id="selector-gate") == records
        assert lake.connect().execute(count_rows).fetchall() == [(3246,)]

    # Persistence and idempotence must survive closing and reopening the public handle.
    with Lake.cloud(catalog=catalog, storage=storage) as lake:
        assert lake.publications(run_id="selector-gate") == records
        assert lake.publish_scope("sim_obitos", staging, policy="skip_same", **publication) is None
        assert lake.connect().execute(count_rows).fetchall() == [(3246,)]
        assert lake.snapshots()[-1]["snapshot_id"] == result.snapshot_id

    # A read-only session sees the same data with no writer lock, DATA_PATH or option
    # calls, and a pin to the pre-publication snapshot does not see the table at all.
    target = f"ducklake:{catalog}&storage={storage}"
    with LakeReader(target) as reader:
        assert reader.publications(run_id="selector-gate") == records
        assert reader.connect().execute(count_rows).fetchall() == [(3246,)]
    with LakeReader(target, snapshot_id=before[-1]["snapshot_id"]) as reader:
        assert "sim_obitos" not in reader.tables()

    # Removal keeps data and manifest coherent, and a reader observes both sides.
    with Lake.cloud(catalog=catalog, storage=storage) as lake:
        deletion = lake.delete_scope("sim_obitos", scope)
        assert deletion == DeletionResult(rows_deleted=3246, publications_retired=1)
    with LakeReader(target) as reader:
        assert reader.connect().execute(count_rows).fetchall() == [(0,)]
        (record,) = reader.publications(run_id="selector-gate")
        assert record["active"] is False
        assert record["scope"] == scope


SIM_RR_2022 = Path(__file__).resolve().parents[1] / "fixtures" / "dbc" / "sim_rr_2022_mini.dbc"


@pytest.fixture
def moved_lake(postgres_catalog, monkeypatch, tmp_path):
    """DORR2022.dbc (`sim_rr_2022_mini`, `tests/fixtures/FIXTURES.md`) imported through
    the fake server into a PostgreSQL catalog with storage in ``A/``, whose files were
    then moved to ``B/``. Returns the catalog and both storages."""
    old, new = tmp_path / "A", tmp_path / "B"
    scope = ScopeKey(uf="RR", ano=2022)
    fake_datasus.serve(monkeypatch, "sim_obitos", {scope: SIM_RR_2022.read_bytes()})
    sus.import_dataset(
        "sim_obitos", scopes=[scope], target=f"ducklake:{postgres_catalog}&storage={old}"
    )
    shutil.move(old, new)
    return postgres_catalog, old, new


def _password(catalog: str) -> str | None:
    from psycopg.conninfo import conninfo_to_dict

    return conninfo_to_dict(catalog).get("password")


def test_reader_refuses_a_target_storage_other_than_the_catalogs(moved_lake):
    """Before, the reader ignored the target's ``storage=`` and read the catalog's path:
    the moved files were not read, and the data query failed on ``A/``, or read the old
    data had ``A/`` still been there."""
    catalog, old, new = moved_lake
    target = f"ducklake:{catalog}&storage={new}"

    with pytest.raises(StorageMismatchError) as caught:
        sus.read("sim_obitos", target=target)

    assert (caught.value.recorded, caught.value.requested) == (str(old), str(new))
    password = _password(catalog)
    assert password is None or password not in str(caught.value)
    # Object storage is compared as text: nothing reaches a bucket.
    with pytest.raises(StorageMismatchError):
        LakeReader(f"ducklake:{catalog}&storage=s3://bucket/lake")


def test_reader_compares_object_storage_with_a_postgresql_catalog(postgres_catalog):
    """A catalog created with storage in a bucket. Only the catalog is written: nothing
    reaches the bucket, so there is no DATASUS file to import; `moved_lake` imports one."""
    close_connection(make_connection(catalog_uri=postgres_catalog, storage_root="s3://b/lake"))

    with pytest.raises(StorageMismatchError) as caught:
        LakeReader(f"ducklake:{postgres_catalog}&storage=s3://b/other/")

    assert (caught.value.recorded, caught.value.requested) == ("s3://b/lake", "s3://b/other")
    with LakeReader(f"ducklake:{postgres_catalog}&storage=s3://b/lake") as reader:
        assert reader.tables() == []


def test_writer_refuses_a_storage_other_than_the_catalogs(moved_lake):
    """Before, ``Lake.cloud`` failed with ``CatalogAttachError: Error during attach``
    and no cause."""
    catalog, old, new = moved_lake

    with pytest.raises(StorageMismatchError) as caught:
        Lake.cloud(catalog=catalog, storage=str(new))

    assert (caught.value.recorded, caught.value.requested) == (str(old), str(new))
    password = _password(catalog)
    assert password is None or password not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_the_catalogs_own_storage_still_opens(moved_lake):
    catalog, old, new = moved_lake
    shutil.move(new, old)

    assert sus.read("sim_obitos", target=f"ducklake:{catalog}&storage={old}/").height > 0
    with Lake.cloud(catalog=catalog, storage=f"{old}/") as lake:
        assert "sim_obitos" in lake.tables()
