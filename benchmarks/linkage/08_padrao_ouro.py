"""08 · Padrão-ouro: linkage só com chaves demográficas em bases que têm identificador publicado.

Pergunta: quando um identificador publicado diz quem é quem, quantos pares verdadeiros a
cascata (04), o Splink (05) e o pós-processado (06) acham usando SÓ campos demográficos?

1. Candidatos (resultados/08_candidatos.csv): pares de bases de RR 2022 no lake do 02 com
   identificador publicado (SIH SP → RD e RJ → RD pelo n_aih; famílias do SIA entre si
   pelo CNS criptografado), os campos demográficos em comum, o preenchimento deles e
   quantos pares verdadeiros (mesmo identificador nas duas bases) existem.
2. Nos pares de ESCOLHIDOS, os três métodos com as chaves de CHAVES. O identificador nunca
   é chave, variável do Splink nem regra do pós-processado: só confere o resultado.
3. Por par e método: VP, FP, FN, sensibilidade e VPP com IC 95% (Wilson) e o % por acaso
   do controle negativo, em dois conjuntos: "régua" (os passos que a régua mantém) e
   "todos" (todos os pares achados, antes de tirar os passos reprovados; mostra se o %
   por acaso do controle estima os falsos positivos de verdade). Para o Splink, a curva
   sensibilidade × VPP com o limiar de 0,5 a 0,99 (cada limiar com o mesmo 1:1 por melhor
   escore mútuo do 05; o 05 só guarda candidatos com probabilidade >= 0,5).

O CNS criptografado é padrão-ouro imperfeito: na evidência do repo, o sexo concorda em 96%
a 100% entre registros com o mesmo CNS. Parte dos "falsos positivos" pode ser verdadeira.

Unidade: uma linha por identificador em cada base (a pessoa no SIA, a AIH no SIH), com o
valor mais frequente de cada campo (no empate, o menor). Sensibilidade = VP ÷ todos os pares
verdadeiros, inclusive os que têm campo vazio.

Redesenho pós-auditoria (2026-12-09), refeito com o novo 05:
- Splink com níveis e os bloqueios do desenho: PS → BPA-I nascimento; idade + sexo + município;
  dia e mês do nascimento + sexo. AD → BPA-I idade + sexo + município; idade + raça +
  município; idade + sexo + raça. ATD → AM CEP; idade + sexo; município + sexo + raça.
  No AD → BPA-I, uma 4ª regra sem idade (sexo + município + raça), para o EM estimar o m
  da idade (as três do desenho têm idade);
- como no 05 (desvio do desenho aprovado, 2026-12-10), o EM treina em regras próprias,
  separadas das de predição: PS → BPA-I nascimento; município + sexo + raça
  (a única sem nascimento nem idade, que sai dele). AD → BPA-I idade + sexo; sexo + município + raça; idade + município + raça
  (sem campo fino, todas são largas). ATD → AM CEP; idade + sexo + raça. Nenhuma é chave da
  cascata; comparação × regra em resultados/08_treino_em.csv e m/u em 08_m_u.csv;
- λ = cobertura × |A| ÷ (|A| × |B|) com cobertura de 50% (COBERTURA_08): premissa nossa,
  aprovada em 2026-12-09, sem olhar o identificador.
  Sensibilidade com λ × 0,5 e × 2. A cobertura verdadeira (verdadeiros ÷ |A|) só aparece
  ao lado, para comparar;
- controle negativo: nascimento + 35 dias (PS → BPA-I); nas APAC, sem nascimento, idade + 2
  anos é o principal e idade + 1 a sensibilidade (coluna `controle`). O + 2 diverge do
  CONTEXT.md ("age by 1"): com idade ±1 como nível do Splink, + 1 cai no nível "quase igual";
- o 06 só roda se a zona 0,5–0,9 tiver candidatos; a curva do Splink, idem, e só se o EM
  convergiu;
- onde o EM não convergiu (NAO_CONVERGIU: AD → BPA-I e ATD → AM), as tabelas e figuras do 09
  dizem "não convergiu (m implausível)" em vez de 0 pares (coluna `situacao_splink`). No
  PS → BPA-I o EM convergiu, mas nenhum par chega a 0,9.

Entradas: lake do 02 (não citável). Saídas: resultados/08_candidatos.csv, 08_resultado.csv
(formato longo, para a checagem), 08_sensibilidade_vpp.csv e 08_curva_splink.csv.

Rodar (venv do benchmark):
    python -I -B -X utf8 08_padrao_ouro.py
"""

