"""03 com as fixtures: o notebook roda duas vezes (+7 e +35), grava as tabelas e repete o
passo 1 SIM → SINASC."""

from conftest import valor


def test_03_roda_o_notebook_e_grava_as_tabelas(apos_03, pastas):
    derivados, resultados = pastas
    assert (resultados / "03_resultado.csv").exists()
    for nome in ("sim_p", "nv_p", "sih_p", "capitulo_cid"):
        assert (derivados / f"03_{nome}.parquet").exists()
    assert set(apos_03["par"]) == {"SIH→SIM", "SIM→SINASC", "SINASC→SIH", "DOMAT→SIH"}
    assert set(apos_03["metodo"]) == {"original", "original_reproduzido"}


def test_03_sim_sinasc_passo_1_igual_a_referencia(apos_03):
    # SIM e SINASC das fixtures são os arquivos do servidor (FIXTURES.md): 117 pares e 0
    # no controle de 7 dias, como em evidence/2026-09-23-colunas-e-linkage.md.
    assert valor(apos_03, "SIM→SINASC", "original", "1", "pares") == "117"
    assert valor(apos_03, "SIM→SINASC", "original", "1", "pares_controle") == "0"


def test_03_mais_35_da_os_mesmos_pares(apos_03):
    assert valor(apos_03, "SIM→SINASC", "original_reproduzido", "1", "pares") == "117"
    assert (
        valor(apos_03, "SIM→SINASC", "original_reproduzido", "total", "pares_iguais_7_e_35")
        == "sim"
    )
    # concordância só nos mantidos, com n/N
    assert "/" in valor(apos_03, "SIM→SINASC", "original_reproduzido", "total", "concordancia_n_N")


def test_03_sem_domat_no_lake_diz_o_motivo(apos_03):
    assert valor(apos_03, "DOMAT→SIH", "original", "total", "erro") is not None
