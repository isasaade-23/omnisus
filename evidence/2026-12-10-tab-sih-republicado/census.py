"""List every member of a TAB_SIH.zip and compare it with what the repository recorded.

    uv run --locked python evidence/2026-12-10-tab-sih-republicado/census.py ZIP > members.csv

One CSV row per member: path, size, SHA-256, the date stored in the zip, and the SHA-256
the repository holds for it, empty when it holds none. Two places hold one:
``evidence/2026-11-28-tab-sih-republicado/members.csv`` for every member of
``sih-tab-2491e8d4f2db``, and ``vinculos.json`` for the packaged members of the earlier
editions of this URL. A member held under both has two rows. A member whose path differs
from a recorded one only in letter case is compared with it. The summary goes to stderr.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VINCULOS = ROOT / "sources/cnv/vinculos.json"
PREVIOUS = ROOT / "evidence/2026-11-28-tab-sih-republicado/members.csv"
PREVIOUS_ID = "sih-tab-2491e8d4f2db"
PACKAGED_IDS = (PREVIOUS_ID, "sih-tab-21e42384645a", "sih-tab-f05b32f32908")


def recorded() -> dict[str, dict[str, str]]:
    """``{member path in lower case: {source id: SHA-256}}`` from the two places."""
    out: dict[str, dict[str, str]] = {}
    with PREVIOUS.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            out.setdefault(row["member"].lower(), {})[PREVIOUS_ID] = row["sha256"]
    for entry in json.loads(VINCULOS.read_text(encoding="utf-8"))["membros"].values():
        if entry["fonte"] in PACKAGED_IDS:
            out.setdefault(entry["membro"].lower(), {})[entry["fonte"]] = entry["sha256"]
    return out


def main(zip_path: Path) -> None:
    known = recorded()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        ["member", "bytes", "sha256", "zip_date", "recorded_source", "recorded_sha256"]
    )
    compared = equal = 0
    changed: list[str] = []
    added: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in sorted(zf.infolist(), key=lambda i: i.filename):
            if info.is_dir():
                continue
            digest = hashlib.sha256(zf.read(info)).hexdigest()
            date = "{:04d}-{:02d}-{:02d}T{:02d}:{:02d}:{:02d}".format(*info.date_time)
            held = known.pop(info.filename.lower(), {})
            if not held:
                added.append(info.filename)
            for source, sha in sorted(held.items()) or [("", "")]:
                writer.writerow([info.filename, info.file_size, digest, date, source, sha])
                if source:
                    compared += 1
                    equal += sha == digest
                    if sha != digest:
                        changed.append(f"{info.filename} ({source})")
    print(f"{compared} recorded hashes compared, {equal} equal", file=sys.stderr)
    print(f"{len(changed)} changed: {changed}", file=sys.stderr)
    print(f"{len(added)} without a recorded hash: {added}", file=sys.stderr)
    print(f"{len(known)} recorded members absent from the zip: {sorted(known)}", file=sys.stderr)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