from __future__ import annotations

import importlib.util
import itertools
import math
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

from dataclasses import replace  # noqa: E402

import polars as pl  # noqa: E402
import splink.comparison_library as cl  # noqa: E402
import utils_linkage as u  # noqa: E402

import omnisus as sus  # noqa: E402


def etapa(nome: str):
    """Importa um script NN_*.py desta pasta (o nome começa com dígito)."""
    spec = importlib.util.spec_from_file_location(f"etapa_{nome[:2]}", PASTA / nome)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


m05 = etapa("05_splink_probabilistico.py")
m06 = etapa("06_pos_processamento.py")

SIA = {
    "BPA-I": "sia_bpa_individualizado",
    "PS": "sia_psicossocial",
    "AQ": "sia_apac_quimioterapia",
    "ATD": "sia_apac_tratamento_dialitico",
    "AM": "sia_apac_medicamentos",
    "AD": "sia_apac_laudos_diversos",
    "ACF": "sia_apac_fistula_arteriovenosa",
}
RAAS = {"BPA-I", "PS"}  # têm data de nascimento; as APAC só a idade
CAMPOS = ["nasc", "sexo", "mun", "cep", "raca", "idade"]
MINIMO_VERDADEIROS = 100

# Escolhidos em 2026-12-09 depois de ver 08_candidatos.csv: um por tipo de chave, n >= 100
# verdadeiros, o de mais verdadeiros no tipo. PS → BPA-I (1.262; nascimento), AD → BPA-I
# (2.670; idade, contra 78 mil pessoas) e ATD → AM (331; idade + CEP). Fora: SP → RD (sem
# campo demográfico) e RJ → RD (8 verdadeiros).
ESCOLHIDOS = [("PS", "BPA-I"), ("AD", "BPA-I"), ("ATD", "AM")]

LIMIARES = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 0.99]
COBERTURA_08 = 0.5  # premissa nossa para o λ do 08 (ver o docstring)
# 2026-12-10: o m do EM não bate com o dos pares verdadeiros (08_m_u.csv, m_verdadeiro):
# AD→BPA-I sexo 0,24 contra 0,97 e raça 0,20 contra 0,88; ATD→AM idade 0,13 contra 0,82.
NAO_CONVERGIU = {"AD→BPA-I", "ATD→AM"}


# ---------------------------------------------------------------- leitura do lake
def texto(coluna: str) -> pl.Expr:
    valor = pl.col(coluna).cast(pl.String).str.strip_chars()
    return pl.when(valor != "").then(valor)


def data(coluna: str, formato: str) -> pl.Expr:
    return (
        pl.col(coluna)
        .cast(pl.String)
        .str.strip_chars()
        .str.strptime(pl.Date, formato, strict=False)
    )


def numero(coluna: str) -> pl.Expr:
    return pl.col(coluna).cast(pl.String).str.strip_chars().cast(pl.Int32, strict=False)


def competencia(coluna: str) -> pl.Expr:
    return (pl.col(coluna).cast(pl.String).str.strip_chars() + "01").str.strptime(
        pl.Date, "%Y%m%d", strict=False
    )


def rotulo(t: pl.DataFrame, base: str, coluna: str) -> pl.Expr | None:
    """O rótulo do dicionário (sus.label); None se a coluna não tem rótulos."""
    rotulos = sus.label(base, t.select(pl.col(coluna).unique()))
    if f"{coluna}_rotulo" not in rotulos.columns:
        return None
    mapa = dict(rotulos.select(coluna, f"{coluna}_rotulo").iter_rows())
    return pl.col(coluna).replace_strict(mapa, default=None, return_dtype=pl.String)


def sexo(t: pl.DataFrame, base: str, coluna: str) -> pl.Expr:
    """M ou F pelo rótulo; sem rótulo no dicionário (sexopac do BPA-I), o valor bruto se já for M ou F."""
    r = rotulo(t, base, coluna)
    letra = (texto(coluna) if r is None else r).str.slice(0, 1)
    return pl.when(letra.is_in(["M", "F"])).then(letra).alias("sexo")


