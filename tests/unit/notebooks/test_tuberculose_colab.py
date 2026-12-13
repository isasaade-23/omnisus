"""tuberculose_colab.ipynb follows tuberculosis through SINAN, SIM and SIH on real files.

The fake server in `tests/support/fake_datasus.py` serves, each under its own server
name, `sinan_tuberculose_br_2020_excerpt`, `sim_rr_2022_mini` and
`sih_rr_2024_01_mini` (`tests/fixtures/FIXTURES.md`): the notebook's default cut. The
code cells run in order in one namespace, without the `!` install line, as
`test_explorar_colab.py` runs its notebook. `google.colab` is a stand-in module that
records the Drive calls, and `sus.set_lake_dir` records the folder instead of moving the
lake from `$OMNISUS_DATA_DIR`.

Left out: the cell that imports the IBGE census (`sus.import_ibge_populacao`) reads the
IBGE API, which has no committed response for Roraima; `test_colab_e2e.py` runs the same
import against the live API.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
import types
from pathlib import Path

import polars as pl
import pytest
from tests.support import fake_datasus
from tests.unit.test_fixture_provenance import load_fixture_rows

import omnisus as sus
from omnisus.sources._base import ScopeKey

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks" / "tuberculose_colab.ipynb"
DBC = ROOT / "tests" / "fixtures" / "dbc"
# dataset -> (scope, fixture, server directory), the notebook's default cut.
ARQUIVOS = {
    "sinan_tuberculose": (
        ScopeKey(uf=None, ano=2020),
        DBC / "sinan_tuberculose_br_2020_excerpt.dbc",
        "prelim",
    ),
    "sim_obitos": (ScopeKey(uf="RR", ano=2022), DBC / "sim_rr_2022_mini.dbc", "final"),
    "sih_aih_reduzida": (
        ScopeKey(uf="RR", ano=2024, mes=1),
        DBC / "sih_rr_2024_01_mini.dbc",
        "final",
    ),
}
DRIVE = "/content/drive"
LAKE_NO_DRIVE = "/content/drive/MyDrive/omnisus"


def _registros(arquivo: Path) -> int:
    nome = f"dbc/{arquivo.name}"
    return int(next(r for r in load_fixture_rows() if r["file"] == nome)["records"])


def _cells(tipo: str) -> list[str]:
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    return ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == tipo]


def _code() -> list[str]:
    return _cells("code")


def _servir(monkeypatch) -> list[str]:
    return fake_datasus.serve_many(
        monkeypatch,
        [
            (nome, {escopo: arquivo.read_bytes()}, pasta)
            for nome, (escopo, arquivo, pasta) in ARQUIVOS.items()
        ],
    )


def _executar(monkeypatch, lake: Path, **campos: object) -> tuple[dict, list[tuple]]:
    """Run the code cells but the IBGE one; return what they define and the Drive calls."""
    monkeypatch.setenv("OMNISUS_DATA_DIR", str(lake))
    chamadas: list[tuple] = []
    drive = types.SimpleNamespace(
        mount=lambda pasta: chamadas.append(("mount", pasta)),
        flush_and_unmount=lambda: chamadas.append(("flush_and_unmount",)),
    )
    colab = types.ModuleType("google.colab")
    colab.drive = drive  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "google", types.ModuleType("google"))
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    monkeypatch.setattr(sus, "set_lake_dir", lambda pasta: chamadas.append(("lake", pasta)))

    namespace: dict = {"display": lambda *args, **kwargs: None}
    ibge = [c for c in _code() if "import_ibge_populacao" in c]
    assert len(ibge) == 1
    for i, cell in enumerate(_code()):
        if cell in ibge:
            continue
        linhas = []
        for linha in cell.splitlines():
            if linha.startswith("!"):
                continue
            campo = re.match(r"(\w+) = .+?(  # @param.*)$", linha)
            if campo and campo[1] in campos:
                linha = f"{campo[1]} = {campos.pop(campo[1])!r}{campo[2]}"
            linhas.append(linha)
        codigo = "\n".join(linhas)
        exec(compile(codigo, f"tuberculose_colab.ipynb, cell {i + 1}", "exec"), namespace)
    assert not campos, f"not form fields of the notebook: {campos}"
    return namespace, chamadas


@pytest.fixture(scope="module")
def executado(tmp_path_factory) -> tuple[Path, dict, list[tuple], list[str]]:
    """The lake the notebook fills with its default cut, what it defines, Drive calls, fetches."""
    lake = tmp_path_factory.mktemp("tuberculose_colab")
    with pytest.MonkeyPatch.context() as monkeypatch:
        fake_datasus.block_ftp_listing(monkeypatch)
        baixados = _servir(monkeypatch)
        definidos, chamadas = _executar(monkeypatch, lake)
    return lake, definidos, chamadas, baixados


def test_installs_this_version_from_pypi_with_uv():
    """Colab ships uv and sets UV_SYSTEM_PYTHON, so `uv pip install` reaches the kernel."""
    install = _code()[0]
    assert f'!uv pip install -q "omnisus[colab]=={sus.__version__}"' in install.splitlines()


def test_cells_are_python_that_uses_only_public_names():
    for cell in _code():
        python = "\n".join(line for line in cell.splitlines() if not line.startswith("!"))
        for node in ast.walk(ast.parse(python)):
            if isinstance(node, ast.Attribute) and getattr(node.value, "id", None) == "sus":
                assert node.attr in sus.__all__, node.attr


def test_every_link_points_to_a_page_of_the_docs_or_a_file_of_the_repository():
    text = NOTEBOOK.read_text(encoding="utf-8")
    links = re.findall(r"\]\((https?://[^)]+)\)", text)
    assert links
    for url in links:
        site = re.fullmatch(r"https://raphaelfh\.github\.io/omnisus/([^#]*?)/?(#.*)?", url)
        repositorio = re.fullmatch(
            r"https://github\.com/raphaelfh/omnisus/(?:blob|tree)/main/(.+)", url
        )
        if site:
            pagina = ROOT / "docs" / site[1]
            assert pagina.with_suffix(".md").is_file() or (pagina / "index.md").is_file(), url
        else:
            assert repositorio and (ROOT / repositorio[1]).exists(), url


def test_cells_query_the_lake_with_polars_not_sql():
    """As in colab.ipynb: lake tables come back as polars DataFrames, joined in polars."""
    for cell in _code():
        assert ".execute(" not in cell and "SELECT" not in cell, cell


def test_the_lake_is_on_google_drive_in_the_folder_the_other_colab_notebooks_use(executado):
    _, _, chamadas, _ = executado

    assert chamadas == [("mount", DRIVE), ("lake", LAKE_NO_DRIVE), ("flush_and_unmount",)]
    assert LAKE_NO_DRIVE in (ROOT / "notebooks" / "colab.ipynb").read_text(encoding="utf-8")


def test_the_tuberculosis_codes_are_the_a15_a19_block_of_the_packaged_cid10(executado):
    _, definidos, _, _ = executado
    cid10 = definidos["cid10"]
    esperados = cid10.filter(
        pl.col("codigo").str.slice(0, 3).is_between(pl.lit("A15"), pl.lit("A19"))
    )

    assert sorted(definidos["codigos_tb"]) == sorted(esperados["codigo"].to_list())
    assert "B90" not in definidos["codigos_tb"]
    assert set(definidos["lista_tb"]["descricao"]) == set(esperados["descricao"])


def test_sinan_reads_the_national_file_and_keeps_the_uf_of_residence(executado):
    _, definidos, _, _ = executado
    _, arquivo, _ = ARQUIVOS["sinan_tuberculose"]
    notificacoes = definidos["tb_brasil"]

    assert notificacoes.height == _registros(arquivo)
    assert definidos["por_uf"]["notificacoes"].sum() == notificacoes.height
    assert definidos["sem_uf"] == 0
    # Roraima's IBGE code in the packaged aux_uf.
    assert definidos["tb_uf"].height == (notificacoes["sg_uf"] == "14").sum()
    for coluna, tabela in definidos["categorias_sinan"].items():
        assert tabela["Brasil"].sum() == notificacoes.height, coluna
        assert tabela["RR"].sum() == definidos["tb_uf"].height, coluna
    forma = definidos["categorias_sinan"]["forma"]
    assert {"Pulmonar", "Extrapulmonar"} <= set(forma["forma_rotulo"])


def test_sim_counts_deaths_whose_underlying_cause_is_tuberculosis(executado):
    _, definidos, _, _ = executado
    _, arquivo, _ = ARQUIVOS["sim_obitos"]
    obitos = definidos["obitos"]
    tb = obitos.filter(pl.col("causabas").str.slice(0, 3).is_between(pl.lit("A15"), pl.lit("A19")))

    assert obitos.height == _registros(arquivo)
    assert tb.height > 0
    assert definidos["obitos_tb"].height == tb.height
    assert definidos["obitos_por_causa"]["obitos"].sum() == tb.height
    # SIM RR 2022 is a validated source: the harmonised categories are there.
    assert "idade_anos_completos" in obitos.columns
    assert definidos["obitos_por_faixa"].drop("faixa_etaria").sum_horizontal().sum() <= tb.height


def test_sih_counts_aih_whose_main_diagnosis_is_tuberculosis(executado):
    _, definidos, _, _ = executado
    _, arquivo, _ = ARQUIVOS["sih_aih_reduzida"]
    aih = definidos["aih"]
    tb = aih.filter(pl.col("diag_princ").str.slice(0, 3).is_between(pl.lit("A15"), pl.lit("A19")))

    assert aih.height == _registros(arquivo)
    assert tb.height > 0
    assert definidos["aih_tb"].height == tb.height
    resumo = definidos["aih_por_diagnostico"]
    assert resumo["aih"].sum() == tb.height
    assert resumo["aih_com_obito"].sum() == (tb["morte"] == 1).sum()
    assert resumo["valor_total"].sum() == pytest.approx(tb["val_tot"].sum(), abs=0.05)


def test_the_citation_names_each_file_by_its_sha256(executado):
    _, definidos, _, _ = executado

    for _, arquivo, _ in ARQUIVOS.values():
        assert hashlib.sha256(arquivo.read_bytes()).hexdigest() in definidos["citacao"]


def test_a_second_run_downloads_nothing_already_in_the_lake(executado, monkeypatch):
    lake, _, _, baixados_antes = executado
    assert len(baixados_antes) == len(ARQUIVOS)
    baixados = _servir(monkeypatch)

    definidos, _ = _executar(monkeypatch, lake)

    assert baixados == []
    assert definidos["obitos_tb"].height > 0
