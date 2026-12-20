"""SI-PNI vaccination coverage by municipality of residence, as lake publications.

The server publishes one ``Cobertura_Residencia.parquet`` in
``ftp.datasus.gov.br/dissemin/publicos/Dados_Abertos/SIPNIBD``, with every year in it
(2015 to 2026 in the file of 2026-08-04). The importer splits it by ``CO_ANO``: one
year is one national publication of ``sipni_cobertura_residencia``, and every
publication of an import names the same whole file. All years are written in one
transaction. A year missing from a later file keeps its previous publication.

Values stay as published: ``nu_taxa_cobertura`` is a proportion, not a percentage, and
``nu_imuno`` is the vaccine's name as each year writes it. Only the column names change,
to lower case.
"""

from __future__ import annotations

import hashlib
import io
import tempfile
from pathlib import Path
from uuid import uuid4

import polars as pl

from omnisus._loop import run_sync
from omnisus.lake import Lake
from omnisus.lake.publication import ImportPolicy, SourceFile
from omnisus.sources._base import ImportReport, ScopeKey, ScopeOutcome
from omnisus.sources.datasus_ftp._ftp import ftp_host
from omnisus.sources.datasus_ftp.fetch import FtpFileNotFound, fetch_dbc_bytes
from omnisus.sources.datasus_ftp.inventory import list_dir
from omnisus.transforms.dictionaries import load_dicionario

DIRECTORY = "/dissemin/publicos/Dados_Abertos/SIPNIBD"
FILE = "Cobertura_Residencia.parquet"
TABLE = "sipni_cobertura_residencia"
PARSER_VERSION = "sipni-cobertura-residencia-v1"


def download() -> tuple[bytes, str]:
    """The file's bytes and its server time (``YYYY-MM-DDTHH:MM``, as ``LIST`` gives it).

    Raises:
        FtpFileNotFound: the directory does not list the file.
        FtpPathNotFound: the server has no such directory.
        FtpUnavailable: the server did not answer after retries.
        FtpSizeMismatch: the bytes are not the listed size.
    """
    entry = next((e for e in list_dir(DIRECTORY).files if e.name == FILE), None)
    if entry is None:
        raise FtpFileNotFound(f"{DIRECTORY} lists no {FILE}")
    raw = run_sync(lambda: fetch_dbc_bytes(entry))
    return raw, entry.modified.strftime("%Y-%m-%dT%H:%M")


def read_cobertura(raw: bytes) -> pl.DataFrame:
    """The file's rows under lower-case names, plus ``_source_ano`` (``co_ano`` as a number).

    Raises:
        ValueError: the columns are not the ones the dictionary declares, in that
            order, or a ``CO_ANO`` is empty or not four digits.
    """
    frame = pl.read_parquet(io.BytesIO(raw))
    declared = [field["name"] for field in load_dicionario(TABLE).fields]
    if [name.lower() for name in frame.columns] != declared:
        expected = [name.upper() for name in declared]
        raise ValueError(f"{FILE} has columns {frame.columns}, not {expected}")
    frame = frame.rename(str.lower)
    if not frame["co_ano"].str.contains(r"^\d{4}$").fill_null(False).all():
        raise ValueError(f"{FILE} has a CO_ANO that is not four digits")
    return frame.with_columns(pl.col("co_ano").cast(pl.Int32).alias("_source_ano"))


def import_cobertura_residencia(*, lake: Lake, policy: ImportPolicy = "skip_same") -> ImportReport:
    """Publish every year the server's file holds; one outcome per year, oldest first.

    Raises:
        ValueError: the file is not the one already published and ``policy`` does not
            allow replacing it, or its layout is not the dictionary's. Nothing is
            written: the years are one transaction.
    """
    return _publish(lake, policy)


def refresh_coverage(lake: Lake) -> int:
    """Update a distribution lake from one whole file and pin the resulting snapshot."""
    from omnisus.research import latest_snapshot_id

    _publish(lake, None)
    return latest_snapshot_id(lake)


def _publish(lake: Lake, policy: ImportPolicy | None) -> ImportReport:
    """A scheduled refresh (policy=None) replaces only a changed edition."""
    raw, modified = download()
    frame = read_cobertura(raw)
    uri = f"ftp://{ftp_host()}{DIRECTORY}/{FILE}"
    digest = hashlib.sha256(raw).hexdigest()
    if policy is None:
        active = [p for p in lake.publications() if p["active"] and p["dataset"] == TABLE]
        missing = {p["scope"].ano for p in active} - set(frame["_source_ano"].unique())
        if missing or frame.is_empty():
            raise ValueError(f"Cannot refresh coverage with missing years: {sorted(missing)}")
        changed = any(
            p["source_sha256"] != digest or p["parser_version"] != PARSER_VERSION for p in active
        )
        policy = "replace" if changed else "skip_same"
    source = SourceFile(uri, digest, len(raw), modified)
    run_id = str(uuid4())
    outcomes = []
    with tempfile.TemporaryDirectory() as tmp, lake.transaction():
        for ano in sorted(frame["_source_ano"].unique()):
            scope = ScopeKey(uf=None, ano=ano)
            staging = Path(tmp) / f"{ano}.parquet"
            frame.filter(pl.col("_source_ano") == ano).write_parquet(staging)
            result = lake.publish_scope(
                TABLE,
                staging,
                scope=scope,
                source_sha256=digest,
                parser_version=PARSER_VERSION,
                policy=policy,
                run_id=run_id,
                partition_by=("_source_ano",),
                source_uri=uri,
                source_files=(source,),
            )
            if result is None:
                outcomes.append(
                    ScopeOutcome(
                        scope, "skipped", reason="same source already published", code="unchanged"
                    )
                )
            else:
                outcomes.append(ScopeOutcome(scope, "ok", result=result))
    return ImportReport(outcomes=tuple(outcomes), run_id=run_id)