def raca(t: pl.DataFrame, base: str, coluna: str) -> pl.Expr:
    """Raça/cor pelo rótulo, em minúsculas; sem informação (ou sem a coluna, como no RD antigo) vira nulo."""
    r = rotulo(t, base, coluna) if coluna in t.columns else None
    if r is None:
        return pl.lit(None, pl.String).alias("raca")
    r = r.str.to_lowercase()
    return pl.when(~r.str.contains("sem inf|ignor")).then(r).alias("raca")


def moda(*colunas: str) -> list[pl.Expr]:
    return [pl.col(c).drop_nulls().mode().sort().first().alias(c) for c in colunas]


def por_identificador(linhas: pl.DataFrame, campos: list[str]) -> pl.DataFrame:
    """Uma linha por identificador; id = ordem do identificador (estável entre execuções)."""
    agregados = moda(*[c for c in campos if c not in ("idade", "primeira")])
    if "idade" in campos:
        agregados.append(pl.col("idade").min())
    if "primeira" in campos:
        agregados.append(pl.col("primeira").min())
    return (
        linhas.drop_nulls("ident")
        .group_by("ident")
        .agg(agregados)
        .sort("ident")
        .with_row_index("id")
        .with_columns(pl.col("id").cast(pl.UInt32))
    )


def pessoas_raas(t: pl.DataFrame, base: str) -> pl.DataFrame:
    """BPA-I e RAAS psicossocial: CNS, nascimento, sexo, município, raça; idade na 1ª competência."""
    linhas = t.select(
        texto("cns_pac").alias("ident"),
        data("dtnasc", "%Y%m%d").alias("nasc"),
        sexo(t, base, "sexopac"),
        texto("munpac").alias("mun"),
        raca(t, base, "racacor"),
        competencia("dt_atend").alias("primeira"),
    )
    pessoas = por_identificador(linhas, ["nasc", "sexo", "mun", "raca", "primeira"])
    dias = (pl.col("primeira") - pl.col("nasc")).dt.total_days()
    return pessoas.with_columns((dias / 365.25).floor().cast(pl.Int32).alias("idade"))


def pessoas_apac(t: pl.DataFrame, base: str) -> pl.DataFrame:
    """APAC: CNS, sexo, CEP, município, raça e a menor idade em anos (sem rótulo de unidade, nula)."""
    unidade = rotulo(t, base, "ap_coidade")
    idade = (
        pl.lit(None, pl.Int32)
        if unidade is None
        else pl.when(unidade == "Anos").then(numero("ap_nuidade"))
    )
    linhas = t.select(
        texto("ap_cnspcn").alias("ident"),
        sexo(t, base, "ap_sexo"),
        texto("ap_ceppcn").alias("cep"),
        texto("ap_munpcn").alias("mun"),
        raca(t, base, "ap_racacor"),
        idade.alias("idade"),
        competencia("ap_cmp").alias("primeira"),
    )
    return por_identificador(linhas, ["sexo", "cep", "mun", "raca", "idade", "primeira"])


def aihs(t: pl.DataFrame, base: str) -> pl.DataFrame:
    """SIH RD e RJ: uma linha por n_aih, com nascimento, sexo, município, CEP e raça."""
    linhas = t.select(
        texto("n_aih").alias("ident"),
        data("nasc", "%Y%m%d").alias("nasc"),
        sexo(t, base, "sexo"),
        texto("munic_res").alias("mun"),
        texto("cep").alias("cep"),
        raca(t, base, "raca_cor"),
    )
    return por_identificador(linhas, ["nasc", "sexo", "mun", "cep", "raca"])


def carregar(lake: str) -> dict[str, pl.DataFrame]:
    """As tabelas por identificador que o lake tem; a base que falta não entra."""
    tabelas = {}
    pedidos = {**{s: (b, pessoas_raas if s in RAAS else pessoas_apac) for s, b in SIA.items()}}
    pedidos["RD"] = ("sih_aih_reduzida", aihs)
    pedidos["RJ"] = ("sih_aih_rejeitada", aihs)
    for sigla, (base, montar) in pedidos.items():
        try:
            t = sus.read(base, years=[u.ANO], ufs=[u.UF], target=lake)
        except Exception as erro:  # base fora do lake
            print(f"{sigla} ({base}): não lida — {type(erro).__name__}: {str(erro)[:120]}")
            continue
        if t.height:
            tabelas[sigla] = montar(t, base)
    try:
        sp = sus.read("sih_servicos_profissionais", years=[u.ANO], ufs=[u.UF], target=lake)
        tabelas["SP"] = por_identificador(sp.select(texto("sp_naih").alias("ident")), [])
    except Exception as erro:
        print(f"SP: não lida — {type(erro).__name__}: {str(erro)[:120]}")
    return tabelas


