"""`sus.contract()` and `omnisus contract`: the library's public outputs as one JSON (#250).

A consumer outside Python reads the lake through DuckDB and needs what today exists only
as Python calls. The export is composed of those calls, so every value here is compared
with the public function that produced it, on the packaged dictionaries. The projection
SQL is also compared with ``analytical_projection`` on the schema a real DATASUS file
gets in a lake (one committed fixture per dataset with analytical rules).
"""

from __future__ import annotations

import hashlib
import json
import warnings
from pathlib import Path

import duckdb
import jsonschema
import pytest
from typer.testing import CliRunner

import omnisus as sus
from omnisus.cli.main import app
from omnisus.metadata import canonical_json
from omnisus.sources._base import ScopeKey
from tests.support.lake_rows import load_fixture

ROOT = Path(__file__).resolve().parents[2]
FTP_SIM_RR_2023 = "ftp://ftp.datasus.gov.br/dissemin/publicos/SIM/CID10/DORES/DORR2023.dbc"
SHA256_SIM_RR_2023 = "15b5203507161b7c35f9c69a52c955bdac133629549099b85a88e03a9a45baf0"
SCHEMA = ROOT / "docs/dicionario/schemas/contract.schema.json"

# One committed fixture (tests/fixtures/FIXTURES.md) per dataset with analytical rules.
FIXTURES = {
    "sinan_chagas": ("sinan_chagas_br_2023", ScopeKey(None, 2023)),
    "sinan_hanseniase": ("sinan_hanseniase_br_2026", ScopeKey(None, 2026)),
    "sinan_tuberculose": ("sinan_tuberculose_br_2020_excerpt", ScopeKey(None, 2020)),
    "sinan_dengue": ("sinan_dengue_br_2017_excerpt", ScopeKey(None, 2017)),
    "sim_obitos": ("sim_rr_2023_mini", ScopeKey("RR", 2023)),
    "sinasc_nascidos_vivos": ("sinasc_rr_2022_mini", ScopeKey("RR", 2022)),
    "sih_aih_reduzida": ("sih_rr_2024_01_mini", ScopeKey("RR", 2024, 1)),
    "sia_bpa_individualizado": ("sia_bi_rr_2022_01_mini", ScopeKey("RR", 2022, 1)),
    "sia_psicossocial": ("sia_ps_rr_2024_01_mini", ScopeKey("RR", 2024, 1)),
    "sia_atencao_domiciliar": ("sia_sad_ma_2018_10_mini", ScopeKey("MA", 2018, 10)),
}


@pytest.fixture(scope="module")
def exported() -> dict:
    return sus.contract()


def _products(exported: dict) -> dict[str, dict]:
    return {product["name"]: product for product in exported["content"]["products"]}


def test_the_export_is_json_and_two_exports_are_byte_identical(exported) -> None:
    assert json.loads(json.dumps(exported, allow_nan=False)) == exported
    assert canonical_json(sus.contract()) == canonical_json(exported)


def test_the_header_names_the_versions_and_hashes_the_content(exported) -> None:
    assert exported["contract_version"] == "1.0.0"
    assert exported["omnisus_version"] == sus.__version__
    digest = hashlib.sha256(canonical_json(exported["content"])).hexdigest()
    assert exported["content_sha256"] == digest


def test_the_export_validates_against_its_committed_schema(exported) -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(exported)


def test_products_are_the_public_products_with_their_dictionaries(exported) -> None:
    rows = {row["name"]: row for row in sus.describe_datasets().to_dicts()}
    products = exported["content"]["products"]

    assert [p["name"] for p in products] == [p.name for p in sus.products()]
    for product, expected in zip(products, sus.products(), strict=True):
        assert product["scope_fields"] == list(expected.scope_fields)
        assert product["policies"] == list(expected.policies)
        assert product["reconcile_by"] == expected.reconcile_by
        assert product["inventory"] == expected.inventory
        assert product["summary"] == rows.get(product["name"])
    by_name = _products(exported)
    for name in [d.name for d in sus.datasets()] + [
        "sipni_cobertura_residencia",
        "ibge_populacao",
    ]:
        assert by_name[name]["dictionary"] == sus.describe_dataset(name), name
    # CNES master has no packaged dictionary: describe_dataset raises, the export says null.
    with pytest.raises(FileNotFoundError):
        sus.describe_dataset("cnes_master")
    assert by_name["cnes_master"]["dictionary"] is None


