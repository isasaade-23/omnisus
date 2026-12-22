"""Régua comum do benchmark de linkage (etapas 03 a 07 e 99).

Uma régua só para todos os métodos, nos termos do CONTEXT.md do omnisus:

- linkage pass (passo): uma junção numa chave; cada passo só vê os registros que os
  anteriores deixaram sem par;
- negative control (controle negativo): o mesmo passo, nos mesmos registros restantes,
  com a data de nascimento de A deslocada; todo par achado ali é por acaso;
- viable linkage (veredito): um passo é reprovado com mais de 20% estimado por acaso ou
  quando o controle acha tantos pares quanto ele; nos passos mantidos, até 5% por acaso
  e validação >= 90% = "viável"; até 20% e >= 75% = "com cautela"; o resto, "não viável".

Redesenho pós-auditoria (decidido em 2026-12-09):
- controle negativo com nascimento + 35 dias em todos os métodos (o CONTEXT.md diz 7; o
  probabilístico precisa de um deslocamento maior que a tolerância mais larga do
  nascimento). No SIM → SINASC, quem nasceu depois de 26/11 desloca −35, para ficar no ano;
- um 1:1 só para todos os métodos (`um_para_um`): a cascata passa por ele com escore 1
  em todo par de um passo, e dá o mesmo resultado do "combinação única em A e em B";
- a concordância (validação) é medida só nos pares mantidos, com numerador e denominador.

A montagem dos quatro pares repete o notebooks/linkage.py (seções 4.1, 4.2, 4.3 e 4.11),
para que 04, 05 e 06 partam das mesmas entradas que o 03.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl

# Os scripts ficam numa pasta própria; resultados/ e figuras/ ficam na pasta acima dela. O repo do
# omnisus é a pasta acima (benchmarks/linkage dentro do repo) ou a pasta irmã "omnisus_repo".
AQUI = Path(__file__).resolve().parent
TRABALHO = AQUI.parent
_RAIZ = AQUI.parents[1]
REPO = Path(
    os.environ.get(
        "OMNISUS_REPO",
        _RAIZ if (_RAIZ / "src" / "omnisus").is_dir() else TRABALHO.parent / "omnisus_repo",
    )
)
# O caso (uma UF e um lake): "rr" = lake do espelho, o original; "rr_oficial", "ac" e "ms" =
# só o FTP oficial. Cada caso tem a sua pasta de lake, de derivados e de resultados.
CASO = os.environ.get("OMNISUS_CASO", "rr").lower()
UF = CASO[:2].upper()
CODIGOS_IBGE = {  # IBGE: os 2 primeiros dígitos do município
    "RO": "11", "AC": "12", "AM": "13", "RR": "14", "PA": "15", "AP": "16", "TO": "17",
    "MA": "21", "PI": "22", "CE": "23", "RN": "24", "PB": "25", "PE": "26", "AL": "27", "SE": "28", "BA": "29",
    "MG": "31", "ES": "32", "RJ": "33", "SP": "35", "PR": "41", "SC": "42", "RS": "43",
    "MS": "50", "MT": "51", "GO": "52", "DF": "53",
}  # fmt: skip
CODIGO_UF = CODIGOS_IBGE[UF]
# Bases mínimas: só as dos 4 pares, a RAAS psicossocial e a menor APAC da UF (o 02 escolhe). Sem a
# RAAS, o linkage.py quebra no SIM → RAAS da seção 4.9 (o laço confere se A está vazia, não B); sem
# BPA-I e sem APAC, na seção 4.8 (nada a comparar com a RAAS). Padrão nas UFs de fora de RR, AC e MS
# (decisão de 2026-12-22, para caber na memória em SP e MG); OMNISUS_MINIMO=1 liga o modo em
# qualquer caso, para conferir que dá o mesmo.
CASOS_COMPLETOS = ("rr", "rr_oficial", "ac", "ms")
MINIMO = os.environ.get("OMNISUS_MINIMO", "0" if CASO in CASOS_COMPLETOS else "1") == "1"
BASES_DOS_PARES = [
    "sim_obitos",
    "sinasc_nascidos_vivos",
    "sih_aih_reduzida",
    "cnes_estabelecimentos",
    "sim_obitos_maternos",
]
BASES_MINIMAS = [*BASES_DOS_PARES, "sia_psicossocial"]
SUBCONJUNTOS_SIM = [
    "sim_obitos_fetais",
    "sim_obitos_infantis",
    "sim_obitos_maternos",
    "sim_obitos_externos",
]
SINAN = ["sinan_tuberculose", "sinan_hanseniase", "sinan_chagas"]
NACIONAIS = SUBCONJUNTOS_SIM + SINAN
APAC = [
    "sia_apac_quimioterapia", "sia_apac_radioterapia", "sia_apac_nefrologia",
    "sia_apac_tratamento_dialitico", "sia_apac_cirurgia_bariatrica",
    "sia_apac_acompanhamento_bariatrica", "sia_apac_medicamentos", "sia_apac_laudos_diversos",
    "sia_apac_fistula_arteriovenosa", "sia_apac_acompanhamento_multiprofissional",
]  # fmt: skip
SIA = ["sia_bpa_individualizado", "sia_psicossocial", "sia_atencao_domiciliar", *APAC]
POR_UF = [  # as bases da célula de download do linkage.py
    "sim_obitos", "sinasc_nascidos_vivos",  # primeiro: o SHA deles é conferido antes do resto
    "sih_aih_reduzida", "sih_servicos_profissionais", "sih_aih_rejeitada", "sih_aih_rejeitada_erro",
    *SIA, "cnes_estabelecimentos",
]  # fmt: skip
_DADOS = Path.home() / "omnisus_dados"
_SUB = "" if CASO == "rr" else CASO
LAKE_ESPELHO = Path(os.environ.get("OMNISUS_ESPELHO_LAKE", _DADOS / (_SUB or "espelho")))
DERIVADOS = Path(os.environ.get("OMNISUS_BENCHMARK_DIR", _DADOS / "benchmark" / _SUB))
RESULTADOS = Path(os.environ.get("OMNISUS_RESULTADOS", TRABALHO / "resultados" / _SUB))
ESPERADO = AQUI / "esperado.csv"

ANO = 2022
DIAS_CONTROLE = 35  # controle negativo: nascimento de A + 35 dias (redesenho)
DIAS_CONTROLE_REPO = 7  # o do linkage.py e do CONTEXT.md: só para checar o 03 contra o repo
RECUA_DEPOIS_DE = date(ANO, 11, 26)  # SIM → SINASC: nascido depois disso desloca −35

PARES = ["SIH→SIM", "SIM→SINASC", "SINASC→SIH", "DOMAT→SIH"]
TABELAS_03 = ["sim_p", "nv_p", "sih_p", "obitos_maternos", "capitulo_cid"]


def slug(par: str) -> str:
    return par.replace("→", "-")


# ---------------------------------------------------------------- linkage determinístico
def ligar(a: pl.DataFrame, b: pl.DataFrame, chaves: list[str]) -> pl.DataFrame:
    """Linkage determinístico 1:1 pela régua única: todo candidato (mesma chave) tem
    escore 1, e `um_para_um` só deixa o par em que A e B têm um candidato cada. É o
    mesmo que "a combinação precisa ser única em A e em B" do linkage.py."""
    candidatos = (
        a.drop_nulls(chaves)
        .select(pl.col("id").cast(pl.UInt32), *chaves)
        .join(
            b.drop_nulls(chaves).select(pl.col("id").cast(pl.UInt32).alias("id_b"), *chaves),
            on=chaves,
        )
    )
    candidatos = candidatos.select(
        "id", "id_b", pl.col("id_b").alias("uid_b"), pl.lit(1.0).alias("prob")
    )
    pares = um_para_um(candidatos, 1.0).select("id", "id_b")
    if "gemelar" in a.columns:  # só o SINASC → SIH (A = partos)
        pares = pl.concat(
            [pares, gemeos(candidatos, a).join(pares, on=["id", "id_b"], how="anti")]
        )
    return pares


def gemeos(candidatos: pl.DataFrame, a: pl.DataFrame) -> pl.DataFrame:
    """A exceção do 1:1 (decidida em 2026-12-10): gêmeos que nasceram em dias diferentes podem ficar
    N:1 na mesma internação da mesma mãe. O parto tem de ser de gestação múltipla e ter essa
    internação como único candidato, e a internação tem de ter outro parto múltiplo de mãe
    com o mesmo município (a chave já iguala nascimento da mãe e hospital)."""
    c = candidatos.select("id", "id_b").with_columns(pl.len().over("id").alias("n_aih"))
    c = c.join(a.select("id", "gemelar", "mun"), on="id").filter(pl.col("gemelar"))
    return c.filter((pl.col("n_aih") == 1) & (pl.len().over("id_b", "mun") >= 2)).select(
        "id", "id_b"
    )


def delta_controle(dias: int = DIAS_CONTROLE, recua_no_fim_do_ano: bool = False) -> pl.Expr:
    """O deslocamento do nascimento no controle negativo, como expressão."""
    if not recua_no_fim_do_ano:
        return pl.duration(days=dias)
    return (
        pl.when(pl.col("nasc") > RECUA_DEPOIS_DE)
        .then(pl.duration(days=-dias))
        .otherwise(pl.duration(days=dias))
    )


def deslocar(
    a: pl.DataFrame, dias: int = DIAS_CONTROLE, recua_no_fim_do_ano: bool = False
) -> pl.DataFrame:
    """A do controle negativo: nascimento + 35 dias (−35 para quem nasceu depois de
    26/11, quando `recua_no_fim_do_ano`)."""
    return a.with_columns(pl.col("nasc") + delta_controle(dias, recua_no_fim_do_ano))


def deslocar_sim_sinasc(a: pl.DataFrame) -> pl.DataFrame:
    return deslocar(a, recua_no_fim_do_ano=True)


def tabela_passos(linhas: list[dict]) -> pl.DataFrame:
    """passo, chaves, pares, pares_controle, pct_acaso (controle ÷ pares, por passo)."""
    esquema = {
        "passo": pl.Int32,
        "chaves": pl.String,
        "pares": pl.Int64,
        "pares_controle": pl.Int64,
    }
    return pl.DataFrame(linhas, schema=esquema).with_columns(
        pl.when(pl.col("pares") > 0)
        .then(100 * pl.col("pares_controle") / pl.col("pares"))
        .round(1)
        .alias("pct_acaso")
    )


def ligar_em_passos(
    a: pl.DataFrame,
    b: pl.DataFrame,
    passos: list[list[str]],
    desloca: Callable[[pl.DataFrame], pl.DataFrame] = deslocar,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Os passos em ordem; cada um só usa quem ainda não foi ligado, e o seu controle
    negativo (A passado por `desloca`) roda sobre os mesmos registros restantes."""
    pares = pl.DataFrame(schema={"id": pl.UInt32, "id_b": pl.UInt32, "passo": pl.Int32})
    linhas = []
    for passo, chaves in enumerate(passos, start=1):
        resto_a = a.join(pares.select("id"), on="id", how="anti")
        resto_b = b.join(pares.select(pl.col("id_b").alias("id")), on="id", how="anti")
        novos = ligar(resto_a, resto_b, chaves)
        por_acaso = ligar(desloca(resto_a), resto_b, chaves)
        linhas.append(
            {
                "passo": passo,
                "chaves": " + ".join(chaves),
                "pares": novos.height,
                "pares_controle": por_acaso.height,
            }
        )
        novos = novos.select(
            pl.col("id").cast(pl.UInt32),
            pl.col("id_b").cast(pl.UInt32),
            pl.lit(passo, dtype=pl.Int32).alias("passo"),
        )
        pares = pl.concat([pares, novos])
    return pares, tabela_passos(linhas)


