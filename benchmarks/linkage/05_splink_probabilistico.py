"""05 · Linkage probabilístico (Fellegi-Sunter, Splink 4 + DuckDB), redesenhado depois da auditoria.

Redesenho pós-auditoria, aprovado em 2026-12-09. Para o Splink deixar
de ser a cascata com outro nome:

- comparações em níveis, com variáveis além das chaves da cascata (tabela abaixo);
- nascimento em 3 níveis: exato / parecido (dia e mês trocados, 1 dígito ou ±1 ano) / outro;
- fora do modelo: a variável de validação de cada par (município de residência no
  SIH → SIM, tipo de parto no SIM → SINASC, cap. XV no SINASC → SIH) e as idades
  calculadas do nascimento;
- bloqueios R1–R4 por par, só para gerar os candidatos da predição;
- **desvio do desenho aprovado (2026-12-10)**: o EM treina em regras próprias,
  apertadas (`treino`), separadas das de predição. Com o EM nas regras largas de predição
  (município + mês do nascimento; estab + sexo), o EM convergia para a classe errada: no
  SIM → SINASC, o m do nascimento exato ficava 0,02 e nenhum dos 117 pares do original
  passava de 0,5; com regras apertadas, 0,94 e 116 de 117. Cuidados: cada comparação treina
  em pelo menos uma regra que não a usa, e nenhuma regra de treino é igual a uma chave da
  cascata (os dois são conferidos e registrados: resultados/05_treino_em.csv; o m e o u
  finais de cada nível: resultados/05_m_u.csv);
- λ pela premissa de cobertura, sem a regra da cascata: λ = cobertura × |A| ÷ (|A| × |B|),
  com SIH → SIM 95%, SIM → SINASC 80%, SINASC → SIH 85%; sensibilidade com λ × 0,5 e × 2
  (o mesmo modelo, só o λ muda: o peso de cada par soma log2 da razão das chances);
- raça lida do lake, juntada por id, com checagem linha a linha (utils_linkage.ler_racas);
  se uma linha não bate, o script para;
- fora do Splink, só no original reproduzido: DOMAT → SIH (19 registros não treinam o EM) e
  SINASC → SIH (2026-12-10: o EM não converge com 3 comparações informativas; 5
  conjuntos de regras de treino testados, m do nascimento da mãe entre 0,003 e 0,03).

| Par | Bloqueios (predição) | Comparações |
|---|---|---|
| SIH → SIM | R1 ano do nascimento + sexo; R2 data do evento; R3 estab + mês do evento; R4 dia e mês do nascimento | nascimento; sexo; data do evento 0 / ±1 / ±7 / outro; estab; município de ocorrência; CID 4 car. / 3 car. / capítulo / outro; raça |
| SIM → SINASC | R1 nascimento; R2 município + mês do nascimento; R3 estab + sexo | nascimento; sexo; município; estab; peso exato / ±50 g / ±250 g / outro; idade da mãe exata / ±1 / ±3 / outro; semanas de gestação exata / ±1 / ±2 / outro; tipo de gravidez; raça; município de ocorrência |
| SINASC → SIH | R1 nascimento da mãe + estab; R2 nascimento da mãe + mês do parto = mês da internação; R3 estab + dia do parto = dia da internação; R4 dia e mês do nascimento da mãe + estab | nascimento da mãe; estab; parto dentro da internação / até 1 dia fora / até 7 dias fora / outro; município de residência; município de ocorrência; raça da mãe (racacormae × raca_cor) |

No SINASC → SIH, B passa a uma linha por internação (antes, uma por dia internado).

Regras de treino do EM: SIH → SIM nascimento + sexo; data do evento + estab. SIM → SINASC
nascimento; peso + idade da mãe + sexo. SINASC → SIH nascimento da mãe + estab; dia do
parto = dia da internação + município de residência.

u por amostragem aleatória (semente fixa). O par vem do 1:1 único (utils_linkage.um_para_um)
com probabilidade >= 0,9. Controle negativo: o MESMO modelo em A com o nascimento + 35
dias (−35 no SIM → SINASC para quem nasceu depois de 26/11), com o mesmo 1:1 e limiar.

Entradas: <DERIVADOS>/03_*.parquet e o lake do 02 (raça). Saídas: resultados/05_resultado.csv
e 05_resumo.csv; <DERIVADOS>/05_pares_<par>.parquet, 05_pontuados_<par>_{real,controle}.parquet
(candidatos com probabilidade >= 0,3 no λ principal, para o 06 e a sensibilidade do λ) e
05_modelo_<par>.json.

Rodar (venv do benchmark):
    python -I -B -X utf8 05_splink_probabilistico.py
"""

