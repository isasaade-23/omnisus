"""12 · Figuras editoriais da melhoria do determinístico (10 e 11), com a paleta v3.

  12_figA_antes_depois      dumbbell: cobertura antes e depois, por UF e par
  12_figB_ponte_cobertura   ponte: quanto cada passo acrescenta no SINASC → SIH, um painel por UF
  12_figC_motivos_sem_par   barras: por que os partos continuam sem par, um painel por UF

Todo número vem dos CSV do 10 e do 11. Intervalos de 95%:
- cobertura e motivos: Wilson;
- ganho (depois − antes): Newcombe para proporções pareadas (Stat Med 1998;17:2635, método 10),
  porque antes e depois são os mesmos registros;
- % por acaso: Poisson exato para os pares do controle ÷ pares do passo.

`UFS` diz onde estão os resultados de cada UF: RR (lake oficial), AC e MS, do 99_1.
Antes de gravar, `sobreposicoes` confere texto × texto, texto × marca e texto fora da figura;
se achar algo, o script para.

A A traz, em cada par, uma linha por UF e o total; a B e a C, um painel por UF na mesma escala.

Entradas: resultados/10_cascata.csv, 10_diagnostico.csv, 10_1_estabelecimentos_sem_aih.csv,
11_cascata.csv, 11_diagnostico.csv;
fontes/*.ttf. Saídas: resultados/para_revisao/figuras/12_fig*.{png,svg}.

Rodar (venv do benchmark):
    python -I -B -X utf8 12_figuras_editoriais.py
"""

from __future__ import annotations

import math
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.font_manager as fm  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

PASTA = u.TRABALHO / "resultados"
UFS = {
    "RR": ("Roraima", PASTA / "rr_oficial"),
    "AC": ("Acre", PASTA / "ac"),
    "MS": ("Mato Grosso do Sul", PASTA / "ms"),
}
SAIDA = PASTA / "para_revisao" / "figuras"
NUMEROS = {2: "dois", 3: "três", 4: "quatro", 5: "cinco"}

FUNDO, TEXTO, SECUNDARIO = "#F8E8D0", "#2B211E", "#5E4A43"
ANTES, DEPOIS = "#6D574F", "#B53C12"
DEPOIS_CLARO = "#D99A7C"  # laranja misturado ao fundo: o mesmo "depois", sem ênfase
GRADE = "#E3D0BA"  # malva misturada ao fundo
NEXT = ["Atkinson Hyperlegible Next Estatica", "DejaVu Sans"]  # DejaVu só para a seta
MONO = ["Atkinson Hyperlegible Mono Estatica", "DejaVu Sans Mono"]
Z = 1.959964


# ------------------------------------------------------------------ estatística
def wilson(n: int, total: int) -> tuple[float, float, float]:
    p, d = n / total, 1 + Z**2 / total
    meio = (p + Z**2 / (2 * total)) / d
    raio = Z * math.sqrt(p * (1 - p) / total + Z**2 / (4 * total**2)) / d
    return p, max(0.0, meio - raio), min(1.0, meio + raio)


