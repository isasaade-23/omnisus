# Distribute SI-PNI coverage over HTTPS

The pilot covers [vaccination coverage by residence](../sources/sipni_cobertura_residencia.md).
Readers need only a trusted manifest URL and omnisus. The publisher maintains
a lake and serves static files. There is no default public endpoint.

## Build a release

Give the publisher its own local lake. Only the SI-PNI importer should write
the table. The exporter checks the active publications, source, columns, years
and counts. It cannot detect arbitrary SQL edits that preserve these checks.

```bash
omnisus export-sipni releases --target ducklake:./coverage.ducklake --refresh
```

Run the same command from a scheduler with stable absolute paths and one writer.
The last output line is the path to the manifest. Each refresh downloads the
whole source, compares its SHA-256 and parser version and replaces the annual
scopes together when either changes. A missing year stops the refresh before
writing. An unchanged source reuses the publications. A refresh commits the
lake before exporting. If export fails, retry without `--refresh`.

To export an existing lake, omit `--refresh`. Add `--snapshot-id` to select a
retained snapshot. The exporter pins the snapshot, reads through DuckLake and
writes one Zstandard Parquet per year ordered by UF, municipality and vaccine.
A direct scan of the lake storage would bypass the catalog and its deletions.

The output directory name is the SHA-256 of the exact `manifest.json` bytes.
Format 1 records the dataset, snapshot, dictionary version at export, citation
and annual files. Each file records its year, relative path, row and byte counts,
SHA-256, source URI and original SHA-256, publication and run IDs, parser
version and publication time. Identical output reuses the existing directory.
Different snapshots or exporter versions can produce different releases.

## Serve a version

Keep the lake and staging area private. Upload only the completed version
directory to a static HTTPS host. Preserve the directory name. Upload annual
files first and the manifest last. Serve the original bytes with HEAD and
byte ranges enabled. Verify a range request returns HTTP 206 and check a full
download against the manifest before sharing its URL. Retain previous versions.
Avoid overwrites and redirects. Publish the pinned URL through a trusted channel.
The hash identifies the release and does not authenticate its publisher.

## Read and cite

Set `SIPNI_MANIFEST_URL` to the shared HTTPS URL ending in
`/<64 lowercase hex digits>/manifest.json`. Credentials and query strings are
unsupported. Plain HTTP is reserved for loopback previews.

```python
import os
from pathlib import Path
from omnisus.distribution import fetch_manifest, read_sipni

url = os.environ["SIPNI_MANIFEST_URL"]
print(fetch_manifest(url)["citation"])
sp = read_sipni(url, years=[2024], ufs=["SP"])
verified = read_sipni(url, years=[2024], ufs=["SP"], cache=Path("cache"))
```

Both calls fetch and check the manifest. Keep its URL with the citation
and record the selected years and UFs. The first call uses DuckDB HTTP ranges
and needs access to the DuckDB extension repository on first use. It checks
returned years but cannot verify the full Parquet digest from selected bytes.
The second downloads each selected year in full and checks its size and
SHA-256 before querying. Subsequent calls recheck cached files. The manifest
still requires network access. For offline work, keep the release locally
or use a local lake.
