"""04 com as fixtures: a cascata da régua (1:1 único, +35) repete o original (03) nos IDs e
no controle de cada passo; o 1:1 único é igual ao "combinação única em A e em B"."""

import random

import polars as pl
import utils_linkage as u

from conftest import valor


def test_04_repete_os_passos_do_03_com_35(apos_03, apos_04):
    chave = ["par", "passo", "metrica", "valor"]
    passos_03 = (
        apos_03.filter((pl.col("passo") != "total") & (pl.col("metodo") == "original_reproduzido"))
        .select(chave)
        .sort(chave)
    )
    passos_04 = apos_04.filter(pl.col("passo") != "total").select(chave).sort(chave)
    pares_03 = set(passos_03["par"])
    assert pares_03, "o 03 não gravou passos"
    assert passos_04.filter(pl.col("par").is_in(pares_03)).equals(passos_03)


def test_04_ids_iguais_ao_03(apos_04, pastas):
    derivados, resultados = pastas
    assert valor(apos_04, "SIM→SINASC", "cascata", "1", "pares") == "117"
    assert valor(apos_04, "SIM→SINASC", "cascata", "total", "ids_iguais_03") == "sim"
    assert valor(apos_04, "SIM→SINASC", "cascata", "total", "controle_igual_03") == "sim"
    assert valor(apos_04, "SIM→SINASC", "cascata", "total", "veredito") in {
        "viável",
        "com cautela",
        "não viável",
    }
    assert (resultados / "04_resumo.csv").exists()
    assert (derivados / "04_pares_SIM-SINASC.parquet").exists()


def ligar_antigo(a, b, chaves):
    """O `ligar` do linkage.py (seção 4)."""
    a_unicos = a.drop_nulls(chaves).filter(pl.len().over(chaves) == 1)
    b_unicos = b.drop_nulls(chaves).filter(pl.len().over(chaves) == 1)
    return a_unicos.select("id", *chaves).join(
        b_unicos.select(pl.col("id").alias("id_b"), *chaves), on=chaves
    )


def test_04_gemeos_ficam_n_para_1_e_o_resto_sai():
    """Internação 1: dois partos únicos (saem). Internação 2: dois partos gemelares (ficam)."""
    a = pl.DataFrame(
        {
            "id": [1, 2, 3, 4],
            "k": [1, 2, 3, 4],
            "gemelar": [False, False, True, True],
            "mun": ["x", "x", "y", "y"],
        }
    )
    b = pl.DataFrame({"id": [1, 1, 2, 2], "k": [1, 2, 3, 4]})
    assert u.ligar(a, b, ["k"]).sort("id").rows() == [(3, 2), (4, 2)]


def test_04_um_para_um_unico_igual_ao_do_notebook():
    rnd = random.Random(7)
    for _ in range(20):
        a = pl.DataFrame(
            {
                "id": range(300),
                "k": [rnd.randrange(150) for _ in range(300)],
                "j": [rnd.choice([1, 2, None]) for _ in range(300)],
            }
        )
        b = pl.DataFrame(
            {
                "id": range(400),
                "k": [rnd.randrange(150) for _ in range(400)],
                "j": [rnd.choice([1, 2]) for _ in range(400)],
            }
        )
        a, b = (t.with_columns(pl.col("id").cast(pl.UInt32)) for t in (a, b))
        novo = u.ligar(a, b, ["k", "j"]).sort("id")
        antigo = ligar_antigo(a, b, ["k", "j"]).select("id", "id_b").sort("id")
        assert novo.equals(antigo)
