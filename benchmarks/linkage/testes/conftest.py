"""Fixtures dos testes rápidos do benchmark: um lake com as fixtures do repo, e as etapas
encadeadas (03 → 04 → 05 → 06) rodadas uma vez por sessão.

Lake de teste: SIM e SINASC RR 2022 completos (mesmo SHA do servidor, FIXTURES.md), o
BPA-I RR 2022-01 e o RD `sih_rd_rr_2007_12_mini` servido como RR 2022-12 (o repo não tem
RD de 2022). Com ele
os pares com SIH rodam, mas os números de SIH não significam nada; SIM → SINASC sim.

Rodar (venv do benchmark, na pasta acima desta; no Windows, --basetemp com um caminho curto):
    python -B -m pytest <pasta dos scripts>/testes -p no:cacheprovider
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
NOTEBOOKS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(NOTEBOOKS))

import utils_linkage as u  # noqa: E402

sys.path.insert(0, str(u.REPO))  # tests.support do omnisus (só leitura)


def etapa(nome: str):
    """Importa um script NN_*.py da pasta notebooks (o nome começa com dígito)."""
    spec = importlib.util.spec_from_file_location(f"etapa_{nome[:2]}", NOTEBOOKS / nome)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="session")
def lake_fixtures(tmp_path_factory) -> str:
    from tests.support.lake_rows import load_fixture

    from omnisus.sources._base import ScopeKey

    pasta = tmp_path_factory.mktemp("lake")
    load_fixture("sim_obitos", "sim_rr_2022_mini", ScopeKey(uf="RR", ano=2022, mes=None), pasta)
    load_fixture(
        "sinasc_nascidos_vivos",
        "sinasc_rr_2022_mini",
        ScopeKey(uf="RR", ano=2022, mes=None),
        pasta,
    )
    load_fixture(
        "sih_aih_reduzida", "sih_rd_rr_2007_12_mini", ScopeKey(uf="RR", ano=2022, mes=12), pasta
    )
    # A seção 4.8 do notebook quebra sem nenhuma base do SIA: o BPA-I RR 2022-01 das fixtures.
    load_fixture(
        "sia_bpa_individualizado",
        "sia_bi_rr_2022_01_mini",
        ScopeKey(uf="RR", ano=2022, mes=1),
        pasta,
    )
    return f"ducklake:{pasta}/lake.ducklake"


@pytest.fixture(scope="session")
def pastas(tmp_path_factory) -> tuple[Path, Path]:
    return tmp_path_factory.mktemp("derivados"), tmp_path_factory.mktemp("resultados")


@pytest.fixture(scope="session")
def apos_03(lake_fixtures, pastas):
    import polars as pl

    derivados, resultados = pastas
    # O RD de fixture é de 2007: nenhum parto de 2022 cai numa internação, e a célula de
    # validação SINASC → SIH do notebook quebra com zero pares (média de série vazia).
    # Só no teste, essa célula é trocada por um resumo que diz isso; e as células que quebram
    # por faltar base no lake de teste (SIA, SINAN, subconjuntos do SIM) são puladas.
    sem_pares = {
        "detalhe_nv_sih": pl.DataFrame(),
        "validacao_nv_sih": pl.DataFrame(),
        "resumo_nv_sih": {"linkage": "SINASC → SIH", "veredito": "sem pares nas fixtures"},
    }
    return etapa("03_linkage_original.py").main(
        lake_fixtures, derivados, resultados, sem_pares, tolerante=True
    )


@pytest.fixture(scope="session")
def apos_04(apos_03, pastas):
    return etapa("04_cascata_todas_bases.py").main(*pastas)


@pytest.fixture(scope="session")
def apos_05(apos_04, pastas, lake_fixtures):
    return etapa("05_splink_probabilistico.py").main(*pastas, lake_fixtures)


@pytest.fixture(scope="session")
def apos_06(apos_05, pastas):
    return etapa("06_pos_processamento.py").main(*pastas)


def valor(tabela, par, metodo, passo, metrica) -> str | None:
    import polars as pl

    achado = tabela.filter(
        (pl.col("par") == par)
        & (pl.col("metodo") == metodo)
        & (pl.col("passo") == passo)
        & (pl.col("metrica") == metrica)
    )
    return achado["valor"].item() if achado.height else None
