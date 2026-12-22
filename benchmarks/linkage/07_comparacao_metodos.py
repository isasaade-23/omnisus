"""07 · Original reproduzido × Splink × pós-processado: pares, % por acaso, concordância, veredito.

Redesenho pós-auditoria (2026-12-09): a comparação entre métodos usa só o controle de
+35 dias, e 03 + 04 viram uma linha, "original reproduzido":

- original reproduzido = o 03 com +35 (`original_reproduzido`) onde o 04 dá os mesmos IDs
  (`ids_iguais_03`); onde não dá (SINASC → SIH, pelo 1:1 único) ou o 03 não expõe os passos
  (DOMAT → SIH), a cascata da régua (04). A origem fica na coluna `fonte_linha`;
- Splink (05) e pós-processado (06; "zona vazia" quando não roda).

A concordância é medida só nos pares mantidos, como n/N (utils_linkage.avaliar). Para o
Splink e o pós-processado, a sobreposição com a cascata (04, os mesmos IDs do original):
pares mantidos em comum, só no método e só na cascata.

Entradas: resultados/03..06_resultado.csv e <DERIVADOS>/04..06_pares_<par>.parquet.
Saídas: resultados/07_comparacao_metodos.csv (uma linha por par e método, só +35) e
resultados/07_resultado.csv (formato longo de todos os métodos, inclusive o original com
+7, para a checagem do 99).

Rodar (venv do benchmark):
    python -I -B -X utf8 07_comparacao_metodos.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402

ETAPAS = ["03", "04", "05", "06"]
PARES_DE = {"cascata": "04", "splink": "05", "pos_processado": "06"}
COMPARACAO = ["original_reproduzido", "splink", "pos_processado"]
COLUNAS = [
    "fonte_linha",
    "registros_A",
    "pares",
    "pares_mantidos",
    "passos_reprovados",
    "pares_controle",
    "pct_acaso",
    "pct_A_ligado",
    "concordancia",
    "concordancia_n_N",
    "validacao",
    "veredito",
    "veredito_notebook",
    "ids_iguais_03",
    "pares_iguais_7_e_35",
    "zona_0.5_0.9",
    "situacao",
    "lambda",
    "pares_lambda_x0.5",
    "pct_acaso_lambda_x0.5",
    "pares_lambda_x2",
    "pct_acaso_lambda_x2",
    "pares_em_comum_com_cascata",
    "so_no_metodo",
    "so_na_cascata",
    "erro",
]


def pares_mantidos(derivados: Path, etapa: str, par: str) -> pl.DataFrame | None:
    arquivo = derivados / f"{etapa}_pares_{u.slug(par)}.parquet"
    if not arquivo.exists():
        return None
    pares = pl.read_parquet(arquivo)
    if "mantido" in pares.columns:
        pares = pares.filter(pl.col("mantido"))
    return pares.select("id", "id_b").unique()


def sobreposicao(derivados: Path) -> list[dict]:
    linhas = []
    for par in u.PARES:
        cascata = pares_mantidos(derivados, PARES_DE["cascata"], par)
        if cascata is None:
            continue
        for metodo in ("splink", "pos_processado"):
            outro = pares_mantidos(derivados, PARES_DE[metodo], par)
            if outro is None:
                continue
            comum = outro.join(cascata, on=["id", "id_b"]).height
            for metrica, valor in (
                ("pares_em_comum_com_cascata", comum),
                ("so_no_metodo", outro.height - comum),
                ("so_na_cascata", cascata.height - comum),
            ):
                linhas.append(
                    {
                        "par": par,
                        "metodo": metodo,
                        "passo": "total",
                        "metrica": metrica,
                        "valor": str(valor),
                    }
                )
    return linhas


def original_reproduzido(longo: pl.DataFrame) -> pl.DataFrame:
    """Uma linha por par: o 03 com +35; se o 04 não repete os IDs (SINASC → SIH, pelo 1:1
    único) ou o 03 não expõe os passos (DOMAT), a cascata (04)."""
    total = longo.filter(pl.col("passo") == "total")
    partes = []
    for par in u.PARES:
        do_03 = total.filter((pl.col("par") == par) & (pl.col("metodo") == "original_reproduzido"))
        tem_passos = (
            do_03.filter((pl.col("metrica") == "pares_mantidos") & (pl.col("valor") != "")).height
            > 0
        )
        ids_diferem = (
            total.filter(
                (pl.col("par") == par)
                & (pl.col("metrica") == "ids_iguais_03")
                & (pl.col("valor") == "não")
            ).height
            > 0
        )
        if tem_passos and not ids_diferem:
            fonte = "03 (linkage.py) com +35 dias"
            base = do_03
        else:
            fonte = "04 (cascata da régua): " + (
                "1:1 único, gêmeos N:1" if ids_diferem else "o 03 não expõe os passos deste par"
            )
            base = total.filter(
                (pl.col("par") == par) & (pl.col("metodo") == "cascata")
            ).with_columns(pl.lit("original_reproduzido").alias("metodo"))
        checagem = total.filter(
            (pl.col("par") == par)
            & (pl.col("metodo") == "cascata")
            & (pl.col("metrica") == "ids_iguais_03")
        ).with_columns(pl.lit("original_reproduzido").alias("metodo"))
        fonte_linha = pl.DataFrame(
            [
                {
                    "par": par,
                    "metodo": "original_reproduzido",
                    "passo": "total",
                    "metrica": "fonte_linha",
                    "valor": fonte,
                }
            ]
        )
        partes += [base.filter(pl.col("metrica") != "ids_iguais_03"), checagem, fonte_linha]
    return pl.concat(partes)


def main(derivados: Path, resultados: Path) -> pl.DataFrame:
    tabelas = [
        u.ler_csv_texto(resultados / f"{etapa}_resultado.csv")
        for etapa in ETAPAS
        if (resultados / f"{etapa}_resultado.csv").exists()
    ]
    linhas = [r for t in tabelas for r in t.to_dicts()] + sobreposicao(derivados)
    longo = u.gravar_resultado(linhas, resultados / "07_resultado.csv")
    comparacao = pl.concat(
        [original_reproduzido(longo), longo.filter(pl.col("metodo").is_in(COMPARACAO[1:]))]
    )
    largo = u.resumo_largo(comparacao)
    largo = (
        largo.select("par", "metodo", *[c for c in COLUNAS if c in largo.columns])
        .with_columns(
            pl.col("par").replace_strict(u.PARES, range(len(u.PARES)), default=99).alias("_p"),
            pl.col("metodo")
            .replace_strict(COMPARACAO, range(len(COMPARACAO)), default=99)
            .alias("_m"),
        )
        .sort("_p", "_m")
        .drop("_p", "_m")
    )
    largo.write_csv(resultados / "07_comparacao_metodos.csv")
    print(largo)
    return longo


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_width_chars(250)
    pl.Config.set_tbl_rows(40)
    main(u.DERIVADOS, u.RESULTADOS)