def newcombe_pareado(antes: int, depois: int, total: int) -> tuple[float, float, float]:
    """Diferença depois − antes quando todo par de antes continua depois (nenhum se perde)."""
    ambos, ganho, nenhum = antes, depois - antes, total - depois
    p2, l2, u2 = wilson(antes, total)
    p1, l1, u1 = wilson(depois, total)
    margens = depois * nenhum * antes * (total - antes)  # as quatro margens da tabela 2 × 2
    phi = max(ambos * nenhum - total / 2, 0) / math.sqrt(margens) if margens else 0.0
    baixo = math.sqrt((p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2)
    cima = math.sqrt((u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2)
    return ganho / total, ganho / total - baixo, ganho / total + cima


def poisson(k: int) -> tuple[float, float]:
    """IC 95% exato da média de Poisson, por bisseção."""

    def acumulada(x: int, media: float) -> float:
        return math.fsum(
            math.exp(i * math.log(media) - media - math.lgamma(i + 1)) for i in range(x + 1)
        )

    def raiz(alvo: float, x: int) -> float:
        a, b = 1e-9, k + 10 * math.sqrt(k + 1) + 10
        for _ in range(100):
            meio = (a + b) / 2
            a, b = (meio, b) if acumulada(x, meio) > alvo else (a, meio)
        return (a + b) / 2

    return (0.0 if k == 0 else raiz(0.975, k - 1)), raiz(0.025, k)


# ------------------------------------------------------------------ texto e estilo
def br(valor: float, casas: int = 0) -> str:
    return (
        f"{valor:,.{casas}f}".replace(",", "_")
        .replace(".", ",")
        .replace("_", ".")
        .replace("-", "−")
    )


def pct(valor: float, casas: int = 1) -> str:
    return br(100 * valor, casas)


def estilo() -> None:
    for arquivo in (Path(__file__).resolve().parent / "fontes").glob("*.ttf"):
        fm.fontManager.addfont(str(arquivo))
    plt.rcParams.update(
        {
            "font.family": NEXT, "font.size": 10, "text.color": TEXTO, "figure.facecolor": FUNDO, "axes.facecolor": "none",
            "savefig.facecolor": FUNDO, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
            "axes.edgecolor": SECUNDARIO, "xtick.color": SECUNDARIO, "ytick.color": TEXTO, "svg.fonttype": "path",
        }
    )  # fmt: skip


def moldura(fig, titulo: str, subtitulo: str, notas: str) -> None:
    """Título que afirma, subtítulo que mede e rodapé, alinhados à esquerda; distâncias em polegadas."""
    alt, larg = fig.get_figheight(), fig.get_figwidth()
    x = 0.4 / larg
    fig.text(x, 1 - 0.38 / alt, titulo, fontsize=16, fontweight="bold", va="top", linespacing=1.15)
    linhas = titulo.count("\n") + 1
    fig.text(
        x,
        1 - (0.50 + 0.335 * linhas) / alt,
        subtitulo,
        fontsize=10.5,
        color=SECUNDARIO,
        va="top",
        linespacing=1.35,
    )
    fig.text(x, 0.28 / alt, notas, fontsize=7.8, color=SECUNDARIO, va="bottom", linespacing=1.45)


def onde() -> str:
    """'em Roraima' com uma UF; 'nos três estados' com mais."""
    return (
        f"em {next(iter(UFS.values()))[0]}"
        if len(UFS) == 1
        else f"nos {NUMEROS.get(len(UFS), len(UFS))} estados"
    )


def fonte_dados(bases: str) -> str:
    return f"Fonte: {bases} (DATASUS), {', '.join(UFS)}, {u.ANO}; SIH com AIH de {u.ANO} e {u.ANO + 1}. Arquivos do FTP oficial. Preliminar."


# ------------------------------------------------------------------ verificador
def sobreposicoes(fig) -> list[str]:
    """Texto × texto, texto × marca (barra, ponto, linha de dado) e texto a menos de 0,25 pol da borda.
    A grade (gid "grade") pode passar atrás de texto."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    textos, marcas = [], []
    for t in fig.findobj(matplotlib.text.Text):
        if t.get_visible() and t.get_text().strip():
            textos.append((t.get_text().replace("\n", " ")[:45], t.get_window_extent(r)))
    for eixo in fig.axes:
        for p in eixo.patches:
            marcas.append(("barra", p.get_window_extent(r)))
        for linha in eixo.lines:
            if linha.get_gid() == "grade":
                continue
            caixa = linha.get_window_extent(r)
            folga = (
                linha.get_markersize()
                if linha.get_marker() not in ("None", None, "")
                else linha.get_linewidth()
            ) / 2
            marcas.append(("linha/ponto", caixa.padded(folga * fig.dpi / 72)))

    def cruza(a, b) -> bool:
        return min(a.x1, b.x1) - max(a.x0, b.x0) > 0.5 and min(a.y1, b.y1) - max(a.y0, b.y0) > 0.5

    achados = []
    for i, (nome, caixa) in enumerate(textos):
        if (
            min(caixa.x0, caixa.y0, fig.bbox.x1 - caixa.x1, fig.bbox.y1 - caixa.y1)
            < 0.25 * fig.dpi
        ):
            achados.append(f"fora da margem: {nome}")
        achados += [
            f"texto × texto: {nome} | {outro}" for outro, c in textos[i + 1 :] if cruza(caixa, c)
        ]
        achados += [f"texto × {tipo}: {nome}" for tipo, c in marcas if cruza(caixa, c)]
    return achados


def salvar(fig, nome: str) -> list[Path]:
    achados = sobreposicoes(fig)
    n = len(
        [t for t in fig.findobj(matplotlib.text.Text) if t.get_visible() and t.get_text().strip()]
    )
    print(f"{nome}: {n} textos conferidos, {len(achados)} sobreposições")
    if achados:
        raise SystemExit("\n".join(achados))
    SAIDA.mkdir(parents=True, exist_ok=True)
    caminhos = [SAIDA / f"{nome}.png", SAIDA / f"{nome}.svg"]
    fig.savefig(caminhos[0], dpi=300)
    fig.savefig(caminhos[1])
    plt.close(fig)
    return caminhos


# ------------------------------------------------------------------ dados
def ler(uf: str) -> dict:
    pasta = UFS[uf][1]
    casc = {r["passo"]: r for r in pl.read_csv(pasta / "10_cascata.csv").iter_rows(named=True)}
    domat = {r["passo"]: r for r in pl.read_csv(pasta / "11_cascata.csv").iter_rows(named=True)}

    def total(
        arquivo: str,
    ) -> int:  # o município está preenchido em todos: a soma é o total de registros
        d = pl.read_csv(pasta / arquivo)
        return d.filter(pl.col("dimensao") == "município de residência")["registros"].sum()

    diag = pl.read_csv(pasta / "10_diagnostico.csv")
    sem_aih = pl.read_csv(pasta / "10_1_estabelecimentos_sem_aih.csv")
    if sem_aih["aih_de_parto"].sum():
        raise ValueError(f"{uf}: há AIH de parto no motivo 3; rever o rótulo da figura C")
    return {
        "cascata": casc,
        "partos": total("10_diagnostico.csv"),
        "motivos": {
            r["categoria"][:1]: r["sem_par_depois"]
            for r in diag.filter(pl.col("dimensao") == "motivo").iter_rows(named=True)
        },
        "sem_aih": dict(sem_aih.group_by("grupo").agg(pl.col("partos").sum()).iter_rows()),
        "sem_sus": sem_aih.filter(pl.col("vinc_sus").cast(pl.String) == "0")["partos"].sum(),
        "pares": [
            (
                "SINASC→SIH",
                "partos",
                total("10_diagnostico.csv"),
                casc["original"]["pares"],
                casc["total mantido"]["pares"],
            ),
            (
                "DOMAT→SIH",
                "óbitos maternos",
                total("11_diagnostico.csv"),
                domat["original"]["pares"],
                domat["total mantido"]["pares"],
            ),
        ],
    }


# ------------------------------------------------------------------ figuras
def fig_a(dados: dict) -> list[Path]:
    por_uf = [(uf, *par) for uf, d in dados.items() for par in d["pares"]]
    somas = [
        (par, unid, *(sum(x[i] for x in por_uf if x[1] == par) for i in (3, 4, 5)))
        for _, par, unid, *_ in por_uf[:2]
    ]
    linhas = []
    for soma in somas:  # em cada par, as UF e o total
        linhas += [x for x in por_uf if x[1] == soma[0]] + (
            [("Total", *soma)] if len(dados) > 1 else []
        )
    alto = 2.75 + 1.25 * len(linhas)
    larg_eixo = 5.45
    fig = plt.figure(figsize=(10, alto))
    eixo = fig.add_axes([0.235, 1.25 / alto, larg_eixo / 10, 1.25 * len(linhas) / alto])
    eixo.set(xlim=(0, 100), ylim=(len(linhas) - 0.5, -0.5))
    for x in (0, 25, 50, 75, 100):
        eixo.axvline(x, color=GRADE, lw=0.8, zorder=0, gid="grade")
    limpa = {"fc": FUNDO, "ec": "none", "pad": 1}  # tira a grade de trás do número, sem borda
    ponto = 12  # diâmetro do ponto com o contorno, em pontos tipográficos
    for y, (uf, par, unidade, n, a, d) in enumerate(linhas):
        g, lg, ug = newcombe_pareado(a, d, n)
        eixo.plot(
            [100 * a / n, 100 * d / n],
            [y, y],
            color=DEPOIS,
            lw=2.2,
            zorder=3,
            solid_capstyle="butt",
        )
        for nome, k, cor, cheio, lado in (
            ("antes", a, ANTES, FUNDO, -1),
            ("depois", d, DEPOIS, DEPOIS, 1),
        ):
            p, lo, s = wilson(k, n)
            cabe = (s - lo) * larg_eixo * 72 < ponto
            if not cabe:
                eixo.add_patch(
                    Rectangle(
                        (100 * lo, y - 0.085),
                        100 * (s - lo),
                        0.17,
                        color=cor,
                        alpha=0.28,
                        lw=0,
                        zorder=2,
                    )
                )
            eixo.plot(100 * p, y, "o", ms=10, mfc=cheio, mec=cor, mew=2, zorder=4)
            va = "bottom" if lado < 0 else "top"
            eixo.text(
                100 * p,
                y + lado * 0.14,
                f"{nome} {pct(p)}% ({pct(lo)}–{pct(s)})",
                family=MONO,
                fontsize=9,
                color=cor,
                ha="center",
                va=va,
                bbox=limpa,
            )
            if cabe:
                eixo.text(
                    100 * p,
                    y + lado * 0.31,
                    "IC menor que o ponto",
                    fontsize=7.8,
                    color=SECUNDARIO,
                    ha="center",
                    va=va,
                    bbox=limpa,
                )
        eixo.text(-35.8, y - 0.03, f"{uf} · {par}", fontsize=12, fontweight="bold", va="bottom")
        eixo.text(
            -35.8, y + 0.03, f"n = {br(n)} {unidade}", fontsize=9, color=SECUNDARIO, va="top"
        )
        eixo.text(
            104,
            y - 0.03,
            f"+{pct(g)} p.p.",
            family=MONO,
            fontsize=13,
            fontweight="bold",
            color=DEPOIS,
            va="bottom",
        )
        eixo.text(
            104,
            y + 0.03,
            f"IC 95% {pct(lg)} a {pct(ug)}",
            family=MONO,
            fontsize=8.5,
            color=SECUNDARIO,
            va="top",
        )
        if par == "DOMAT→SIH":
            eixo.text(
                104,
                y + 0.2,
                "n pequeno ·\ninterpretar com cautela",
                fontsize=8.5,
                color=TEXTO,
                va="top",
                linespacing=1.15,
            )
    eixo.set_xticks(
        [0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], family=MONO, fontsize=8.5
    )
    eixo.set_yticks([])
    eixo.tick_params(length=0, pad=6)
    eixo.spines["bottom"].set_visible(False)
    (_, _, _, a1, d1), (_, _, n2, a2, d2) = somas
    moldura(
        fig,
        f"A nova cascata liga {br(d1 - a1)} partos a mais {onde()};\nnos óbitos maternos, são {br(d2 - a2)} a mais em {br(n2)}",
        "Cobertura: % de registros com internação encontrada no SIH, antes (cascata original) e depois (cascata nova)",
        "Faixa translúcida e parênteses: IC 95% de Wilson. Ganho em pontos percentuais: IC 95% de Newcombe para proporções pareadas.\n"
        + fonte_dados("SINASC, SIM (DOMAT) e SIH"),
    )
    return salvar(fig, "12_figA_antes_depois")


PASSO_D = "d · idade da mãe sem nascimento"
PASSOS_B = [
    ("a · SIH 2023", "+ SIH 2023"),
    ("c · só AIH de parto", "+ só AIH\nde parto"),
    ("b1 · janela ±1 dia", "+ janela de\n±1 dia"),
    ("e · outro CNES, mesmo município", "+ outro CNES,\nmesmo município"),
]


def fig_b(dados: dict) -> list[Path]:
    alto = 2.6 + 4.6 + 5.3 * (len(dados) - 1)
    fig = plt.figure(figsize=(10, alto))
    for i, (uf, d) in enumerate(dados.items()):
        eixo = fig.add_axes([0.04, (1.72 + 5.3 * (len(dados) - 1 - i)) / alto, 0.92, 3.95 / alto])
        n, c = d["partos"], d["cascata"]
        ini, fim = c["original"], c["total mantido"]
        eixo.set(xlim=(-0.5, 5.5), ylim=(0, 100))
        acumulado, colunas = ini["pares"], [("Original", ini, 0, ini["pares"], ANTES)]
        for chave, nome in PASSOS_B:
            p = c[chave]
            colunas.append((nome, p, acumulado, acumulado + p["pares"], DEPOIS))
            acumulado += p["pares"]
        colunas.append(("Cascata nova", fim, 0, fim["pares"], DEPOIS))
        assert fim["pares"] - acumulado == c[PASSO_D]["pares"]
        for x, (nome, p, base, topo, cor) in enumerate(colunas):
            eixo.add_patch(
                Rectangle(
                    (x - 0.31, 100 * base / n),
                    0.62,
                    100 * (topo - base) / n,
                    color=cor,
                    lw=0,
                    zorder=2,
                )
            )
            if x < 5:
                eixo.plot(
                    [x + 0.31, x + 0.69], [100 * topo / n] * 2, color=SECUNDARIO, lw=0.8, zorder=1
                )
            cob, lo, s = wilson(topo, n)
            eixo.plot(
                [x, x], [100 * lo, 100 * s], color=TEXTO, lw=1.4, zorder=3, solid_capstyle="butt"
            )
            lo, hi = (min(1, v / p["pares"]) for v in poisson(p["pares_controle"]))
            y = 100 * s + 1.5
            total = x in (0, 5)
            eixo.text(
                x,
                y,
                f"acaso {pct(p['pares_controle'] / p['pares'])}%\n({pct(lo)}–{pct(hi)})",
                family=MONO,
                fontsize=7.8,
                color=SECUNDARIO,
                ha="center",
                va="bottom",
                linespacing=1.3,
            )
            grande = f"{pct(cob)}%" if total else f"+{pct(p['pares'] / n)} p.p."
            eixo.text(
                x,
                y + 9.2,
                grande,
                family=MONO,
                fontsize=14 if total else 12,
                fontweight="bold",
                color=cor,
                ha="center",
                va="bottom",
            )
            eixo.text(
                x,
                -2.5,
                nome,
                fontsize=10,
                fontweight="bold" if total else "normal",
                ha="center",
                va="top",
                linespacing=1.15,
            )
            eixo.text(
                x,
                -13.5,
                f"{'' if total else '+'}{br(p['pares'])} pares",
                family=MONO,
                fontsize=8.5,
                color=SECUNDARIO,
                ha="center",
                va="top",
            )
        eixo.set_xticks([])
        eixo.set_yticks([])
        eixo.text(
            -0.31,
            99,
            f"{UFS[uf][0]} · n = {br(n)} partos",
            fontsize=10.5,
            fontweight="bold",
            va="top",
        )
    soma = lambda chave: sum(d["cascata"][chave]["pares"] for d in dados.values())  # noqa: E731
    ganho = soma("total mantido") - soma("original")
    sih_2023 = soma("a · SIH 2023")
    maior_c = [
        uf
        for uf, d in dados.items()
        if d["cascata"]["c · só AIH de parto"]["pares"] > d["cascata"]["a · SIH 2023"]["pares"]
    ]
    assert maior_c == ["RR"]  # o que o título diz
    passo_d = "; ".join(
        f"{uf} {d['cascata'][PASSO_D]['pares']} ({d['cascata'][PASSO_D]['pares_controle']} no controle)"
        for uf, d in dados.items()
    )
    moldura(
        fig,
        f"O SIH 2023 responde por {pct(sih_2023 / ganho, 0)}% do ganho {onde()};\nsó em Roraima o filtro de AIH de parto pesa mais",
        "SINASC→SIH: % dos partos com internação encontrada, passo a passo, e % dos pares de cada passo que se esperam por acaso",
        f"Traço vertical: IC 95% de Wilson da cobertura acumulada. Acaso: pares do controle negativo (nascimento da mãe + 35 dias) ÷ pares do passo, IC 95% de Poisson.\n"
        f"A cascata nova inclui os pares do passo pela idade da mãe, não desenhado: {passo_d}.\n{fonte_dados('SINASC e SIH')}",
    )
    return salvar(fig, "12_figB_ponte_cobertura")


# motivo no 10 → rótulo, situação, e se o parto foi fora de um hospital com AIH da UF
MOTIVOS = {
    "1": ("Sem CNES", "aldeia, domicílio ou outros", True),
    "2": ("Parto fora da UF", "só há SIH da própria UF", True),
    "3": ("Estabelecimento sem AIH", "nenhuma AIH de parto em 2022 nem 2023", True),
    "4": ("Nascimento da mãe vazio", "hospital com AIH", False),
    "5": ("Empate", "duas ou mais AIH possíveis", False),
    "6": ("AIH disputada", "a única possível serve a outro parto", False),
    "7": ("Nenhuma AIH compatível", "hospital com AIH", False),
}


def fig_c(dados: dict) -> list[Path]:
    listas = {
        uf: sorted(((k, v) for k, v in d["motivos"].items() if v), key=lambda kv: -kv[1])
        for uf, d in dados.items()
    }
    passo = 0.58
    altos = [passo * len(x) for x in listas.values()]
    maior = max(
        x[0][1] / sum(v for _, v in x) for x in listas.values()
    )  # a mesma escala em todos os painéis
    alto = 3.35 + sum(altos) + 0.45 * len(altos)
    fig = plt.figure(figsize=(10, alto))
    topo = alto - 1.6
    for (uf, lista), h in zip(listas.items(), altos, strict=True):
        eixo = fig.add_axes([0.335, (topo - 0.45 - h) / alto, 0.40, h / alto])
        topo -= h + 0.45
        n = sum(v for _, v in lista)
        assert n == dados[uf]["partos"] - dados[uf]["cascata"]["total mantido"]["pares"]
        eixo.set(xlim=(0, 100 * maior * 1.06), ylim=(len(lista) - 0.5, -0.5))
        for y, (k, v) in enumerate(lista):
            nome, detalhe, fora = MOTIVOS[k]
            p, lo, s = wilson(v, n)
            eixo.add_patch(
                Rectangle(
                    (0, y - 0.29),
                    100 * p,
                    0.58,
                    color=DEPOIS if fora else DEPOIS_CLARO,
                    lw=0,
                    zorder=2,
                )
            )
            eixo.plot(
                [100 * lo, 100 * s], [y, y], color=TEXTO, lw=1.4, zorder=3, solid_capstyle="butt"
            )
            valor = f"{br(v)} · {pct(p)}%"
            eixo.text(
                100 * s + 0.9, y, valor, family=MONO, fontsize=10.5, fontweight="bold", va="center"
            )
            eixo.annotate(
                f"({pct(lo)}–{pct(s)})",
                (100 * s + 0.9, y),
                xytext=(6.7 * len(valor) + 8, 0),
                textcoords="offset points",
                family=MONO,
                fontsize=8.5,
                color=SECUNDARIO,
                va="center",
            )
            eixo.annotate(
                nome,
                (0, y),
                xytext=(-10, 0.5),
                textcoords="offset points",
                fontsize=10.5,
                fontweight="bold" if fora else "normal",
                ha="right",
                va="bottom",
            )
            eixo.annotate(
                detalhe,
                (0, y),
                xytext=(-10, -0.5),
                textcoords="offset points",
                fontsize=8.3,
                color=SECUNDARIO,
                ha="right",
                va="top",
            )
        eixo.axvline(0, color=SECUNDARIO, lw=0.8, zorder=3, gid="grade")
        eixo.set_xticks([])
        eixo.set_yticks([])
        eixo.spines["bottom"].set_visible(False)
        fig.text(
            0.04,
            (topo + h + 0.2) / alto,
            f"{UFS[uf][0]} · n = {br(n)} partos sem par",
            fontsize=10.5,
            fontweight="bold",
            va="center",
        )
    composicao = []
    for uf, d in dados.items():
        assert sum(d["sem_aih"].values()) == d["motivos"]["3"]
        grupos = "; ".join(
            f"{g}, {br(v)}" for g, v in sorted(d["sem_aih"].items(), key=lambda gv: -gv[1])
        )
        composicao.append(
            f"{uf}: {grupos}"
            + (f" (sem vínculo SUS no CNES, {br(d['sem_sus'])})" if d["sem_sus"] else "")
        )
    sem_rr = [d["motivos"] for uf, d in dados.items() if uf != "RR"]
    compativel = sum(x["7"] for x in sem_rr) / sum(sum(x.values()) for x in sem_rr)
    moldura(
        fig,
        f"No Acre e em Mato Grosso do Sul, {pct(compativel, 0)}% dos partos sem par\nforam em hospital com AIH, mas nenhuma é compatível",
        "SINASC→SIH: motivo de cada parto sem par depois da cascata nova, em número e % (IC 95%)",
        "Laranja cheio: parto fora de hospital com AIH no SIH da UF. Laranja claro: parto em hospital com AIH. Cada parto tem um motivo só. Traço: IC 95% de Wilson.\n"
        + "Estabelecimento sem AIH, em partos, pela natureza jurídica no CNES:\n"
        + "\n".join(composicao)
        + "\n"
        + fonte_dados("SINASC e SIH"),
    )
    return salvar(fig, "12_figC_motivos_sem_par")


def main() -> list[Path]:
    estilo()
    dados = {uf: ler(uf) for uf in UFS}
    return fig_a(dados) + fig_b(dados) + fig_c(dados)


if __name__ == "__main__":
    for arquivo in main():
        print(
            datetime.fromtimestamp(arquivo.stat().st_mtime).strftime("%d/%m/%Y %H:%M:%S"),
            f"{arquivo.stat().st_size / 1024:.0f} KB",
            arquivo,
        )