# ---------------------------------------------------------------- 1. candidatos
def pct(parte: int, total: int) -> float | None:
    return round(100 * parte / total, 1) if total else None


def campos_comuns(a: pl.DataFrame, b: pl.DataFrame) -> list[str]:
    return [
        c
        for c in CAMPOS
        if c in a.columns
        and c in b.columns
        and a[c].null_count() < a.height
        and b[c].null_count() < b.height
    ]


def candidato(nome: str, ident: str, a: pl.DataFrame, b: pl.DataFrame) -> dict:
    comuns = campos_comuns(a, b)
    v = a.join(b, on="ident", suffix="_b")
    linha = {
        "par": nome,
        "identificador": ident,
        "registros_A": a.height,
        "registros_B": b.height,
        "verdadeiros": v.height,
        "campos_comuns": " + ".join(comuns) or "nenhum",
        "preenchimento_A_B": "; ".join(
            f"{c} {pct(a.height - a[c].null_count(), a.height)}/{pct(b.height - b[c].null_count(), b.height)}"
            for c in comuns
        ),
    }
    for c, rotulo_ in (
        ("sexo", "sexo_igual_pct"),
        ("nasc", "nasc_igual_pct"),
        ("idade", "idade_1_ano_pct"),
    ):
        linha[rotulo_] = None
        if c in comuns:
            ambos = v.drop_nulls([c, f"{c}_b"])
            iguais = (
                (pl.col(c) - pl.col(f"{c}_b")).abs() <= 1
                if c == "idade"
                else pl.col(c) == pl.col(f"{c}_b")
            )
            linha[rotulo_] = pct(ambos.filter(iguais).height, ambos.height)
    return linha


def candidatos(t: dict[str, pl.DataFrame]) -> pl.DataFrame:
    linhas = []
    if "RD" in t:
        for sigla in ("SP", "RJ"):
            if sigla in t:
                linhas.append(candidato(f"{sigla}→RD", "n_aih", t[sigla], t["RD"]))
    sia = [s for s in SIA if s in t]
    for x, y in itertools.combinations(sia, 2):
        # B = BPA-I quando ele está no par (a referência da evidência); senão, a base maior.
        a, b = (x, y) if y == "BPA-I" or (x != "BPA-I" and t[x].height <= t[y].height) else (y, x)
        linhas.append(candidato(f"{a}→{b}", "CNS criptografado", t[a], t[b]))
    outras = [s for s in sia if s != "BPA-I"]
    if "BPA-I" in t and outras:
        uniao = pl.concat([t[s].select("ident") for s in outras]).unique()
        v = uniao.join(t["BPA-I"].select("ident"), on="ident").height
        linhas.append(
            {
                "par": "SIA outras→BPA-I",
                "identificador": "CNS criptografado",
                "registros_A": uniao.height,
                "registros_B": t["BPA-I"].height,
                "verdadeiros": v,
                "campos_comuns": "(união de " + ", ".join(outras) + ")",
            }
        )
    return pl.DataFrame(linhas, infer_schema_length=None)


# ---------------------------------------------------------------- 2. as chaves por tipo de par
def desloca_nasc(a: pl.DataFrame) -> pl.DataFrame:
    return u.deslocar(a)  # + 35 dias


def desloca_idade(anos: int):
    def desloca(a: pl.DataFrame) -> pl.DataFrame:
        return a.with_columns(pl.col("idade") + anos)

    return desloca


def _idade_1(expr_a: str = "idade") -> pl.Expr:
    return (pl.col(expr_a) - pl.col(f"{expr_a}_b")).abs() <= 1


def _lado(*colunas: str):
    return lambda t: t.select("id", *colunas)