from __future__ import annotations

import json
import logging
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import duckdb  # noqa: E402
import polars as pl  # noqa: E402
import splink.comparison_level_library as cll  # noqa: E402
import splink.comparison_library as cl  # noqa: E402
import utils_linkage as u  # noqa: E402
from splink import DuckDBAPI, Linker, SettingsCreator, block_on  # noqa: E402

METODO = "splink"
LIMIAR = u.LIMIAR_SPLINK
LIMIAR_CINZA = u.LIMIAR_CINZA
LIMIAR_GRAVAR = 0.3  # com λ × 2, a prob 0,5 equivale a ~0,33 no λ principal
FATORES_LAMBDA = [1, 0.5, 2]  # o 1º é o principal
SEMENTE = 2022
MAX_PARES_U = 1e6
COBERTURA = {"SIH→SIM": 0.95, "SIM→SINASC": 0.80, "SINASC→SIH": 0.85}  # premissa nossa
FORA_DO_SPLINK = {
    "DOMAT→SIH": "fora do Splink (19 registros não treinam o EM): só no original reproduzido",
    # decisão de 2026-12-10; a configuração do par fica em CONFIG só para repetir o diagnóstico
    "SINASC→SIH": "fora do Splink: EM não converge com 3 comparações informativas; 5 conjuntos de regras de treino testados, m do nascimento da mãe entre 0,003 e 0,03",
}

logging.getLogger("splink").setLevel(logging.WARNING)


# ---------------------------------------------------------------- comparações
def _custom(sql: str, rotulo: str, nulo: bool = False):
    nivel = cll.CustomLevel(sql, rotulo, base_dialect_str="duckdb")
    return nivel.configure(is_null_level=True) if nulo else nivel


def niveis_nascimento(esq: str, dir_: str) -> dict[str, str]:
    """Os níveis intermediários do nascimento, em SQL do DuckDB (esq e dir_: as duas colunas)."""
    return {
        "dia e mês trocados": f"day({esq}) = month({dir_}) AND month({esq}) = day({dir_}) AND year({esq}) = year({dir_})",
        "1 dígito": f"hamming(strftime({esq}, '%Y%m%d'), strftime({dir_}, '%Y%m%d')) = 1",
        "±1 ano": f"month({esq}) = month({dir_}) AND day({esq}) = day({dir_}) AND abs(year({esq}) - year({dir_})) = 1",
    }


def nascimento(coluna: str = "nasc"):
    """Exato / parecido / outro. "Parecido" junta dia e mês trocados, 1 dígito e ±1 ano:
    separados, os níveis não apareciam nos pares e o m ficava no padrão do Splink
    (decisão de 2026-12-09)."""
    parecido = " OR ".join(
        f"({sql})" for sql in niveis_nascimento(f"{coluna}_l", f"{coluna}_r").values()
    )
    return cl.CustomComparison(
        [
            cll.NullLevel(coluna),
            cll.ExactMatchLevel(coluna),
            _custom(parecido, "parecido (dia e mês trocados, 1 dígito ou ±1 ano)"),
            cll.ElseLevel(),
        ],
        output_column_name=coluna,
    )


def data_em_niveis(coluna: str, dias: list[int]):
    return cl.CustomComparison(
        [
            cll.NullLevel(coluna),
            cll.ExactMatchLevel(coluna),
            *[
                cll.AbsoluteDateDifferenceLevel(
                    coluna, input_is_string=False, threshold=d, metric="day"
                )
                for d in dias
            ],
            cll.ElseLevel(),
        ],
        output_column_name=coluna,
    )


