"""tuberculose_colab.ipynb follows tuberculosis through SINAN, SIM and SIH on real files.

The fake server in `tests/support/fake_datasus.py` serves, each under its own server
name, `sinan_tuberculose_br_2020_excerpt`, `sim_rr_2022_mini` (plus `sim_rr_2023_mini`
for multi-year checks) and `sih_rr_2024_01_mini` (`tests/fixtures/FIXTURES.md`). The
IBGE cell runs offline against the committed 2022 census response for Roraima's 15
municipalities (`tests/unit/sources/ibge/fixtures/4714-population-rr.json`), so every
code cell runs end to end in one namespace, without the `!` install line.

`google.colab` is a stand-in module that records the Drive calls, and `sus.set_lake_dir`
records the folder instead of moving the lake from `$OMNISUS_DATA_DIR`.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
import types
import unicodedata
from pathlib import Path

import polars as pl
import pytest
import respx
from tests.support import fake_datasus
from tests.unit.test_fixture_provenance import load_fixture_rows

import omnisus as sus
from omnisus.sources._base import ScopeKey

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks" / "tuberculose_colab.ipynb"
DBC = ROOT / "tests" / "fixtures" / "dbc"
IBGE_FIXTURES = ROOT / "tests" / "unit" / "sources" / "ibge" / "fixtures"
IBGE_BASE = "https://servicodados.ibge.gov.br/api/v3/agregados/4714"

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
SIM_RR_2023 = DBC / "sim_rr_2023_mini.dbc"
DRIVE = "/content/drive"
LAKE_NO_DRIVE = "/content/drive/MyDrive/omnisus"
POPULACAO_RR_2022 = 636_707


def _registros(arquivo: Path) -> int:
    nome = f"dbc/{arquivo.name}"
    return int(next(r for r in load_fixture_rows() if r["file"] == nome)["records"])


def _cells(tipo: str) -> list[str]:
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    return ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == tipo]


def _code() -> list[str]:
    return _cells("code")


def _slug_mkdocs(heading: str) -> str:
    """Anchor slug MkDocs/Python-Markdown builds for a markdown heading."""
    sem_acento = unicodedata.normalize("NFKD", heading).encode("ascii", "ignore").decode("ascii")
    limpo = re.sub(r"[^\w\s-]", "", sem_acento.lower()).strip()
    return re.sub(r"[-\s]+", "-", limpo)


def _servir(
    monkeypatch: pytest.MonkeyPatch,
    *,
    extras_sim: dict[ScopeKey, bytes] | None = None,
) -> list[str]:
    sim_payloads = {ARQUIVOS["sim_obitos"][0]: ARQUIVOS["sim_obitos"][1].read_bytes()}
    if extras_sim:
        sim_payloads.update(extras_sim)
    return fake_datasus.serve_many(
        monkeypatch,
        [
            (
                "sinan_tuberculose",
                {ARQUIVOS["sinan_tuberculose"][0]: ARQUIVOS["sinan_tuberculose"][1].read_bytes()},
                ARQUIVOS["sinan_tuberculose"][2],
            ),
            ("sim_obitos", sim_payloads, ARQUIVOS["sim_obitos"][2]),
            (
                "sih_aih_reduzida",
                {ARQUIVOS["sih_aih_reduzida"][0]: ARQUIVOS["sih_aih_reduzida"][1].read_bytes()},
                ARQUIVOS["sih_aih_reduzida"][2],
            ),
        ],
    )


def _servir_ibge_rr(router: respx.MockRouter) -> dict[str, respx.Route]:
    """Serve the real IBGE 2022 census JSON for Roraima's 15 municipalities."""
    raw_pop = (IBGE_FIXTURES / "4714-population-rr.json").read_bytes()
    body = json.loads(raw_pop.decode("utf-8"))
    routes = {}
    for nome in ("metadados", "periodos"):
        routes[nome] = router.get(f"{IBGE_BASE}/{nome}").respond(
            200, content=(IBGE_FIXTURES / f"4714-{nome}.json").read_bytes()
        )
    routes["localidades"] = router.get(f"{IBGE_BASE}/localidades/N6").respond(
        200, json=[s["localidade"] for s in body[0]["resultados"][0]["series"]]
    )
    routes["population"] = router.get(
        f"{IBGE_BASE}/periodos/2022/variaveis/93", params={"localidades": "N6"}
    ).respond(200, content=raw_pop)
    return routes


