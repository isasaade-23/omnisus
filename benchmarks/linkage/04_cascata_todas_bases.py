"""04 · Checagem: a cascata da régua comum repete o original (03) nos IDs.

Redesenho pós-auditoria (2026-12-09): o 04 era um 2º método, mas é a mesma cascata
do linkage.py (mesmos passos, mesmas tabelas). Agora 03 + 04 são uma linha só, "original
reproduzido" (no 07), e o 04 só confere:

- os pares da cascata com o 1:1 único de utils_linkage (`um_para_um`, escore 1 em todo
  par de um passo) contra os pares do 03, nos IDs: `ids_iguais_03`, `so_no_03`, `so_no_04`;
- o controle de cada passo (+35 dias; −35 no SIM → SINASC para quem nasceu depois de
  26/11) contra o do 03 com +35 (`controle_igual_03`).

No SINASC → SIH os IDs não são iguais: o notebook é 1:1 por dia internado e aceita 53 pares
em que a internação tem outro parto candidato. Um é de gestação múltipla e fica (N:1,
utils_linkage.gemeos); os outros 52, de gravidez única, saem pelo 1:1 único (decisão de
2026-12-10). A linha desse par no 07 vem daqui.

No DOMAT → SIH, que o 03 não expõe (os passos são locais da célula), a cascata daqui é a
linha do original reproduzido no 07.

Entradas: <DERIVADOS>/03_*.parquet e resultados/03_resultado.csv. Saídas:
resultados/04_resultado.csv (formato longo), resultados/04_resumo.csv (uma linha por par)
e <DERIVADOS>/04_pares_<par>.parquet.

Rodar (venv do benchmark):
    python -I -B -X utf8 04_cascata_todas_bases.py
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402

METODO = "cascata"


def checar_03(
    nome: str, achados: pl.DataFrame, passos: pl.DataFrame, derivados: Path, resultados: Path
) -> list[dict]:
    """03 = 04 nos IDs e no controle de cada passo (03 com +35)."""
    total = {}
    arquivo = derivados / f"03_pares_{u.slug(nome)}.parquet"
    if arquivo.exists():
        chave = ["id", "id_b", "passo"]
        do_03 = pl.read_parquet(arquivo).select(chave)
        do_04 = achados.select(chave)
        so_03 = do_03.join(do_04, on=chave, how="anti").height
        so_04 = do_04.join(do_03, on=chave, how="anti").height
        total.update(
            {
                "ids_iguais_03": "sim" if so_03 == so_04 == 0 else "não",
                "so_no_03": so_03,
                "so_no_04": so_04,
            }
        )
    else:
        total["ids_iguais_03"] = "o 03 não expõe os pares deste par"
    csv = resultados / "03_resultado.csv"
    if csv.exists():
        r03 = u.ler_csv_texto(csv).filter(
            (pl.col("par") == nome)
            & (pl.col("metodo") == "original_reproduzido")
            & (pl.col("metrica") == "pares_controle")
            & (pl.col("passo") != "total")
        )
        if r03.height:
            meu = {str(p): str(c) for p, c in passos.select("passo", "pares_controle").iter_rows()}
            iguais = all(meu.get(p) == v for p, v in r03.select("passo", "valor").iter_rows())
            total["controle_igual_03"] = "sim" if iguais and len(meu) == r03.height else "não"
    return u.linhas(nome, METODO, None, total)


def main(derivados: Path, resultados: Path) -> pl.DataFrame:
    u.limpar(derivados, "04")
    pares = u.montar_pares(u.ler_tabelas(derivados))
    todas = []
    for nome in u.PARES:
        par = pares[nome]
        if isinstance(par, str):
            todas += u.nao_executado(nome, METODO, par)
            continue
        try:
            achados, passos = u.ligar_em_passos(par.a, par.b, par.passos, par.desloca)
            linhas, achados = u.avaliar(par, METODO, achados, passos)
            achados.write_parquet(derivados / f"04_pares_{u.slug(nome)}.parquet")
            todas += linhas + checar_03(nome, achados, passos, derivados, resultados)
            print(f"{nome}\n{passos}")
        except Exception as erro:  # um par com erro não para os outros
            traceback.print_exc()
            todas += u.nao_executado(nome, METODO, f"{type(erro).__name__}: {erro}")
    tabela = u.gravar_resultado(todas, resultados / "04_resultado.csv")
    resumo = u.resumo_largo(tabela)
    resumo.write_csv(resultados / "04_resumo.csv")
    print(resumo)
    return tabela


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_width_chars(200)
    main(u.DERIVADOS, u.RESULTADOS)
