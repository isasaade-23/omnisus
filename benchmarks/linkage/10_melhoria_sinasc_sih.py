"""10 · Melhoria do determinístico no SINASC → SIH, sem mudar o original (03/04).

1. Diagnóstico dos partos sem par do original: motivo, mês, CNES, campos vazios e vínculo SUS.
2. Cada hipótese sozinha, como 2º passo depois do original:
   a   SIH 2023 (AIH processada depois)            chave do original, B = 2022 + 2023
   b1  parto até 1 dia fora da internação          nascimento da mãe + CNES, janela ±1
   b7  parto até 7 dias fora da internação         idem, janela ±7
   c   só AIH com procedimento de parto (SIGTAP)   chave do original
   d   idade da mãe no lugar do nascimento vazio   idade + CNES + município de residência + dia
   e   outro CNES (ou sem CNES), mesmo município   nascimento da mãe + município do parto + dia
3. A cascata nova: original → a → c → b1 → b7 → e → d. A ordem (do mais estrito ao mais
   largo) foi fixada antes de rodar; do c em diante, B = AIH de parto de 2022 + 2023. Em RR
   só ficou o passo "viável" sozinho: o b7, com 6 pares e 16,7% por acaso, saiu, e devolve os
   registros ao seguinte. Essa composição (CONGELADA) vale para toda UF: o b7 continua medido,
   mas nunca entra, e os outros entram sempre (critério fixado em 2026-12-15, antes de rodar AC e MS).
   Sensibilidade (10_cascata_seletiva.csv): só fica o passo "viável" na própria UF.

Controle: nascimento da mãe + 35 dias. No d não há nascimento: idade + 2, como nas APAC do 08.
Concordância da régua: diagnóstico no cap. XV. Ela é quase circular quando B só tem AIH de parto;
por isso há duas independentes ao lado: município de residência e tipo de parto (SINASC
contra o procedimento da AIH).

Entradas: <DERIVADOS>/03_*.parquet, 04_pares_SINASC-SIH.parquet; lake do 02 (SIH 2022 e 2023,
CNES). Saídas: resultados/10_diagnostico.csv, 10_hipoteses.csv, 10_cascata.csv, 10_cascata_seletiva.csv e
<DERIVADOS>/10_pares_SINASC-SIH.parquet. Lake não citável.

Rodar (venv do benchmark):
    python -I -B -X utf8 10_melhoria_sinasc_sih.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402
import utils_melhoria as m  # noqa: E402

PAR = "SINASC→SIH"
DIA = pl.col("data_evento")


def janela(dias: int) -> pl.Expr:
    """O parto entre a internação − dias e a saída + dias."""
    d = pl.duration(days=dias)
    return DIA.is_between(pl.col("inter_b") - d, pl.col("data_evento_b") + d)


def idade_mais_2(a: pl.DataFrame) -> pl.DataFrame:
    return a.with_columns(pl.col("idade") + 2)


def completar_partos(partos: pl.DataFrame, nv_p: pl.DataFrame) -> pl.DataFrame:
    """Junta a idade da mãe e o tipo de parto aos partos do original (mesmo id)."""
    chave = ["nasc", "estab", "data_evento"]
    extra = nv_p.group_by(pl.col("nasc_mae").alias("nasc"), "estab", "data_evento").agg(
        pl.col("idademae").min().alias("idade"),
        pl.when(pl.col("parto").n_unique() == 1).then(pl.col("parto").first()).alias("parto"),
    )
    juntos = partos.join(extra, on=chave, how="left", nulls_equal=True, maintain_order="left")
    assert juntos.height == partos.height
    return juntos.with_columns(pl.col("id").cast(pl.UInt32))


def hipoteses(sih: pl.DataFrame) -> list[m.Passo]:
    s22 = sih.filter(pl.col("competencia") == u.ANO)
    parto22 = s22.filter(pl.col("proc").is_in(m.PARTO_VAGINAL + m.PARTO_CESAREO))
    chave = ["nasc", "estab"]
    return [
        m.Passo("a · SIH 2023", sih, chave, janela(0)),
        m.Passo("b1 · janela ±1 dia", s22, chave, janela(1)),
        m.Passo("b7 · janela ±7 dias", s22, chave, janela(7)),
        m.Passo("c · só AIH de parto", parto22, chave, janela(0)),
        passo_d(s22),
        passo_e(s22),
    ]


def passo_d(b: pl.DataFrame) -> m.Passo:
    return m.Passo(
        "d · idade da mãe sem nascimento",
        b,
        ["idade", "estab", "mun"],
        pl.col("nasc").is_null() & janela(0),
        idade_mais_2,
    )


def passo_e(b: pl.DataFrame) -> m.Passo:
    return m.Passo(
        "e · outro CNES, mesmo município",
        b,
        ["nasc", "mun_evento"],
        pl.col("estab").ne_missing(pl.col("estab_b")) & janela(0),
    )


def cascata_nova(sih: pl.DataFrame) -> list[m.Passo]:
    """Os passos depois do original, do mais estrito ao mais largo."""
    parto = sih.filter(pl.col("proc").is_in(m.PARTO_VAGINAL + m.PARTO_CESAREO))
    chave = ["nasc", "estab"]
    return [
        m.Passo("a · SIH 2023", sih, chave, janela(0)),
        m.Passo("c · só AIH de parto", parto, chave, janela(0)),
        m.Passo("b1 · janela ±1 dia", parto, chave, janela(1)),
        m.Passo("b7 · janela ±7 dias", parto, chave, janela(7)),
        passo_e(parto),
        passo_d(parto),
    ]


CONGELADA = ("a ·", "c ·", "b1 ·", "e ·", "d ·")  # os passos que ficaram em RR


def concordancias(pares: pl.DataFrame, partos: pl.DataFrame, sih: pl.DataFrame) -> dict:
    d = u.detalhar(pares, partos, sih)
    via_b = (
        pl.when(pl.col("proc_b").is_in(m.PARTO_VAGINAL))
        .then(pl.lit("Vaginal"))
        .when(pl.col("proc_b").is_in(m.PARTO_CESAREO))
        .then(pl.lit("Cesário"))
    )
    cap = m.n_N(d, pl.col("capitulo_b") == 15)
    mun = m.n_N(d, pl.col("mun") == pl.col("mun_b"))
    via = m.n_N(d, pl.col("parto") == via_b, pl.col("parto").is_not_null() & via_b.is_not_null())
    return {
        "capXV_n_N": cap[0], "capXV_pct": cap[1],
        "municipio_n_N": mun[0], "municipio_pct": mun[1],
        "tipo_parto_n_N": via[0], "tipo_parto_pct": via[1],
    }  # fmt: skip


def medir(
    passo: m.Passo, pares: pl.DataFrame, partos: pl.DataFrame, sih: pl.DataFrame
) -> tuple[pl.DataFrame, dict]:
    novos, linha = m.rodar_passo(partos, passo, pares)
    linha.update(concordancias(novos, partos, sih))
    linha["veredito"] = m.veredito(linha["pares"], linha["pares_controle"], linha["capXV_pct"])
    return novos, linha


def encadear(
    original: pl.DataFrame, linha_orig: dict, partos: pl.DataFrame, sih: pl.DataFrame, entra
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """A cascata nova depois do original; `entra(linha)` diz se o passo fica."""
    pares, linhas, mantidos = (
        original.with_columns(passo=pl.lit("original")),
        [linha_orig],
        [linha_orig],
    )
    for passo in cascata_nova(sih):
        novos, linha = medir(passo, pares.select("id", "id_b"), partos, sih)
        linhas.append(linha)
        if entra(linha):
            mantidos.append(linha)
            pares = pl.concat([pares, novos.with_columns(passo=pl.lit(passo.nome))])
    controle = sum(x["pares_controle"] for x in mantidos)
    total = {
        "passo": "total mantido", "com_candidato": None, "pares": pares.height, "pares_controle": controle,
        "pct_acaso": round(100 * controle / pares.height, 1), **concordancias(pares.select("id", "id_b"), partos, sih),
    }  # fmt: skip
    total["veredito"] = u.regra(
        pares.height, max(x["pct_acaso"] for x in mantidos if x["pares"]), total["capXV_pct"]
    )
    return pares, pl.DataFrame([*linhas, total], infer_schema_length=None)


# ------------------------------------------------------------------ diagnóstico
def classificar(partos: pl.DataFrame, original: pl.DataFrame, sih: pl.DataFrame) -> pl.DataFrame:
    """Cada parto com `ligado` e, se sem par, um motivo só (o primeiro que se aplica)."""
    s22 = sih.filter(pl.col("competencia") == u.ANO)
    resto = partos.join(original, on="id", how="anti")
    com_cand = m.candidatos(resto, m.Passo("", s22, ["nasc", "estab"], janela(0)))
    n_cand = com_cand.group_by("id").agg(pl.len().alias("n_cand"))
    hosp_sih = s22["estab"].unique().implode()
    sem_cnes = pl.col("estab").is_null()
    return (
        partos.join(original.select("id", ligado=pl.lit(True)), on="id", how="left")
        .join(n_cand, on="id", how="left")
        .with_columns(pl.col("ligado").fill_null(False))
        .with_columns(
            pl.when(pl.col("ligado")).then(None)
            .when(sem_cnes).then(pl.lit("1 sem CNES: aldeia, domicílio ou outros"))
            .when(~pl.col("mun_evento").str.starts_with(u.CODIGO_UF)).then(pl.lit(f"2 parto fora de {u.UF}"))
            .when(~pl.col("estab").is_in(hosp_sih)).then(pl.lit(f"3 CNES de {u.UF} sem nenhuma AIH em 2022"))
            .when(pl.col("nasc").is_null()).then(pl.lit("4 nascimento da mãe vazio"))
            .when(pl.col("n_cand") > 1).then(pl.lit("5 empate: 2 ou mais AIH candidatas"))
            .when(pl.col("n_cand") == 1).then(pl.lit("6 a única AIH candidata é disputada por outro parto"))
            .otherwise(pl.lit("7 hospital com AIH, mas nenhuma candidata")).alias("motivo")
        )
    )  # fmt: skip


def diagnostico(c: pl.DataFrame) -> pl.DataFrame:
    return pl.concat(
        [
            m.contar(c.filter(~pl.col("ligado")), "motivo", pl.col("motivo")).sort("categoria"),
            m.contar(c, "mês do parto", DIA.dt.strftime("%m")).sort("categoria"),
            m.contar(c, "estabelecimento (CNES)", pl.col("estab").fill_null("vazio")),
            m.contar(c, "local do parto", pl.col("locnasc")),
            m.contar(c, "nascimento da mãe", m.preenchido("nasc")),
            m.contar(c, "CNES", m.preenchido("estab")),
            m.contar(c, "município de residência", m.preenchido("mun")),
            m.contar(c, "vínculo no CNES", pl.col("vinculo")),
        ]
    )


def main(derivados: Path, resultados: Path, lake: str = m.LAKE) -> dict[str, pl.DataFrame]:
    t = u.ler_tabelas(derivados)
    partos = completar_partos(u.montar_pares(t)[PAR].a, t["nv_p"])
    sih = m.ler_sih(lake, t["sih_p"], t["capitulo_cid"])

    # O original refeito com as peças daqui tem de dar os IDs do 04.
    s22 = sih.filter(pl.col("competencia") == u.ANO)
    vazio = pl.DataFrame(schema={"id": pl.UInt32, "id_b": pl.UInt32})
    original, linha_orig = medir(
        m.Passo("original", s22, ["nasc", "estab"], janela(0)), vazio, partos, sih
    )
    do_04 = pl.read_parquet(derivados / "04_pares_SINASC-SIH.parquet").select("id", "id_b")
    if not original.sort("id", "id_b").equals(do_04.sort("id", "id_b")):
        raise ValueError("o original refeito não dá os mesmos pares do 04")

    tab_hip = pl.DataFrame(
        [linha_orig] + [medir(p, original, partos, sih)[1] for p in hipoteses(sih)],
        infer_schema_length=None,
    )

    pares, tab_cas = encadear(
        original, linha_orig, partos, sih, lambda x: x["passo"].startswith(CONGELADA)
    )
    _, tab_sel = encadear(original, linha_orig, partos, sih, lambda x: x["veredito"] == "viável")

    c = m.com_vinculo(classificar(partos, original, sih), lake)
    diag = diagnostico(c.with_columns(ligado_novo=pl.col("id").is_in(pares["id"].implode())))

    resultados.mkdir(parents=True, exist_ok=True)
    u.limpar(derivados, "10")
    pares.write_parquet(derivados / "10_pares_SINASC-SIH.parquet")
    tabelas = {
        "diagnostico": diag,
        "hipoteses": tab_hip,
        "cascata": tab_cas,
        "cascata_seletiva": tab_sel,
    }
    for nome, tabela in tabelas.items():
        tabela.write_csv(resultados / f"10_{nome}.csv")
    return tabelas


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_rows(200)
    pl.Config.set_tbl_width_chars(230)
    pl.Config.set_fmt_str_lengths(60)
    for nome, tabela in main(u.DERIVADOS, u.RESULTADOS).items():
        print(nome, tabela, sep="\n")
