"""Export a pinned SI-PNI snapshot as immutable annual Parquet files."""

from __future__ import annotations

import filecmp
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from omnisus.lake import LakeReader
from omnisus.lake.sql import quote_literal
from omnisus.research import cite, latest_snapshot_id
from omnisus.sources.sipni import TABLE
from omnisus.transforms.dictionaries import load_dicionario

_FIELDS = (
    "source_uri",
    "source_sha256",
    "publication_id",
    "run_id",
    "parser_version",
    "published_at",
)


def _manifest(reader: LakeReader, staging: Path) -> bytes:
    dictionary = load_dicionario(TABLE)
    active = [p for p in reader.publications() if p["dataset"] == TABLE and p["active"]]
    annual = {p["scope"].ano: p for p in active}
    if not active or len(active) != len(annual) or len({p["source_sha256"] for p in active}) != 1:
        raise ValueError("expected one SI-PNI source file and one active publication per year")
    for p in active:
        scope = p["scope"]
        if (
            scope.uf is not None
            or scope.mes is not None
            or not p["managed"]
            or p["source_uri"] != dictionary.raw["x-source-url"]
            or not all(p[key] for key in _FIELDS)
        ):
            raise ValueError("expected a managed national SI-PNI publication with provenance")

    con = reader.connect()
    rows = con.sql(f"SELECT * FROM lake.{TABLE}")
    if rows.columns != [field["name"] for field in dictionary.fields] + ["_source_ano"]:
        raise ValueError("unexpected SI-PNI columns")
    counts = con.execute(f"""
        SELECT _source_ano, count(*), countif(co_ano IS DISTINCT FROM _source_ano::VARCHAR)
        FROM lake.{TABLE} GROUP BY 1
    """).fetchall()
    if any(bad for _, _, bad in counts) or {year: n for year, n, _ in counts} != {
        year: p["rows"] for year, p in annual.items()
    }:
        raise ValueError("SI-PNI rows disagree with the active publications")

    files = []
    for year, p in sorted(annual.items()):
        path = staging / f"{year}.parquet"
        con.execute(
            f"""
            COPY (SELECT * FROM lake.{TABLE} WHERE _source_ano = ?
                  ORDER BY co_uf, co_municipio, nu_imuno)
            TO {quote_literal(str(path))} (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 16384)
        """,
            [year],
        )
        files.append(
            {
                "year": year,
                "path": path.name,
                "rows": p["rows"],
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                **{key: p[key] for key in _FIELDS},
            }
        )

    manifest = {
        "format": 1,
        "dataset": TABLE,
        "snapshot_id": reader.snapshot_id,
        "citation": cite(reader, dataset=TABLE).text,
        "dictionary_version": dictionary.version,
        "files": files,
    }
    return json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode()


def export_sipni(
    directory: Path, *, target: str | None = None, snapshot_id: int | None = None
) -> Path:
    """Write a version under the SHA-256 of its manifest and return the manifest path.

    With no snapshot supplied, pin the latest before reading any publications or rows.
    Reject mixed sources, unmanaged scopes and mismatched counts. Never repair a
    damaged version in place.
    """
    if snapshot_id is None:
        with LakeReader(target) as current:
            snapshot_id = latest_snapshot_id(current)
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as tmp:
        staging = Path(tmp)
        with LakeReader(target, snapshot_id=snapshot_id) as reader:
            manifest = _manifest(reader, staging)
        (staging / "manifest.json").write_bytes(manifest)
        version = directory / hashlib.sha256(manifest).hexdigest()
        try:
            staging.rename(version)
        except OSError:
            if not version.is_dir():
                raise
            if any(
                not (version / f.name).is_file()
                or not filecmp.cmp(f, version / f.name, shallow=False)
                for f in staging.iterdir()
            ):
                raise FileExistsError(f"inconsistent SI-PNI version {version.name}") from None
    return version / "manifest.json"