def detalhar(pares: pl.DataFrame, a: pl.DataFrame, b: pl.DataFrame) -> pl.DataFrame:
    """Junta aos pares as variáveis das duas bases (as de B com sufixo _b)."""
    return pares.join(a, on="id").join(b.rename(lambda coluna: f"{coluna}_b"), on="id_b")


def concordancia(detalhe, coluna, valores=None, tolerancia=None) -> dict:
    """% de pares em que a coluna é igual nas duas bases, entre os que têm as duas preenchidas."""
    a, b = pl.col(coluna), pl.col(f"{coluna}_b")
    ambos = detalhe.drop_nulls([coluna, f"{coluna}_b"])
    if valores is not None:
        ambos = ambos.filter(a.is_in(valores) & b.is_in(valores))
    iguais = ambos.filter(a == b if tolerancia is None else (a - b).abs() <= tolerancia).height
    return {
        "variável": coluna if tolerancia is None else f"{coluna} (±{tolerancia})",
        "pares comparáveis": ambos.height,
        "iguais": iguais,
        "% iguais": round(100 * iguais / max(ambos.height, 1), 1),
    }


def validacao(texto: str, n: int, total: int) -> tuple[str, float | None, int, int]:
    """(texto com n/N e %, %, n, N); sem par comparável, % = None."""
    if total == 0:
        return f"{texto}: sem pares comparáveis", None, 0, 0
    pct = round(100 * n / total, 1)
    return f"{texto} em {n}/{total} ({pct}%)", pct, n, total


