"""10 e 11 com dados sintéticos: cada hipótese liga o caso que deve ligar, e só ele."""

from datetime import date, timedelta

import polars as pl
import utils_linkage as u
import utils_melhoria as m

from conftest import etapa

D = date(2022, 6, 10)
MAE = date(1995, 3, 4)
AIH = {"sexo": "F", "mun": "140010", "estab": "H1", "mun_evento": "140010", "morte": 0, "cid": "O809",
       "proc": "0310010039", "idade": 27, "competencia": 2022, "capitulo": 15}  # fmt: skip
PARTO = {
    "estab": "H1",
    "gemelar": False,
    "mun": "140010",
    "mun_evento": "140010",
    "idade": 27,
    "parto": "Vaginal",
}


def tabela(linhas: list[dict], padrao: dict) -> pl.DataFrame:
    return pl.DataFrame(
        [{"id": i, **padrao, **x} for i, x in enumerate(linhas)], infer_schema_length=None
    ).with_columns(pl.col("id").cast(pl.UInt32), pl.col("nasc").cast(pl.Date))


def aih(inter: date, saida: date, nasc=MAE, **resto) -> dict:
    return {"nasc": nasc, "inter": inter, "data_evento": saida, **resto}


def dias(n: int) -> date:
    return D + timedelta(days=n)


def ligados(passo: m.Passo, a: pl.DataFrame) -> list[tuple]:
    return m.ligar_passo(a, passo).sort("id").rows()


def passos_10(sih):
    return {p.nome.split(" ")[0]: p for p in etapa("10_melhoria_sinasc_sih.py").hipoteses(sih)}


def test_10_sih_2023_so_no_passo_a():
    a = tabela([{"nasc": MAE, "data_evento": D}], PARTO)
    p = passos_10(tabela([aih(D, dias(2), competencia=2023)], AIH))
    assert ligados(p["a"], a) == [(0, 0)]
    assert ligados(p["b7"], a) == []


def test_10_janela_de_1_e_de_7_dias():
    a = tabela(
        [{"nasc": MAE, "data_evento": D}, {"nasc": date(1990, 1, 1), "data_evento": D}], PARTO
    )
    b = tabela([aih(dias(1), dias(3)), aih(dias(-9), dias(-7), nasc=date(1990, 1, 1))], AIH)
    p = passos_10(b)
    assert ligados(p["b1"], a) == [(0, 0)]
    assert ligados(p["b7"], a) == [(0, 0), (1, 1)]


def test_10_procedimento_de_parto_desfaz_o_empate():
    a = tabela([{"nasc": MAE, "data_evento": D}], PARTO)
    b = tabela([aih(dias(-3), D, proc="0303100044"), aih(D, dias(2))], AIH)
    p = passos_10(b)
    assert ligados(p["b1"], a) == []  # empate
    assert ligados(p["c"], a) == [(0, 1)]


def test_10_idade_so_para_quem_nao_tem_nascimento():
    a = tabela(
        [
            {"nasc": None, "data_evento": D},
            {"nasc": date(1994, 1, 1), "data_evento": D, "estab": "H2"},
        ],
        PARTO,
    )
    b = tabela([aih(D, dias(2)), aih(D, dias(2), estab="H2")], AIH)
    d = passos_10(b)["d"]
    assert ligados(d, a) == [(0, 0)]
    assert ligados(d, d.desloca(a)) == []  # controle: idade + 2


def test_10_outro_cnes_no_mesmo_municipio():
    a = tabela(
        [
            {"nasc": MAE, "data_evento": D, "estab": None},
            {"nasc": date(1990, 1, 1), "data_evento": D},
        ],
        PARTO,
    )
    b = tabela([aih(D, dias(2)), aih(D, dias(2), nasc=date(1990, 1, 1))], AIH)
    assert ligados(passos_10(b)["e"], a) == [(0, 0)]  # o 2º é do mesmo CNES


def test_11_sih_2023_e_42_dias_apos_a_alta():
    etapa_11 = etapa("11_melhoria_domat_sih.py")
    a = tabela(
        [
            {"nasc": date(1980 + i, 1, 1), "data_evento": D, "estab": "H1", "mun": "140010"}
            for i in range(4)
        ],
        {},
    )
    b = tabela(
        [
            aih(dias(-5), D, nasc=date(1980, 1, 1), competencia=2023, morte=1),
            aih(dias(-45), dias(-42), nasc=date(1981, 1, 1), estab="H2"),
            aih(dias(-45), dias(-43), nasc=date(1982, 1, 1), estab="H2"),
            aih(dias(-5), dias(-2), nasc=date(1983, 1, 1)),
        ],
        AIH,
    )
    p = [ligados(x, a) for x in etapa_11.hipoteses(b)]
    assert p[0] == [(0, 0)]  # a
    assert p[1] == p[2] == [(1, 1)]  # f: 42 dias entra, 43 não, mesmo CNES não
    assert p[3] == [(1, 1), (3, 3)]  # f*, só 2022
    assert p[4] == [(0, 0), (1, 1), (3, 3)]


def test_controle_e_veredito():
    a = tabela([{"nasc": MAE, "data_evento": D}], PARTO)
    b = tabela([aih(D, dias(2)), aih(D, dias(2), nasc=MAE + timedelta(days=35))], AIH)
    vazio = pl.DataFrame(schema={"id": pl.UInt32, "id_b": pl.UInt32})
    _, linha = m.rodar_passo(a, m.Passo("x", b, ["nasc", "estab"]), vazio)
    assert (linha["pares"], linha["pares_controle"], linha["pct_acaso"]) == (1, 1, 100.0)
    assert m.veredito(1, 1, 100) == "reprovado"
    assert m.veredito(0, 0, None) == "sem pares"
    assert m.veredito(100, 2, 95) == u.regra(100, 2, 95) == "viável"
