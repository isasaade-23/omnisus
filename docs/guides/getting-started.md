# Getting Started

Install the package, choose where the lake lives, import a scope and query it.

## 1. Install

Python 3.12 or newer is required. CI runs the test suite on Python 3.13 (Linux and
Windows) and checks that the built wheel installs on 3.12, 3.13 and 3.14.

With [uv](https://docs.astral.sh/uv/):

```bash
uv add omnisus          # in a uv project
uv pip install omnisus  # in an existing virtual environment
```

On Colab, `!uv pip install -q "omnisus[colab]"`; Colab ships uv, and the `colab` extra
adds the Jupyter kernel, which the base install leaves out. Without uv, `pip install
omnisus`. To upgrade, `uv pip install -U omnisus`, or `uv sync --upgrade-package omnisus`
in a project.

### Rust decoder

On Linux x86_64, macOS (arm64, x86_64) and Windows x86_64, `omnisus` installs
`omnisus-dbf` from PyPI as a dependency. Other platforms use the Python decoders.

DBF decoding and DBC decompression default to `auto`: Rust when installed, otherwise
Python. `OMNISUS_DBF_BACKEND` and `OMNISUS_DBC_BACKEND` take `rust`, `python` or
`auto`. `auto` falls back only for an absent extension or unsupported DBF metadata;
corrupt files always fail. `omnisus doctor` prints the installed `omnisus-dbf` and the
backend each setting resolves to.

### From a checkout

Notebooks do not need a checkout: `uvx marimo edit --sandbox notebooks/<name>.py`
installs the omnisus version pinned in the notebook. For development and
documentation, use the committed lock:

```bash
git clone https://github.com/raphaelfh/omnisus.git
cd omnisus
uv sync --locked --all-extras
```

Opening a lake loads the DuckDB `ducklake` extension; if it is not cached, the
environment needs access to DuckDB's extension repository.

## 2. Where the lake lives

The local default uses SQLite for the catalog and DuckDB for queries.
One writer can coexist with readers in other processes. PostgreSQL is optional
for a shared catalog. For read-only distribution without giving readers catalog
access, see [SI-PNI over HTTPS](sipni-distribution.md).

The lake is two things in one folder: the catalog (`omnisus-catalog.sqlite`) and the
storage with the Parquet files (`omnisus.ducklake/`). By default the folder is
`data/raw/` under the working directory. To keep it elsewhere, say so once, at the top
of the notebook; every call without `target` then uses it:

```python
import omnisus as sus

sus.set_lake_dir("~/omnisus")
```

Scripts can set `OMNISUS_DATA_DIR` instead, and CLI commands take `--target`.
`omnisus init` creates the lake and seeds auxiliary tables (UF, municipios, CID-10,
ocupações and países).

A local lake stays tied to the folder it was created in: the catalog records the
absolute path of its storage, and DuckLake reads the Parquet files there. A copy of the
folder at another path is refused for reading and for writing, with a
`StorageMismatchError` that names both paths, instead of being read from the original's
files. Copying the folder back to the same path works. A relative path or a symlink to
the same folder is the same lake (#87).

### On Colab: keep the lake on Google Drive

Deleting a Colab runtime erases `/content`. Put the lake on Drive and it stays:

```python
!uv pip install -q "omnisus[colab]"

from google.colab import drive
drive.mount("/content/drive")

import omnisus as sus
sus.set_lake_dir("/content/drive/MyDrive/omnisus")

dados = sus.load("sim_obitos", years=[2023], ufs=["RR"])
```

Before closing the notebook, run `drive.flush_and_unmount()` so every file reaches
Drive. Write to the lake from one notebook at a time; two sessions writing at once are
not protected.

## 3. Import some data

```bash
omnisus inventory sim_obitos --refresh
omnisus import sim_obitos --plan inventory --year 2023 --ufs RR
```

If the listing has no matching scope, choose one it actually lists. Imports
append data by default: repeating a scope inserts it again. Use `--policy skip_same`
to skip a previously managed publication with the same source and parser version.
Local handles enforce a cooperative single-writer lock.
See [inventory and import results](inventory.md) for skipped scopes, failures
and interrupted imports.

## 4. Query

After the scope has imported successfully:

```bash
omnisus query "SELECT count(*) FROM lake.sim_obitos WHERE ano=2023 AND uf='RR'"
```

Or in Python:

```python
import omnisus as sus

report = sus.import_research(
    "sim_obitos",
    scopes=sus.available("sim_obitos", years=[2023], ufs=["RR"]),
    run_id="sim-rr-2023-01",
)
with sus.LakeReader() as reader:
    snapshot_id = sus.latest_snapshot_id(reader)
    citacao = sus.cite(reader, dataset="sim_obitos", snapshot_id=snapshot_id, run_id="sim-rr-2023-01")
    df = reader.connect().sql(
        "SELECT count(*) AS obitos FROM lake.sim_obitos WHERE ano=2023 AND uf='RR'"
    ).pl()
print(citacao.text)
```

`import_research` skips a scope that is already published with the same source
and parser (`skip_same`). Repeating `import_dataset` without a policy appends
again. Pin `snapshot_id` on a second `LakeReader` if another import may run
after you print the count. Every explicit lake target must start with
`ducklake:`, for example `ducklake:./data/raw/omnisus.ducklake`. A `LakeReader` takes no
writer lock; open `Lake.local` only to write.

## 5. Bigger imports

```bash
omnisus import sim_obitos --plan inventory --years 2020-2024 --ufs SP,RJ,MG
omnisus import sinasc_nascidos_vivos --plan inventory --years 2020-2024
```

A completed FTP import reports every requested position. The CLI exits 1 for
failed scopes or interrupted imports. Inspect an unknown commit before retrying;
see [the transaction contract](inventory.md#transactions-and-interrupted-imports).
The separate [IBGE population importer](../sources/ibge_populacao.md) requires an explicit
product and edition and returns a list of results. For example:

```bash
omnisus import ibge_populacao --year 2022 --census
```

Historical estimates without a verified territorial universe are unavailable.

[SI-PNI vaccination coverage](../sources/sipni_cobertura_residencia.md) is one server
file with every year, so its import takes no year, UF or month:

```bash
omnisus import sipni_cobertura_residencia --policy skip_same
```

### Memory of the lake write

The connection that writes the lake (`Lake`, every import) takes three DuckDB
settings from the environment. Unset, DuckDB's defaults apply; omnisus sets no limit
of its own.

| Variable | DuckDB setting | Example |
| --- | --- | --- |
| `OMNISUS_DUCKDB_MEMORY_LIMIT` | `memory_limit` | `2GB` |
| `OMNISUS_DUCKDB_THREADS` | `threads` | `1` |
| `OMNISUS_DUCKDB_PRESERVE_INSERTION_ORDER` | `preserve_insertion_order` | `false` |

Issue #147 measured, on 2026-10-25, the import of `DENGBR23.dbc` (SINAN dengue 2023,
1,645,956 rows) under a 3 GiB memory limit: only the three examples together finished;
`memory_limit` alone, or with `threads=1`, was killed, and `memory_limit=1GB` with
`preserve_insertion_order=false` failed with DuckDB's "failed to pin block". That is
one file on one machine, not a bound for every dataset. `LakeReader`, `sus.load` and
`sus.read` read with DuckDB's defaults.

The lake does not promise any row order: sort with `ORDER BY` or `DataFrame.sort`
when the order matters. `preserve_insertion_order=true` does not keep it either: one
scope of repeated SIH rows came back out of the staging order from 356,690 rows with
2 threads, 463,697 with 4 and 1,070,070 with one, whatever the setting, and the
setting changed neither peak memory nor time without `memory_limit`
(`evidence/2026-12-06-ordem-de-insercao/`).

With little memory, set `threads=1` first. On repeated rows of the 123-column SINAN
dengue excerpt (1,650,000 rows), the write with 4 threads failed with DuckDB's "Out
of Memory Error" under `memory_limit=1GB` and `500MB`, and finished with one thread;
`preserve_insertion_order` changed the outcome in no measured case, and the peak
memory and the time only within the variation between rounds. `memory_limit` bounds DuckDB's buffers, not the process: the
peak resident memory went past it by up to about 1.1 GiB. Repeated rows do not
reproduce the measurement of `DENGBR23.dbc` above, which stays as reported.

## Cloud target

Commands that operate on a lake accept `--target/-t`; inventory does not use a
lake. PostgreSQL catalog targets use this form:

```bash
omnisus import sim_obitos --year 2023 --ufs RR \
  --target "ducklake:postgresql://user:pwd@host/db?storage=s3://bucket/lake"
```

The DuckDB connection needs the appropriate catalog and object-storage
credentials. The parser extracts exactly one `storage` parameter and preserves
other PostgreSQL query parameters, including `sslmode`. Percent-encode embedded
query characters in the storage value, or use `Lake.cloud(catalog=...,
storage=...)` in Python to pass the values separately. When the catalog cannot
be opened, `Lake.cloud`/`Lake.local` raise `CatalogAttachError`: `.stage` tells
whether the ducklake extension (`install`), the catalog (`attach`) or the
compression option (`set_option`) failed, and a remote catalog's error never
includes the connection string.
The catalog also records the storage it was created with. A target whose
`storage` is another one, even with the same files moved there, raises
`StorageMismatchError`, a `CatalogAttachError` whose message names both storages.
Object storage paths are compared as text, ignoring a final slash.
Acceptance tests validate local catalogs; cloud concurrency still requires
external writer coordination. See [reprocessing and maintenance](reprocessing-and-maintenance.md).