def com_capitulo(tabela, coluna, nome, capitulo_cid):
    """O capítulo da CID-10 pelos três primeiros caracteres do código."""
    return tabela.join(
        capitulo_cid.rename({"categoria": "_categoria", "capitulo": nome}),
        left_on=pl.col(coluna).str.slice(0, 3),
        right_on="_categoria",
        how="left",
    )


# ---------------------------------------------------------------- os quatro pares
@dataclass
class Par:
    nome: str
    a: pl.DataFrame  # registros de A (id único)
    b: pl.DataFrame  # B como entra no linkage (em SINASC→SIH, uma linha por dia internada)
    b_detalhe: pl.DataFrame  # B com id único, para a validação
    passos: list[list[str]]  # os passos determinísticos do linkage.py
    validar: Callable[
        [pl.DataFrame], tuple[str, float | None, int, int]
    ]  # detalhe → (texto, %, n, N)
    registros_a: int  # denominador do "% de A ligado"
    desloca: Callable[[pl.DataFrame], pl.DataFrame] = deslocar  # A do controle negativo


def limpar(derivados: Path, etapa: str) -> None:
    """Apaga o que a etapa gravou em <DERIVADOS> numa execução anterior, para que um par
    que falhe agora não deixe os arquivos velhos para as etapas seguintes."""
    derivados.mkdir(parents=True, exist_ok=True)
    for arquivo in derivados.glob(f"{etapa}_*"):
        if arquivo.suffix in {".parquet", ".json"}:
            arquivo.unlink()


