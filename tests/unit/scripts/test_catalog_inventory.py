"""Real FTP listings recorded in tests/fixtures/FIXTURES.md."""

from collections import Counter
from hashlib import sha256

from omnisus.sources import sipni
from omnisus.sources.datasus_ftp import inventory
from omnisus.sources.datasus_ftp.datasets import REGISTRY
from tests.support.listings import serve_listings
from tests.unit.sources.sipni.test_sipni import EXCERPT


def test_catalog_counts_parts_once_and_reads_each_directory_once(monkeypatch):
    from scripts.catalog_inventory import collect

    bi = REGISTRY["sia_bpa_individualizado"]
    pa = REGISTRY["sia_producao_ambulatorial"]
    serve_listings(
        monkeypatch,
        {
            bi.ftp_dir: "siasus_200801_dados",
            sipni.DIRECTORY: "dados_abertos_sipnibd",
        },
    )
    calls = Counter()
    original = inventory._blocking_list

    def counted(path, timeout):
        calls[path] += 1
        return original(path, timeout)

    monkeypatch.setattr(inventory, "_blocking_list", counted)

    async def fetch(entry):
        assert entry.name == sipni.FILE
        return EXCERPT.read_bytes()

    monkeypatch.setattr("scripts.catalog_inventory.fetch_dbc_bytes", fetch)
    data = collect([bi, pa])
    assert calls == {bi.ftp_dir: 1, sipni.DIRECTORY: 1}
    # BISP2401.dbc is superseded by the two numbered parts.
    assert [2024, 1, "SP", 222175216 + 121255259] in data["scopes"][bi.name]
    assert [2024, 1, "SP", 138597279 + 161406512 + 63873983] in data["scopes"][pa.name]
    assert data["sipni_bytes"] == 5090134
    assert set(data["sources"]) == set(calls)
    assert all(len(digest) == 64 for digest in data["sources"].values())
    assert data["sipni_sha256"] == sha256(EXCERPT.read_bytes()).hexdigest()
    assert [2024, 0, "SP", 44] in data["sipni_rows"]
    assert [2015, 0, "PA", 14] in data["sipni_rows"]
    assert sum(row[3] for row in data["sipni_rows"]) == 855
