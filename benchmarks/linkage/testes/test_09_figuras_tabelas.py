"""09 com entradas sintéticas: grava as 2 tabelas (CSV + XLSX) e as 4 figuras (PNG + SVG), toda
tabela com o rodapé de preliminar, e o formato longo para a checagem."""

import polars as pl

from conftest import etapa

m09 = etapa("09_figuras_tabelas.py")

FIGURAS = [
    "09_fig1_pares_por_metodo",
    "09_fig2_sensibilidade_vpp",
    "09_fig3_curva_limiar_splink",
    "09_fig4_sobreposicao_cascata_splink",
]
TABELAS = [
    "09_tabela_a_resumo_metodos",
    "09_tabela_b_sensibilidade_vpp",
    "09_tabela_c_antes_depois",
]


def entradas(pasta):
    metodos = ["original_reproduzido", "splink", "pos_processado"]
    linhas = []
    for par, n in (("P1", 100), ("P2", 10)):
        for i, m in enumerate(metodos):
            vazia = m == "pos_processado" and par == "P2"
            linhas.append(
                {
                    "par": par,
                    "metodo": m,
                    "registros_A": "200",
                    "pares": "" if vazia else str(n + i),
                    "pares_mantidos": "" if vazia else str(n + i),
                    "pares_controle": "" if vazia else "1",
                    "pct_acaso": "" if vazia else "1.5",
                    "pct_A_ligado": "50.0",
                    "concordancia": "95.0",
                    "concordancia_n_N": "95/100",
                    "validacao": "x igual em 95/100 (95.0%)",
                    "veredito": "" if vazia else "viável",
                    "situacao": "zona vazia" if vazia else "",
                    "pares_em_comum_com_cascata": str(n - 2) if m == "splink" else "",
                    "so_no_metodo": "3" if m == "splink" else "",
                    "so_na_cascata": "2" if m == "splink" else "",
                }
            )
    pl.DataFrame(linhas).write_csv(pasta / "07_comparacao_metodos.csv")
    antes = [
        {
            "par": par,
            "metodo": m,
            "pares": "50",
            "pares_mantidos": "50",
            "pares_controle": "1",
            "pct_acaso": "1.0",
            "concordancia": "90.0",
            "veredito": "viável",
        }
        for par in ("P1", "P2")
        for m in ("original", "cascata", "splink", "pos_processado")
    ]
    pl.DataFrame(antes).write_csv(pasta / "antes_07.csv")
    sens = [
        {
            "par": "A→B",
            "metodo": m,
            "controle": "idade + 2",
            "principal": True,
            "conjunto": conjunto,
            "verdadeiros": 100,
            "pares_mantidos": 90,
            "vp": 80,
            "fp": 10,
            "fn": 20,
            "sensibilidade": 80.0,
            "sens_ic_inf": 71.1,
            "sens_ic_sup": 86.7,
            "vpp": 88.9,
            "vpp_ic_inf": 80.7,
            "vpp_ic_sup": 93.9,
            "pct_acaso": 2.0,
            "passos_reprovados": "—",
            "veredito": "viável",
            "situacao_splink": None if m == "cascata" else "não convergiu (m implausível)",
            "em_comum_com_cascata": 85,
            "so_no_metodo": 5,
            "so_na_cascata": 5,
        }
        for m in ("cascata", "splink", "pos_processado")
        for conjunto in ("régua", "todos")
    ]
    pl.DataFrame(sens).write_csv(pasta / "08_sensibilidade_vpp.csv")
    curva = [
        {"par": "A→B", "limiar": t, "sensibilidade": 90 - 40 * t, "vpp": 50 + 45 * t}
        for t in (0.5, 0.7, 0.9, 0.99)
    ]
    pl.DataFrame(curva).write_csv(pasta / "08_curva_splink.csv")


def test_09_gera_tabelas_e_figuras_com_rodape(tmp_path):
    resultados, figuras = tmp_path / "resultados", tmp_path / "figuras"
    resultados.mkdir()
    entradas(resultados)
    longo = m09.main(resultados, figuras, resultados / "antes_07.csv")
    for nome in FIGURAS:
        for ext in ("png", "svg"):
            assert (figuras / f"{nome}.{ext}").stat().st_size > 0
    assert "Preliminar · RR 2022" in (figuras / f"{FIGURAS[0]}.svg").read_text(encoding="utf-8")
    for nome in TABELAS:
        csv = resultados / "tabelas" / f"{nome}.csv"
        assert (
            csv.read_text(encoding="utf-8-sig").strip().splitlines()[-1].strip('"') == m09.RODAPE
        )
        assert (resultados / "tabelas" / f"{nome}.xlsx").stat().st_size > 0
    assert set(longo["metodo"]) == {"original_reproduzido", "cascata", "splink", "pos_processado"}
    assert (
        longo.filter(
            (pl.col("par") == "P1")
            & (pl.col("metodo") == "splink")
            & (pl.col("metrica") == "pares")
        )["valor"].item()
        == "101"
    )
    b = (resultados / "tabelas" / "09_tabela_b_sensibilidade_vpp.csv").read_text(
        encoding="utf-8-sig"
    )
    assert b.count("não convergiu (m implausível)") == 4  # Splink e pós-processado, régua e todos
    assert "zona vazia" in (resultados / "tabelas" / "09_tabela_c_antes_depois.csv").read_text(
        encoding="utf-8-sig"
    )