def ler_tabelas(derivados: Path) -> dict[str, pl.DataFrame | None]:
    """As tabelas padronizadas que o 03 gravou; a que falta fica None."""
    return {
        nome: pl.read_parquet(derivados / f"03_{nome}.parquet")
        if (derivados / f"03_{nome}.parquet").exists()
        else None
        for nome in TABELAS_03
    }


def montar_pares(
    t: dict[str, pl.DataFrame | None], racas: dict[str, pl.DataFrame] | None = None
) -> dict[str, Par | str]:
    """Os quatro pares como no linkage.py. Um par sem dados vira o motivo (texto).

    `racas` (do `ler_racas`): a raça juntada por id a sim_p, nv_p e sih_p (o 05 usa;
    a cascata não)."""
    sim_p, nv_p, sih_p, cap = t["sim_p"], t["nv_p"], t["sih_p"], t["capitulo_cid"]
    if racas is not None:
        sim_p = sim_p.join(racas["sim_p"], on="id", how="left")
        nv_p = nv_p.join(racas["nv_p"], on="id", how="left")
        sih_p = sih_p.join(racas["sih_p"], on="id", how="left")
    pares: dict[str, Par | str] = {}

    # 4.1 · SIH → SIM: óbitos no hospital
    obitos_sih = sih_p.filter(pl.col("morte") == 1)  # 1 = "Com óbito"

    def validar_sih_sim(d):
        c = concordancia(d.filter(pl.col("passo") != 3), "mun")  # mun só é chave no passo 3
        return validacao("município igual", c["iguais"], c["pares comparáveis"])

    pares["SIH→SIM"] = Par(
        "SIH→SIM",
        obitos_sih,
        sim_p,
        sim_p,
        [
            ["nasc", "sexo", "data_evento", "estab"],
            ["nasc", "sexo", "data_evento"],
            ["nasc", "sexo", "mun", "estab"],
        ],
        validar_sih_sim,
        obitos_sih.height,
    )

    # 4.2 · SIM → SINASC: óbitos infantis
    dias_de_vida = (pl.col("data_evento") - pl.col("nasc")).dt.total_days()
    obitos_infantis = sim_p.filter((pl.col("nasc").dt.year() == ANO) & (dias_de_vida < 365))

    def validar_sim_nv(d):
        c = concordancia(d, "parto", ["Vaginal", "Cesário"])
        return validacao("tipo de parto igual", c["iguais"], c["pares comparáveis"])

    pares["SIM→SINASC"] = Par(
        "SIM→SINASC",
        obitos_infantis,
        nv_p,
        nv_p,
        [
            ["nasc", "sexo", "mun", "peso"],
            ["nasc", "sexo", "mun", "idademae"],
            ["nasc", "sexo", "mun", "estab"],
        ],
        validar_sim_nv,
        obitos_infantis.height,
        deslocar_sim_sinasc,
    )

    # 4.3 · SINASC → SIH: o parto e a internação da mãe
    internacoes_de_mulheres = sih_p.filter(pl.col("sexo") == "F")
    dias_internada = (
        internacoes_de_mulheres.with_columns(pl.date_ranges("inter", "data_evento").alias("dia"))
        .explode("dia", empty_as_null=False)
        .select("id", "nasc", "estab", pl.col("dia").alias("data_evento"))
    )
    partos = (
        nv_p.group_by(
            pl.col("nasc_mae").alias("nasc"), "estab", "data_evento", maintain_order=True
        )
        .agg(
            pl.len().alias("nascidos"),
            pl.col("gravidez").is_in(["Dupla", "Tripla e+"]).all().alias("gemelar"),
            pl.col("mun").min(),
            pl.col("locnasc").min(),
            pl.col("mun_evento").min(),
            *([pl.col("raca_mae").min()] if "raca_mae" in nv_p.columns else []),
        )
        .with_row_index("id")
    )
    hospitais_sih = sih_p["estab"].unique().implode()
    partos_em_hospitais_sih = partos.filter(pl.col("estab").is_in(hospitais_sih))

    def validar_nv_sih(d):
        d = com_capitulo(d, "cid_b", "capitulo_b", cap)
        return validacao(
            "diagnóstico no cap. XV", d.filter(pl.col("capitulo_b") == 15).height, d.height
        )

    pares["SINASC→SIH"] = Par(
        "SINASC→SIH",
        partos,
        dias_internada,
        internacoes_de_mulheres,
        [["nasc", "estab", "data_evento"]],
        validar_nv_sih,
        partos_em_hospitais_sih.height,
    )

    # 4.11 · Óbito materno (DOMAT) → internações de mulheres
    if t["obitos_maternos"] is None:
        pares["DOMAT→SIH"] = "DOMAT fora do lake"
    else:
        mulheres = com_capitulo(sih_p, "cid", "capitulo", cap).filter(pl.col("sexo") == "F")

        def validar_domat(d):
            return validacao(
                "internação com óbito no SIH", d.filter(pl.col("morte_b") == 1).height, d.height
            )

        pares["DOMAT→SIH"] = Par(
            "DOMAT→SIH",
            t["obitos_maternos"],
            mulheres,
            mulheres,
            [["nasc", "data_evento", "estab"], ["nasc", "data_evento"], ["nasc", "mun", "estab"]],
            validar_domat,
            t["obitos_maternos"].height,
        )
    return pares


