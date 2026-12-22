"""Peças comuns de 10 e 11 (melhoria do determinístico). A régua (1:1 único, controle de
+35 dias, veredito) continua a do utils_linkage, que não muda.

O que há de novo aqui:
- `ler_sih`: o SIH de 2022 igual ao do 03 (conferido linha a linha) mais o de 2023, com
  o procedimento realizado (`proc_rea`), que o 03 não guarda;
- `ligar_passo`: um passo com chave exata + um filtro sobre o par (janela de dias, CNES
  diferente), que passa pelo mesmo 1:1 único (`utils_linkage.um_para_um` e `gemeos`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import polars as pl
import utils_linkage as u

LAKE = f"ducklake:{u.LAKE_ESPELHO}/lake.ducklake"
ID_2023 = 1_000_000  # os ids do SIH 2023 começam aqui, para não colidir com os de 2022
# SIGTAP, procedimento realizado na AIH do parto
PARTO_VAGINAL = ["0310010039", "0310010047", "0310010055"]
PARTO_CESAREO = ["0411010026", "0411010034", "0411010042"]


@dataclass
class Passo:
    nome: str
    b: pl.DataFrame  # as AIH que entram no passo (uma linha por internação)
    chaves: list[str]
    filtro: pl.Expr | None = None  # sobre o par; as colunas de B têm sufixo _b
    desloca: Callable[[pl.DataFrame], pl.DataFrame] = u.deslocar  # o A do controle


def _ler_rd(lake: str, ano: int) -> pl.DataFrame:
    import omnisus as sus

    with sus.LakeReader(lake) as leitor:
        escopos = [
            p["scope"]
            for p in leitor.publications()
            if p["active"] and p["dataset"] == "sih_aih_reduzida"
        ]
    meses = sorted(e.mes for e in escopos if e.ano == ano and e.uf == u.UF)
    bruto = sus.read(
        "sih_aih_reduzida", years=[ano], ufs=[u.UF], months=meses, target=lake
    ).with_row_index("id")
    sexo = {
        c: r[:1]
        for c, r in sus.label(
            "sih_aih_reduzida", bruto.select(pl.col("sexo").unique())
        ).iter_rows()
    }

    def texto(c):
        valor = pl.col(c).cast(pl.String).str.strip_chars()
        return pl.when(valor != "").then(valor)

    def data(c):
        return pl.col(c).str.strip_chars().str.strptime(pl.Date, "%Y%m%d", strict=False)

    return bruto.select(
        pl.col("id").cast(pl.UInt32),
        data("nasc").alias("nasc"),
        pl.col("sexo").replace_strict(sexo, default=None, return_dtype=pl.String).alias("sexo"),
        texto("munic_res").alias("mun"),
        texto("cnes").alias("estab"),
        data("dt_inter").alias("inter"),
        data("dt_saida").alias("data_evento"),
        texto("munic_mov").alias("mun_evento"),
        pl.col("morte").cast(pl.Int64),
        texto("diag_princ").alias("cid"),
        texto("proc_rea").alias("proc"),
    ).with_columns(
        ((pl.col("inter") - pl.col("nasc")).dt.total_days() / 365.25)
        .floor()
        .cast(pl.Int32)
        .alias("idade")
    )


def ler_sih(lake: str, sih_p: pl.DataFrame, cap: pl.DataFrame) -> pl.DataFrame:
    """Internações de mulheres, competências 2022 (ids do 03) e 2023 (ids + 1.000.000)."""
    sih22 = _ler_rd(lake, u.ANO)
    comuns = [
        "id",
        "nasc",
        "sexo",
        "mun",
        "estab",
        "inter",
        "data_evento",
        "mun_evento",
        "morte",
        "cid",
        "idade",
    ]
    if not sih22.select(comuns).equals(sih_p.select(comuns)):
        raise ValueError("o SIH 2022 lido do lake não é o mesmo sih_p do 03")
    sih23 = _ler_rd(lake, u.ANO + 1).with_columns(pl.col("id") + ID_2023)
    sih = pl.concat(
        [
            sih22.with_columns(competencia=pl.lit(u.ANO)),
            sih23.with_columns(competencia=pl.lit(u.ANO + 1)),
        ]
    )
    return u.com_capitulo(sih.filter(pl.col("sexo") == "F"), "cid", "capitulo", cap)


def candidatos(a: pl.DataFrame, passo: Passo) -> pl.DataFrame:
    """Todos os pares (id, id_b) com a mesma chave e aceitos pelo filtro."""
    b = passo.b.drop_nulls(passo.chaves)
    b = b.rename({c: f"{c}_b" for c in b.columns if c not in passo.chaves})
    c = a.drop_nulls(passo.chaves).join(b, on=passo.chaves)
    return (
        (c if passo.filtro is None else c.filter(passo.filtro))
        .select("id", "id_b")
        .unique(maintain_order=True)
    )


def ligar_passo(a: pl.DataFrame, passo: Passo) -> pl.DataFrame:
    c = candidatos(a, passo).with_columns(pl.col("id_b").alias("uid_b"), pl.lit(1.0).alias("prob"))
    pares = u.um_para_um(c, 1.0).select("id", "id_b")
    if "gemelar" in a.columns:
        pares = pl.concat([pares, u.gemeos(c, a).join(pares, on=["id", "id_b"], how="anti")])
    return pares


def restos(a: pl.DataFrame, passo: Passo, pares: pl.DataFrame) -> tuple[pl.DataFrame, Passo]:
    """A e B sem os registros já ligados."""
    livre = passo.b.join(pares.select(pl.col("id_b").alias("id")), on="id", how="anti")
    return a.join(pares, on="id", how="anti"), Passo(
        passo.nome, livre, passo.chaves, passo.filtro, passo.desloca
    )


def rodar_passo(a: pl.DataFrame, passo: Passo, pares: pl.DataFrame) -> tuple[pl.DataFrame, dict]:
    """O passo nos registros que sobraram, com o controle nos mesmos registros."""
    resto_a, livre = restos(a, passo, pares)
    novos = ligar_passo(resto_a, livre)
    por_acaso = ligar_passo(passo.desloca(resto_a), livre).height
    return novos, {
        "passo": passo.nome,
        "com_candidato": candidatos(resto_a, livre)["id"].n_unique(),
        "pares": novos.height,
        "pares_controle": por_acaso,
        "pct_acaso": round(100 * por_acaso / novos.height, 1) if novos.height else None,
    }


def veredito(pares: int, controle: int, concordancia: float | None) -> str:
    """A régua do utils_linkage aplicada a um passo só."""
    if pares == 0:
        return "sem pares"
    acaso = round(100 * controle / pares, 1)
    if acaso > 20 or controle >= pares:
        return "reprovado"
    return u.regra(pares, acaso, concordancia)


def n_N(
    detalhe: pl.DataFrame, igual: pl.Expr, comparavel: pl.Expr | None = None
) -> tuple[str, float | None]:
    base = detalhe if comparavel is None else detalhe.filter(comparavel)
    n = base.filter(igual).height
    return f"{n}/{base.height}", round(100 * n / base.height, 1) if base.height else None


def com_vinculo(a: pl.DataFrame, lake: str) -> pl.DataFrame:
    """Junta o vínculo SUS do CNES da UF, dez/2022 (a única competência no lake)."""
    import omnisus as sus

    cnes = sus.read(
        "cnes_estabelecimentos", years=[u.ANO], ufs=[u.UF], months=[12], target=lake
    ).select(
        pl.col("cnes").str.strip_chars().alias("estab"),
        pl.when(pl.col("vinc_sus").cast(pl.String) == "1")
        .then(pl.lit("SUS"))
        .otherwise(pl.lit("não SUS"))
        .alias("vinculo"),
    )
    return a.join(cnes, on="estab", how="left", maintain_order="left").with_columns(
        pl.when(pl.col("estab").is_null())
        .then(pl.lit("sem CNES (fora de estabelecimento)"))
        .when(pl.col("vinculo").is_null())
        .then(pl.lit(f"CNES fora do cadastro de {u.UF} em dez/2022"))
        .otherwise(pl.col("vinculo"))
        .alias("vinculo")
    )


def contar(c: pl.DataFrame, dimensao: str, categoria: pl.Expr) -> pl.DataFrame:
    """Registros de A, sem par no original (`ligado`) e sem par na cascata nova (`ligado_novo`)."""
    return (
        c.group_by(categoria.cast(pl.String).alias("categoria"))
        .agg(
            pl.len().alias("registros"),
            (~pl.col("ligado")).sum().alias("sem_par"),
            (~pl.col("ligado_novo")).sum().alias("sem_par_depois"),
        )
        .with_columns(
            pl.lit(dimensao).alias("dimensao"),
            (100 * pl.col("sem_par") / pl.col("registros")).round(1).alias("pct_sem_par"),
        )
        .select("dimensao", "categoria", "registros", "sem_par", "pct_sem_par", "sem_par_depois")
        .sort(["sem_par", "categoria"], descending=[True, False])
    )


def preenchido(coluna: str) -> pl.Expr:
    return pl.when(pl.col(coluna).is_null()).then(pl.lit("vazio")).otherwise(pl.lit("preenchido"))
