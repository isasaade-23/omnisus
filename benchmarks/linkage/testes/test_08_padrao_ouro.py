"""08: IC de Wilson; o identificador nunca é chave; num par sintético com verdade conhecida,
VP + FN = verdadeiros e VP + FP = pares mantidos nos três métodos; no lake das fixtures (só o
BPA-I do SIA), o 08 grava os candidatos e diz por que os pares escolhidos não rodaram."""

import random
from datetime import date, timedelta

import polars as pl

from conftest import etapa

m08 = etapa("08_padrao_ouro.py")


def test_08_wilson():
    assert m08.wilson(50, 100) == (50.0, 40.4, 59.6)
    assert m08.wilson(0, 0) == (None, None, None)
    p, inf, sup = m08.wilson(100, 100)
    assert p == 100.0 and sup == 100.0 and 95 < inf < 100


def test_08_identificador_nunca_e_chave():
    exemplo = pl.DataFrame({c: [None] for c in ["id", "ident", *m08.CAMPOS]})
    for chaves in m08.CHAVES.values():
        usadas = {c for passo in chaves["passos"] for c in passo}
        usadas |= set(chaves["regra"][1]) | set(chaves["regra"][2])
        usadas |= set(chaves["lado_a"](exemplo).columns) | set(chaves["lado_b"](exemplo).columns)
        assert "ident" not in usadas
        assert usadas <= {"id", *m08.CAMPOS}


def pessoas(n: int, semente: int, prefixo: str) -> list[dict]:
    rnd = random.Random(semente)
    return [
        {
            "ident": f"{prefixo}{i:05d}",
            "nasc": date(1950, 1, 1) + timedelta(days=rnd.randrange(25_000)),
            "sexo": rnd.choice("MF"),
            "mun": rnd.choice(["140010", "140020", "140030"]),
            "raca": rnd.choice(["branca", "parda", "preta"]),
        }
        for i in range(n)
    ]


def tabela(linhas: list[dict]) -> pl.DataFrame:
    # idade em 2022, como a do pessoas_raas (o Splink do 08 bloqueia por idade + sexo + município)
    idade = (
        ((pl.lit(date(2022, 1, 1)) - pl.col("nasc")).dt.total_days() / 365.25)
        .floor()
        .cast(pl.Int32)
        .alias("idade")
    )
    return (
        pl.DataFrame(linhas)
        .sort("ident")
        .with_row_index("id")
        .with_columns(pl.col("id").cast(pl.UInt32), idade)
    )


def test_08_par_sintetico_fecha_as_contas():
    b = pessoas(600, 1, "C")
    a = [dict(p) for p in b[:150]]  # 150 pares verdadeiros
    for p in a[:15]:
        p["mun"] = "140040"  # 10% com o município trocado
    a += pessoas(50, 3, "X")  # 50 sem par
    a, b = tabela(a), tabela(b)
    chaves = m08.CHAVES["raas→raas"]
    par = m08.montar_par("SA→SB", a, b, chaves)
    verdadeiros = a.join(b, on="ident").height
    assert verdadeiros == 150
    longas, largas, curva = m08.rodar_par(par, chaves, verdadeiros)
    zona = next(int(r["valor"]) for r in longas if r["metrica"] == "zona_0.5_0.9")
    metodos = ("cascata", "splink", "pos_processado") if zona else ("cascata", "splink")
    assert {(linha["metodo"], linha["conjunto"]) for linha in largas} == {
        (m, c) for m in metodos for c in ("régua", "todos")
    }
    assert {linha["controle"] for linha in largas} == {"nasc + 35 dias"}
    for linha in largas:
        assert linha["vp"] + linha["fn"] == verdadeiros
        assert linha["vp"] + linha["fp"] == linha["pares_mantidos"]
    cascata = next(
        linha for linha in largas if linha["metodo"] == "cascata" and linha["conjunto"] == "régua"
    )
    assert cascata["vp"] >= 140  # nascimento + sexo quase sempre é único entre 600 pessoas
    assert [c["limiar"] for c in curva] == (m08.LIMIARES if zona else [])


def test_08_apac_tem_controle_principal_e_sensibilidade():
    for tipo in ("apac→raas", "apac→apac"):
        assert [c[0] for c in m08.CHAVES[tipo]["controles"]] == ["idade + 2", "idade + 1"]


def test_08_no_lake_das_fixtures(lake_fixtures, tmp_path):
    resultado = m08.main(lake_fixtures, tmp_path)
    assert (tmp_path / "08_candidatos.csv").exists()
    erros = resultado.filter(pl.col("metrica") == "erro")
    assert erros.height == len(m08.ESCOLHIDOS)  # as fixtures só têm o BPA-I do SIA