# ---------------------------------------------------------------- raça, lida do lake (05)
# base do lake → tabela do 03, colunas brutas (nascimento, sexo, data do evento, formato da
# data) para a checagem linha a linha, e colunas de raça → nome na tabela.
RACA_NO_LAKE = {
    "sim_obitos": ("sim_p", "dtnasc", "sexo", "dtobito", "%d%m%Y", {"racacor": "raca"}),
    "sinasc_nascidos_vivos": (
        "nv_p",
        "dtnasc",
        "sexo",
        "dtnasc",
        "%d%m%Y",
        {"racacor": "raca", "racacormae": "raca_mae"},
    ),
    "sih_aih_reduzida": ("sih_p", "nasc", "sexo", "dt_saida", "%Y%m%d", {"raca_cor": "raca"}),
}


CATEGORIAS_RACA = {
    "bra": "branca",
    "pret": "preta",
    "pard": "parda",
    "amar": "amarela",
    "indig": "indígena",
}


def depara_raca(base: str, coluna: str) -> dict[str, str | None]:
    """Código → categoria (branca, preta, parda, amarela, indígena; sem informação = None),
    a partir do x-decode do dicionário do omnisus (src/omnisus/data/dicionarios). Os
    rótulos variam entre bases ("Bra" no SIM, "Branca" no SINASC) e a ordem dos códigos
    também (SIH: 03 parda, 04 amarela; SIM e SINASC: 3 amarela, 4 parda)."""
    import unicodedata

    import yaml

    texto = (REPO / "src" / "omnisus" / "data" / "dicionarios" / f"{base}.yaml").read_text(
        encoding="utf-8"
    )

    def achar(no):
        if isinstance(no, dict):
            if no.get("name") == coluna and "x-decode" in no:
                return no["x-decode"]
            no = list(no.values())
        if isinstance(no, list):
            for item in no:
                achado = achar(item)
                if achado is not None:
                    return achado
        return None

    decode = achar(yaml.safe_load(texto))
    if decode is None:
        raise ValueError(f"{coluna} sem x-decode em {base}.yaml")
    saida = {}
    for codigo, rotulo in decode.items():
        simples = (
            unicodedata.normalize("NFKD", str(rotulo))
            .encode("ascii", "ignore")
            .decode()
            .lower()
            .strip()
        )
        saida[str(codigo)] = next(
            (cat for prefixo, cat in CATEGORIAS_RACA.items() if simples.startswith(prefixo)), None
        )
    return saida