def test_reference_joins_are_reference_join_sql_for_every_declaring_field(exported) -> None:
    for name, product in _products(exported).items():
        dictionary = product["dictionary"]
        declaring = (
            []
            if dictionary is None
            else [
                field["name"]
                for field in dictionary["schema"]["fields"]
                if len(field.get("foreignKeys", [])) == 1
            ]
        )
        assert list(product["reference_joins"]) == declaring, name
        for field, sql in product["reference_joins"].items():
            assert sql == sus.reference_join_sql(name, field), (name, field)
    assert _products(exported)["sim_obitos"]["reference_joins"]["causabas"] == (
        'LEFT JOIN "lake"."aux_cid10" AS "ref_causabas" ON d."causabas" = "ref_causabas"."codigo"'
    )


def test_the_municipality_key_template_is_municipality_join_key_sql(exported) -> None:
    templates = exported["content"]["municipality_join_key_sql"]
    assert sorted(templates) == ["6", "7"]
    for digits, template in templates.items():
        for column in ("codmunres", "codigo_ibge", 'a"b'):
            quoted = column.replace('"', '""')
            assert template.replace("{column}", quoted) == sus.municipality_join_key_sql(
                column, digits=int(digits)
            )


def test_only_datasets_with_analytical_rules_export_a_projection(exported) -> None:
    with_rules = set()
    for name, product in _products(exported).items():
        dictionary = product["dictionary"]
        if dictionary is not None and dictionary["analytics"]:
            with_rules.add(name)
            assert product["analytical_projection"] is not None, name
        else:
            assert product["analytical_projection"] is None, name
    assert with_rules == set(FIXTURES)


@pytest.mark.parametrize("dataset", sorted(FIXTURES))
def test_projection_is_analytical_projection_on_a_real_lake_schema(
    exported, dataset, tmp_path
) -> None:
    """The export's SQL is the function's on the schema a real file gets in a lake.

    The export assumes every input column is present and no date input is ``DATE``; the
    real files agree. Their other inputs are VARCHAR or BIGINT (SINAN ``nu_idade_n``,
    SIH ``idade``), and the SQL is the same: it casts them to text. The contexts are
    another validated source than the export's: the SQL depends on whether every
    source is validated, not on which one.
    """
    fixture, scope = FIXTURES[dataset]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        load_fixture(dataset, fixture, scope, tmp_path)
    with sus.LakeReader(f"ducklake:{tmp_path}/lake.ducklake") as reader:
        described = reader.connect().execute(f"DESCRIBE lake.{dataset}").fetchall()
    schema = {row[0]: row[1] for row in described}
    exported_projection = _products(exported)[dataset]["analytical_projection"]
    rules = sus.describe_dataset(dataset)["analytics"]
    assert set(exported_projection["inputs"]) <= set(schema)
    assert all(schema[name] != "DATE" for name in rules.get("dates", []))

    last = rules["validated_sources"][-1]
    context = sus.SourceContext(
        ScopeKey(last.get("uf"), last["ano"], last.get("mes")),
        last["release"],
        last["source_sha256"],
    )
    projection = sus.analytical_projection(dataset, observed_schema=schema, scopes=[context])

    assert exported_projection == {
        "inputs": exported_projection["inputs"],
        "rule_version": projection.rule_version,
        "metadata_hash": projection.metadata_hash,
        "columns": [
            {"name": c.name, "sql_type": c.sql_type, "expression": c.expression}
            for c in projection.columns
        ],
        "unavailable": [{"field": u.field, "reason": u.reason} for u in projection.unavailable],
    }


def _attach(lake_dir: Path) -> duckdb.DuckDBPyConnection:
    """The lake in ``lake_dir`` through plain DuckDB, as a reader outside Python attaches it."""
    con = duckdb.connect()
    con.execute("INSTALL ducklake; LOAD ducklake; INSTALL sqlite; LOAD sqlite")
    con.execute(f"ATTACH 'ducklake:sqlite:{lake_dir}/lake-catalog.sqlite' AS lake (READ_ONLY)")
    return con


def _files(publications: list[dict], dataset: str) -> list[tuple]:
    """``publications()`` flattened to one row per file, in the example query's columns."""
    head = ["publication_id", "dataset", "scope_json", "source_sha256", "parser_version"]
    head += ["run_id", "batch_id", "published_at", "rows", "managed"]
    file = ["ordinal", "source_uri", "source_sha256", "source_bytes", "source_modified"]
    rows = []
    for p in publications:
        if p["dataset"] != dataset or not p["active"]:
            continue
        for f in p["sources"] or [dict.fromkeys(file)]:
            rows.append(tuple(p[k] for k in head) + tuple(f[k] for k in file))
    return rows


