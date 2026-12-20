"""Read a trusted SI-PNI release pinned by the manifest's SHA-256 in its URL."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import duckdb
import httpx
import polars as pl

from omnisus.sources._base import ALL_UFS
from omnisus.sources.sipni import TABLE
from omnisus.transforms.dictionaries import load_dicionario


def _digest(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def _valid_manifest(data: dict) -> bool:
    if not (
        isinstance(data, dict)
        and type(data.get("format")) is int
        and data["format"] == 1
        and data.get("dataset") == TABLE
        and type(data.get("snapshot_id")) is int
        and isinstance(data.get("files"), list)
        and data["files"]
        and all(
            isinstance(data.get(k), str) and data[k] for k in ("citation", "dictionary_version")
        )
    ):
        return False
    years = set()
    source = load_dicionario(TABLE).raw["x-source-url"]
    for entry in data["files"]:
        if not isinstance(entry, dict):
            return False
        year = entry.get("year")
        if not (
            type(year) is int
            and 1000 <= year <= 9999
            and year not in years
            and entry.get("source_uri") == source
            and entry.get("path") == f"{year}.parquet"
            and all(type(entry.get(k)) is int and entry[k] > 0 for k in ("bytes", "rows"))
            and all(_digest(entry.get(k)) for k in ("sha256", "source_sha256"))
            and all(
                isinstance(entry.get(k), str) and entry[k]
                for k in (
                    "publication_id",
                    "run_id",
                    "parser_version",
                    "published_at",
                )
            )
        ):
            return False
        years.add(year)
    return len({entry["source_sha256"] for entry in data["files"]}) == 1


def fetch_manifest(manifest_url: str) -> dict:
    """Fetch and verify the manifest, including the publisher's citation.

    Supply a trusted HTTPS URL ending in /<sha256>/manifest.json.
    Plain HTTP is allowed only on loopback for local previews.
    """
    url = urlsplit(manifest_url)
    path = url.path.split("/")
    if not (
        url.hostname
        and url.username is None
        and (
            url.scheme == "https"
            or (url.scheme == "http" and url.hostname in ("127.0.0.1", "::1", "localhost"))
        )
        and re.fullmatch(r"[a-zA-Z0-9.:/_~\[\]-]+", manifest_url)
        and not {".", ".."}.intersection(path)
        and len(path) >= 3
        and path[-1] == "manifest.json"
        and _digest(path[-2])
    ):
        raise ValueError("Expected a pinned HTTPS manifest URL without credentials")
    raw = httpx.get(manifest_url, timeout=30).raise_for_status().content
    if hashlib.sha256(raw).hexdigest() != path[-2]:
        raise ValueError("Manifest SHA-256 does not match its URL")
    data = json.loads(raw)
    if not _valid_manifest(data):
        raise ValueError("Invalid SI-PNI manifest")
    return data


def _verified_file(cache: Path, url: str, entry: dict) -> str:
    if any(c in str(cache.resolve()) for c in "*?[]"):
        raise ValueError("Cache path must not contain glob characters")
    cache.mkdir(parents=True, exist_ok=True)
    digest = entry["sha256"]
    path = cache / f"{digest}.parquet"
    if path.is_file() and path.stat().st_size == entry["bytes"]:
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() == digest:
                return str(path.resolve())
    with TemporaryDirectory(dir=cache) as tmp:
        part = Path(tmp) / path.name
        check = hashlib.sha256()
        with httpx.stream("GET", url, timeout=30) as response, part.open("wb") as out:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                check.update(chunk)
                out.write(chunk)
                if out.tell() > entry["bytes"]:
                    break
        if check.hexdigest() != digest or part.stat().st_size != entry["bytes"]:
            raise ValueError(f"Parquet SHA-256 or size mismatch for {entry['year']}")
        part.replace(path)
    return str(path.resolve())


def read_sipni(
    manifest_url: str,
    *,
    years: Sequence[int] | None = None,
    ufs: Sequence[str] | None = None,
    cache: Path | None = None,
) -> pl.DataFrame:
    """Read annual coverage files with optional UF filtering.

    By default DuckDB reads remote ranges without checking the whole Parquet
    digest. Supply a cache directory to download and verify each selected year
    before querying. Both modes fetch the pinned manifest on every call.
    """
    files = fetch_manifest(manifest_url)["files"]
    if years is not None:
        available = {f["year"] for f in files}
        if not years or any(type(y) is not int or y not in available for y in years):
            raise ValueError("Select one or more years listed in the manifest")
        files = [f for f in files if f["year"] in years]
    if ufs is not None and (not ufs or any(uf not in ALL_UFS for uf in ufs)):
        raise ValueError("Select one or more UF abbreviations")
    frames = []
    with duckdb.connect() as con:
        if cache is None:
            con.execute("INSTALL httpfs; LOAD httpfs")
            con.execute("SET enable_server_cert_verification=true")
        sql = "SELECT * FROM read_parquet(?, hive_partitioning=false)"
        if ufs is not None:
            markers = ", ".join("?" for _ in ufs)
            sql += f" WHERE co_uf IN ({markers})"
        for entry in files:
            url = manifest_url.rsplit("/", 1)[0] + "/" + entry["path"]
            path = url if cache is None else _verified_file(cache, url, entry)
            frame = con.sql(sql, params=[path, *(ufs or ())]).pl()
            year = entry["year"]
            if (
                (ufs is None and frame.height != entry["rows"])
                or not (frame["_source_ano"] == year).all(ignore_nulls=False)
                or not (frame["co_ano"] == str(year)).all(ignore_nulls=False)
            ):
                raise ValueError(f"Unexpected coverage records for year {year}")
            frames.append(frame)
    return pl.concat(frames)
