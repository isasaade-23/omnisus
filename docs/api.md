# API reference

Every signature, parameter table and accepted value below is rendered from the
docstrings of the version named in the header, so it changes with the code. In
Python, `help(sus.load)` shows the same text for the version you have installed.
Which `years`, `ufs` and `months` each dataset takes is in
[Bases e argumentos](datasets.md), rendered from `describe_datasets()`. To install,
follow the [installation guide](guides/getting-started.md).

## For researchers

Four calls cover an analysis from download to citation:

```python
import omnisus as sus

dados = sus.load("sim_obitos", years=[2023], ufs=["RR"])        # rows, codes as published
dados = sus.label("sim_obitos", dados, columns=["sexo", "racacor"])  # + sexo_rotulo, racacor_rotulo
sus.check_columns("sim_obitos", dados)                           # can I trust each column?
with sus.LakeReader() as lake:
    print(sus.cite(lake, dataset="sim_obitos").text)             # files, SHA-256, snapshot
```

- `load` downloads what DATASUS publishes into the lake ([where it
  lives](guides/getting-started.md#2-where-the-lake-lives)) and returns the rows. A second call
  downloads nothing. When the files are validated sources it also adds the harmonised
  categories the dataset's dictionary defines: age (`idade_anos_completos`), sex
  (`sexo_categoria`) and dates (`<date>_data`), or only some of them, as
  [Bases e argumentos](datasets.md) shows per dataset; otherwise it warns which were
  left out (see [ADR 0003](decisions/0003-harmonised-categories-only-for-validated-sources.md)).
- `label` puts the dictionary's label next to each code; a code the dictionary does
  not know gets no label.
- `check_columns` reports, per column, empties, unlabelled codes and date ranges.
- `read` returns any lake table or view as a polars DataFrame: the `aux_*`
  vocabularies, `ibge_populacao`, or every scope of a dataset already imported.

::: omnisus.load
::: omnisus.read
::: omnisus.label
::: omnisus.check_columns
::: omnisus.cite

## Catalog queries

The [catalog](catalogo.md) generates Python calls with the selected filters and fields.

::: omnisus.catalog.consultar

## Static SI-PNI releases

See [Distribute SI-PNI coverage](guides/sipni-distribution.md) for publishing,
reading, caching and citation.

::: omnisus.distribution.export_sipni
::: omnisus.distribution.fetch_manifest
::: omnisus.distribution.read_sipni

## Discovery

Ask the server what exists before deciding what to import.

::: omnisus.available
::: omnisus.available_releases
::: omnisus.browse
::: omnisus.FtpEntry

## Releases

Some datasets publish final and preliminary files under the same names in two
directories (a row's `prelim_dir`). `available_releases` reports which
directory each scope came from; `outdated` compares the files a lake has
published against what the server lists today — by path, and by size or
server mtime when recorded — and returns the scopes that differ (a moved
directory, or a same-name republish), to be re-imported with
`import_dataset(..., policy="replace")`. See
[reprocessing and maintenance](guides/reprocessing-and-maintenance.md).

::: omnisus.outdated

## Planning

Planning is composition: build a list of scopes any way you like and hand it
to `import_dataset`. There is no planner flag on the Python API.

::: omnisus.scopes_for
::: omnisus.ALL_UFS

## Importing

The FTP importers return `ImportReport`; inspect `report.failed`, `report.skipped`
and `report.ok`. `import_ibge_populacao` returns `list[ImportResult]`, while
`import_cnes_master` and `import_cnes_master_ftp` return the number of records written.

`import_ibge_populacao` writes the base table `ibge_population` (one row per
`publication_id`, `codigo_ibge` and `ano`) and its manifest `ibge_population_manifest`;
`ibge_populacao` is a view over the base table that refuses an ambiguous value. Read
the base table when you pin a snapshot with `AT (VERSION => N)`.
`describe_dataset("ibge_populacao")["storage"]` names both tables.

`import_research` is the researcher door: it requires `run_id` and defaults to
`policy="skip_same"`. It refuses `append`. `import_dataset` remains the operator
API and still appends unless a policy is set.

`ImportAbortedError` interrupts an FTP run when it cannot safely continue.
Inspect its `report` for determined outcomes and `unresolved` for
`(input_index, ScopeKey)` pairs before retrying. Imports append data unless an
explicit replay `policy` is selected. FTP imports accept `append` (default),
`skip_same`, `error_if_exists` and `replace`. See
[reprocessing and maintenance](guides/reprocessing-and-maintenance.md) for legacy
scope restrictions, run IDs and byte budgets.

Every import function also runs from inside a notebook cell, where an event loop
is already running. Importing `cnes_estabelecimentos` by any function refreshes the
`aux_cnes` view.

::: omnisus.import_dataset
::: omnisus.import_research
::: omnisus.import_ibge_populacao
::: omnisus.import_cnes_master
::: omnisus.import_cnes_master_ftp
::: omnisus.import_sigtap
::: omnisus.import_sipni_cobertura_residencia
::: omnisus.available_sigtap

## Vocabularies

The bootstrap tables (`aux_uf`, `aux_municipios`, `aux_cid10`, `aux_ocupacoes`,
`aux_paises`) come from DATASUS's `SIM/CID10/TABELAS`; the CBO 2002 codes in
`aux_ocupacoes` and the CID-10 blocks of `aux_cid10` (`bloco`, `bloco_descricao`) come
from `CBO2002.CNV` and `CID10-grup_d.cnv` in `SIM/CID10/TAB/OBITOS_CID10_TAB.zip`. Each
file is hashed in the source registry. Nothing joins at import: `reference_join_sql` writes the `LEFT JOIN` a
field's dictionary declares. See [vocabularies](sources/vocabularios.md).

::: omnisus.reference_join_sql

## Dictionaries, labels and harmonised categories

Each dataset ships a dictionary: fields, labels, code maps and audited analytical
rules. `display_row` is the per-row door to the same lookup as `label`.
`analytical_projection` returns the SQL behind `load`'s harmonised categories, for
queries you write yourself; take the schema and the sources from the snapshot you
query. See [consumption](dicionario/consumo.md).

::: omnisus.describe_dataset
::: omnisus.display_row
::: omnisus.analytical_projection
::: omnisus.SourceContext

## Results

`ImportResult.bytes_written` measures the temporary staging Parquet file, not
final lake storage growth. `snapshot_id=None` can mean an uncommitted result or
an unavailable snapshot ID; it does not alone establish whether a write committed.
Managed FTP results also carry `run_id`, `batch_id` and `publication_id`; IBGE
results carry their canonical `publication_id`.

::: omnisus.sources._base.ImportReport
::: omnisus.sources._base.ScopeOutcome
::: omnisus.sources._base.ImportResult
::: omnisus.sources._base.ScopeKey
::: omnisus.DeletionResult

## The lake

`Lake.local()` and `LakeReader()` without a target open the default lake, in the
folder set by `set_lake_dir` ([where the lake lives](guides/getting-started.md#2-where-the-lake-lives)).
Pass a target such as `ducklake:/path/omnisus.ducklake` for another lake.
Local handles enforce a cooperative writer lock for their lifetime.
Use `Lake.transaction()` for managed writes; raw SQL
transaction control is outside this contract. Managed transactions cannot nest.

To read, open a `LakeReader` on the same target: it attaches the catalog
read-only, takes no lock, creates nothing and sets no option, so it runs
alongside an import. Pass `snapshot_id` to pin the session; without it every
statement reads the latest committed snapshot.

```python
import omnisus as sus

with sus.LakeReader() as reader:
    latest = reader.snapshots()[-1]["snapshot_id"]
    rows = reader.connect().sql("SELECT count(*) FROM lake.sim_obitos").fetchall()

with sus.LakeReader(snapshot_id=latest) as reader:
    ...  # every statement here sees exactly that snapshot
```

`LakeReader(snapshot_id=N)` is enough when one session reads one snapshot. When one
attach serves many snapshots (opening another attach costs a round trip to a
PostgreSQL catalog), pin each query instead: `reader.publications(snapshot_id=N)` and
`reference_join_sql(..., snapshot_id=N)` read the manifest and the vocabulary at `N`,
whatever snapshot the attach is pinned to. The data table is pinned by the query you
write, with the alias before `AT`:

```python
with sus.LakeReader() as reader:
    n = sus.latest_snapshot_id(reader)
    fontes = reader.publications(snapshot_id=n)
    join = sus.reference_join_sql("sim_obitos", "causabas", snapshot_id=n)
    df = reader.connect().sql(
        f"SELECT ref_causabas.capitulo, count(*) AS obitos "
        f"FROM lake.sim_obitos AS d AT (VERSION => {n}) {join} GROUP BY ALL"
    ).pl()
```

```python
import omnisus as sus
import polars as pl

with sus.Lake.local() as lake:
    with lake.transaction() as receipt:
        result = lake.ingest("example", pl.DataFrame({"id": [1]}).lazy())
        assert result.snapshot_id is None
    assert receipt.committed
    print(receipt.snapshot_id, result.rows)
```

The receipt's `snapshot_id` may remain `None` after a successful commit when no new snapshot was created or the lookup was unavailable.
See [Architecture](architecture.md) for rollback and recovery boundaries.

`Lake.publications(run_id=...)` reads the durable source-publication manifest;
each row carries `scope`, the `ScopeKey` the package wrote (`None` for a shape
this version does not write), alongside the raw `scope_json`.
`Lake.attempts(run_id=...)` reads separately recorded known failures.
`Lake.ingest_parquet` appends a staging file directly. `Lake.publish_scope` adds
scope validation, source identity and replay policy to that write.
`Lake.delete_scope(table, scope)` removes one source scope and retires every
publication within it in the same transaction; a yearly scope on a monthly
table covers all its months. `import_ibge_populacao` and `import_cnes_master` do not
take part in this manifest — see their docstrings for how each reconciles.
`import_cnes_master_ftp` records each load as a publication of `cnes_master` (the
competência's national scope, the file and its SHA-256), so `cite` names the full CNES
base; the API rows of `import_cnes_master` have no file to record.

`Lake.optimize(table)` merges adjacent files. `Lake.expire_snapshots` and
`Lake.cleanup_files` take `older_than` as a timezone-aware datetime and default
to `dry_run=True`. Each returns a list of result dictionaries.

::: omnisus.set_lake_dir
::: omnisus.Lake
::: omnisus.LakeReader

## Research citations and joins

`import_research` and `cite` are above. `cite` reads the publication manifest (or
`ibge_population_manifest`) and returns Portuguese text matching the
[reproducibility guide](pesquisa/reprodutibilidade.md). `latest_snapshot_id`
is the newest catalog snapshot. Municipality helpers take the leftmost 6 or 7
digits; they do not pad and they do not rewrite stored columns.

::: omnisus.Citation
::: omnisus.citation_from_publications
::: omnisus.latest_snapshot_id
::: omnisus.municipality_join_key
::: omnisus.municipality_join_key_sql

## Registry

`datasets()` lists every curated FTP dataset; `describe_datasets()` gives the same
datasets as one table, offline, with title, system, coverage and labelled columns.
`products()` covers every importer
family except SIGTAP: the FTP datasets and the three families outside the registry
(`sipni_cobertura_residencia`, `ibge_populacao`, `cnes_master`). It states, per family, the scope fields, accepted
policies, how an interrupted run is reconciled and whether `available()` applies. A
product's `name` is also the relation it writes in the lake. Year rules for IBGE are
`CENSUS_YEARS` and `ESTIMATE_UNAVAILABLE_YEARS`; an estimate is importable only as its
latest edition, so there is no floor year. `latest_estimate_edition()` asks the IBGE
which year that is, before importing.

::: omnisus.Dataset
::: omnisus.resolve
::: omnisus.datasets
::: omnisus.describe_datasets
::: omnisus.products
::: omnisus.Product
::: omnisus.CENSUS_YEARS
::: omnisus.ESTIMATE_UNAVAILABLE_YEARS
::: omnisus.latest_estimate_edition

## Readers outside Python

A program in another language that reads the lake through DuckDB needs what the calls
above return. `contract()` puts them in one JSON document, offline: every product with
its `describe_datasets()` row, its `describe_dataset()` dictionary, the SQL of its
`analytical_projection` for validated sources, the `reference_join_sql` of each field
that declares a vocabulary, and the `municipality_join_key_sql` template.
`omnisus contract` prints the same document as one line of UTF-8 JSON with sorted keys,
so two runs of one version print the same bytes:

```bash
omnisus contract > omnisus-contract.json
```

The document validates against
[contract.schema.json](dicionario/schemas/contract.schema.json). `contract_version`
names its shape; `content_sha256` changes only when the content does. Three things stay
with the reader:

- **Validated sources.** The projection SQL is for a relation whose every source is in
  the dictionary's `analytics.validated_sources`, by scope, release and SHA-256
  ([ADR 0003](decisions/0003-harmonised-categories-only-for-validated-sources.md)).
  Compare them with the publications of the snapshot you read.
- **Types.** The SQL assumes every column in `inputs` is present and no date input
  (`analytics.dates`) is `DATE` in `DESCRIBE`; the other inputs are cast to text, so
  their type does not matter. For any other relation, call `analytical_projection`.
- **Snapshots.** `reference_joins` read the vocabulary at the attach's snapshot. To pin
  it, attach the lake at that snapshot, or put `AT (VERSION => N)` after the join's
  `AS "ref_<field>"`, as `reference_join_sql(..., snapshot_id=N)` does.

### Certifying a scope's origin

Every import records where a scope came from in two tables of the lake, which are part
of the contract: `_omnisus_publications`, one row per publication, and
`_omnisus_sources`, one row per file, linked by `publication_id`. `content.provenance`
lists each table's columns with their type and meaning, how a publication's release
follows from its `source_uri`, and `active_files_sql`: the active publications of a
dataset with their files at a snapshot, the rows `LakeReader.publications(snapshot_id=)`
returns for them. Its parameters are `$1`, the snapshot id, and `$2`, the dataset; it
reads the lake attached as `lake`, e.g. the default local lake with DuckDB's `ducklake`
and `sqlite` extensions loaded:

```sql
ATTACH 'ducklake:sqlite:omnisus-catalog.sqlite' AS lake (READ_ONLY);
-- then run active_files_sql with the parameters [snapshot_id, 'sim_obitos']
```

- **`active`** is true until a later write retires the publication (a `replace` or
  `delete_scope` of its scope). Retired rows stay, so filter on it.
- **`managed`** is true when, at the moment of the publication, the scope held only
  rows written through the manifest. It is not updated later: compare `rows` with the
  table to check the scope today.
- **Older lakes.** A snapshot from before the first import has neither table. A lake
  where no publication recorded a file, or one written before `_omnisus_sources`
  existed, lacks that table: the query fails with a Catalog Error, and each
  publication's one file is the manifest's `source_uri`. A manifest written before
  `source_uri` existed lacks that column until the next import adds it, NULL for the
  older rows; at a snapshot before that import the query fails with a Binder Error.

::: omnisus.contract

## Errors

A `WriterBusyError` means another handle already has the lake open for writing. Inside
`Lake.transaction()`, an exception from the body that the ROLLBACK undid comes out
unchanged and the handle stays usable, so the work can be retried. A
`TransactionStateError` means the state is not known: the transaction could not begin,
or the ROLLBACK failed too (the body's exception is its `__cause__`). Its subclass
`CommitOutcomeUnknown` means the COMMIT raised. Either way the handle is unusable;
inspect the catalog before retrying. The FTP runner wraps transaction state
failures in the top-level `ImportAbortedError` with partial progress.
`CatalogAttachError` means the catalog could not be opened at all: `.stage`
says which statement failed, and for a remote catalog the message never
carries the connection string. Its subclass `StorageMismatchError` means a lake
was opened with a storage other than the one its catalog records: a local lake
copied to another folder, or a target whose `storage=` is not the catalog's, with a
SQLite or a PostgreSQL catalog. `LakeReader`, `Lake.local` and `Lake.cloud` refuse it
instead of reading the recorded storage. `.recorded` and `.requested` name both
storages; the message never carries the connection string.

::: omnisus.ImportAbortedError
::: omnisus.CatalogAttachError
::: omnisus.StorageMismatchError
::: omnisus.WriterBusyError
::: omnisus.CommitOutcomeUnknown
::: omnisus.TransactionStateError
::: omnisus.FtpPathNotFound
::: omnisus.FtpUnavailable
::: omnisus.IbgeUnavailable