def numero_em_niveis(coluna: str, tolerancias: list[int]):
    return cl.CustomComparison(
        [
            cll.NullLevel(coluna),
            cll.ExactMatchLevel(coluna),
            *[cll.AbsoluteDifferenceLevel(coluna, t) for t in tolerancias],
            cll.ElseLevel(),
        ],
        output_column_name=coluna,
    )


def cid_em_niveis():
    return cl.CustomComparison(
        [
            cll.NullLevel("cid"),
            _custom("substr(cid_l, 1, 4) = substr(cid_r, 1, 4)", "4 caracteres"),
            _custom("substr(cid_l, 1, 3) = substr(cid_r, 1, 3)", "3 caracteres"),
            _custom("cap_l = cap_r", "mesmo capítulo"),
            cll.ElseLevel(),
        ],
        output_column_name="cid",
    )


def parto_na_internacao():
    """A tem `parto` (e inter/saida nulos); B tem `inter` e `saida` (e parto nulo)."""
    parto, inter, saida = (
        "COALESCE(parto_l, parto_r)",
        "COALESCE(inter_l, inter_r)",
        "COALESCE(saida_l, saida_r)",
    )
    return cl.CustomComparison(
        [
            _custom(f"{parto} IS NULL OR {inter} IS NULL", "sem data", nulo=True),
            _custom(f"{parto} BETWEEN {inter} AND {saida}", "dentro da internação"),
            _custom(
                f"{parto} BETWEEN {inter} - INTERVAL 1 DAY AND {saida} + INTERVAL 1 DAY",
                "até 1 dia fora",
            ),
            _custom(
                f"{parto} BETWEEN {inter} - INTERVAL 7 DAY AND {saida} + INTERVAL 7 DAY",
                "até 7 dias fora",
            ),
            cll.ElseLevel(),
        ],
        output_column_name="parto_internacao",
    )


# ---------------------------------------------------------------- os pares
def _texto_data(coluna: str, formato: str) -> pl.Expr:
    return pl.col(coluna).dt.strftime(formato)


def _datas_nulas(*colunas: str) -> list[pl.Expr]:
    return [pl.lit(None, pl.Date).alias(c) for c in colunas]