def _executar(monkeypatch: pytest.MonkeyPatch, lake: Path, **campos: object) -> tuple[dict, list]:
    """Run every code cell in order; return what they define and the Drive calls."""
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
    for i, cell in enumerate(_code()):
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
    with (
        pytest.MonkeyPatch.context() as monkeypatch,
        respx.mock(assert_all_called=False) as router,
    ):
        fake_datasus.block_ftp_listing(monkeypatch)
        baixados = _servir(monkeypatch)
        _servir_ibge_rr(router)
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


def test_every_link_points_to_a_page_and_anchor_of_the_docs_or_a_file_of_the_repository():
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
            arquivo = (
                pagina.with_suffix(".md")
                if pagina.with_suffix(".md").is_file()
                else pagina / "index.md"
            )
            assert arquivo.is_file(), url
            if site[2]:
                ancora = site[2].lstrip("#")
                titulos = re.findall(r"^#+\s+(.+)$", arquivo.read_text(encoding="utf-8"), re.M)
                assert ancora in {_slug_mkdocs(t) for t in titulos}, url
        else:
            assert repositorio and (ROOT / repositorio[1]).exists(), url


def test_cells_query_the_lake_with_polars_not_sql():
    """As in colab.ipynb: lake tables come back as polars DataFrames, joined in polars."""
    for cell in _code():
        assert ".execute(" not in cell and "SELECT" not in cell, cell


def test_run_all_keeps_google_drive_mounted_until_requested(executado, monkeypatch):
    lake, _, chamadas, _ = executado

    assert chamadas == [("mount", DRIVE), ("lake", LAKE_NO_DRIVE)]
    assert LAKE_NO_DRIVE in (ROOT / "notebooks" / "colab.ipynb").read_text(encoding="utf-8")

    _servir(monkeypatch)
    _, chamadas_desmontar = _executar(monkeypatch, lake, DESMONTAR_DRIVE=True)
    assert chamadas_desmontar == [
        ("mount", DRIVE),
        ("lake", LAKE_NO_DRIVE),
        ("flush_and_unmount",),
    ]


def test_usar_drive_false_skips_google_colab_drive(executado, monkeypatch):
    lake, _, _, _ = executado
    _servir(monkeypatch)

    _, chamadas = _executar(monkeypatch, lake, USAR_DRIVE=False)
    assert chamadas == []


def test_the_tuberculosis_codes_are_the_a15_a19_block_of_the_packaged_cid10(executado):
    _, definidos, _, _ = executado
    cid10 = definidos["cid10"]
    esperados = cid10.filter(
        pl.col("codigo").str.slice(0, 3).is_between(pl.lit("A15"), pl.lit("A19"))
    )

    assert sorted(definidos["codigos_tb"]) == sorted(esperados["codigo"].to_list())
    assert "B90" not in definidos["codigos_tb"]
    assert "B200" not in definidos["codigos_tb"]
    assert set(definidos["lista_tb"]["descricao"]) == set(esperados["descricao"])


def test_researcher_can_add_extra_cids_or_switch_block(executado, monkeypatch):
    lake, _, _, _ = executado
    _servir(monkeypatch)

    # RR 2022 has 18 deaths in A15-A19, 1 in B90* and 1 in B200.
    definidos, _ = _executar(monkeypatch, lake, USAR_DRIVE=False, CIDS_EXTRAS="B90, B20.0")
    assert "B90" in definidos["codigos_tb"]
    assert "B909" in definidos["codigos_tb"]
    assert "B200" in definidos["codigos_tb"]
    assert definidos["obitos_tb"].height == 20

    # Selecting by block code ("A15-A19") matches the same 42 codes as "Tuberculose".
    por_faixa, _ = _executar(monkeypatch, lake, USAR_DRIVE=False, BLOCO_CID10="A15-A19")
    assert len(por_faixa["codigos_tb"]) == 42

    # Leaving BLOCO_CID10 empty lets the researcher inspect any custom list alone.
    so_b200, _ = _executar(monkeypatch, lake, USAR_DRIVE=False, BLOCO_CID10="", CIDS_EXTRAS="B200")
    assert so_b200["codigos_tb"] == ["B200"]
    assert so_b200["obitos_tb"].height == 1