def ler_racas(lake: str, t: dict[str, pl.DataFrame | None]) -> dict[str, pl.DataFrame]:
    """A raça de SIM, SINASC e SIH, lida do lake como o linkage.py lê (mesmo pedido,
    id = número da linha), e juntada por id. Antes, confere linha a linha que a linha
    lida é a mesma da tabela do 03 (nascimento, sexo, data do evento); se uma não bate,
    para com erro. Raça pelo rótulo do dicionário, em minúsculas; sem informação = nulo."""
    import omnisus as sus

    with sus.LakeReader(lake) as leitor:
        publicados = [p for p in leitor.publications() if p["active"]]

    def rotular(tabela, base, coluna) -> pl.Expr:
        mapa = dict(sus.label(base, tabela.select(pl.col(coluna).unique())).iter_rows())
        return pl.col(coluna).replace_strict(mapa, default=None, return_dtype=pl.String)

    saida = {}
    for base, (nome, c_nasc, c_sexo, c_evento, formato, c_raca) in RACA_NO_LAKE.items():
        escopos = [
            p["scope"]
            for p in publicados
            if p["dataset"] == base and p["scope"].ano == ANO and p["scope"].uf == UF
        ]
        meses = sorted({e.mes for e in escopos if e.mes is not None})
        bruto = sus.read(
            base, years=[ANO], ufs=[UF], months=meses or None, target=lake
        ).with_row_index("id")

        def data(c: str, formato: str = formato) -> pl.Expr:
            return (
                pl.col(c)
                .cast(pl.String)
                .str.strip_chars()
                .str.strptime(pl.Date, formato, strict=False)
            )

        letra = rotular(bruto, base, c_sexo).str.slice(0, 1)
        lido = bruto.select(
            "id",
            data(c_nasc).alias("nasc"),
            pl.when(letra.is_in(["M", "F"])).then(letra).alias("sexo"),
            data(c_evento).alias("data_evento"),
            # Pelo de-para dos dicionários; código fora dele (9, 99) e "N Inf" ficam nulos.
            # Sem a coluna (o RD antigo das fixtures não tem raca_cor), a raça fica nula.
            *[
                (
                    pl.col(c)
                    .cast(pl.String)
                    .str.strip_chars()
                    .replace_strict(depara_raca(base, c), default=None, return_dtype=pl.String)
                    if c in bruto.columns
                    else pl.lit(None, pl.String)
                ).alias(n)
                for c, n in c_raca.items()
            ],
        )
        tabela = t[nome]
        if lido.height != tabela.height:
            raise ValueError(
                f"raça: {base} tem {lido.height} linhas no lake e {nome} tem {tabela.height}"
            )
        juntos = tabela.select("id", "nasc", "sexo", "data_evento").join(
            lido, on="id", suffix="_lake"
        )
        for coluna in ("nasc", "sexo", "data_evento"):
            difere = juntos.filter(pl.col(coluna).ne_missing(pl.col(f"{coluna}_lake"))).height
            if difere:
                raise ValueError(
                    f"raça: {difere} linhas de {base} não batem com {nome} em {coluna}; o id não é a mesma linha"
                )
        saida[nome] = lido.select(pl.col("id").cast(pl.UInt32), *c_raca.values())
        for n in c_raca.values():
            print(
                f"raça de {base} ({n}):", dict(saida[nome][n].value_counts(sort=True).iter_rows())
            )
    return saida


# ---------------------------------------------------------------- Splink (05 e 06)
LIMIAR_SPLINK = 0.9  # passo 1 do Splink
LIMIAR_CINZA = 0.5  # zona cinzenta (0,5 a 0,9): candidatos que o 06 pós-processa