# tipo → passos da cascata; lados, colunas de bloqueio, regras e comparações do Splink;
# regra do 06; controles (o 1º é o principal)
CHAVES = {
    "raas→raas": {
        "passos": [["nasc", "sexo", "mun", "raca"], ["nasc", "sexo", "mun"], ["nasc", "sexo"]],
        "lado_a": _lado("nasc", "sexo", "mun", "raca", "idade"),
        "lado_b": _lado("nasc", "sexo", "mun", "raca", "idade"),
        "derivadas": lambda: [pl.col("nasc").dt.strftime("%m%d").alias("dm_nasc")],
        "bloqueio": [("nasc",), ("idade", "sexo", "mun"), ("dm_nasc", "sexo")],
        "treino": [
            ("nasc",),
            ("mun", "sexo", "raca"),
        ],  # a 2ª deixa o nascimento livre (a idade sai dele)
        "comparacoes": lambda: [
            m05.nascimento(),
            cl.ExactMatch("sexo"),
            cl.ExactMatch("mun"),
            cl.ExactMatch("raca"),
        ],
        "regra": (
            "nasc + sexo",
            ["nasc", "sexo"],
            ["nasc", "sexo"],
            m06._igual("nasc") & m06._igual("sexo"),
        ),
        "controles": [("nasc + 35 dias", desloca_nasc)],
    },
    "apac→raas": {
        "passos": [["idade", "sexo", "mun", "raca"], ["idade", "sexo", "mun"]],
        "lado_a": _lado("idade", "sexo", "mun", "raca"),
        "lado_b": _lado("idade", "sexo", "mun", "raca"),
        "derivadas": lambda: [],
        # a 4ª, sem idade, deixa o EM estimar o m da idade (decisão de 2026-12-09)
        "bloqueio": [
            ("idade", "sexo", "mun"),
            ("idade", "raca", "mun"),
            ("idade", "sexo", "raca"),
            ("sexo", "mun", "raca"),
        ],
        "treino": [("idade", "sexo"), ("sexo", "mun", "raca"), ("idade", "mun", "raca")],
        "comparacoes": lambda: [
            m05.numero_em_niveis("idade", [1]),
            cl.ExactMatch("sexo"),
            cl.ExactMatch("mun"),
            cl.ExactMatch("raca"),
        ],
        "regra": (
            "idade ±1 + sexo + município",
            ["idade", "sexo", "mun"],
            ["idade", "sexo", "mun"],
            _idade_1() & m06._igual("sexo") & m06._igual("mun"),
        ),
        "controles": [("idade + 2", desloca_idade(2)), ("idade + 1", desloca_idade(1))],
    },
    "apac→apac": {
        "passos": [
            ["idade", "sexo", "cep", "raca"],
            ["idade", "sexo", "cep"],
            ["idade", "sexo", "mun"],
        ],
        "lado_a": _lado("idade", "sexo", "cep", "mun", "raca"),
        "lado_b": _lado("idade", "sexo", "cep", "mun", "raca"),
        "derivadas": lambda: [],
        "bloqueio": [("cep",), ("idade", "sexo"), ("mun", "sexo", "raca")],
        "treino": [("cep",), ("idade", "sexo", "raca")],
        "comparacoes": lambda: [
            m05.numero_em_niveis("idade", [1]),
            cl.ExactMatch("sexo"),
            cl.ExactMatch("cep"),
            cl.ExactMatch("mun"),
            cl.ExactMatch("raca"),
        ],
        "regra": (
            "idade ±1 + sexo + CEP",
            ["idade", "sexo", "cep"],
            ["idade", "sexo", "cep"],
            _idade_1() & m06._igual("sexo") & m06._igual("cep"),
        ),
        "controles": [("idade + 2", desloca_idade(2)), ("idade + 1", desloca_idade(1))],
    },
}


def tipo(a: str, b: str) -> str:
    return f"{'raas' if a in RAAS else 'apac'}→{'raas' if b in RAAS else 'apac'}"


def montar_par(nome: str, a: pl.DataFrame, b: pl.DataFrame, chaves: dict) -> u.Par:
    """Um u.Par como os do 04–06. A validação é o próprio identificador (só confere)."""

    def validar(d):
        return u.validacao(
            "mesmo identificador", d.filter(pl.col("ident") == pl.col("ident_b")).height, d.height
        )

    m06.REGRAS[nome] = chaves["regra"]
    return u.Par(nome, a, b, b, chaves["passos"], validar, a.height, chaves["controles"][0][1])


# ---------------------------------------------------------------- 3. métricas
def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float | None, float | None, float | None]:
    """Proporção em % e IC 95% de Wilson."""
    if n == 0:
        return None, None, None
    p = k / n
    den = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / den
    meia = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (
        round(100 * p, 1),
        round(100 * max(0.0, centro - meia), 1),
        round(100 * min(1.0, centro + meia), 1),
    )