def test_uf_accepts_lowercase_and_spaces_and_rejects_unknown_uf(executado, monkeypatch):
    lake, _, _, _ = executado
    _servir(monkeypatch)

    definidos, _ = _executar(monkeypatch, lake, USAR_DRIVE=False, UF=" rr ")
    assert definidos["UF"] == "RR"
    assert definidos["obitos_tb"].height == 18

    with pytest.raises(ValueError, match="UF"):
        _executar(monkeypatch, lake, USAR_DRIVE=False, UF="XX")


def test_sinan_reads_the_national_file_and_keeps_the_uf_of_residence(executado, monkeypatch):
    lake, definidos, _, _ = executado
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

    # In the 2020 excerpt, SP has 2,769 real notifications; custom SINAN columns work too.
    fake_datasus.serve_many(
        monkeypatch,
        [
            (
                "sinan_tuberculose",
                {ARQUIVOS["sinan_tuberculose"][0]: ARQUIVOS["sinan_tuberculose"][1].read_bytes()},
                "prelim",
            ),
            (
                "sim_obitos",
                {ScopeKey(uf="SP", ano=2022): ARQUIVOS["sim_obitos"][1].read_bytes()},
                "final",
            ),
            (
                "sih_aih_reduzida",
                {ScopeKey(uf="SP", ano=2024, mes=1): ARQUIVOS["sih_aih_reduzida"][1].read_bytes()},
                "final",
            ),
        ],
    )
    sp, _ = _executar(
        monkeypatch,
        lake,
        USAR_DRIVE=False,
        UF="SP",
        COLUNAS_SINAN="tratamento, hiv, nduplic_n",
    )
    assert sp["tb_uf"].height == (notificacoes["sg_uf"] == "35").sum()
    assert sp["tb_uf"].height > 0
    assert set(sp["categorias_sinan"]) == {"tratamento", "hiv", "nduplic_n"}
    assert sp["categorias_sinan"]["hiv"]["SP"].sum() == sp["tb_uf"].height


def test_sim_counts_deaths_whose_underlying_cause_is_tuberculosis(
    executado, monkeypatch, tmp_path
):
    _, definidos, _, _ = executado
    _, arquivo, _ = ARQUIVOS["sim_obitos"]
    obitos = definidos["obitos"]
    tb = obitos.filter(pl.col("causabas").str.slice(0, 3).is_between(pl.lit("A15"), pl.lit("A19")))

    assert obitos.height == _registros(arquivo)
    assert tb.height == 18
    assert definidos["obitos_tb"].height == tb.height
    assert definidos["obitos_por_causa"]["obitos"].sum() == tb.height
    # SIM RR 2022 is a validated source: the harmonised categories are there.
    assert "idade_anos_completos" in obitos.columns
    assert definidos["obitos_por_faixa"].drop("faixa_etaria").sum_horizontal().sum() <= tb.height

    # A scope outside validated_sources falls back cleanly to dictionary-labelled sexo.
    with respx.mock(assert_all_called=False) as router:
        _servir(monkeypatch, extras_sim={ScopeKey(uf="RR", ano=2019): arquivo.read_bytes()})
        _servir_ibge_rr(router)
        with pytest.warns(UserWarning, match="sim_obitos: harmonised categories left out"):
            nao_validado, _ = _executar(
                monkeypatch, tmp_path / "nao_validado", USAR_DRIVE=False, ANOS_SIM="2019"
            )
    assert "idade_status" not in nao_validado["obitos_tb"].columns


