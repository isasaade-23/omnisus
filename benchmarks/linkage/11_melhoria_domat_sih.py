"""11 · Melhoria do determinístico no DOMAT → SIH (óbitos maternos), sem mudar o original (04).

1. Diagnóstico dos óbitos sem par: por óbito (sem data de nascimento) e por dimensão.
2. Cada hipótese sozinha, como passo depois do original:
   a   SIH 2023 (AIH processada depois)               nascimento + data do óbito + CNES
   f   óbito de 0 a 42 dias após a alta, em outro CNES (ou sem CNES)   nascimento + janela
   f*  o mesmo, em qualquer CNES (sensibilidade)
   As duas f rodam com o SIH 2022 e com 2022 + 2023.
3. A cascata nova: original → a. O f (2022 + 2023) é medido depois do a, mas nunca entra: em
   RR ele não se separou do acaso, e a composição de RR vale para toda UF (critério fixado em 2026-12-15).

Controle: nascimento + 35 dias. Com 10 óbitos ele quase sempre dá 0; por isso há também a
média de 20 deslocamentos (35, 70, …, 700 dias).
Concordância da régua: internação com óbito no SIH. No f ela é quase 0 por construção (a
mulher teve alta viva), então o "não viável" do f não diz nada sozinho: quem o julga é o
acaso médio. Ao lado, município de residência e diagnóstico no cap. XV.

Entradas: <DERIVADOS>/03_*.parquet, 04_pares_DOMAT-SIH.parquet; lake do 02 (SIH 2022 e 2023,
CNES). Saídas: resultados/11_obitos_sem_par.csv, 11_diagnostico.csv, 11_hipoteses.csv,
11_cascata.csv e <DERIVADOS>/11_pares_DOMAT-SIH.parquet. Lake não citável.

Rodar (venv do benchmark):
    python -I -B -X utf8 11_melhoria_domat_sih.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402
import utils_melhoria as m  # noqa: E402

PAR = "DOMAT→SIH"
DIAS_APOS_ALTA = (pl.col("data_evento") - pl.col("data_evento_b")).dt.total_days()
ATE_42 = DIAS_APOS_ALTA.is_between(0, 42)
OUTRO_CNES = pl.col("estab").ne_missing(pl.col("estab_b"))


def passo_a(sih: pl.DataFrame) -> m.Passo:
    return m.Passo("a · SIH 2023", sih, ["nasc", "data_evento", "estab"])


def passo_f(sih: pl.DataFrame, rotulo: str) -> m.Passo:
    return m.Passo(
        f"f · até 42 dias após a alta, outro CNES ({rotulo})", sih, ["nasc"], ATE_42 & OUTRO_CNES
    )


def hipoteses(sih: pl.DataFrame) -> list[m.Passo]:
    s22 = sih.filter(pl.col("competencia") == u.ANO)
    qualquer = "f* · até 42 dias após a alta, qualquer CNES"
    return [
        passo_a(sih),
        passo_f(s22, "2022"),
        passo_f(sih, "2022 + 2023"),
        m.Passo(f"{qualquer} (2022)", s22, ["nasc"], ATE_42),
        m.Passo(f"{qualquer} (2022 + 2023)", sih, ["nasc"], ATE_42),
    ]


def acaso_medio(obitos: pl.DataFrame, passo: m.Passo, pares: pl.DataFrame, n: int = 20) -> float:
    """Média de pares no controle com o nascimento deslocado em 35, 70, …, 35n dias."""
    resto, livre = m.restos(obitos, passo, pares)
    return round(
        sum(m.ligar_passo(u.deslocar(resto, 35 * k), livre).height for k in range(1, n + 1)) / n, 2
    )


def medir(
    passo: m.Passo, pares: pl.DataFrame, obitos: pl.DataFrame, sih: pl.DataFrame
) -> tuple[pl.DataFrame, dict]:
    novos, linha = m.rodar_passo(obitos, passo, pares)
    linha["controle_medio_20"] = acaso_medio(obitos, passo, pares)
    linha.update(concordancias(novos, obitos, sih))
    linha["veredito"] = m.veredito(linha["pares"], linha["pares_controle"], linha["obito_sih_pct"])
    return novos, linha


def concordancias(pares: pl.DataFrame, obitos: pl.DataFrame, sih: pl.DataFrame) -> dict:
    d = u.detalhar(pares, obitos, sih)
    obito = m.n_N(d, pl.col("morte_b") == 1)
    mun = m.n_N(d, pl.col("mun") == pl.col("mun_b"))
    cap = m.n_N(d, pl.col("capitulo_b") == 15)
    return {
        "obito_sih_n_N": obito[0],
        "obito_sih_pct": obito[1],
        "municipio_n_N": mun[0],
        "capXV_n_N": cap[0],
    }


def classificar(obitos: pl.DataFrame, original: pl.DataFrame, sih: pl.DataFrame) -> pl.DataFrame:
    """Cada óbito com `ligado` e quantas AIH a mulher (mesmo nascimento) tem em cada situação."""

    def n(nome: str, b: pl.DataFrame, filtro: pl.Expr) -> pl.DataFrame:
        return (
            m.candidatos(obitos, m.Passo("", b, ["nasc"], filtro))
            .group_by("id")
            .agg(pl.len().alias(nome))
        )

    s22 = sih.filter(pl.col("competencia") == u.ANO)
    s23 = sih.filter(pl.col("competencia") == u.ANO + 1)
    mesmo_dia = (DIAS_APOS_ALTA == 0) & ~OUTRO_CNES
    c = obitos.join(original.select("id", ligado=pl.lit(True)), on="id", how="left").with_columns(
        pl.col("ligado").fill_null(False)
    )
    for tabela in (
        n("aih_do_obito_2022", s22, mesmo_dia),
        n("aih_do_obito_2023", s23, mesmo_dia),
        n("aih_ate_42_dias", sih, ATE_42),
    ):
        c = c.join(tabela, on="id", how="left")
    return c.with_columns(pl.col("^aih_.*$").fill_null(0))


def diagnostico(c: pl.DataFrame) -> pl.DataFrame:
    return pl.concat(
        [
            m.contar(c, "mês do óbito", pl.col("data_evento").dt.strftime("%m")).sort("categoria"),
            m.contar(c, "estabelecimento (CNES)", pl.col("estab").fill_null("vazio")),
            m.contar(c, "local do óbito", pl.col("lococor")),
            m.contar(c, "nascimento da mulher", m.preenchido("nasc")),
            m.contar(c, "CNES", m.preenchido("estab")),
            m.contar(c, "município de residência", m.preenchido("mun")),
            m.contar(c, "vínculo no CNES", pl.col("vinculo")),
        ]
    )


def main(derivados: Path, resultados: Path, lake: str = m.LAKE) -> dict[str, pl.DataFrame]:
    t = u.ler_tabelas(derivados)
    obitos = t["obitos_maternos"].with_columns(pl.col("id").cast(pl.UInt32))
    sih = m.ler_sih(lake, t["sih_p"], t["capitulo_cid"])
    original = (
        pl.read_parquet(derivados / "04_pares_DOMAT-SIH.parquet")
        .filter("mantido")
        .select("id", "id_b")
    )

    c = m.com_vinculo(classificar(obitos, original, sih), lake)
    sem_par = c.filter(~pl.col("ligado")).sort("data_evento").select(
        "id", pl.col("data_evento").dt.strftime("%m").alias("mes"), "lococor", "estab", "vinculo", "mun", "cid",
        "aih_do_obito_2022", "aih_do_obito_2023", "aih_ate_42_dias",
    )  # fmt: skip
    tab_hip = pl.DataFrame(
        [medir(p, original, obitos, sih)[1] for p in hipoteses(sih)], infer_schema_length=None
    )

    do_04 = u.ler_csv_texto(resultados / "04_resultado.csv").filter(
        (pl.col("par") == PAR) & (pl.col("passo") == "total")
    )
    controle = int(do_04.filter(pl.col("metrica") == "pares_controle")["valor"].item())
    base = {
        "passo": "original",
        "pares": original.height,
        "pares_controle": controle,
        **concordancias(original, obitos, sih),
    }
    pares, linhas = original.with_columns(passo=pl.lit("original")), [base]
    for passo in (passo_a(sih), passo_f(sih, "2022 + 2023")):
        novos, linha = medir(passo, pares.select("id", "id_b"), obitos, sih)
        linhas.append(linha)
        if passo.nome.startswith("a ·"):
            pares = pl.concat([pares, novos.with_columns(passo=pl.lit(passo.nome))])
    linhas.append(
        {
            "passo": "total mantido",
            "pares": pares.height,
            **concordancias(pares.select("id", "id_b"), obitos, sih),
        }
    )
    tab_cas = pl.DataFrame(linhas, infer_schema_length=None)
    c = c.with_columns(ligado_novo=pl.col("id").is_in(pares["id"].implode()))

    resultados.mkdir(parents=True, exist_ok=True)
    u.limpar(derivados, "11")
    pares.write_parquet(derivados / "11_pares_DOMAT-SIH.parquet")
    tabelas = {
        "obitos_sem_par": sem_par,
        "diagnostico": diagnostico(c),
        "hipoteses": tab_hip,
        "cascata": tab_cas,
    }
    for nome, tabela in tabelas.items():
        tabela.write_csv(resultados / f"11_{nome}.csv")
    return tabelas


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_rows(200)
    pl.Config.set_tbl_width_chars(230)
    pl.Config.set_fmt_str_lengths(60)
    for nome, tabela in main(u.DERIVADOS, u.RESULTADOS).items():
        print(nome, tabela, sep="\n")
