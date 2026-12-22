"""10_1 · Quem são os estabelecimentos do motivo 3 do 10 (CNES da UF sem AIH), depois da cascata nova.

Confere se eles têm AIH no SIH 2022 ou 2023 (qualquer sexo) e classifica cada um pelo CNES ST
de dez/2022 do lake: natureza jurídica (1xxx = pública), vínculo SUS e leito hospitalar. O ST
só diz se há leito, não se o leito é SUS (isso está no CNES LT, que não está no lake).
CNES que não está no ST: nome no dicionário do SINASC (CNES24.DBF, em NASC_NOV_TAB.zip) e no
CADGERBR.dbf (TAB_CNES.zip), os dois do FTP do DATASUS; natureza na API pública do Ministério
da Saúde. O 2320592 é o código antigo do Hospital Lotty Iris (excluído em 09/05/2017); o atual
é 7521251, que tem AIH, e por isso a conferência de AIH de parto usa o código atual.

Entradas: <DERIVADOS>/03_*, 04_pares_SINASC-SIH, 10_pares_SINASC-SIH; lake do 02.
Saída: resultados/10_1_estabelecimentos_sem_aih.csv (lido pela figura C do 12).

Rodar (venv do benchmark):
    python -I -B -X utf8 10_1_estabelecimentos_sem_aih.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402
import utils_melhoria as m  # noqa: E402

CODIGO_ATUAL = {"2320592": "7521251"}  # CADGERBR.dbf
# https://apidadosabertos.saude.gov.br/cnes/estabelecimentos/<cnes>, consultada em 15/12/2026.
# 2143 = cooperativa; 2240 = sociedade simples limitada; 2062 = sociedade empresária limitada.
NATUREZA_API = {"6185177": "2143", "5101344": "2240", "2320592": "2062"}  # 2320592: a do 7521251
NOMES = {
    "6185177": "Hospital Unimed de Boa Vista",
    "5101344": "Hospital da Mulher",
    "9937854": "Hospital da Mulher",
    "2320592": "Hospital Lotty Iris",
}


def main() -> pl.DataFrame:
    import omnisus as sus

    spec = importlib.util.spec_from_file_location(
        "etapa_10", Path(__file__).with_name("10_melhoria_sinasc_sih.py")
    )
    e10 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e10)
    t = u.ler_tabelas(u.DERIVADOS)
    partos = e10.completar_partos(u.montar_pares(t)[e10.PAR].a, t["nv_p"])
    sih = m.ler_sih(m.LAKE, t["sih_p"], t["capitulo_cid"])
    original = pl.read_parquet(u.DERIVADOS / "04_pares_SINASC-SIH.parquet").select("id", "id_b")
    novos = pl.read_parquet(u.DERIVADOS / "10_pares_SINASC-SIH.parquet")
    sem = (
        e10.classificar(partos, original, sih)
        .filter(pl.col("motivo").str.starts_with("3"))
        .join(novos, on="id", how="anti")
    )

    aih = [
        m._ler_rd(m.LAKE, ano).group_by("estab").agg(pl.len().alias(f"aih_{ano}"))
        for ano in (u.ANO, u.ANO + 1)
    ]
    de_parto = (
        sih.filter(pl.col("proc").is_in(m.PARTO_VAGINAL + m.PARTO_CESAREO)).group_by("estab").agg(pl.len().alias("aih_de_parto"))
        .rename({"estab": "codigo_atual"})
    )  # fmt: skip
    st = sus.read(
        "cnes_estabelecimentos", years=[u.ANO], ufs=[u.UF], months=[12], target=m.LAKE
    ).select(
        pl.col("cnes").str.strip_chars().alias("estab"),
        pl.col("nat_jur").alias("nat_st"),
        "vinc_sus",
        pl.col("leithosp").alias("tem_leito"),
    )
    tabela = (
        sem.group_by("estab").agg(pl.len().alias("partos"), (pl.col("parto") == "Cesário").mean().round(3).alias("prop_cesarea"))
        .join(aih[0], on="estab", how="left").join(aih[1], on="estab", how="left").join(st, on="estab", how="left")
        .with_columns(
            pl.col("estab").replace(CODIGO_ATUAL).alias("codigo_atual"),
            pl.col("estab").replace_strict(NOMES, default=None, return_dtype=pl.String).alias("nome"),
        )
        .join(de_parto, on="codigo_atual", how="left")
        .with_columns(
            pl.col("aih_de_parto").fill_null(0),
            pl.col(f"aih_{u.ANO}", f"aih_{u.ANO + 1}").fill_null(0),
            pl.coalesce("nat_st", pl.col("estab").replace_strict(NATUREZA_API, default=None, return_dtype=pl.String)).alias("natureza"),
            pl.when(pl.col("nat_st").is_not_null()).then(pl.lit("CNES ST dez/2022 (lake)"))
            .when(pl.col("estab").is_in(list(NATUREZA_API))).then(pl.lit("API do MS, 15/12/2026"))
            .otherwise(pl.lit("não encontrado")).alias("fonte_natureza"),
        )
        .with_columns(
            pl.when(pl.col("natureza").is_null()).then(pl.lit("CNES não identificado"))
            .when(~pl.col("natureza").str.starts_with("1")).then(pl.lit("hospital privado"))
            .when(pl.col("tem_leito") == "1").then(pl.lit("hospital ou unidade mista pública"))
            .otherwise(pl.lit("unidade pública sem leito")).alias("grupo")
        )
        .drop("nat_st").sort("partos", "estab", descending=[True, False])
    )  # fmt: skip
    tabela.write_csv(u.RESULTADOS / "10_1_estabelecimentos_sem_aih.csv")
    return tabela


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_rows(50)
    pl.Config.set_tbl_width_chars(200)
    t = main()
    print(
        t,
        t.group_by("grupo").agg(
            pl.col("partos").sum(),
            pl.len().alias("estabelecimentos"),
            pl.col("aih_2022").sum(),
            pl.col("aih_2023").sum(),
        ),
    )