def conferir(pares: pl.DataFrame, par: u.Par, verdadeiros: int) -> dict:
    """VP, FP, FN, sensibilidade e VPP dos pares (id, id_b) contra o identificador."""
    c = pares.join(par.a.select("id", "ident"), on="id").join(
        par.b.select(pl.col("id").alias("id_b"), pl.col("ident").alias("ident_b")), on="id_b"
    )
    vp = c.filter(pl.col("ident") == pl.col("ident_b")).height
    s, s_inf, s_sup = wilson(vp, verdadeiros)
    v, v_inf, v_sup = wilson(vp, pares.height)
    return {
        "verdadeiros": verdadeiros,
        "pares_mantidos": pares.height,
        "vp": vp,
        "fp": pares.height - vp,
        "fn": verdadeiros - vp,
        "sensibilidade": s,
        "sens_ic_inf": s_inf,
        "sens_ic_sup": s_sup,
        "vpp": v,
        "vpp_ic_inf": v_inf,
        "vpp_ic_sup": v_sup,
    }


def tres_metodos(
    par: u.Par, chaves: dict, reais: pl.DataFrame, por_acaso: pl.DataFrame, desloca, zona: int
) -> dict:
    """Cascata, Splink (λ principal) e pós-processado com um controle; método → ((linhas, marcados), passos)."""
    resultados = {}
    achados, passos = u.ligar_em_passos(par.a, par.b, par.passos, desloca)
    resultados["cascata"] = (u.avaliar(par, "cascata", achados, passos), passos)
    p1, c1 = u.um_para_um(reais, u.LIMIAR_SPLINK), u.um_para_um(por_acaso, u.LIMIAR_SPLINK)
    passos_s = u.tabela_passos(
        [
            {
                "passo": 1,
                "chaves": f"Splink, prob >= {u.LIMIAR_SPLINK}",
                "pares": p1.height,
                "pares_controle": c1.height,
            }
        ]
    )
    resultados["splink"] = (
        u.avaliar(
            par,
            "splink",
            p1.select("id", "id_b", pl.lit(1, dtype=pl.Int32).alias("passo")),
            passos_s,
        ),
        passos_s,
    )
    if zona == 0:  # o 06 seria o próprio Splink
        return resultados
    q1, q2, _ = m06.dois_passos(par, reais, par.a)
    k1, k2, _ = m06.dois_passos(par, por_acaso, desloca(par.a))
    passos_p = u.tabela_passos(
        [
            {
                "passo": 1,
                "chaves": f"Splink, prob >= {u.LIMIAR_SPLINK}",
                "pares": q1.height,
                "pares_controle": k1.height,
            },
            {
                "passo": 2,
                "chaves": f"zona cinzenta + {chaves['regra'][0]}",
                "pares": q2.height,
                "pares_controle": k2.height,
            },
        ]
    )
    pares_p = pl.concat(
        [
            q1.select("id", "id_b", pl.lit(1, dtype=pl.Int32).alias("passo")),
            q2.select("id", "id_b", pl.lit(2, dtype=pl.Int32).alias("passo")),
        ]
    )
    resultados["pos_processado"] = (u.avaliar(par, "pos_processado", pares_p, passos_p), passos_p)
    return resultados


