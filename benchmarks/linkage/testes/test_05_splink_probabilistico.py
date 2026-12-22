"""05 com as fixtures: o Splink redesenhado roda em SIM → SINASC, com λ pela cobertura,
controle negativo de +35 e veredito pela régua; o +35 nunca cai num nível intermediário
do nascimento; DOMAT fica fora."""

from datetime import date, timedelta

import duckdb
import polars as pl
import utils_linkage as u

from conftest import etapa, valor

m05 = etapa("05_splink_probabilistico.py")


def test_05_sim_sinasc_tem_passo_controle_e_veredito(apos_05, pastas):
    derivados, _ = pastas
    pares = valor(apos_05, "SIM→SINASC", "splink", "1", "pares")
    controle = valor(apos_05, "SIM→SINASC", "splink", "1", "pares_controle")
    assert pares is not None and int(pares) > 0
    assert controle is not None and int(controle) >= 0
    assert valor(apos_05, "SIM→SINASC", "splink", "total", "veredito") in {
        "viável",
        "com cautela",
        "não viável",
    }
    assert valor(apos_05, "SIM→SINASC", "splink", "total", "cobertura_premissa") == "0.8"
    for fator in ("0.5", "2"):
        assert (
            valor(apos_05, "SIM→SINASC", "splink", "total", f"pares_lambda_x{fator}") is not None
        )
    assert (derivados / "05_pontuados_SIM-SINASC_controle.parquet").exists()


def test_05_todo_par_tem_resultado_ou_motivo(apos_05):
    for par in ("SIH→SIM", "SIM→SINASC", "SINASC→SIH", "DOMAT→SIH"):
        assert apos_05.filter(pl.col("par") == par).height > 0
    assert "fora do Splink" in valor(apos_05, "DOMAT→SIH", "splink", "total", "erro")


def test_05_controle_de_35_dias_cai_em_outro_nivel():
    """Todas as datas de 1920 a 2022: o nascimento + 35 (e o −35 do SIM → SINASC) nunca é
    exato, dia e mês trocados, 1 dígito nem ±1 ano."""
    datas = [
        date(1920, 1, 1) + timedelta(days=i)
        for i in range((date(2022, 12, 31) - date(1920, 1, 1)).days + 1)
    ]
    t = pl.DataFrame({"nasc": datas}).with_columns(
        (pl.col("nasc") + u.delta_controle()).alias("mais"),
        (pl.col("nasc") + u.delta_controle(recua_no_fim_do_ano=True)).alias("sim_sinasc"),
    )
    niveis = ["nasc_l = nasc_r", *m05.niveis_nascimento("nasc_l", "nasc_r").values()]
    con = duckdb.connect()
    con.register("t", t.to_arrow())
    for coluna in ("mais", "sim_sinasc"):
        cond = (
            " OR ".join(f"({n})" for n in niveis)
            .replace("nasc_r", coluna)
            .replace("nasc_l", "nasc")
        )
        assert con.execute(f"SELECT count(*) FROM t WHERE {cond}").fetchone()[0] == 0
    assert t.filter(pl.col("nasc").dt.year() == 2022)[
        "sim_sinasc"
    ].dt.year().unique().to_list() == [2022]


def test_05_controle_de_7_dias_cai_em_1_digito():
    """O motivo do redesenho: com + 7, parte dos nascimentos cai no nível "1 dígito"."""
    t = pl.DataFrame({"nasc": [date(2000, 1, 1), date(2000, 1, 21)]}).with_columns(
        (pl.col("nasc") + pl.duration(days=7)).alias("r")
    )
    con = duckdb.connect()
    con.register("t", t.to_arrow())
    sql = m05.niveis_nascimento("nasc", "r")["1 dígito"]
    assert con.execute(f"SELECT count(*) FROM t WHERE {sql}").fetchone()[0] == 2


def test_05_um_para_um_tira_empates_e_repetidos():
    pontuados = pl.DataFrame(
        {
            "id": [1, 1, 2, 3, 3],
            "uid_b": [10, 11, 12, 13, 14],
            "id_b": [100, 100, 100, 300, 301],  # A=1 tem dois dias da mesma internação
            "prob": [0.95, 0.92, 0.91, 0.97, 0.97],  # A=3 empata entre 300 e 301
        },
        schema_overrides={"id": pl.UInt32, "uid_b": pl.UInt32, "id_b": pl.UInt32},
    )
    pares = u.um_para_um(pontuados, 0.9)
    assert pares.select("id", "id_b").rows() == [(1, 100)]


def test_05_lambda_muda_so_a_priori():
    p = pl.DataFrame({"mw": [0.0, 3.0], "prob": [0.5, 8 / 9]})
    dobro = m05.com_lambda(p, 0.001, 2)
    # chances a priori × ~2: 0,5 vira ~2/3
    assert 0.66 < dobro["prob"][0] < 0.67
