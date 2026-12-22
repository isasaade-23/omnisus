"""99 · Roda 03 a 09 em ordem e, depois de cada etapa, grava resultados/checagem_NN.md.

O 08 é conferido com as linhas `padrao_ouro` do esperado.csv. Redesenho pós-auditoria
(2026-12-09): o esperado.csv é do controle de 7 dias, então só o `original` (03 com +7)
é conferido em tudo; da cascata (04, agora com +35), só os pares, que não dependem do
controle. O 09 é conferido contra o 07 (as tabelas têm de repetir os números dele).

Cada etapa roda num processo próprio (python -I -B -X utf8), com a saída em
resultados/NN_execucao_<data>.log. Depois dela, o NN_resultado.csv é comparado com
resultados/esperado.csv: obtido, esperado, diferença e veredito COERENTE / DIVERGE / SEM
REFERÊNCIA (regras em utils_linkage.checar). Se uma etapa diverge ou quebra, a checagem
diz isso e o 99 segue para a próxima, sem corrigir nada.

Rodar (venv do benchmark, terminal separado; leva alguns minutos):
    python -I -B -X utf8 99_rodar_tudo.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402

# etapa, script, título, métodos que a checagem compara (None = todos)
QUATRO = ["original", "cascata", "splink", "pos_processado"]
ETAPAS = [
    ("03", "03_linkage_original.py", "linkage.py original no lake do 02 (+7 e +35)", ["original"]),
    ("04", "04_cascata_todas_bases.py", "checagem 03 = 04 nos IDs", ["cascata"]),
    ("05", "05_splink_probabilistico.py", "Splink (Fellegi-Sunter), redesenhado", ["splink"]),
    (
        "06",
        "06_pos_processamento.py",
        "determinístico depois do probabilístico",
        ["pos_processado"],
    ),
    ("07", "07_comparacao_metodos.py", "comparação dos métodos", QUATRO),
    ("08", "08_padrao_ouro.py", "padrão-ouro (identificador publicado)", ["padrao_ouro"]),
    ("09", "09_figuras_tabelas.py", "figuras e tabelas", None),
]
CONTRA_O_07 = {"09"}


def esperado_do_07(resultados: Path) -> pl.DataFrame:
    """O 07_comparacao_metodos.csv como esperado (tolerância 0), para conferir o 09."""
    largo = u.ler_csv_texto(resultados / "07_comparacao_metodos.csv")
    return largo.unpivot(
        index=["par", "metodo"], variable_name="metrica", value_name="valor_esperado"
    ).with_columns(
        pl.lit("total").alias("passo"),
        pl.lit("0").alias("tolerancia"),
        pl.lit("07_comparacao_metodos.csv").alias("fonte"),
    )


def rodar_etapa(
    etapa: str,
    script: Path,
    titulo: str,
    metodos: list[str] | None,
    resultados: Path,
    esperado: pl.DataFrame,
) -> str:
    resultados.mkdir(parents=True, exist_ok=True)
    saida = resultados / f"{etapa}_resultado.csv"
    saida.unlink(
        missing_ok=True
    )  # uma etapa que quebra não pode ser checada com o resultado anterior
    log = resultados / f"{etapa}_execucao_{date.today().isoformat()}.log"
    inicio = time.time()
    with log.open("w", encoding="utf-8") as arquivo:
        processo = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(script)],
            stdout=arquivo,
            stderr=subprocess.STDOUT,
            env={**os.environ, "OMNISUS_RESULTADOS": str(resultados)},
        )
    segundos = time.time() - inicio
    if processo.returncode == 0:
        status = f"ok em {segundos:.0f} s"
    else:
        status = f"ERRO (código {processo.returncode}) em {segundos:.0f} s"
    obtido = u.ler_csv_texto(saida) if saida.exists() else None
    if etapa in CONTRA_O_07:
        if obtido is not None and (resultados / "07_comparacao_metodos.csv").exists():
            esperado = esperado_do_07(resultados).join(
                obtido.select("par", "metodo", "metrica").unique(), on=["par", "metodo", "metrica"]
            )
        else:
            esperado = esperado.head(0)
    else:
        # cascata (+35): só os pares; o resto do esperado é do controle de 7 dias
        esperado = esperado.filter(
            (pl.col("metodo") != "cascata") | (pl.col("metrica") == "pares")
        )
    tabela = u.checar(
        obtido,
        esperado.select(
            "par", "metodo", "passo", "metrica", "valor_esperado", "tolerancia", "fonte"
        ),
        metodos,
    )
    u.escrever_checagem(
        resultados / f"checagem_{etapa}.md",
        f"Checagem {etapa} · {titulo}",
        f"{status}; log em resultados/{log.name}",
        tabela,
    )
    contagem = tabela.group_by("veredito").len().sort("veredito").rows()
    return f"{etapa} {titulo}: {status}; " + ", ".join(f"{v}: {n}" for v, n in contagem)


def main(resultados: Path = u.RESULTADOS, so: list[str] | None = None) -> None:
    """`so`: as etapas a rodar (ex.: ["08", "09"]); sem ela, todas."""
    esperado = u.ler_csv_texto(u.ESPERADO)
    for etapa, script, titulo, metodos in ETAPAS:
        if so and etapa not in so:
            continue
        print(
            rodar_etapa(etapa, PASTA / script, titulo, metodos, resultados, esperado), flush=True
        )


if __name__ == "__main__":
    main(so=sys.argv[1:])  # python -I -B -X utf8 99_rodar_tudo.py [08 09 ...]