# par → lado A e lado B (colunas no mesmo nome), colunas de bloqueio derivadas, regras e comparações
CONFIG = {
    "SIH→SIM": {
        "lado_a": lambda t: t.select(
            "id", "nasc", "sexo", "data_evento", "estab", "mun_evento", "cid", "cap", "raca"
        ),
        "lado_b": lambda t: t.select(
            "id", "nasc", "sexo", "data_evento", "estab", "mun_evento", "cid", "cap", "raca"
        ),
        "b": "b",
        "derivadas": lambda: [
            pl.col("nasc").dt.year().alias("ano_nasc"),
            _texto_data("nasc", "%m%d").alias("dm_nasc"),
            _texto_data("data_evento", "%Y-%m").alias("mes_evento"),
        ],
        "bloqueio": [
            ("ano_nasc", "sexo"),
            ("data_evento",),
            ("estab", "mes_evento"),
            ("dm_nasc",),
        ],
        "treino": [("nasc", "sexo"), ("data_evento", "estab")],
        "comparacoes": lambda: [
            nascimento(),
            cl.ExactMatch("sexo"),
            data_em_niveis("data_evento", [1, 7]),
            cl.ExactMatch("estab"),
            cl.ExactMatch("mun_evento"),
            cid_em_niveis(),
            cl.ExactMatch("raca"),
        ],
    },
    "SIM→SINASC": {
        "lado_a": lambda t: t.select(
            "id",
            "nasc",
            "sexo",
            "mun",
            "estab",
            "peso",
            "idademae",
            "semagestac",
            "gravidez",
            "raca",
            "mun_evento",
        ),
        "lado_b": lambda t: t.select(
            "id",
            "nasc",
            "sexo",
            "mun",
            "estab",
            "peso",
            "idademae",
            "semagestac",
            "gravidez",
            "raca",
            "mun_evento",
        ),
        "b": "b",
        "derivadas": lambda: [_texto_data("nasc", "%Y-%m").alias("mes_nasc")],
        "bloqueio": [("nasc",), ("mun", "mes_nasc"), ("estab", "sexo")],
        "treino": [("nasc",), ("peso", "idademae", "sexo")],
        "comparacoes": lambda: [
            nascimento(),
            cl.ExactMatch("sexo"),
            cl.ExactMatch("mun"),
            cl.ExactMatch("estab"),
            numero_em_niveis("peso", [50, 250]),
            numero_em_niveis("idademae", [1, 3]),
            numero_em_niveis("semagestac", [1, 2]),
            cl.ExactMatch("gravidez"),
            cl.ExactMatch("raca"),
            cl.ExactMatch("mun_evento"),
        ],
    },
    "SINASC→SIH": {
        # A: os partos (nascimento da mãe, data do parto); B: uma linha por internação de mulher.
        "lado_a": lambda t: t.select(
            "id",
            "nasc",
            "estab",
            pl.col("data_evento").alias("parto"),
            *_datas_nulas("inter", "saida"),
            "mun",
            "mun_evento",
            pl.col("raca_mae").alias("raca"),
        ),
        "lado_b": lambda t: t.select(
            "id",
            "nasc",
            "estab",
            *_datas_nulas("parto"),
            "inter",
            pl.col("data_evento").alias("saida"),
            "mun",
            "mun_evento",
            "raca",
        ),
        "b": "b_detalhe",
        "derivadas": lambda: [
            _texto_data("nasc", "%m%d").alias("dm_nasc"),
            pl.coalesce("parto", "inter").alias("dia"),
            pl.coalesce("parto", "inter").dt.strftime("%Y-%m").alias("mes"),
        ],
        "bloqueio": [("nasc", "estab"), ("nasc", "mes"), ("estab", "dia"), ("dm_nasc", "estab")],
        "treino": [("nasc", "estab"), ("dia", "mun")],
        "comparacoes": lambda: [
            nascimento(),
            cl.ExactMatch("estab"),
            parto_na_internacao(),
            cl.ExactMatch("mun"),
            cl.ExactMatch("mun_evento"),
            cl.ExactMatch("raca"),
        ],
    },
}


def preparar(t: pl.DataFrame, lado, cfg: dict) -> pl.DataFrame:
    """Um lado do par: id (registro), uid (linha), as colunas comparadas e as de bloqueio."""
    return (
        lado(t)
        .with_columns(pl.col("id").cast(pl.UInt32), *cfg["derivadas"]())
        .with_row_index("uid")
    )


def entradas(par: u.Par, cfg: dict) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """A, B e A do controle negativo (deslocado ANTES de derivar as colunas de bloqueio)."""
    b_tabela = par.b_detalhe if cfg["b"] == "b_detalhe" else par.b
    a = preparar(par.a, cfg["lado_a"], cfg)
    a_controle = preparar(par.desloca(par.a), cfg["lado_a"], cfg)
    b = preparar(b_tabela, cfg["lado_b"], cfg)
    return a, b, a_controle