def um_para_um(pontuados: pl.DataFrame, minimo: float, maximo: float = 1.01) -> pl.DataFrame:
    """O 1:1 de todos os métodos (cascata, Splink, 06): o par fica se for o melhor do
    registro de A e do de B, sem empate. Vários dias da mesma internação contam como um
    candidato (o melhor). Na cascata, todo par de um passo tem escore 1."""
    c = (
        pontuados.filter((pl.col("prob") >= minimo) & (pl.col("prob") < maximo))
        .sort(["prob", "uid_b"], descending=[True, False])
        .unique(["id", "id_b"], keep="first", maintain_order=True)
    )
    melhor = (pl.col("prob") == pl.col("prob").max().over("id")) & (
        pl.col("prob") == pl.col("prob").max().over("id_b")
    )
    c = c.filter(melhor)
    return c.filter((pl.len().over("id") == 1) & (pl.len().over("id_b") == 1)).select(
        "id", "id_b", "uid_b", "prob"
    )


# ---------------------------------------------------------------- veredito
def regra(pares_mantidos: int, acaso: float | None, validacao: float | None) -> str:
    """CONTEXT.md, "Viable linkage", decidido antes dos números."""
    if pares_mantidos == 0 or validacao is None:
        return "não viável"
    acaso = 0 if acaso is None else acaso
    if acaso <= 5 and validacao >= 90:
        return "viável"
    if acaso <= 20 and validacao >= 75:
        return "com cautela"
    return "não viável"


def reprovados(passos: pl.DataFrame) -> list[int]:
    """Passos com mais de 20% por acaso, ou cujo controle acha tantos pares quanto eles."""
    controle, reais = pl.col("pares_controle"), pl.col("pares")
    return passos.filter((pl.col("pct_acaso") > 20) | ((controle > 0) & (controle >= reais)))[
        "passo"
    ].to_list()


def julgar(
    passos: pl.DataFrame, pares: pl.DataFrame, registros_a: int, validacao: float | None
) -> dict:
    """Os números de um linkage pela régua: passos reprovados saem; o acaso é o do pior
    passo mantido que achou pares."""
    fora = reprovados(passos)
    mantidos_passos = passos.filter(~pl.col("passo").is_in(fora))
    mantidos = pares.filter(~pl.col("passo").is_in(fora)).height
    acaso = mantidos_passos.filter(pl.col("pares") > 0)["pct_acaso"].max()
    return {
        "registros_A": registros_a,
        "pares": pares.height,
        "pares_mantidos": mantidos,
        "passos_reprovados": ", ".join(str(p) for p in fora) or "—",
        "pares_controle": int(mantidos_passos["pares_controle"].sum()),
        "pct_acaso": acaso,
        "pct_A_ligado": round(100 * mantidos / max(registros_a, 1), 1),
        "concordancia": validacao,
        "veredito": regra(mantidos, acaso, validacao),
    }


def linhas(par: str, metodo: str, passos: pl.DataFrame | None, total: dict) -> list[dict]:
    """O formato longo do NN_resultado.csv: par, metodo, passo, metrica, valor."""
    saida = []
    if passos is not None:
        for p in passos.iter_rows(named=True):
            for metrica in ("pares", "pares_controle", "pct_acaso"):
                saida.append(
                    {
                        "par": par,
                        "metodo": metodo,
                        "passo": str(p["passo"]),
                        "metrica": metrica,
                        "valor": p[metrica],
                    }
                )
    for metrica, valor in total.items():
        saida.append(
            {"par": par, "metodo": metodo, "passo": "total", "metrica": metrica, "valor": valor}
        )
    return [
        {**linha, "valor": "" if linha["valor"] is None else str(linha["valor"])}
        for linha in saida
    ]


def avaliar(
    par: Par, metodo: str, pares: pl.DataFrame, passos: pl.DataFrame
) -> tuple[list[dict], pl.DataFrame]:
    """Validação + veredito de um método num par. A validação é medida só nos pares
    mantidos (passos não reprovados), com n/N. Devolve as linhas do resultado e os pares
    com a coluna `mantido`."""
    fora = reprovados(passos)
    pares = pares.with_columns((~pl.col("passo").is_in(fora)).alias("mantido"))
    texto, pct, n, total_n = par.validar(
        detalhar(pares.filter(pl.col("mantido")).drop("mantido"), par.a, par.b_detalhe)
    )
    total = julgar(passos, pares, par.registros_a, pct)
    total["concordancia_n_N"] = f"{n}/{total_n}"
    total["validacao"] = texto
    return linhas(par.nome, metodo, passos, total), pares


def nao_executado(par: str, metodo: str, motivo: str) -> list[dict]:
    return [{"par": par, "metodo": metodo, "passo": "total", "metrica": "erro", "valor": motivo}]


