"""07 com as fixtures: uma linha por par e método (original reproduzido, Splink,
pós-processado), a checagem 03 = 04 e a sobreposição com a cascata."""

import polars as pl

from conftest import etapa, valor


def test_07_compara_os_tres_metodos(apos_06, pastas):
    derivados, resultados = pastas
    longo = etapa("07_comparacao_metodos.py").main(derivados, resultados)
    largo = pl.read_csv(resultados / "07_comparacao_metodos.csv", infer_schema=False)
    sim_nv = largo.filter(pl.col("par") == "SIM→SINASC")
    assert set(sim_nv["metodo"]) == {"original_reproduzido", "splink", "pos_processado"}
    original = sim_nv.filter(pl.col("metodo") == "original_reproduzido")
    assert original["ids_iguais_03"].item() == "sim"
    assert original["fonte_linha"].item().startswith("03")
    assert "/" in original["concordancia_n_N"].item()
    assert valor(longo, "SIM→SINASC", "splink", "total", "pares_em_comum_com_cascata") is not None