def rodar_par(
    par: u.Par, chaves: dict, verdadeiros: int, relatorio: dict | None = None
) -> tuple[list[dict], list[dict], list[dict]]:
    """Cascata, Splink e pós-processado num par, com cada controle. Devolve linhas longas
    (só o controle principal), a tabela larga e a curva."""
    longas, largas = [], []
    cfg = {
        k: chaves[k]
        for k in ("lado_a", "lado_b", "derivadas", "bloqueio", "treino", "comparacoes")
    }
    a, b = m05.preparar(par.a, cfg["lado_a"], cfg), m05.preparar(par.b, cfg["lado_b"], cfg)
    lam = COBERTURA_08 * a.height / (a.height * b.height)
    modelo, avisos = m05.treinar(a, b, cfg, lam)
    treino, m_u, cuidados = m05.relatorio_treino(par.nome, cfg, modelo, par.passos)
    avisos += cuidados
    # m verdadeiro do nível exato: entre os pares com o mesmo identificador (só confere o EM)
    iguais = par.a.join(par.b, on="ident", suffix="_b")
    for c in {r["comparacao"] for r in m_u}:
        ambos = iguais.drop_nulls([c, f"{c}_b"])
        next(r for r in m_u if r["comparacao"] == c)["m_verdadeiro"] = round(
            ambos.filter(pl.col(c) == pl.col(f"{c}_b")).height / max(ambos.height, 1), 4
        )
    for r in m_u:
        r.setdefault("m_verdadeiro", None)
    if relatorio is not None:
        relatorio["treino"] += treino
        relatorio["m_u"] += m_u
    reais = m05.pontuar(modelo, a, b)
    zona = m05.zona_cinzenta(reais, u.um_para_um(reais, u.LIMIAR_SPLINK)).height
    extras = {
        "cobertura_premissa": COBERTURA_08,
        "cobertura_verdadeira": pct(verdadeiros, a.height),
        "lambda": f"{lam:.3e}",
        "zona_0.5_0.9": zona,
    }
    if zona == 0:
        extras["situacao_pos_processado"] = "zona vazia"
    situacao = None
    if par.nome in NAO_CONVERGIU:
        situacao = "não convergiu (m implausível)"
    elif u.um_para_um(reais, u.LIMIAR_SPLINK).height == 0:
        situacao = f"convergiu, mas nenhum par com prob ≥ 0,9 (máxima {reais['prob'].max() or 0:.2f})".replace(
            "0.", "0,"
        )
    extras["situacao_splink"] = situacao
    for fator in m05.FATORES_LAMBDA[1:]:
        achados_f = u.um_para_um(m05.com_lambda(reais, lam, fator), u.LIMIAR_SPLINK)
        conferido_f = conferir(achados_f.select("id", "id_b"), par, verdadeiros)
        extras.update(
            {
                f"{k}{m05.sufixo(fator)}": conferido_f[k]
                for k in ("pares_mantidos", "vp", "sensibilidade", "vpp")
            }
        )
    longas += u.linhas(par.nome, "splink", None, extras)
    for aviso in avisos:
        print(f"{par.nome}: {aviso}")
        longas.append(
            {
                "par": par.nome,
                "metodo": "splink",
                "passo": "total",
                "metrica": "aviso",
                "valor": aviso[:300],
            }
        )

    curva = []
    for i, (rotulo_controle, desloca) in enumerate(chaves["controles"]):
        principal = i == 0
        par_c = replace(par, desloca=desloca)
        por_acaso = m05.pontuar(modelo, m05.preparar(desloca(par.a), cfg["lado_a"], cfg), b)
        resultados = tres_metodos(par_c, chaves, reais, por_acaso, desloca, zona)
        mantidos = {}
        linhas_controle = []
        # Dois conjuntos: "régua" = os pares dos passos que a régua mantém; "todos" = todos os
        # pares achados, antes de tirar os passos reprovados (o % por acaso é o do total).
        for metodo, ((linhas_, marcados), passos_m) in resultados.items():
            total = {r["metrica"]: r["valor"] for r in linhas_ if r["passo"] == "total"}
            if principal:
                longas += linhas_
            soma, soma_controle = (
                int(passos_m["pares"].sum()),
                int(passos_m["pares_controle"].sum()),
            )
            conjuntos = {
                "régua": (marcados.filter(pl.col("mantido")), total.get("pct_acaso") or None),
                "todos": (marcados, pct(soma_controle, soma)),
            }
            for conjunto, (pares_c, acaso) in conjuntos.items():
                mantidos[(metodo, conjunto)] = pares_c.select("id", "id_b")
                conferido = conferir(mantidos[(metodo, conjunto)], par, verdadeiros)
                linhas_controle.append(
                    {
                        "par": par.nome,
                        "metodo": metodo,
                        "controle": rotulo_controle,
                        "principal": principal,
                        "conjunto": conjunto,
                        **conferido,
                        "pct_acaso": acaso,
                        "passos_reprovados": total.get("passos_reprovados"),
                        "veredito": total.get("veredito"),
                        "situacao_splink": None if metodo == "cascata" else situacao,
                    }
                )
                if principal:
                    sufixo = "" if conjunto == "régua" else "_todos"
                    longas += [
                        {
                            "par": par.nome,
                            "metodo": metodo,
                            "passo": "total",
                            "metrica": f"{k}{sufixo}",
                            "valor": "" if v is None else str(v),
                        }
                        for k, v in conferido.items()
                        if k != "verdadeiros"
                    ]
        for linha in linhas_controle:  # sobreposição com a cascata, no mesmo conjunto
            m, c = (
                mantidos[(linha["metodo"], linha["conjunto"])],
                mantidos[("cascata", linha["conjunto"])],
            )
            comum = m.join(c, on=["id", "id_b"]).height
            linha.update(
                {
                    "em_comum_com_cascata": comum,
                    "so_no_metodo": m.height - comum,
                    "so_na_cascata": c.height - comum,
                }
            )
        largas += linhas_controle
        # curva do Splink: o mesmo 1:1 em cada limiar (sem sentido se o EM não convergiu)
        if principal and zona > 0 and par.nome not in NAO_CONVERGIU:
            for limiar in LIMIARES:
                achados_l, controle_l = (
                    u.um_para_um(reais, limiar),
                    u.um_para_um(por_acaso, limiar),
                )
                c = conferir(achados_l.select("id", "id_b"), par, verdadeiros)
                curva.append(
                    {
                        "par": par.nome,
                        "limiar": limiar,
                        **c,
                        "pares_controle": controle_l.height,
                        "pct_acaso": pct(controle_l.height, achados_l.height),
                    }
                )
    with pl.Config(tbl_rows=-1, tbl_cols=-1):
        print(
            f"{par.nome} (zona 0,5–0,9: {zona})\n{pl.DataFrame(largas).select('metodo', 'controle', 'conjunto', 'pares_mantidos', 'vp', 'fp', 'fn', 'sensibilidade', 'vpp', 'pct_acaso')}"
        )
    return longas, largas, curva


