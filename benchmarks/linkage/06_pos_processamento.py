"""06 · Etapa determinística depois do probabilístico (CSP 2018) + amostra para revisão manual.

Parte dos candidatos que o Splink pontuou no 05 (probabilidade >= 0,5), reais e do
controle negativo, e monta dois passos:

1. **passo 1**: o do Splink (1:1 único de utils_linkage, probabilidade >= 0,9);
2. **passo 2**: a zona cinzenta (0,5 a 0,9), só entre os registros que o passo 1 deixou
   sem par, aceita apenas quando o candidato cumpre uma regra determinística, nascimento
   igual + o evento em comum do par:
   - SIH → SIM: sexo igual e data de saída = data do óbito ±1 dia;
   - SIM → SINASC: sexo igual e peso ±100 g;
   - SINASC → SIH: o parto cai dentro da internação (B é uma linha por internação).
   Depois, o mesmo 1:1.

Redesenho pós-auditoria (2026-12-09): o 06 só roda num par se a zona 0,5–0,9 tiver
candidatos; senão, registra "zona vazia" (o pós-processado seria o próprio Splink). O
DOMAT → SIH e o SINASC → SIH ficam fora, como no 05 (só no original reproduzido).

O controle negativo passa pelos mesmos dois passos com A deslocado (+35 dias; −35 no
SIM → SINASC para quem nasceu depois de 26/11), e o veredito é o da régua
(utils_linkage). A regra do passo 2 é a leitura do plano ("etapa determinística depois do
probabilístico, CSP 2018"); conferir com o artigo antes de citar.

Amostra para revisão manual (semente fixa): até 20 pares do passo 1, 20 do passo 2 e 10
candidatos da zona cinzenta rejeitados, por par, com as variáveis das duas bases lado a
lado e as colunas `revisao` (mesmo / diferente / incerto) e `comentario` em branco.

Entradas: <DERIVADOS>/03_*.parquet e 05_pontuados_*.parquet. Saídas:
resultados/06_resultado.csv, 06_resumo.csv, 06_amostra_revisao_<par>.csv e
<DERIVADOS>/06_pares_<par>.parquet.

Rodar (venv do benchmark):
    python -I -B -X utf8 06_pos_processamento.py
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402

METODO = "pos_processado"
SEMENTE = 2022
AMOSTRA = {"passo 1": 20, "passo 2": 20, "zona cinzenta rejeitada": 10}


def _dias(coluna: str) -> pl.Expr:
    return (pl.col(coluna) - pl.col(f"{coluna}_b")).dt.total_days().abs()


def _igual(coluna: str) -> pl.Expr:
    return pl.col(coluna) == pl.col(f"{coluna}_b")


# par → (texto, colunas de A, colunas de B, expressão sobre A e B com sufixo _b)
REGRAS = {
    "SIH→SIM": (
        "nasc + sexo + data ±1 dia",
        ["nasc", "sexo", "data_evento"],
        ["nasc", "sexo", "data_evento"],
        _igual("nasc") & _igual("sexo") & (_dias("data_evento") <= 1),
    ),
    "SIM→SINASC": (
        "nasc + sexo + peso ±100 g",
        ["nasc", "sexo", "peso"],
        ["nasc", "sexo", "peso"],
        _igual("nasc") & _igual("sexo") & ((pl.col("peso") - pl.col("peso_b")).abs() <= 100),
    ),
    "SINASC→SIH": (
        "nasc da mãe + parto dentro da internação",
        ["nasc", "data_evento"],
        ["nasc", "inter", "data_evento"],
        _igual("nasc")
        & (pl.col("data_evento") >= pl.col("inter_b"))
        & (pl.col("data_evento") <= pl.col("data_evento_b")),
    ),
}
B_POR_REGISTRO = {"SINASC→SIH"}  # B do Splink = b_detalhe (uma linha por internação)
FORA = dict.fromkeys(
    ["DOMAT→SIH", "SINASC→SIH"], "fora do Splink e do 06: só no original reproduzido"
)


def dois_passos(
    par: u.Par, pontuados: pl.DataFrame, a: pl.DataFrame
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """Passo 1 (Splink >= 0,9), passo 2 (zona cinzenta + regra) e os rejeitados da zona cinzenta."""
    _, colunas_a, colunas_b, regra = REGRAS[par.nome]
    p1 = u.um_para_um(pontuados, u.LIMIAR_SPLINK)
    cinza = (
        pontuados.filter((pl.col("prob") >= u.LIMIAR_CINZA) & (pl.col("prob") < u.LIMIAR_SPLINK))
        .join(p1.select("id"), on="id", how="anti")
        .join(p1.select("id_b"), on="id_b", how="anti")
    )
    tabela_b = par.b_detalhe if par.nome in B_POR_REGISTRO else par.b
    linhas_b = tabela_b.with_row_index("uid").select(
        pl.col("uid").cast(pl.UInt32), *[pl.col(c).alias(f"{c}_b") for c in colunas_b]
    )
    candidatos = cinza.join(a.select("id", *colunas_a), on="id").join(
        linhas_b, left_on="uid_b", right_on="uid"
    )
    aceitos = candidatos.filter(regra.fill_null(False))
    p2 = u.um_para_um(aceitos.select("id", "id_b", "uid_b", "prob"), u.LIMIAR_CINZA)
    rejeitados = cinza.join(p2.select("id", "id_b"), on=["id", "id_b"], how="anti")
    return p1, p2, rejeitados


def amostra(par: u.Par, grupos: dict[str, pl.DataFrame]) -> pl.DataFrame:
    partes = []
    for grupo, n in AMOSTRA.items():
        pares = grupos[grupo].unique(["id", "id_b"]).sort(["id", "id_b"])
        pares = pares.sample(n=min(n, pares.height), seed=SEMENTE)
        detalhe = u.detalhar(pares.select("id", "id_b", "prob"), par.a, par.b_detalhe)
        partes.append(detalhe.select(pl.lit(grupo).alias("grupo"), pl.all()))
    tabela = pl.concat(partes, how="diagonal_relaxed")
    return tabela.with_columns(pl.lit("").alias("revisao"), pl.lit("").alias("comentario"))


def rodar_par(par: u.Par, derivados: Path, resultados: Path) -> list[dict]:
    s = u.slug(par.nome)
    reais = pl.read_parquet(derivados / f"05_pontuados_{s}_real.parquet")
    por_acaso = pl.read_parquet(derivados / f"05_pontuados_{s}_controle.parquet")
    p1, p2, rejeitados = dois_passos(par, reais, par.a)
    zona = reais.filter((pl.col("prob") >= u.LIMIAR_CINZA) & (pl.col("prob") < u.LIMIAR_SPLINK))
    zona = zona.join(p1.select("id"), on="id", how="anti").join(
        p1.select("id_b"), on="id_b", how="anti"
    )
    if zona.height == 0:
        print(f"{par.nome}: zona vazia (nenhum candidato entre 0,5 e 0,9); o 06 não roda")
        return u.linhas(par.nome, METODO, None, {"zona_0.5_0.9": 0, "situacao": "zona vazia"})
    c1, c2, _ = dois_passos(par, por_acaso, par.desloca(par.a))
    passos = u.tabela_passos(
        [
            {
                "passo": 1,
                "chaves": f"Splink, prob >= {u.LIMIAR_SPLINK}",
                "pares": p1.height,
                "pares_controle": c1.height,
            },
            {
                "passo": 2,
                "chaves": f"zona cinzenta + {REGRAS[par.nome][0]}",
                "pares": p2.height,
                "pares_controle": c2.height,
            },
        ]
    )
    pares = pl.concat(
        [
            p1.select("id", "id_b", pl.lit(1, dtype=pl.Int32).alias("passo"), "prob"),
            p2.select("id", "id_b", pl.lit(2, dtype=pl.Int32).alias("passo"), "prob"),
        ]
    )
    linhas, marcados = u.avaliar(par, METODO, pares.select("id", "id_b", "passo"), passos)
    linhas += u.linhas(par.nome, METODO, None, {"zona_0.5_0.9": zona.height, "situacao": "rodou"})
    marcados.join(pares.select("id", "id_b", "prob"), on=["id", "id_b"]).write_parquet(
        derivados / f"06_pares_{s}.parquet"
    )
    revisao = amostra(par, {"passo 1": p1, "passo 2": p2, "zona cinzenta rejeitada": rejeitados})
    revisao.write_csv(resultados / f"06_amostra_revisao_{s}.csv")
    print(f"{par.nome}\n{passos}\namostra para revisão: {revisao.height} linhas")
    return linhas


def main(derivados: Path, resultados: Path) -> pl.DataFrame:
    u.limpar(derivados, "06")
    pares = u.montar_pares(u.ler_tabelas(derivados))
    todas = []
    for nome in u.PARES:
        par = pares[nome]
        if nome in FORA:
            todas += u.nao_executado(nome, METODO, FORA[nome])
            continue
        if isinstance(par, str):
            todas += u.nao_executado(nome, METODO, par)
            continue
        if not (derivados / f"05_pontuados_{u.slug(nome)}_real.parquet").exists():
            todas += u.nao_executado(nome, METODO, "o 05 não pontuou este par")
            continue
        try:
            todas += rodar_par(par, derivados, resultados)
        except Exception as erro:  # um par com erro não para os outros
            traceback.print_exc()
            todas += u.nao_executado(nome, METODO, f"{type(erro).__name__}: {str(erro)[:200]}")
    tabela = u.gravar_resultado(todas, resultados / "06_resultado.csv")
    resumo = u.resumo_largo(tabela)
    resumo.write_csv(resultados / "06_resumo.csv")
    print(resumo)
    return tabela


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_width_chars(200)
    main(u.DERIVADOS, u.RESULTADOS)
