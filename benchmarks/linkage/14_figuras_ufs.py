"""14 · Figuras da melhoria do determinístico em todas as UFs, com o Brasil (soma das UFs).

  14_figD_antes_depois_ufs   dumbbell: cobertura do SINASC → SIH antes e depois, por UF, ordenada pelo ganho
  14_figE_ganho_por_passo    barras empilhadas: quantos p.p. cada passo da cascata nova acrescenta, por UF
  14_figF_motivos_sem_par    barras de 100%: por que os partos continuam sem par, por UF
  14_figG_domat_regioes      dumbbell: DOMAT → SIH por região e Brasil (n pequeno)

As figuras A, B e C do 12 (RR, AC e MS) não mudam. Lê as mesmas pastas que o 13 (toda pasta de
resultados com 10_cascata.csv; RR = rr_oficial) e usa a estatística, o estilo e o verificador de
sobreposição do 12: IC 95% de Wilson na cobertura, Newcombe pareado no ganho. Todo número de título
vem de cálculo, conferido por assert; o script para se o verificador achar alguma sobreposição.

Cores: o laranja e o creme do 12; nas categorias, verde e ocre mais saturados, porque a malva e
o taupe do 12 ficam abaixo do croma mínimo de um validador de paleta (OKLCH; daltonismo conferido). E: laranja,
verde, ocre; F: dois laranjas (fora de hospital com AIH) e dois verdes (em hospital com AIH).

Entradas: resultados/<caso>/10_cascata.csv, 10_diagnostico.csv, 11_cascata.csv, 11_diagnostico.csv.
Saídas: resultados/para_revisao/figuras/14_fig*.{png,svg}.

Rodar (venv do benchmark):
    python -I -B -X utf8 14_figuras_ufs.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib.pyplot as plt  # noqa: E402
import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402


def _etapa(nome: str):
    spec = importlib.util.spec_from_file_location(nome[:2], Path(__file__).with_name(nome))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


e12, e13 = _etapa("12_figuras_editoriais.py"), _etapa("13_tabela_replicacao.py")
br, pct, wilson, newcombe = e12.br, e12.pct, e12.wilson, e12.newcombe_pareado
FUNDO, TEXTO, SECUNDARIO, GRADE, ANTES, DEPOIS = (
    e12.FUNDO,
    e12.TEXTO,
    e12.SECUNDARIO,
    e12.GRADE,
    e12.ANTES,
    e12.DEPOIS,
)
MONO = e12.MONO

REGIOES = {"1": "Norte", "2": "Nordeste", "3": "Sudeste", "4": "Sul", "5": "Centro-Oeste"}
NOMES_UF = {
    "RO": "Rondônia", "AC": "Acre", "AM": "Amazonas", "RR": "Roraima", "PA": "Pará", "AP": "Amapá", "TO": "Tocantins",
    "MA": "Maranhão", "PI": "Piauí", "CE": "Ceará", "RN": "Rio Grande do Norte", "PB": "Paraíba", "PE": "Pernambuco",
    "AL": "Alagoas", "SE": "Sergipe", "BA": "Bahia", "MG": "Minas Gerais", "ES": "Espírito Santo", "RJ": "Rio de Janeiro",
    "SP": "São Paulo", "PR": "Paraná", "SC": "Santa Catarina", "RS": "Rio Grande do Sul", "MS": "Mato Grosso do Sul",
    "MT": "Mato Grosso", "GO": "Goiás", "DF": "Distrito Federal",
}  # fmt: skip
# E: os passos da composição congelada em três grupos (laranja, verde, ocre: validador da skill dataviz)
GRUPOS_E = [
    ("SIH 2023 (a)", ("a ·",), "#B53C12"),
    ("só AIH de parto (c)", ("c ·",), "#2F8551"),
    ("janela ±1 dia, outro CNES e idade (b1, e, d)", ("b1 ·", "e ·", "d ·"), "#C9902A"),
]
# F: os 7 motivos do 10 em quatro grupos; laranjas = fora de hospital com AIH da UF, verdes = em hospital com AIH
GRUPOS_F = [
    ("Sem CNES", ("1",), "#9E3510"),
    ("Fora da UF ou em estabelecimento sem AIH", ("2", "3"), "#E0893A"),
    ("Empate, AIH disputada ou nascimento vazio", ("4", "5", "6"), "#2F8551"),
    ("Nenhuma AIH compatível", ("7",), "#86B96A"),
]


# ------------------------------------------------------------------ dados
def ler(pasta: Path) -> dict:
    casc = pl.read_csv(pasta / "10_cascata.csv", infer_schema_length=None).to_dicts()
    domat = pl.read_csv(pasta / "11_cascata.csv", infer_schema_length=None).to_dicts()

    def total(
        arquivo: str,
    ) -> int:  # o município está preenchido em todos: a soma é o total de registros
        return (
            pl.read_csv(pasta / arquivo)
            .filter(pl.col("dimensao") == "município de residência")["registros"]
            .sum()
        )

    diag = pl.read_csv(pasta / "10_diagnostico.csv").filter(pl.col("dimensao") == "motivo")
    passos = {x["passo"]: x["pares"] for x in casc[1:-1]}
    return {
        "n": total("10_diagnostico.csv"), "antes": casc[0]["pares"], "depois": casc[-1]["pares"], "passos": passos,
        "motivos": {r["categoria"][:1]: r["sem_par_depois"] for r in diag.iter_rows(named=True)},
        "domat": (total("11_diagnostico.csv"), domat[0]["pares"], domat[-1]["pares"]),
    }  # fmt: skip


def dados() -> tuple[dict, str]:
    """UF → dados, com o Brasil (soma) em "BR"; e o rótulo do total ("Brasil" só com as 27 UFs)."""
    por_uf = {uf: ler(pasta) for uf, pasta in e13.casos().items()}
    for uf, d in por_uf.items():
        assert sum(d["motivos"].values()) == d["n"] - d["depois"], uf
        assert (
            d["antes"]
            + sum(v for k, v in d["passos"].items() if k.startswith(e13.PARES["SINASC→SIH"][1]))
            == d["depois"]
        ), uf
    rotulo = "Brasil" if len(por_uf) == 27 else f"Total ({len(por_uf)} UFs)"
    soma = {
        "n": sum(d["n"] for d in por_uf.values()), "antes": sum(d["antes"] for d in por_uf.values()),
        "depois": sum(d["depois"] for d in por_uf.values()),
        "passos": {k: sum(d["passos"][k] for d in por_uf.values()) for k in next(iter(por_uf.values()))["passos"]},
        "motivos": {k: sum(d["motivos"].get(k, 0) for d in por_uf.values()) for k in "1234567"},
        "domat": tuple(sum(d["domat"][i] for d in por_uf.values()) for i in range(3)),
    }  # fmt: skip
    return {"BR": soma, **por_uf}, rotulo


def nome(uf: str, rotulo: str) -> str:
    return rotulo if uf == "BR" else NOMES_UF[uf]


def ganho(d: dict) -> float:
    return newcombe(d["antes"], d["depois"], d["n"])[0]


def linhas_ordenadas(todos: dict) -> list[str]:
    """O total em cima; as UFs pelo ganho do SINASC → SIH, do maior para o menor."""
    return [
        "BR",
        *sorted((uf for uf in todos if uf != "BR"), key=lambda uf: (-ganho(todos[uf]), uf)),
    ]


def fonte(rotulo: str, n_ufs: int) -> str:
    return f"Fonte: SINASC, SIM e SIH (DATASUS), {n_ufs} UFs, {u.ANO}; SIH com AIH de {u.ANO} e {u.ANO + 1}. Arquivos do FTP oficial. {rotulo} = soma das UFs. Preliminar."


def eixo_linhas(fig, n_linhas: int, alto: float, x0: float, larg: float):
    eixo = fig.add_axes([x0, 1.35 / alto, larg, 0.34 * n_linhas / alto])
    eixo.set_ylim(n_linhas - 0.5, -0.5)
    eixo.set_yticks([])
    eixo.tick_params(length=0, pad=6)
    eixo.spines["bottom"].set_visible(False)
    return eixo


# ------------------------------------------------------------------ figuras
def fig_d(todos: dict, rotulo: str) -> list[Path]:
    ordem = linhas_ordenadas(todos)
    alto = 3.3 + 0.34 * len(ordem)
    fig = plt.figure(figsize=(10, alto))
    eixo = eixo_linhas(fig, len(ordem), alto, 0.27, 0.43)
    menor = min(todos[uf]["antes"] / todos[uf]["n"] for uf in ordem)
    maior = max(todos[uf]["depois"] / todos[uf]["n"] for uf in ordem)
    x0, x1 = 10 * int(10 * menor) - 5, 10 * int(10 * maior) + 15
    eixo.set_xlim(x0, x1)
    for x in range(x0 + 5, x1, 10):
        eixo.axvline(x, color=GRADE, lw=0.8, zorder=0, gid="grade")
    eixo.axhline(0.5, color=SECUNDARIO, lw=0.8, zorder=1, gid="grade")
    pol = eixo.get_window_extent().width / fig.dpi / (x1 - x0)  # polegadas por p.p.
    for y, uf in enumerate(ordem):
        d = todos[uf]
        g, lg, ug = newcombe(d["antes"], d["depois"], d["n"])
        a, d_ = d["antes"] / d["n"], d["depois"] / d["n"]
        for k, cor in ((d["antes"], ANTES), (d["depois"], DEPOIS)):
            _, lo, hi = wilson(k, d["n"])
            if (hi - lo) * 100 * pol * 72 >= 7:  # a faixa só aparece se passar do ponto
                eixo.add_patch(
                    Rectangle(
                        (100 * lo, y - 0.17),
                        100 * (hi - lo),
                        0.34,
                        color=cor,
                        alpha=0.28,
                        lw=0,
                        zorder=2,
                    )
                )
        eixo.plot([100 * a, 100 * d_], [y, y], color=DEPOIS, lw=2, zorder=3, solid_capstyle="butt")
        eixo.plot(100 * a, y, "o", ms=7, mfc=FUNDO, mec=ANTES, mew=1.8, zorder=4)
        eixo.plot(100 * d_, y, "o", ms=7, mfc=DEPOIS, mec=DEPOIS, mew=1.8, zorder=4)
        peso = "bold" if uf == "BR" else "normal"
        eixo.annotate(
            nome(uf, rotulo),
            (x0, y),
            xytext=(-52, 0),
            textcoords="offset points",
            fontsize=9.5,
            fontweight=peso,
            ha="right",
            va="center",
        )
        eixo.annotate(
            br(d["n"]),
            (x0, y),
            xytext=(-8, 0),
            textcoords="offset points",
            family=MONO,
            fontsize=8.5,
            color=SECUNDARIO,
            ha="right",
            va="center",
        )
        eixo.annotate(
            f"{pct(a)} → {pct(d_)}",
            (x1, y),
            xytext=(8, 0),
            textcoords="offset points",
            family=MONO,
            fontsize=8.5,
            color=SECUNDARIO,
            va="center",
        )
        eixo.annotate(
            f"+{pct(g)} ({pct(lg)} a {pct(ug)})",
            (x1, y),
            xytext=(96, 0),
            textcoords="offset points",
            family=MONO,
            fontsize=8.5,
            fontweight=peso,
            color=DEPOIS,
            va="center",
        )
    topo = len(ordem) - 0.5
    for texto, x, dx, ha in (
        ("partos", x0, -8, "right"),
        ("antes → depois (%)", x1, 8, "left"),
        ("ganho, p.p. (IC 95%)", x1, 96, "left"),
    ):
        eixo.annotate(
            texto,
            (x, -0.5),
            xytext=(dx, 6),
            textcoords="offset points",
            fontsize=8,
            color=SECUNDARIO,
            ha=ha,
            va="bottom",
        )
    eixo.set_xticks(
        list(range(x0 + 5, x1, 10)),
        [f"{x}%" for x in range(x0 + 5, x1, 10)],
        family=MONO,
        fontsize=8,
    )
    assert topo > 0
    br_ = todos["BR"]
    ufs = [uf for uf in ordem if uf != "BR"]
    g_max, g_min = ganho(todos[ufs[0]]), ganho(todos[ufs[-1]])
    assert g_max == max(ganho(todos[x]) for x in ufs) and g_min == min(
        ganho(todos[x]) for x in ufs
    )
    e12.moldura(
        fig,
        f"A nova cascata liga {br(br_['depois'] - br_['antes'])} partos a mais ({rotulo});\n"
        f"o ganho vai de {pct(g_min)} p.p. ({ufs[-1]}) a {pct(g_max)} p.p. ({ufs[0]})",
        "SINASC→SIH: % dos partos com internação encontrada no SIH, antes (círculo vazio) e depois (cheio),\npor UF, da que mais ganha para a que menos ganha",
        "Faixa translúcida: IC 95% de Wilson, desenhada só quando passa do ponto. Ganho: IC 95% de Newcombe para proporções pareadas.\n"
        + fonte(rotulo, len(ufs)),
    )
    return e12.salvar(fig, "14_figD_antes_depois_ufs")


def fig_e(todos: dict, rotulo: str) -> list[Path]:
    ordem = linhas_ordenadas(todos)
    alto = 3.6 + 0.34 * len(ordem)
    fig = plt.figure(figsize=(10, alto))
    eixo = eixo_linhas(fig, len(ordem), alto, 0.25, 0.62)
    contrib = {
        uf: [
            100
            * sum(v for k, v in todos[uf]["passos"].items() if k.startswith(pref))
            / todos[uf]["n"]
            for _, pref, _ in GRUPOS_E
        ]
        for uf in ordem
    }
    for uf in ordem:
        assert abs(sum(contrib[uf]) - 100 * ganho(todos[uf])) < 1e-9, uf
    x1 = max(sum(c) for c in contrib.values()) * 1.16
    eixo.set_xlim(0, x1)
    for x in range(2, int(x1) + 1, 2):
        eixo.axvline(x, color=GRADE, lw=0.8, zorder=0, gid="grade")
    eixo.axhline(0.5, color=SECUNDARIO, lw=0.8, zorder=1, gid="grade")
    for y, uf in enumerate(ordem):
        x = 0
        for valor, (_, _, cor) in zip(contrib[uf], GRUPOS_E, strict=True):
            if valor > 0:
                eixo.add_patch(
                    Rectangle((x, y - 0.3), valor, 0.6, fc=cor, ec=FUNDO, lw=1.5, zorder=2)
                )
            x += valor
        peso = "bold" if uf == "BR" else "normal"
        eixo.annotate(
            f"+{pct(x / 100)}",
            (x, y),
            xytext=(5, 0),
            textcoords="offset points",
            family=MONO,
            fontsize=8.5,
            fontweight=peso,
            va="center",
        )
        eixo.annotate(
            nome(uf, rotulo),
            (0, y),
            xytext=(-8, 0),
            textcoords="offset points",
            fontsize=9.5,
            fontweight=peso,
            ha="right",
            va="center",
        )
    eixo.set_xticks(
        list(range(0, int(x1) + 1, 2)),
        [f"{x}" for x in range(0, int(x1) + 1, 2)],
        family=MONO,
        fontsize=8,
    )
    eixo.set_xlabel("ganho de cobertura, pontos percentuais", fontsize=8.5, color=SECUNDARIO)
    # legenda numa linha, acima do gráfico
    leg_y = (1.35 + 0.34 * len(ordem) + 0.28) / alto
    x_leg = 0.25
    for texto, _, cor in GRUPOS_E:
        fig.patches.append(
            Rectangle(
                (x_leg, leg_y), 0.014, 0.12 / alto, transform=fig.transFigure, fc=cor, ec="none"
            )
        )
        fig.text(x_leg + 0.02, leg_y + 0.06 / alto, texto, fontsize=8.5, va="center")
        x_leg += 0.04 + 0.0072 * len(texto)
    br_ = contrib["BR"]
    parte = (br_[0] + br_[1]) / sum(br_)
    mais_a = sum(1 for uf in ordem[1:] if contrib[uf][0] > contrib[uf][1])
    e12.moldura(
        fig,
        f"SIH 2023 e só AIH de parto somam {pct(parte, 0)}% do ganho ({rotulo});\no SIH 2023 rende mais que a AIH de parto em {mais_a} de {len(ordem) - 1} UFs",
        "SINASC→SIH: pontos percentuais de cobertura que cada passo da cascata nova acrescenta,\npor UF, na ordem da figura D",
        "Passos na ordem da cascata congelada de RR: a, c, b1, e, d. Barra = ganho total (cascata nova − original), em % dos partos da UF.\n"
        + fonte(rotulo, len(ordem) - 1),
    )
    return e12.salvar(fig, "14_figE_ganho_por_passo")


def fig_f(todos: dict, rotulo: str) -> list[Path]:
    partes = {}
    for uf, d in todos.items():
        sem = sum(d["motivos"].values())
        partes[uf] = [sum(d["motivos"].get(k, 0) for k in ks) / sem for _, ks, _ in GRUPOS_F]
        assert abs(sum(partes[uf]) - 1) < 1e-9, uf
    hospital = {uf: p[2] + p[3] for uf, p in partes.items()}
    ordem = ["BR", *sorted((uf for uf in todos if uf != "BR"), key=lambda uf: (-hospital[uf], uf))]
    alto = 4.0 + 0.34 * len(ordem)
    fig = plt.figure(figsize=(10, alto))
    eixo = eixo_linhas(fig, len(ordem), alto, 0.25, 0.62)
    eixo.set_xlim(0, 100)
    eixo.axhline(0.5, color=SECUNDARIO, lw=0.8, zorder=1, gid="grade")
    for y, uf in enumerate(ordem):
        x = 0
        for p, (_, _, cor) in zip(partes[uf], GRUPOS_F, strict=True):
            if p > 0:
                eixo.add_patch(
                    Rectangle((x, y - 0.3), 100 * p, 0.6, fc=cor, ec=FUNDO, lw=1.5, zorder=2)
                )
            x += 100 * p
        peso = "bold" if uf == "BR" else "normal"
        sem = sum(todos[uf]["motivos"].values())
        eixo.annotate(
            nome(uf, rotulo),
            (0, y),
            xytext=(-62, 0),
            textcoords="offset points",
            fontsize=9.5,
            fontweight=peso,
            ha="right",
            va="center",
        )
        eixo.annotate(
            br(sem),
            (0, y),
            xytext=(-8, 0),
            textcoords="offset points",
            family=MONO,
            fontsize=8.5,
            color=SECUNDARIO,
            ha="right",
            va="center",
        )
        eixo.annotate(
            f"{pct(hospital[uf], 0)}%",
            (100, y),
            xytext=(6, 0),
            textcoords="offset points",
            family=MONO,
            fontsize=8.5,
            fontweight=peso,
            va="center",
        )
    eixo.annotate(
        "sem par",
        (0, -0.5),
        xytext=(-8, 6),
        textcoords="offset points",
        fontsize=8,
        color=SECUNDARIO,
        ha="right",
        va="bottom",
    )
    eixo.annotate(
        "em hospital\ncom AIH",
        (100, -0.5),
        xytext=(6, 6),
        textcoords="offset points",
        fontsize=8,
        color=SECUNDARIO,
        va="bottom",
        linespacing=1.1,
    )
    eixo.set_xticks(
        [0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], family=MONO, fontsize=8
    )
    leg_y = (1.35 + 0.34 * len(ordem) + 0.62) / alto
    for i, (texto, _, cor) in enumerate(GRUPOS_F):
        xl, yl = 0.25 + 0.36 * (i % 2), leg_y - (i // 2) * 0.24 / alto
        fig.patches.append(
            Rectangle((xl, yl), 0.014, 0.12 / alto, transform=fig.transFigure, fc=cor, ec="none")
        )
        fig.text(xl + 0.02, yl + 0.06 / alto, texto, fontsize=8.5, va="center")
    metade = [uf for uf in ordem[1:] if hospital[uf] > 0.5]
    e12.moldura(
        fig,
        f"Em {len(metade)} de {len(ordem) - 1} UFs, mais da metade dos partos ainda sem par\nfoi em hospital com AIH ({rotulo}: {pct(hospital['BR'], 0)}%)",
        "SINASC→SIH: motivo de cada parto sem par depois da cascata nova, em % dos partos sem par da UF;\nà direita, a parte em hospital com AIH",
        "Laranjas: parto fora de hospital com AIH no SIH da UF. Verdes: parto em hospital com AIH. Cada parto tem um motivo só. Números por motivo em 10_diagnostico.csv.\n"
        + fonte(rotulo, len(ordem) - 1),
    )
    return e12.salvar(fig, "14_figF_motivos_sem_par")


def fig_g(todos: dict, rotulo: str) -> list[Path]:
    regioes = {}
    for uf, d in todos.items():
        if uf != "BR":
            r = REGIOES[u.CODIGOS_IBGE[uf][0]]
            regioes[r] = tuple(
                a + b for a, b in zip(regioes.get(r, (0, 0, 0)), d["domat"], strict=True)
            )
    linhas = [(rotulo, todos["BR"]["domat"])] + [
        (r, regioes[r]) for r in REGIOES.values() if r in regioes
    ]
    assert tuple(sum(x[i] for _, x in linhas[1:]) for i in range(3)) == todos["BR"]["domat"]
    alto = 3.0 + 0.62 * len(linhas)
    fig = plt.figure(figsize=(10, alto))
    eixo = fig.add_axes([0.25, 1.35 / alto, 0.40, 0.62 * len(linhas) / alto])
    eixo.set(xlim=(0, 100), ylim=(len(linhas) - 0.5, -0.5))
    eixo.set_yticks([])
    eixo.tick_params(length=0, pad=6)
    eixo.spines["bottom"].set_visible(False)
    for x in (0, 25, 50, 75, 100):
        eixo.axvline(x, color=GRADE, lw=0.8, zorder=0, gid="grade")
    eixo.axhline(0.5, color=SECUNDARIO, lw=0.8, zorder=1, gid="grade")
    for y, (nome_r, (n, a, d)) in enumerate(linhas):
        g, lg, ug = newcombe(a, d, n)
        for k, cor in ((a, ANTES), (d, DEPOIS)):
            _, lo, hi = wilson(k, n)
            eixo.add_patch(
                Rectangle(
                    (100 * lo, y - 0.12),
                    100 * (hi - lo),
                    0.24,
                    color=cor,
                    alpha=0.28,
                    lw=0,
                    zorder=2,
                )
            )
        eixo.plot(
            [100 * a / n, 100 * d / n], [y, y], color=DEPOIS, lw=2, zorder=3, solid_capstyle="butt"
        )
        eixo.plot(100 * a / n, y, "o", ms=8, mfc=FUNDO, mec=ANTES, mew=1.8, zorder=4)
        eixo.plot(100 * d / n, y, "o", ms=8, mfc=DEPOIS, mec=DEPOIS, mew=1.8, zorder=4)
        peso = "bold" if y == 0 else "normal"
        eixo.annotate(
            nome_r,
            (0, y),
            xytext=(-10, 1),
            textcoords="offset points",
            fontsize=10,
            fontweight=peso,
            ha="right",
            va="bottom",
        )
        eixo.annotate(
            f"{br(a)} → {br(d)} de {br(n)}",
            (0, y),
            xytext=(-10, -1),
            textcoords="offset points",
            family=MONO,
            fontsize=8,
            color=SECUNDARIO,
            ha="right",
            va="top",
        )
        eixo.annotate(
            f"+{pct(g)} p.p. ({pct(lg)} a {pct(ug)})",
            (100, y),
            xytext=(10, 1),
            textcoords="offset points",
            family=MONO,
            fontsize=8.5,
            fontweight=peso,
            color=DEPOIS,
            va="bottom",
        )
        eixo.annotate(
            "n pequeno · interpretar com cautela",
            (100, y),
            xytext=(10, -1),
            textcoords="offset points",
            fontsize=8,
            color=TEXTO,
            va="top",
        )
    eixo.set_xticks(
        [0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"], family=MONO, fontsize=8
    )
    n_br, a_br, d_br = todos["BR"]["domat"]
    e12.moldura(
        fig,
        f"Nos óbitos maternos, a nova cascata liga {br(d_br - a_br)} a mais em {br(n_br)} ({rotulo})",
        "DOMAT→SIH: % dos óbitos maternos com internação encontrada no SIH, antes (círculo vazio)\ne depois (cheio), por região",
        "Faixa translúcida: IC 95% de Wilson. Ganho: IC 95% de Newcombe para proporções pareadas. Por UF, o n é pequeno demais para figura (ver 13_replicacao.csv).\n"
        + fonte(rotulo, len(todos) - 1),
    )
    return e12.salvar(fig, "14_figG_domat_regioes")


def main() -> list[Path]:
    e12.estilo()
    todos, rotulo = dados()
    return (
        fig_d(todos, rotulo) + fig_e(todos, rotulo) + fig_f(todos, rotulo) + fig_g(todos, rotulo)
    )


if __name__ == "__main__":
    for arquivo in main():
        print(arquivo)