def linhas_candidatos(tabela: pl.DataFrame) -> list[dict]:
    """Os números dos candidatos no formato longo (método padrao_ouro), para a checagem."""
    saida = []
    for r in tabela.iter_rows(named=True):
        for metrica in (
            "registros_A",
            "registros_B",
            "verdadeiros",
            "sexo_igual_pct",
            "nasc_igual_pct",
            "idade_1_ano_pct",
        ):
            if r.get(metrica) is not None:
                saida.append(
                    {
                        "par": r["par"],
                        "metodo": "padrao_ouro",
                        "passo": "total",
                        "metrica": metrica,
                        "valor": str(r[metrica]),
                    }
                )
    return saida


def main(lake: str, resultados: Path) -> pl.DataFrame:
    resultados.mkdir(parents=True, exist_ok=True)
    t = carregar(lake)
    tabela = candidatos(t)
    tabela.write_csv(resultados / "08_candidatos.csv")
    with pl.Config(tbl_rows=-1, tbl_cols=-1, fmt_str_lengths=60, tbl_width_chars=250):
        print(tabela)
    longas, largas, curva = linhas_candidatos(tabela), [], []
    relatorio = {"treino": [], "m_u": []}
    for nome_a, nome_b in ESCOLHIDOS:
        nome = f"{nome_a}→{nome_b}"
        if nome_a not in t or nome_b not in t:
            longas += u.nao_executado(nome, "cascata", "base fora do lake")
            continue
        verdadeiros = t[nome_a].join(t[nome_b], on="ident").height
        if verdadeiros < MINIMO_VERDADEIROS:
            longas += u.nao_executado(
                nome, "cascata", f"só {verdadeiros} pares verdadeiros (< {MINIMO_VERDADEIROS})"
            )
            continue
        chaves = CHAVES[tipo(nome_a, nome_b)]
        assert not any("ident" in p for p in chaves["passos"])
        assert (
            "ident" not in chaves["lado_a"](t[nome_a]).columns
            and "ident" not in chaves["lado_b"](t[nome_b]).columns
        )
        par = montar_par(nome, t[nome_a], t[nome_b], chaves)
        try:
            l_, w_, c_ = rodar_par(par, chaves, verdadeiros, relatorio)
            longas += l_
            largas += w_
            curva += c_
        except Exception as erro:  # um par com erro não para os outros
            traceback.print_exc()
            longas += u.nao_executado(nome, "cascata", f"{type(erro).__name__}: {str(erro)[:200]}")
    pl.DataFrame(largas, infer_schema_length=None).write_csv(
        resultados / "08_sensibilidade_vpp.csv"
    )
    pl.DataFrame(curva, infer_schema_length=None).write_csv(resultados / "08_curva_splink.csv")
    m05.gravar_relatorio(relatorio, resultados, "08")
    return u.gravar_resultado(longas, resultados / "08_resultado.csv")


if __name__ == "__main__":
    main(f"ducklake:{u.LAKE_ESPELHO}/lake.ducklake", u.RESULTADOS)
