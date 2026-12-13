"""DuckDB connection factory with ducklake extension loaded."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path

import duckdb

from omnisus.lake.sql import quote_identifier, quote_literal

SUPPORTED_CATALOG_SCHEMES = ("sqlite", "postgresql", "postgres", "duckdb")
OBJECT_STORAGE_PREFIXES = ("s3://", "gs://", "az://", "azure://")

WRITER_SETTINGS = {
    "memory_limit": "OMNISUS_DUCKDB_MEMORY_LIMIT",
    "threads": "OMNISUS_DUCKDB_THREADS",
    "preserve_insertion_order": "OMNISUS_DUCKDB_PRESERVE_INSERTION_ORDER",
}
"""DuckDB setting of the writer connection -> the variable that sets it (#147).
An unset variable leaves DuckDB's default."""


class CatalogAttachError(RuntimeError):
    """The DuckLake catalog could not be opened, so there is no lake to use.

    ``stage`` names the statement that failed: ``"install"`` (the ducklake
    extension), ``"attach"`` (the catalog itself) or ``"set_option"``; the
    message adds the DuckDB error class. For a remote catalog the DuckDB error
    is not chained — its text can echo the connection string — so stage and
    class are the whole diagnostic. For a local catalog it is chained, so the
    file-level reason stays visible.
    """

    def __init__(self, stage: str, duckdb_error: str) -> None:
        self.stage = stage
        super().__init__(f"could not open DuckLake catalog: {duckdb_error} during {stage}")


class StorageMismatchError(CatalogAttachError):
    """A lake was opened with a storage other than the one its catalog records.

    The catalog records its storage when the lake is created, and DuckLake reads the
    Parquet files there whatever storage the target names. Opening it with another
    one would read, or write next to, the original's files, so
    :class:`~omnisus.LakeReader`, :meth:`~omnisus.Lake.local` and
    :meth:`~omnisus.Lake.cloud` refuse it: a local lake copied to another folder
    (#87), or a target whose ``storage=`` is not the catalog's, with a SQLite or a
    PostgreSQL catalog. ``recorded`` is the storage the catalog names; ``requested``
    is the one the target names; the message names only these two, never the
    catalog's connection string. ``stage`` is ``"attach"``.
    """

    def __init__(self, recorded: str, requested: str) -> None:
        self.stage = "attach"
        self.recorded = recorded
        self.requested = requested
        RuntimeError.__init__(
            self,
            f"this lake's catalog keeps its data in {recorded}, not in {requested}: "
            "a lake stays tied to the storage it was created with, so it cannot be "
            f"opened with another one. Open the lake with storage {recorded}, or put "
            "its files back there.",
        )


def storage_mismatch(
    con: duckdb.DuckDBPyConnection, *, alias: str, storage_root: str
) -> StorageMismatchError | None:
    """The error to raise when the catalog records a storage other than ``storage_root``.

    Two local paths are compared resolved, so a relative path or a symlink to the same
    folder matches. A path in object storage is compared as text without its final
    slash, which DuckLake appends, so it never matches a local path.
    """
    rows = con.execute("SELECT data_path FROM ducklake_settings(?)", [alias]).fetchall()
    recorded = rows[0][0] if rows else None
    if recorded is None:
        return None
    if not _is_object_storage(recorded) and not _is_object_storage(storage_root):
        if Path(recorded).resolve() == Path(storage_root).resolve():
            return None
        return StorageMismatchError(str(Path(recorded)), str(Path(storage_root)))
    recorded, requested = _without_final_slash(recorded), _without_final_slash(storage_root)
    return None if recorded == requested else StorageMismatchError(recorded, requested)


def make_connection(
    *,
    catalog_uri: str,
    storage_root: str,
    alias: str = "lake",
) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection with ducklake attached for writing.

    Args:
        catalog_uri: ``sqlite:/path/to/catalog.sqlite`` or ``postgresql://...``.
        storage_root: filesystem path or s3:// URI for Parquet storage.
        alias: schema alias for the attached ducklake (default ``lake``).

    Returns:
        Connected ``DuckDBPyConnection`` with ducklake loaded and attached.

    Raises:
        ValueError: DuckDB rejected the value of a ``WRITER_SETTINGS`` variable.
        CatalogAttachError: any of the three setup statements failed; the
            connection is closed before raising.
        StorageMismatchError: the catalog records another storage than
            ``storage_root``.
    """
    remote = _is_remote(catalog_uri)
    if not _is_object_storage(storage_root):
        Path(storage_root).mkdir(parents=True, exist_ok=True)
    try:
        return _attach(
            catalog_uri,
            alias,
            remote=remote,
            options=(f"DATA_PATH {quote_literal(storage_root)}",),
            set_compression=True,
            settings={
                variable: f"SET {name} = {quote_literal(value)}"
                for name, variable in WRITER_SETTINGS.items()
                if (value := os.environ.get(variable))
            },
        )
    except CatalogAttachError as exc:
        # DuckLake refuses a DATA_PATH other than the recorded one; say which, in our words.
        moved = None if exc.stage != "attach" else _moved(catalog_uri, storage_root)
        if moved is None:
            raise
        raise moved from None


def make_reader_connection(
    *,
    catalog_uri: str,
    alias: str = "lake",
    snapshot_id: int | None = None,
) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection with an *existing* ducklake attached read-only.

    No ``DATA_PATH`` is passed — the catalog records its own and rejects a
    different one — no catalog is created when none exists, and no option is
    set, so nothing here needs the writer lock. ``snapshot_id`` pins the whole
    session to one snapshot; without it every statement reads the latest
    committed one.
    """
    options = ["READ_ONLY", "CREATE_IF_NOT_EXISTS false"]
    if snapshot_id is not None:
        options.append(f"SNAPSHOT_VERSION {snapshot_id}")
    return _attach(
        catalog_uri,
        alias,
        remote=_is_remote(catalog_uri),
        options=tuple(options),
        set_compression=False,
    )


def _moved(catalog_uri: str, storage_root: str) -> StorageMismatchError | None:
    """Why a writer attach failed, when the reason is another storage than the catalog's."""
    try:
        con = make_reader_connection(catalog_uri=catalog_uri)
    except CatalogAttachError:
        return None  # no catalog to read: the writer's own error stands
    try:
        return storage_mismatch(con, alias="lake", storage_root=storage_root)
    finally:
        close_connection(con)


def _is_object_storage(path: str) -> bool:
    return path.startswith(OBJECT_STORAGE_PREFIXES)


def _without_final_slash(path: str) -> str:
    """A storage as compared when either side is in object storage."""
    return path.rstrip("/") if _is_object_storage(path) else str(Path(path))


def _is_remote(catalog_uri: str) -> bool:
    """Whether the catalog is PostgreSQL-backed; rejects unsupported schemes first."""
    scheme = catalog_uri.split(":", 1)[0].lower()
    if scheme not in SUPPORTED_CATALOG_SCHEMES:
        raise ValueError(f"unsupported catalog scheme: {scheme!r}")
    return scheme in ("postgres", "postgresql")


def _attach(
    catalog_uri: str,
    alias: str,
    *,
    remote: bool,
    options: tuple[str, ...],
    set_compression: bool,
    settings: dict[str, str] | None = None,
) -> duckdb.DuckDBPyConnection:
    # DuckLake requires an explicit backend selector before a PostgreSQL URI.
    metadata_path = "postgres:" + catalog_uri if remote else catalog_uri
    quoted_alias = quote_identifier(alias)
    statements = [
        ("install", "INSTALL ducklake; LOAD ducklake;"),
        (
            "attach",
            f"ATTACH {quote_literal('ducklake:' + metadata_path)} AS {quoted_alias} "
            f"({', '.join(options)})",
        ),
    ]
    if set_compression:
        statements.append(
            ("set_option", f"CALL {quoted_alias}.set_option('parquet_compression', 'zstd')")
        )
    con = duckdb.connect(":memory:")
    for variable, sql in (settings or {}).items():
        try:
            con.execute(sql)
        except duckdb.Error as exc:
            con.close()
            raise ValueError(f"{variable}: {exc}") from exc
    for stage, sql in statements:
        try:
            con.execute(sql)
        except BaseException as exc:
            con.close()
            if not isinstance(exc, Exception):
                raise
            cause = None if remote else exc  # a remote error can echo the connection string
            raise CatalogAttachError(stage, type(exc).__name__) from cause
    return con


def close_connection(con: duckdb.DuckDBPyConnection, alias: str = "lake") -> None:
    """Detach + close cleanly."""
    with contextlib.suppress(duckdb.Error):
        con.execute(f"DETACH {quote_identifier(alias)}")
    con.close()