def test_sih_counts_aih_whose_main_diagnosis_is_tuberculosis_and_separates_residents(executado):
    _, definidos, _, _ = executado
    _, arquivo, _ = ARQUIVOS["sih_aih_reduzida"]
    aih = definidos["aih"]
    tb = aih.filter(pl.col("diag_princ").str.slice(0, 3).is_between(pl.lit("A15"), pl.lit("A19")))

    assert aih.height == _registros(arquivo)
    assert tb.height == 6
    assert definidos["aih_tb"].height == tb.height
    assert definidos["aih_tb_residentes"].height == tb.height
    resumo = definidos["aih_por_diagnostico"]
    assert resumo["aih"].sum() == tb.height
    assert resumo["aih_com_obito"].sum() == (tb["morte"] == 1).sum()
    assert resumo["valor_total"].sum() == pytest.approx(tb["val_tot"].sum(), abs=0.05)

    markdown = "\n".join(_cells("markdown"))
    assert "diagsec1" in markdown
    assert "munic_res" in markdown
    assert "B200" in markdown


def test_column_explorer_lists_loaded_columns_filters_and_profiles_a_column(
    executado, monkeypatch
):
    lake, definidos, _, _ = executado
    assert "situa_ence" in definidos["colunas_base"]["column"].to_list()
    assert "situa_ence_rotulo" in definidos["detalhe_coluna"].columns
    assert definidos["detalhe_coluna"]["registros"].sum() == definidos["tb_brasil"].height

    _servir(monkeypatch)
    sih_diag, _ = _executar(
        monkeypatch,
        lake,
        USAR_DRIVE=False,
        BASE="sih_aih_reduzida",
        FILTRO_COLUNA="diag",
        COLUNA_DETALHE="diag_princ",
    )
    cols = set(sih_diag["colunas_base"]["column"].to_list())
    assert {"diag_princ", "diagsec1"} <= cols
    assert sih_diag["detalhe_coluna"]["registros"].sum() == definidos["aih"].height


def test_ibge_rate_runs_offline_for_one_and_multiple_years(executado, monkeypatch, capsys):
    lake, definidos, _, _ = executado

    assert definidos["populacao_uf"] == POPULACAO_RR_2022
    assert definidos["fora_da_uf"] == 0
    taxas = definidos["taxas_tb"]
    assert taxas.height == 1
    assert taxas["ano"].to_list() == [2022]
    assert taxas["obitos_residentes"].to_list() == [18]
    assert taxas["obitos_por_100_mil"].item() == pytest.approx(
        100_000 * 18 / POPULACAO_RR_2022, abs=0.01
    )

    # Multiple SIM years compute one annual rate per year and warn when ano != ANO_CENSO.
    _servir(monkeypatch, extras_sim={ScopeKey(uf="RR", ano=2023): SIM_RR_2023.read_bytes()})
    multi, _ = _executar(
        monkeypatch, lake, USAR_DRIVE=False, ANOS_SIM="2022, 2023", MESES_SIH="1-1"
    )
    saida = capsys.readouterr().out
    assert multi["taxas_tb"]["ano"].to_list() == [2022, 2023]
    assert multi["taxas_tb"]["obitos_residentes"].to_list() == [18, 28]
    assert "2023" in saida and "2022" in saida


def test_the_citation_names_each_file_including_ibge_by_its_sha256(executado):
    _, definidos, _, _ = executado

    for _, arquivo, _ in ARQUIVOS.values():
        assert hashlib.sha256(arquivo.read_bytes()).hexdigest() in definidos["citacao"]
    ibge_sha = hashlib.sha256((IBGE_FIXTURES / "4714-population-rr.json").read_bytes()).hexdigest()
    assert ibge_sha in definidos["citacao"]


def test_a_second_run_downloads_nothing_already_in_the_lake(executado, monkeypatch):
    lake, _, _, baixados_antes = executado
    assert len(baixados_antes) == len(ARQUIVOS)
    baixados = _servir(monkeypatch)

    # No respx mock for IBGE: a second run must not touch the IBGE API either.
    with respx.mock(assert_all_called=False) as router:
        definidos, _ = _executar(monkeypatch, lake)
        assert not router.calls

    assert baixados == []
    assert definidos["obitos_tb"].height > 0
