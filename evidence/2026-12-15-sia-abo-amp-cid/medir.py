"""Read every ABO and AMP file of SIASUS/200801_/Dados/ and count its CID fields (#312).

    uv run --locked python evidence/2026-12-15-sia-abo-amp-cid/medir.py DIR LISTING \
        evidence/2026-12-15-sia-abo-amp-cid

DIR holds the folders abo/ and amp/ with every ABO??????.dbc and AMP??????.dbc that
LISTING, the server's listing of SIASUS/200801_/Dados/ (saved with curl), names. Writes:

- files.csv: each file, as listed (date, bytes) and read (SHA-256, records), with the
  CID fields its DBF header has and their widths;
- cid.csv: for each dataset, field and year, the files and records read, the filled rows,
  the rows whose value has a row in aux_cid10.codigo of the packaged bootstrap, and every
  value without one, with its count;
- comorbidades.csv: for each comorbidity field of ABO (ap_cid_c1 to ap_cid_c5 and
  ap_cid_co), each value it holds and ap_sexo, the records over every ABO file.
"""

import csv
import hashlib
import io
import re
import sys
import zipfile
from collections import Counter, defaultdict
from importlib.resources import files
from pathlib import Path

import polars as pl

from omnisus.sources.datasus_ftp.dbc import decompress_bytes
from omnisus.sources.datasus_ftp.dbf_contract import _read_field_descriptors
from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe

folder, listing, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
DATASETS = {
    "ABO": "sia_apac_cirurgia_bariatrica",
    "AMP": "sia_apac_acompanhamento_multiprofissional",
}
NAME = re.compile(r"^(ABO|AMP)([A-Z]{2})(\d{2})(\d{2})\.dbc$")

listed = {}
for line in listing.read_text(encoding="latin-1").splitlines():
    parts = line.split()
    if len(parts) >= 4 and NAME.match(parts[-1]):
        listed[parts[-1]] = (f"{parts[0]} {parts[1]}", int(parts[2]))

raw = (files("omnisus.data") / "auxiliares-bootstrap.zip").read_bytes()
with zipfile.ZipFile(io.BytesIO(raw)) as zf:
    cid10 = set(pl.read_parquet(io.BytesIO(zf.read("aux_cid10.parquet")))["codigo"].to_list())

COMORBIDITY = ["ap_cid_c1", "ap_cid_c2", "ap_cid_c3", "ap_cid_c4", "ap_cid_c5", "ap_cid_co"]
comorbidity: Counter = Counter()
file_rows = []
agg: dict[tuple[str, str, str], dict] = defaultdict(
    lambda: {
        "files": 0,
        "records": 0,
        "widths": set(),
        "filled": 0,
        "resolved": 0,
        "without": Counter(),
    }
)
for name in sorted(listed):
    family, uf, yy, _mm = NAME.match(name).groups()
    data = (folder / family.lower() / name).read_bytes()
    assert len(data) == listed[name][1], name
    header = {
        d.name.strip().lower(): d.width for d in _read_field_descriptors(decompress_bytes(data))
    }
    cid_fields = sorted(f for f in header if "cid" in f)
    frame = dbc_bytes_to_lazyframe(
        data, dataset=DATASETS[family], ano=2000 + int(yy), uf=uf
    ).collect()
    file_rows.append(
        {
            "file": name,
            "listed": listed[name][0],
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "records": frame.height,
            "cid_fields": " ".join(f"{f}:{header[f]}" for f in cid_fields),
        }
    )
    if family == "ABO":
        for field in COMORBIDITY:
            pairs = zip(frame[field].to_list(), frame["ap_sexo"].to_list(), strict=True)
            comorbidity.update((field, value, sexo) for value, sexo in pairs if value)
    for field in cid_fields:
        if field not in frame.columns:
            continue
        cell = agg[(DATASETS[family], field, f"20{yy}")]
        values = Counter(v for v in frame[field].to_list() if v)
        cell["files"] += 1
        cell["records"] += frame.height
        cell["widths"].add(header[field])
        cell["filled"] += sum(values.values())
        cell["resolved"] += sum(n for v, n in values.items() if v in cid10)
        cell["without"].update({v: n for v, n in values.items() if v not in cid10})

out.mkdir(parents=True, exist_ok=True)
with (out / "files.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(file_rows[0]))
    writer.writeheader()
    writer.writerows(file_rows)
with (out / "comorbidades.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["field", "value", "ap_sexo", "records"])
    writer.writerows([*key, n] for key, n in sorted(comorbidity.items()))
with (out / "cid.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(
        [
            "dataset",
            "field",
            "year",
            "files",
            "records",
            "width",
            "filled",
            "resolved",
            "without_row",
        ]
    )
    for (dataset, field, year), cell in sorted(agg.items()):
        writer.writerow(
            [
                dataset,
                field,
                year,
                cell["files"],
                cell["records"],
                " ".join(str(w) for w in sorted(cell["widths"])),
                cell["filled"],
                cell["resolved"],
                " ".join(f"{v}:{n}" for v, n in sorted(cell["without"].items())),
            ]
        )
