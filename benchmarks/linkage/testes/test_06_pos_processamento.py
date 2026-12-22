"""06 com as fixtures: só roda se a zona 0,5–0,9 tiver pares; quando roda, dois passos
(Splink + zona cinzenta com regra), controle e amostra para revisão."""

import polars as pl

from conftest import valor


def test_06_sim_sinasc_roda_ou_registra_zona_vazia(apos_05, apos_06, pastas):
    _, resultados = pastas
    situacao = valor(apos_06, "SIM→SINASC", "pos_processado", "total", "situacao")
    assert situacao in {"rodou", "zona vazia"}
    if situacao == "zona vazia":
        assert valor(apos_06, "SIM→SINASC", "pos_processado", "1", "pares") is None
        return
    for passo in ("1", "2"):
        assert valor(apos_06, "SIM→SINASC", "pos_processado", passo, "pares") is not None
        assert valor(apos_06, "SIM→SINASC", "pos_processado", passo, "pares_controle") is not None
    assert valor(apos_06, "SIM→SINASC", "pos_processado", "1", "pares") == valor(
        apos_05, "SIM→SINASC", "splink", "1", "pares"
    )
    assert valor(apos_06, "SIM→SINASC", "pos_processado", "total", "veredito") in {
        "viável",
        "com cautela",
        "não viável",
    }
    amostra = pl.read_csv(resultados / "06_amostra_revisao_SIM-SINASC.csv", infer_schema=False)
    assert {"grupo", "prob", "revisao", "comentario"} <= set(amostra.columns)
    assert 0 < amostra.height <= 50


def test_06_domat_fica_fora(apos_06):
    assert "fora" in valor(apos_06, "DOMAT→SIH", "pos_processado", "total", "erro")
