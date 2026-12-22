"""09 · Tabelas e figuras do benchmark (07 e 08), com a identidade visual e o rodapé de preliminar.

Redesenho pós-auditoria (2026-12-09): os métodos comparados são original reproduzido,
Splink e pós-processado, todos com o controle de +35 dias.

Tabelas (CSV + XLSX, em resultados/tabelas/):
  (a) 09_tabela_a_resumo_metodos: os 4 pares × 3 métodos do 07 (concordância n/N);
  (b) 09_tabela_b_sensibilidade_vpp: VP, FP, FN, sensibilidade e VPP (IC 95%) do 08, com
      cada controle (o principal e a sensibilidade das APAC);
  (c) 09_tabela_c_antes_depois: por par e método, pares, % por acaso, concordância e
      veredito antes do redesenho (resultados/_old/antes_redesenho_2026-12-09) e depois.
      Antes, o original reproduzido é a cascata (04, +7 dias, mesmos IDs do 03).
Figuras (PNG 300 dpi + SVG, em figuras/):
  09_fig1_pares_por_metodo, 09_fig2_sensibilidade_vpp, 09_fig4_sobreposicao_cascata_splink
  e, só se a zona 0,5–0,9 do 08 tiver pares, 09_fig3_curva_limiar_splink.
Toda tabela e figura leva o RODAPE. Cores fixas do projeto; fonte Lato (se não houver, sans-serif).

Entradas: resultados/07_comparacao_metodos.csv, 08_sensibilidade_vpp.csv, 08_curva_splink.csv
e o 07 de antes do redesenho.
Saída para a checagem: resultados/09_resultado.csv (as tabelas no formato longo).

Rodar (venv do benchmark):
    python -I -B -X utf8 09_figuras_tabelas.py
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.font_manager as fm  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402
import xlsxwriter  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

FIGURAS = Path(os.environ.get("OMNISUS_FIGURAS", u.TRABALHO / "figuras"))
RODAPE = f"Preliminar · RR 2022 · lake não citável · {date.today().isoformat()}"
ANTES = (
    u.TRABALHO / "resultados" / "_old" / "antes_redesenho_2026-12-09" / "07_comparacao_metodos.csv"
)

ARDOSIA, PROFUNDO, CORAL, AMBAR, NEVOA, OSSO = (
    "#3D5A80",
    "#1F3050",
    "#EE6C4D",
    "#F4A261",
    "#E3EBF3",
    "#F6F2EE",
)
METODOS = {
    "original_reproduzido": ("original reproduzido", PROFUNDO),
    "cascata": ("cascata", PROFUNDO),  # a mesma do original reproduzido
    "splink": ("Splink", AMBAR),
    "pos_processado": ("pós-processado", CORAL),
}
CORES_PARES = [ARDOSIA, CORAL, AMBAR, PROFUNDO]

COLUNAS_A = {
    "par": "Par",
    "metodo": "Método",
    "registros_A": "Registros em A",
    "pares": "Pares",
    "pares_mantidos": "Pares mantidos",
    "pares_controle": "Pares do controle",
    "pct_acaso": "% por acaso (pior passo)",
    "pct_A_ligado": "% de A ligado",
    "concordancia_n_N": "Concordância (n/N)",
    "concordancia": "Concordância (%)",
    "validacao": "Validação",
    "veredito": "Veredito",
    "situacao": "Situação",
    "erro": "Não rodou porque",
}
METRICAS_B = [
    "verdadeiros",
    "pares_mantidos",
    "vp",
    "fp",
    "fn",
    "sensibilidade",
    "vpp",
    "pct_acaso",
]


def fonte() -> str:
    """Lato se estiver instalada (no Windows, também a pasta de fontes do usuário); senão sans-serif."""
    for pasta in (
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts",
    ):
        for arquivo in pasta.glob("Lato-*.ttf") if pasta.exists() else []:
            fm.fontManager.addfont(str(arquivo))
    return "Lato" if "Lato" in {f.name for f in fm.fontManager.ttflist} else "sans-serif"


def estilo() -> None:
    plt.rcParams.update(
        {
            "font.family": fonte(),
            "font.size": 9,
            "figure.facecolor": OSSO,
            "axes.facecolor": OSSO,
            "savefig.facecolor": OSSO,
            "axes.edgecolor": PROFUNDO,
            "axes.labelcolor": PROFUNDO,
            "text.color": PROFUNDO,
            "xtick.color": PROFUNDO,
            "ytick.color": PROFUNDO,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": NEVOA,
            "grid.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
        }
    )


def salvar(fig, figuras: Path, nome: str) -> list[Path]:
    fig.text(0.01, 0.01, RODAPE, fontsize=7, color=ARDOSIA, ha="left", va="bottom")
    figuras.mkdir(parents=True, exist_ok=True)
    caminhos = [figuras / f"{nome}.png", figuras / f"{nome}.svg"]
    fig.savefig(caminhos[0], dpi=300)
    fig.savefig(caminhos[1])
    plt.close(fig)
    return caminhos


def gravar_tabela(tabela: pl.DataFrame, pasta: Path, nome: str) -> list[Path]:
    """CSV (com BOM, abre certo no Excel) e XLSX, os dois com o rodapé abaixo da tabela."""
    pasta.mkdir(parents=True, exist_ok=True)
    csv, xlsx = pasta / f"{nome}.csv", pasta / f"{nome}.xlsx"
    tabela.write_csv(csv, include_bom=True)
    with csv.open("a", encoding="utf-8") as arquivo:
        arquivo.write(f'"{RODAPE}"\n')
    with xlsxwriter.Workbook(xlsx) as livro:
        tabela.write_excel(
            livro, worksheet="tabela", autofit=True, table_style="Table Style Light 1"
        )
        livro.get_worksheet_by_name("tabela").write(tabela.height + 2, 0, RODAPE)
    return [csv, xlsx]


def nome_metodo(coluna: str = "metodo") -> pl.Expr:
    return pl.col(coluna).replace_strict(
        {k: v[0] for k, v in METODOS.items()}, default=pl.col(coluna)
    )


# ---------------------------------------------------------------- tabelas
def tabela_a(c07: pl.DataFrame) -> pl.DataFrame:
    colunas = {k: v for k, v in COLUNAS_A.items() if k in c07.columns}
    return c07.select(list(colunas)).with_columns(nome_metodo()).rename(colunas)


# depois → o método de antes que corresponde a ele
ANTES_DE = {
    "original_reproduzido": "cascata",
    "splink": "splink",
    "pos_processado": "pos_processado",
}


def tabela_c(c07: pl.DataFrame, antes: pl.DataFrame) -> pl.DataFrame:
    """Antes × depois do redesenho, por par e método."""

    def lado(t: pl.DataFrame, sufixo: str) -> pl.DataFrame:
        conc = (
            pl.col("concordancia_n_N")
            if "concordancia_n_N" in t.columns
            else pl.lit(None, pl.String)
        )
        return t.select(
            "par",
            "metodo",
            pl.coalesce("pares_mantidos", "pares").alias(f"pares{sufixo}"),
            pl.col("pares_controle").alias(f"controle{sufixo}"),
            pl.col("pct_acaso").alias(f"acaso{sufixo}"),
            pl.when(conc.is_not_null())
            .then(pl.format("{} ({}%)", conc, pl.col("concordancia")))
            .otherwise(pl.col("concordancia"))
            .alias(f"conc{sufixo}"),
            pl.coalesce(*[c for c in ("veredito", "situacao", "erro") if c in t.columns]).alias(
                f"ver{sufixo}"
            ),
        )

    depois = lado(c07, "_depois")
    antes_ = lado(
        antes.with_columns(pl.col("metodo").replace({v: k for k, v in ANTES_DE.items()})).filter(
            pl.col("metodo").is_in(list(ANTES_DE))
        ),
        "_antes",
    )
    t = depois.join(antes_, on=["par", "metodo"], how="full", coalesce=True)
    return t.select(
        pl.col("par").alias("Par"),
        nome_metodo().alias("Método"),
        pl.col("metodo")
        .replace_strict(
            {
                k: METODOS.get(v, (v,))[0] + (" (+7 dias)" if k == "original_reproduzido" else "")
                for k, v in ANTES_DE.items()
            },
            default=None,
        )
        .alias("Método antes"),
        pl.col("pares_antes").alias("Pares antes"),
        pl.col("pares_depois").alias("Pares depois"),
        pl.col("controle_antes").alias("Pares do controle antes"),
        pl.col("controle_depois").alias("Pares do controle depois"),
        pl.col("acaso_antes").alias("% por acaso antes (pior passo)"),
        pl.col("acaso_depois").alias("% por acaso depois (pior passo)"),
        pl.col("conc_antes").alias("Concordância antes (todos os pares)"),
        pl.col("conc_depois").alias("Concordância depois (mantidos, n/N)"),
        pl.col("ver_antes").alias("Veredito antes"),
        pl.col("ver_depois").alias("Veredito depois"),
    )


def ic(valor: str, inf: str, sup: str) -> pl.Expr:
    return pl.when(pl.col(valor).is_not_null()).then(
        pl.format("{} ({}–{})", pl.col(valor), pl.col(inf), pl.col(sup))
    )


CONJUNTOS = {"régua": "mantidos pela régua", "todos": "todos os pares achados"}


def nao_convergiu() -> pl.Expr:
    return pl.col("situacao_splink").fill_null("").str.starts_with("não convergiu")


def tabela_b(c08: pl.DataFrame) -> pl.DataFrame:
    """Onde o EM do Splink não convergiu, os números ficam vazios (não são 0 pares)."""
    numeros = ["pares_mantidos", "vp", "fp", "fn", "sensibilidade", "vpp", "pct_acaso"]
    c08 = c08.with_columns(pl.when(~nao_convergiu()).then(pl.col(c)).alias(c) for c in numeros)
    return c08.select(
        pl.col("par").alias("Par"),
        nome_metodo().alias("Método"),
        pl.col("controle").alias("Controle negativo"),
        pl.col("conjunto").replace_strict(CONJUNTOS, default=pl.col("conjunto")).alias("Conjunto"),
        pl.col("verdadeiros").alias("Pares verdadeiros"),
        pl.col("pares_mantidos").alias("Pares mantidos"),
        pl.col("vp").alias("VP"),
        pl.col("fp").alias("FP"),
        pl.col("fn").alias("FN"),
        ic("sensibilidade", "sens_ic_inf", "sens_ic_sup").alias("Sensibilidade % (IC 95%)"),
        ic("vpp", "vpp_ic_inf", "vpp_ic_sup").alias("VPP % (IC 95%)"),
        pl.col("pct_acaso").alias("% por acaso"),
        pl.coalesce("situacao_splink", "veredito").alias("Veredito"),
    )


def longo(c07: pl.DataFrame, c08: pl.DataFrame | None) -> list[dict]:
    """As tabelas no formato longo do NN_resultado.csv, para a checagem do 99."""
    linhas = [
        {"par": r["par"], "metodo": r["metodo"], "passo": "total", "metrica": m, "valor": r[m]}
        for r in c07.iter_rows(named=True)
        for m in COLUNAS_A
        if m not in ("par", "metodo", "validacao") and m in r
    ]
    if c08 is not None:
        c08 = c08.filter(pl.col("principal"))
        linhas += [
            {
                "par": r["par"],
                "metodo": r["metodo"],
                "passo": "total",
                "metrica": m if r["conjunto"] == "régua" else f"{m}_todos",
                "valor": "" if r[m] is None else str(r[m]),
            }
            for r in c08.iter_rows(named=True)
            for m in METRICAS_B
        ]
    return linhas


# ---------------------------------------------------------------- figuras
def numero(tabela: pl.DataFrame, *colunas: str) -> pl.DataFrame:
    return tabela.with_columns(pl.col(c).cast(pl.Float64, strict=False) for c in colunas)


def br(valor: float, casas: int = 0) -> str:
    """Número no formato brasileiro: 1.182; 0,1."""
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


EIXO_BR = FuncFormatter(lambda valor, _: br(valor))


def por_que_nao_roda(r: dict, registros_a: str | None) -> str:
    """O rótulo da figura 1 para um método que não roda no par."""
    if r["situacao"] == "zona vazia":
        return "zona vazia\n(= Splink)"
    if r["par"] == "SINASC→SIH":
        return "EM não\nconvergiu"
    if r["par"] == "DOMAT→SIH":
        return f"fora\n(n = {registros_a})"
    return "não roda"


def fig_pares(c07: pl.DataFrame, figuras: Path) -> list[Path]:
    situacao = pl.col("situacao") if "situacao" in c07.columns else pl.lit(None, pl.String)
    d = numero(c07, "pares", "pares_mantidos", "pares_controle").with_columns(
        pl.coalesce("pares_mantidos", "pares").alias("n"), situacao.alias("situacao")
    )
    pares = d["par"].unique(maintain_order=True).to_list()
    fig, eixos = plt.subplots(1, len(pares), figsize=(11, 3.8))
    for eixo, par in zip(eixos, pares, strict=True):
        p = d.filter(pl.col("par") == par)
        metodos = p["metodo"].to_list()
        eixo.bar(
            range(len(metodos)),
            p["n"].fill_null(0).to_list(),
            color=[METODOS[m][1] for m in metodos],
        )
        linhas = p.to_dicts()
        splink = next((r for r in linhas if r["metodo"] == "splink"), {})
        for i, r in enumerate(linhas):
            # controle ÷ mantidos: comparável entre métodos (o da régua é o do pior passo)
            acaso = (
                "—"
                if r["pares_controle"] is None or not r["n"]
                else f"{br(100 * r['pares_controle'] / r['n'], 1)}%"
            )
            texto = (
                por_que_nao_roda(r, linhas[0]["registros_A"])
                if r["n"] is None
                else f"{br(r['n'])}\nacaso {acaso}"
            )
            iguais = ("n", "pares_controle", "pares_em_comum_com_cascata", "so_no_metodo")
            if (
                r["metodo"] == "pos_processado"
                and r["n"]
                and all(r.get(k) == splink.get(k) for k in iguais)
            ):
                texto = (
                    f"{br(r['n'])}\n= Splink"  # mesmos pares mantidos: a régua reprovou o passo 2
                )
            eixo.annotate(
                texto,
                (i, r["n"] or 0),
                ha="center",
                va="bottom",
                fontsize=7,
                xytext=(0, 2),
                textcoords="offset points",
            )
        eixo.set_xticks(
            range(len(metodos)),
            [METODOS[m][0] for m in metodos],
            rotation=30,
            ha="right",
            fontsize=7,
        )
        eixo.set_title(par, fontsize=10, color=PROFUNDO)
        eixo.margins(y=0.25)
        eixo.yaxis.set_major_formatter(EIXO_BR)
        eixo.grid(axis="x", visible=False)
    eixos[0].set_ylabel("Pares mantidos")
    fig.suptitle(
        "Pares mantidos por par e método (rótulo: n e % por acaso = controle de +35 dias ÷ mantidos)",
        fontsize=11,
        color=PROFUNDO,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    return salvar(fig, figuras, "09_fig1_pares_por_metodo")


def fig_sens_vpp(c08: pl.DataFrame, figuras: Path) -> list[Path]:
    # Splink e pós-processado só entram onde o EM convergiu
    d = numero(
        c08.filter(pl.col("principal") & ~nao_convergiu()),
        "sensibilidade",
        "sens_ic_inf",
        "sens_ic_sup",
        "vpp",
        "vpp_ic_inf",
        "vpp_ic_sup",
    )
    pares = c08["par"].unique(maintain_order=True).to_list()
    fig, eixos = plt.subplots(1, len(pares), figsize=(4 * len(pares), 4), squeeze=False)
    for eixo, par in zip(eixos[0], pares, strict=True):
        for r in d.filter(pl.col("par") == par).iter_rows(named=True):
            if r["sensibilidade"] is None or r["vpp"] is None:
                continue
            x, y = r["sensibilidade"], r["vpp"]
            cor = METODOS[r["metodo"]][1]
            eixo.errorbar(
                x,
                y,
                xerr=[[x - r["sens_ic_inf"]], [r["sens_ic_sup"] - x]],
                yerr=[[y - r["vpp_ic_inf"]], [r["vpp_ic_sup"] - y]],
                fmt="o" if r["conjunto"] == "régua" else "s",
                color=cor,
                markerfacecolor=cor if r["conjunto"] == "régua" else OSSO,
                label=f"{METODOS[r['metodo']][0]} · {CONJUNTOS[r['conjunto']]}",
                capsize=3,
                markersize=6,
            )
        notas = []
        do_par = c08.filter((pl.col("par") == par) & pl.col("principal"))
        regua = do_par.filter((pl.col("metodo") == "cascata") & (pl.col("conjunto") == "régua"))
        if regua["pares_mantidos"].sum() == 0:
            notas.append("Cascata: régua reprovou todos os passos")
        situacao = do_par.filter(pl.col("metodo") == "splink")["situacao_splink"].drop_nulls()
        if situacao.len():
            notas.append("Splink: " + situacao[0].replace(", mas", ",\nmas"))
        # canto inferior direito: sem ponto nem barra de erro nos três pares
        eixo.text(
            97,
            4,
            "\n".join(notas),
            ha="right",
            va="bottom",
            fontsize=8,
            color=PROFUNDO,
            linespacing=1.4,
        )
        eixo.set_xlim(0, 100)
        eixo.set_ylim(0, 100)
        eixo.set_xlabel("Sensibilidade (%)")
        eixo.set_title(par, fontsize=10, color=PROFUNDO)
    eixos[0][0].set_ylabel("VPP (%)")
    legenda = {}
    for eixo in eixos[0]:
        legenda.update(zip(*eixo.get_legend_handles_labels()[::-1], strict=True))
    fig.legend(
        legenda.values(),
        legenda.keys(),
        fontsize=7,
        frameon=False,
        loc="lower center",
        ncols=3,
        bbox_to_anchor=(0.5, 0.04),
    )
    fig.suptitle(
        "Sensibilidade × VPP contra o CNS criptografado (IC 95% de Wilson; círculo = régua, quadrado vazado = todos os pares)",
        fontsize=10,
        color=PROFUNDO,
    )
    fig.tight_layout(rect=(0, 0.16, 1, 1))
    return salvar(fig, figuras, "09_fig2_sensibilidade_vpp")


def fig_curva(curva: pl.DataFrame, figuras: Path) -> list[Path]:
    d = numero(curva, "limiar", "sensibilidade", "vpp")
    fig, eixo = plt.subplots(figsize=(6.5, 4.8))
    for cor, par in zip(CORES_PARES, d["par"].unique(maintain_order=True).to_list(), strict=False):
        p = d.filter(pl.col("par") == par).drop_nulls(["sensibilidade", "vpp"]).sort("limiar")
        eixo.plot(p["sensibilidade"], p["vpp"], "-o", color=cor, label=par, markersize=4)
        for r in p.filter(pl.col("limiar").is_in([0.5, 0.9, 0.99])).iter_rows(named=True):
            eixo.annotate(
                br(r["limiar"], 2),
                (r["sensibilidade"], r["vpp"]),
                fontsize=7,
                xytext=(4, 4),
                textcoords="offset points",
                color=cor,
            )
    eixo.set_xlim(0, 100)
    eixo.set_ylim(0, 100)
    eixo.set_xlabel("Sensibilidade (%)")
    eixo.set_ylabel("VPP (%)")
    eixo.legend(fontsize=8, frameon=False)
    eixo.set_title(
        "Splink: sensibilidade × VPP com o limiar de 0,5 a 0,99", fontsize=11, color=PROFUNDO
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    return salvar(fig, figuras, "09_fig3_curva_limiar_splink")


def fig_sobreposicao(c07: pl.DataFrame, c08: pl.DataFrame | None, figuras: Path) -> list[Path]:
    partes = [
        numero(
            c07.filter(pl.col("metodo") == "splink"),
            "pares_em_comum_com_cascata",
            "so_no_metodo",
            "so_na_cascata",
        ).select(
            "par",
            pl.col("pares_em_comum_com_cascata").alias("comum"),
            pl.col("so_no_metodo").alias("so_splink"),
            pl.col("so_na_cascata").alias("so_cascata"),
        )
    ]
    if c08 is not None:
        partes.append(
            numero(
                c08.filter(
                    (pl.col("metodo") == "splink")
                    & (pl.col("conjunto") == "todos")
                    & pl.col("principal")
                    & pl.col("situacao_splink").is_null()
                ),
                "em_comum_com_cascata",
                "so_no_metodo",
                "so_na_cascata",
            ).select(
                pl.format("{} (padrão-ouro, todos os pares)", "par").alias("par"),
                pl.col("em_comum_com_cascata").alias("comum"),
                pl.col("so_no_metodo").alias("so_splink"),
                pl.col("so_na_cascata").alias("so_cascata"),
            )
        )
    d = (
        pl.concat(partes)
        .drop_nulls()
        .with_columns(pl.sum_horizontal("comum", "so_splink", "so_cascata").alias("uniao"))
        .filter(pl.col("uniao") > 0)
    )
    altura = 0.65 * d.height + 1.9
    fig, eixo = plt.subplots(figsize=(8, altura))
    fig.subplots_adjust(left=0.14, right=0.97, top=1 - 0.45 / altura, bottom=1.25 / altura)
    y = list(range(d.height))[::-1]
    esquerda = [0.0] * d.height
    for coluna, rotulo, cor in (
        ("comum", "nos dois", NEVOA),
        ("so_cascata", "só na cascata", PROFUNDO),
        ("so_splink", "só no Splink", AMBAR),
    ):
        largura = (100 * d[coluna] / d["uniao"]).to_list()
        eixo.barh(
            y,
            largura,
            left=esquerda,
            height=0.6,
            color=cor,
            edgecolor=OSSO,
            linewidth=0.5,
            label=rotulo,
        )
        for yi, e, w, n in zip(y, esquerda, largura, d[coluna].to_list(), strict=True):
            cabe = w >= 2.5  # a faixa mais estreita que isso leva o número acima da barra
            eixo.text(
                e + w / 2,
                yi if cabe else yi + 0.33,
                br(n),
                ha="center",
                va="center" if cabe else "bottom",
                fontsize=8,
                color=OSSO if cabe and cor == PROFUNDO else PROFUNDO,
            )
        esquerda = [e + w for e, w in zip(esquerda, largura, strict=True)]
    eixo.set_yticks(y, d["par"].to_list())
    eixo.set_ylim(-0.5, d.height - 0.35)
    eixo.set_xlim(0, 100)
    eixo.set_xlabel("% da união dos pares mantidos (rótulo: n)")
    eixo.grid(axis="y", visible=False)
    eixo.set_title(
        "Sobreposição de pares: cascata (original reproduzido) × Splink",
        fontsize=11,
        color=PROFUNDO,
    )
    fig.legend(
        fontsize=8, frameon=False, ncols=3, loc="lower center", bbox_to_anchor=(0.5, 0.28 / altura)
    )
    return salvar(fig, figuras, "09_fig4_sobreposicao_cascata_splink")


def ler(caminho: Path) -> pl.DataFrame | None:
    if not caminho.exists() or caminho.stat().st_size <= 2:
        print(f"{caminho.name} não existe ou está vazio: a parte que depende dele fica de fora")
        return None
    t = pl.read_csv(caminho, infer_schema_length=None)
    return t if t.height else None


def main(resultados: Path, figuras: Path = FIGURAS, antes: Path = ANTES) -> pl.DataFrame:
    estilo()
    c07 = u.ler_csv_texto(resultados / "07_comparacao_metodos.csv").with_columns(
        pl.all().replace("", None)
    )
    c08, curva = (
        ler(resultados / "08_sensibilidade_vpp.csv"),
        ler(resultados / "08_curva_splink.csv"),
    )
    if c08 is not None:
        c08 = c08.with_columns(pl.col("situacao_splink").cast(pl.String))
    tabelas = resultados / "tabelas"
    gerados = gravar_tabela(tabela_a(c07), tabelas, "09_tabela_a_resumo_metodos")
    if antes.exists():
        c_antes = u.ler_csv_texto(antes).with_columns(pl.all().replace("", None))
        gerados += gravar_tabela(tabela_c(c07, c_antes), tabelas, "09_tabela_c_antes_depois")
    else:
        print(f"{antes} não existe: sem a tabela antes × depois")
    gerados += fig_pares(c07, figuras)
    if c08 is not None:
        gerados += gravar_tabela(tabela_b(c08), tabelas, "09_tabela_b_sensibilidade_vpp")
        gerados += fig_sens_vpp(c08, figuras)
    if curva is not None:  # o 08 só grava a curva dos pares com a zona 0,5–0,9 não vazia
        gerados += fig_curva(curva, figuras)
    else:
        print(
            "curva do Splink: zona 0,5–0,9 vazia ou EM que não convergiu nos pares do 08; sem a figura 3"
        )
    gerados += fig_sobreposicao(c07, c08, figuras)
    for caminho in gerados:
        print(f"gravado: {caminho}")
    return u.gravar_resultado(longo(c07, c08), resultados / "09_resultado.csv")


if __name__ == "__main__":
    main(u.RESULTADOS)