def gravar_resultado(linhas_: list[dict], caminho: Path) -> pl.DataFrame:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tabela = pl.DataFrame(
        linhas_, schema=dict.fromkeys(["par", "metodo", "passo", "metrica", "valor"], pl.String)
    )
    tabela.write_csv(caminho)
    return tabela


def resumo_largo(tabela: pl.DataFrame) -> pl.DataFrame:
    """Uma linha por par e método com os números do total (a tabela-resumo)."""
    return tabela.filter(pl.col("passo") == "total").pivot(
        on="metrica", index=["par", "metodo"], values="valor", aggregate_function="first"
    )


# ---------------------------------------------------------------- checagem (99)
def ler_csv_texto(caminho: Path) -> pl.DataFrame:
    return pl.read_csv(caminho, infer_schema=False).with_columns(pl.all().fill_null(""))


def _numero(texto: str) -> float | None:
    try:
        return float(texto)
    except ValueError:
        return None


def checar(
    obtido: pl.DataFrame | None, esperado: pl.DataFrame, metodos: list[str] | None
) -> pl.DataFrame:
    """Cada métrica obtida ao lado da esperada: COERENTE, DIVERGE ou SEM REFERÊNCIA.

    Número: COERENTE se |obtido − esperado| <= tolerância da linha do esperado.csv.
    Texto (veredito): COERENTE se igual. Esperado sem valor: SEM REFERÊNCIA.
    Esperado com valor e nada obtido: DIVERGE ("não obtido").
    """
    chave = ["par", "metodo", "passo", "metrica"]
    if metodos is not None:
        esperado = esperado.filter(pl.col("metodo").is_in(metodos))
    if obtido is None:
        obtido = pl.DataFrame(schema=dict.fromkeys([*chave, "valor"], pl.String))
    juntos = obtido.join(esperado, on=chave, how="full", coalesce=True).with_columns(
        pl.col("valor", "valor_esperado", "tolerancia", "fonte").fill_null("")
    )
    saida = []
    for r in juntos.sort(chave).iter_rows(named=True):
        obt, esp = r["valor"], r["valor_esperado"]
        if esp == "":
            diferenca, veredito = "", "SEM REFERÊNCIA"
        elif obt == "":
            diferenca, veredito = "não obtido", "DIVERGE"
        elif _numero(obt) is not None and _numero(esp) is not None:
            d = _numero(obt) - _numero(esp)
            tol = _numero(r["tolerancia"]) or 0.0
            diferenca = f"{d:+g}"
            veredito = "COERENTE" if abs(d) <= tol + 1e-9 else "DIVERGE"
        else:
            diferenca = (
                "" if obt.strip().casefold() == esp.strip().casefold() else "texto diferente"
            )
            veredito = "COERENTE" if diferenca == "" else "DIVERGE"
        saida.append(
            {
                **{k: r[k] for k in chave},
                "obtido": obt,
                "esperado": esp,
                "diferenca": diferenca,
                "veredito": veredito,
                "fonte": r["fonte"] or "sem referência",
            }
        )
    return pl.DataFrame(
        saida,
        schema=dict.fromkeys(
            [*chave, "obtido", "esperado", "diferenca", "veredito", "fonte"], pl.String
        ),
    )


def escrever_checagem(caminho: Path, titulo: str, status: str, tabela: pl.DataFrame) -> None:
    contagem = {
        v: tabela.filter(pl.col("veredito") == v).height
        for v in ("COERENTE", "DIVERGE", "SEM REFERÊNCIA")
    }
    partes = [
        f"# {titulo}",
        "",
        f"Gerado em {date.today().isoformat()} pelo 99_rodar_tudo.py. Lake do 02: **não citável**.",
        "",
        f"- Etapa: {status}",
        f"- COERENTE: {contagem['COERENTE']} · DIVERGE: {contagem['DIVERGE']} · SEM REFERÊNCIA: {contagem['SEM REFERÊNCIA']}",
        "",
        "| par | método | passo | métrica | obtido | esperado | diferença | veredito | fonte |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in tabela.iter_rows(named=True):
        celulas = [
            r[k].replace("|", "/")
            for k in (
                "par",
                "metodo",
                "passo",
                "metrica",
                "obtido",
                "esperado",
                "diferenca",
                "veredito",
                "fonte",
            )
        ]
        partes.append("| " + " | ".join(celulas) + " |")
    caminho.write_text("\n".join(partes) + "\n", encoding="utf-8")