# ---------------------------------------------------------------- treino e predição
class Avisos(logging.Handler):
    """Junta os avisos do Splink (ex.: "m values not fully trained")."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.mensagens: list[str] = []

    def emit(self, registro):
        texto = " ".join(registro.getMessage().split())
        if texto and texto not in self.mensagens:
            self.mensagens.append(texto)


def conexao(a: pl.DataFrame, b: pl.DataFrame) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for nome, tabela in (("tab_a", a), ("tab_b", b)):
        con.register(f"{nome}_arrow", tabela.to_arrow())
        con.execute(f"CREATE TABLE {nome} AS SELECT * FROM {nome}_arrow")
    return con


def linker(modelo, a: pl.DataFrame, b: pl.DataFrame) -> Linker:
    return Linker(
        ["tab_a", "tab_b"],
        modelo,
        db_api=DuckDBAPI(conexao(a, b)),
        input_table_aliases=["a", "b"],
        set_up_basic_logging=False,
    )


def treinar(a: pl.DataFrame, b: pl.DataFrame, cfg: dict, lam: float) -> tuple[dict, list[str]]:
    """λ fixo (premissa), u por amostragem, m por EM em cada regra de bloqueio."""
    coletor = Avisos()
    logging.getLogger("splink").addHandler(coletor)
    avisos = []
    try:
        settings = SettingsCreator(
            link_type="link_only",
            unique_id_column_name="uid",
            comparisons=cfg["comparacoes"](),
            blocking_rules_to_generate_predictions=[block_on(*r) for r in cfg["bloqueio"]],
            probability_two_random_records_match=lam,
            additional_columns_to_retain=["id"],
            retain_intermediate_calculation_columns=False,
        )
        lk = linker(settings, a, b)
        lk.training.estimate_u_using_random_sampling(max_pairs=MAX_PARES_U, seed=SEMENTE)
        for regra in cfg["treino"]:
            try:
                lk.training.estimate_parameters_using_expectation_maximisation(block_on(*regra))
            except Exception as erro:  # EM sem pares suficientes
                avisos.append(f"EM em {'+'.join(regra)} não rodou: {type(erro).__name__}: {erro}")
        modelo = lk.misc.save_model_to_json()
    finally:
        logging.getLogger("splink").removeHandler(coletor)
    if not math.isclose(modelo["probability_two_random_records_match"], lam, rel_tol=1e-9):
        avisos.append(
            f"o λ mudou no treino: {modelo['probability_two_random_records_match']} (premissa {lam})"
        )
    avisos += [m for m in coletor.mensagens if "not" in m.lower() and "train" in m.lower()]
    return modelo, avisos


def ler_predicao(predicao) -> pl.DataFrame:
    """Predição como id, uid_b, id_b, mw (match weight), prob."""
    p = pl.from_pandas(predicao.as_pandas_dataframe())
    vazio = pl.DataFrame(
        schema={
            "id": pl.UInt32,
            "uid_b": pl.UInt32,
            "id_b": pl.UInt32,
            "mw": pl.Float64,
            "prob": pl.Float64,
        }
    )
    if p.height == 0:
        return vazio
    a_esquerda = pl.col("source_dataset_l") == "a"
    return p.select(
        pl.when(a_esquerda)
        .then(pl.col("id_l"))
        .otherwise(pl.col("id_r"))
        .cast(pl.UInt32)
        .alias("id"),
        pl.when(a_esquerda)
        .then(pl.col("uid_r"))
        .otherwise(pl.col("uid_l"))
        .cast(pl.UInt32)
        .alias("uid_b"),
        pl.when(a_esquerda)
        .then(pl.col("id_r"))
        .otherwise(pl.col("id_l"))
        .cast(pl.UInt32)
        .alias("id_b"),
        pl.col("match_weight").cast(pl.Float64).alias("mw"),
        pl.col("match_probability").cast(pl.Float64).alias("prob"),
    )


def pontuar(modelo: dict, a: pl.DataFrame, b: pl.DataFrame) -> pl.DataFrame:
    return ler_predicao(
        linker(modelo, a, b).inference.predict(threshold_match_probability=LIMIAR_GRAVAR)
    )


def com_lambda(pontuados: pl.DataFrame, lam: float, fator: float) -> pl.DataFrame:
    """A probabilidade com λ × fator: o peso soma log2 da razão das chances a priori."""
    if fator == 1:
        return pontuados
    novo = lam * fator
    soma = math.log2(novo / (1 - novo)) - math.log2(lam / (1 - lam))
    return pontuados.with_columns((pl.col("mw") + soma).alias("mw")).with_columns(
        (1 / (1 + (2.0 ** (-pl.col("mw"))))).alias("prob")
    )


def zona_cinzenta(pontuados: pl.DataFrame, passo_1: pl.DataFrame) -> pl.DataFrame:
    """Candidatos com 0,5 <= prob < 0,9 entre os registros que o passo 1 deixou sem par."""
    return (
        pontuados.filter((pl.col("prob") >= LIMIAR_CINZA) & (pl.col("prob") < LIMIAR))
        .join(passo_1.select("id"), on="id", how="anti")
        .join(passo_1.select("id_b"), on="id_b", how="anti")
    )


def sufixo(fator: float) -> str:
    return f"_lambda_x{fator:g}"


# coluna de bloqueio derivada → a comparação que ela fixa
DERIVADA_DE = {
    "ano_nasc": "nasc",
    "dm_nasc": "nasc",
    "mes_nasc": "nasc",
    "mes_evento": "data_evento",
    "dia": "parto_internacao",
    "mes": "parto_internacao",
    "cap": "cid",
}
# para comparar uma regra com as chaves da cascata (o dia do parto é a data_evento da cascata)
NOME_NA_CASCATA = {"dia": "data_evento"}


def relatorio_treino(
    nome: str, cfg: dict, modelo: dict, passos_cascata: list[list[str]]
) -> tuple[list[dict], list[dict], list[str]]:
    """Tabela comparação × regra de treino (livre / fixada), o m e o u finais de cada nível,
    e os avisos dos dois cuidados: (a) comparação sem regra de treino que a deixe livre;
    (b) regra de treino igual a uma chave da cascata."""
    comparacoes = [c["output_column_name"] for c in modelo["comparisons"]]
    treino, avisos = [], []
    for c in comparacoes:
        livre_em = 0
        for regra in cfg["treino"]:
            fixa = {DERIVADA_DE.get(col, col) for col in regra}
            livre = c not in fixa
            livre_em += livre
            treino.append(
                {
                    "par": nome,
                    "comparacao": c,
                    "regra_treino": " + ".join(regra),
                    "no_treino": "livre (m estimado)" if livre else "fixada",
                }
            )
        if livre_em == 0:
            avisos.append(f"cuidado (a): {c} não fica livre em nenhuma regra de treino")
    chaves = [set(k) for k in passos_cascata]
    for regra in cfg["treino"]:
        if {NOME_NA_CASCATA.get(col, col) for col in regra} in chaves:
            avisos.append(
                f"cuidado (b): a regra de treino {' + '.join(regra)} é uma chave da cascata"
            )
    m_u = []
    for comp in modelo["comparisons"]:
        for nivel in comp["comparison_levels"]:
            if nivel.get("is_null_level"):
                continue
            m, u_ = nivel.get("m_probability"), nivel.get("u_probability")
            m_u.append(
                {
                    "par": nome,
                    "comparacao": comp["output_column_name"],
                    "nivel": nivel.get("label_for_charts"),
                    "m": None if m is None else round(m, 4),
                    "u": None if u_ is None else round(u_, 6),
                    "log2_m_u": round(math.log2(m / u_), 2) if m and u_ else None,
                }
            )
    return treino, m_u, avisos


# ---------------------------------------------------------------- um par
def rodar_par(par: u.Par, derivados: Path, relatorio: dict) -> list[dict]:
    cfg = CONFIG[par.nome]
    a, b, a_controle = entradas(par, cfg)
    lam = COBERTURA[par.nome] * a.height / (a.height * b.height)
    modelo, avisos = treinar(a, b, cfg, lam)
    treino, m_u, cuidados = relatorio_treino(par.nome, cfg, modelo, par.passos)
    relatorio["treino"] += treino
    relatorio["m_u"] += m_u
    avisos += cuidados
    reais, por_acaso = pontuar(modelo, a, b), pontuar(modelo, a_controle, b)
    s = u.slug(par.nome)
    (derivados / f"05_modelo_{s}.json").write_text(
        json.dumps(modelo, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    reais.write_parquet(derivados / f"05_pontuados_{s}_real.parquet")
    por_acaso.write_parquet(derivados / f"05_pontuados_{s}_controle.parquet")

    extras = {
        "cobertura_premissa": COBERTURA[par.nome],
        "lambda": f"{lam:.3e}",
        "registros_B": b.height,
    }
    for fator in FATORES_LAMBDA:
        achados = u.um_para_um(com_lambda(reais, lam, fator), LIMIAR)
        achados_controle = u.um_para_um(com_lambda(por_acaso, lam, fator), LIMIAR)
        if fator != 1:
            extras[f"pares{sufixo(fator)}"] = achados.height
            extras[f"pares_controle{sufixo(fator)}"] = achados_controle.height
            extras[f"pct_acaso{sufixo(fator)}"] = (
                round(100 * achados_controle.height / achados.height, 1)
                if achados.height
                else None
            )
            continue
        passos = u.tabela_passos(
            [
                {
                    "passo": 1,
                    "chaves": f"Splink, prob >= {LIMIAR}",
                    "pares": achados.height,
                    "pares_controle": achados_controle.height,
                }
            ]
        )
        linhas, pares = u.avaliar(
            par,
            METODO,
            achados.select("id", "id_b", pl.lit(1, dtype=pl.Int32).alias("passo")),
            passos,
        )
        pares.join(achados.select("id", "id_b", "prob"), on=["id", "id_b"]).write_parquet(
            derivados / f"05_pares_{s}.parquet"
        )
        extras["zona_0.5_0.9"] = zona_cinzenta(reais, achados).height
    linhas += u.linhas(par.nome, METODO, None, extras)
    for aviso in avisos:
        print(f"{par.nome}: {aviso}")
        linhas.append(
            {
                "par": par.nome,
                "metodo": METODO,
                "passo": "total",
                "metrica": "aviso",
                "valor": aviso[:300],
            }
        )
    print(f"{par.nome}: λ = {lam:.3e}; |A| = {a.height}, |B| = {b.height}\n{passos}\n{extras}")
    return linhas


def gravar_relatorio(relatorio: dict, resultados: Path, etapa: str) -> None:
    """NN_treino_em.csv (comparação × regra de treino, em largo) e NN_m_u.csv."""
    if relatorio["treino"]:
        largo = pl.DataFrame(relatorio["treino"]).pivot(
            on="regra_treino",
            index=["par", "comparacao"],
            values="no_treino",
            aggregate_function="first",
        )
        largo.write_csv(resultados / f"{etapa}_treino_em.csv")
        with pl.Config(tbl_rows=-1, tbl_cols=-1, tbl_width_chars=250):
            print(largo)
    if relatorio["m_u"]:
        pl.DataFrame(relatorio["m_u"]).write_csv(resultados / f"{etapa}_m_u.csv")


def main(derivados: Path, resultados: Path, lake: str) -> pl.DataFrame:
    u.limpar(derivados, "05")
    t = u.ler_tabelas(derivados)
    racas = u.ler_racas(lake, t)  # para com erro se uma linha não bate
    t = {
        **t,
        **{n: u.com_capitulo(t[n], "cid", "cap", t["capitulo_cid"]) for n in ("sim_p", "sih_p")},
    }
    pares = u.montar_pares(t, racas)
    todas = []
    relatorio = {"treino": [], "m_u": []}
    for nome in u.PARES:
        par = pares[nome]
        if nome in FORA_DO_SPLINK:
            todas += u.nao_executado(nome, METODO, FORA_DO_SPLINK[nome])
            continue
        if isinstance(par, str):
            todas += u.nao_executado(nome, METODO, par)
            continue
        try:
            todas += rodar_par(par, derivados, relatorio)
        except Exception as erro:  # um par com erro não para os outros
            traceback.print_exc()
            todas += u.nao_executado(nome, METODO, f"{type(erro).__name__}: {str(erro)[:200]}")
    tabela = u.gravar_resultado(todas, resultados / "05_resultado.csv")
    resumo = u.resumo_largo(tabela)
    resumo.write_csv(resultados / "05_resumo.csv")
    gravar_relatorio(relatorio, resultados, "05")
    print(resumo)
    return tabela


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_width_chars(200)
    main(u.DERIVADOS, u.RESULTADOS, f"ducklake:{u.LAKE_ESPELHO}/lake.ducklake")