def test_the_provenance_tables_have_the_declared_columns(exported, tmp_path) -> None:
    """A real import's two tables, read by plain DuckDB, have the contract's columns."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        load_fixture("sim_obitos", "sim_rr_2023_mini", ScopeKey("RR", 2023), tmp_path)
    provenance = exported["content"]["provenance"]
    con = _attach(tmp_path)
    for part in ("publications", "sources"):
        relation = provenance[part]["relation"]
        described = con.execute(f"DESCRIBE lake.{relation}").fetchall()
        declared = [(c["name"], c["sql_type"]) for c in provenance[part]["columns"]]
        assert [(row[0], row[1]) for row in described] == declared, relation
    assert provenance["key"] == "publication_id"


def test_the_example_query_returns_what_publications_returns(exported, tmp_path) -> None:
    """The contract's SQL, run by plain DuckDB on a lake of real files, gives the active
    publications of a dataset with their files, as ``publications(snapshot_id=)`` does.

    SIM RR 2023 is published, then ``_omnisus_sources`` is dropped (a lake from before
    that table), then SINASC RR 2022 is published and the table comes back without the
    SIM file: the query falls back to the manifest's ``source_uri`` for it.
    """
    sql = exported["content"]["provenance"]["active_files_sql"]
    target = f"ducklake:{tmp_path}/lake.ducklake"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        load_fixture("sim_obitos", "sim_rr_2023_mini", ScopeKey("RR", 2023), tmp_path)
        with sus.Lake.local(target) as lake:
            first = sus.latest_snapshot_id(lake)
            lake.connect().execute("DROP TABLE lake._omnisus_sources")
            dropped = sus.latest_snapshot_id(lake)
        load_fixture(
            "sinasc_nascidos_vivos", "sinasc_rr_2022_mini", ScopeKey("RR", 2022), tmp_path
        )
    with sus.LakeReader(target) as reader:
        last = sus.latest_snapshot_id(reader)
        expected = {s: reader.publications(snapshot_id=s) for s in (first, last)}

    con = _attach(tmp_path)
    for snapshot, publications in expected.items():
        for dataset in ("sim_obitos", "sinasc_nascidos_vivos"):
            got = con.execute(sql, [snapshot, dataset]).fetchall()
            assert got == _files(publications, dataset), (snapshot, dataset)
    (sim,) = con.execute(sql, [last, "sim_obitos"]).fetchall()
    assert sim[11:13] == (FTP_SIM_RR_2023, SHA256_SIM_RR_2023)  # tests/fixtures/FIXTURES.md
    # At a snapshot without _omnisus_sources the query fails, as the contract says.
    with pytest.raises(duckdb.CatalogException, match="_omnisus_sources"):
        con.execute(sql, [dropped, "sim_obitos"])


def test_a_manifest_without_source_uri_is_what_the_contract_says(exported, tmp_path) -> None:
    """A manifest from before ``source_uri`` (simulated by dropping the column after a
    real import): at that snapshot the example query fails and ``publications()`` has
    no release. The next import adds the column back, NULL for the older row, whose
    file then comes from ``_omnisus_sources`` alone, and the query agrees with
    ``publications()`` again.
    """
    sql = exported["content"]["provenance"]["active_files_sql"]
    target = f"ducklake:{tmp_path}/lake.ducklake"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        load_fixture("sim_obitos", "sim_rr_2023_mini", ScopeKey("RR", 2023), tmp_path)
        with sus.Lake.local(target) as lake:
            lake.connect().execute("ALTER TABLE lake._omnisus_publications DROP COLUMN source_uri")
            old = sus.latest_snapshot_id(lake)
        load_fixture(
            "sinasc_nascidos_vivos", "sinasc_rr_2022_mini", ScopeKey("RR", 2022), tmp_path
        )
    with sus.LakeReader(target) as reader:
        last = sus.latest_snapshot_id(reader)
        (before,) = reader.publications(snapshot_id=old)
        after = reader.publications(snapshot_id=last)

    assert "source_uri" not in before
    assert before["release"] is None
    assert [f["source_uri"] for f in before["sources"]] == [FTP_SIM_RR_2023]
    con = _attach(tmp_path)
    with pytest.raises(duckdb.BinderException, match="source_uri"):
        con.execute(sql, [old, "sim_obitos"])
    (sim,) = con.execute(sql, [last, "sim_obitos"]).fetchall()
    assert sim[11:13] == (FTP_SIM_RR_2023, SHA256_SIM_RR_2023)
    assert [p["release"] for p in after if p["dataset"] == "sim_obitos"] == [None]
    for dataset in ("sim_obitos", "sinasc_nascidos_vivos"):
        assert con.execute(sql, [last, dataset]).fetchall() == _files(after, dataset)


def test_the_cli_prints_the_same_bytes(exported) -> None:
    result = CliRunner().invoke(app, ["contract"])
    assert result.exit_code == 0, result.output
    assert result.stdout_bytes == canonical_json(exported) + b"\n"
