"""13 · A melhoria de RR se repete nas outras UFs? Tabela do critério fixado antes de rodar
(em 2026-12-15, antes de AC e MS; o secundário em 2026-12-22, antes das outras 24 UFs).

Por UF e par (SINASC→SIH, DOMAT→SIH): pares antes e depois, ganho de cobertura com IC 95% de
Newcombe pareado (a função do 12), McNemar exato, % por acaso, veredito e o critério:
  a  o IC 95% do ganho exclui 0;
  b  nenhum passo novo da composição congelada passa de 5% por acaso (controle de +35 dias);
     um passo com 0 pares e algum par no controle conta como reprovado;
  c  o veredito não piora em relação ao original.
Critério secundário, fixado em 2026-12-22 antes de rodar as 24 UFs de fora de RR, AC e MS, e só
para elas: no (b), um passo com menos de 20 pares não reprova sozinho (colunas b2_ e
se_repete_secundario; vazias em RR, AC e MS, já vistos quando ele foi fixado).
A linha BR soma as UFs (pares, controle, concordância n/N) e julga a soma pelo mesmo critério.
A cascata nova só acrescenta pares; por isso os discordantes do McNemar são todos a favor dela,
e o (a) só pergunta se o ganho é maior que uns poucos registros. Quem testa o passo é o (b).
As colunas sens_ são a sensibilidade: a cascata que só mantém o passo "viável" na própria UF.

Entradas: resultados/<caso>/ de cada UF com 10_cascata.csv (rr_oficial para RR): 04_resumo.csv, 10_cascata.csv, 10_diagnostico.csv,
10_cascata_seletiva.csv, 11_cascata.csv, 11_diagnostico.csv; para a revisão, 02_origem_dos_dados.csv e
10_1_estabelecimentos_sem_aih.csv. Saídas: resultados/13_replicacao.csv, 13_passos.csv e 13_revisao.csv
(checagens por UF e anomalias: cobertura antes < 40% ou > 90%, SIH 2023 vazio, DOMAT com n = 0).

Rodar (venv do benchmark):
    python -I -B -X utf8 13_tabela_replicacao.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402

ORDEM = {"não viável": 0, "com cautela": 1, "viável": 2}
VISTAS = ("RR", "AC", "MS")  # já vistas quando o critério secundário foi fixado
N_MINIMO = 20  # critério secundário: passo com menos pares não reprova sozinho
PARES = {  # par → (prefixo, os passos novos da composição congelada, a concordância da régua)
    "SINASC→SIH": ("10", ("a ·", "c ·", "b1 ·", "e ·", "d ·"), "capXV_pct"),
    "DOMAT→SIH": ("11", ("a ·",), "obito_sih_pct"),
}


def _etapa_12():
    spec = importlib.util.spec_from_file_location(
        "etapa_12", Path(__file__).with_name("12_figuras_editoriais.py")
    )
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def mcnemar_exato(a_mais: int, a_menos: int) -> float:
    """p bilateral exato (binomial, 0,5) dos registros discordantes."""
    from math import comb

    n, k = a_mais + a_menos, min(a_mais, a_menos)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n) if n else 1.0


def casos() -> dict[str, Path]:
    """UF → pasta de resultados, para toda pasta com 10_cascata.csv (RR: rr_oficial), na ordem do IBGE."""
    pastas = {}
    for pasta in (u.TRABALHO / "resultados").iterdir():
        uf = "RR" if pasta.name == "rr_oficial" else pasta.name.upper()
        if (
            uf in u.CODIGOS_IBGE
            and pasta.name != "rr"
            and (pasta / "10_cascata.csv").exists()
            and (pasta / "11_cascata.csv").exists()
        ):
            pastas[uf] = pasta
    return dict(sorted(pastas.items(), key=lambda x: u.CODIGOS_IBGE[x[0]]))


def ler(par: str, pasta: Path) -> dict:
    """O que o julgamento usa de uma UF: a cascata, o n, a linha do 04 e a sensibilidade."""
    prefixo = PARES[par][0]
    seletiva = pasta / "10_cascata_seletiva.csv"
    return {
        "cascata": pl.read_csv(
            pasta / f"{prefixo}_cascata.csv", infer_schema_length=None
        ).to_dicts(),
        "n": pl.read_csv(pasta / f"{prefixo}_diagnostico.csv")
        .filter(pl.col("dimensao") == "município de residência")["registros"]
        .sum(),
        "r04": pl.read_csv(pasta / "04_resumo.csv", infer_schema_length=None)
        .filter(pl.col("par") == par)
        .to_dicts()[0],
        "seletiva": pl.read_csv(seletiva, infer_schema_length=None).to_dicts()
        if par == "SINASC→SIH"
        else None,
    }


def _n_N(valores: list) -> tuple[int, int]:
    pares = [tuple(int(x) for x in v.split("/")) for v in valores if v]
    return sum(a for a, _ in pares), sum(b for _, b in pares)


def somar(par: str, ufs: list[dict]) -> dict:
    """O Brasil: soma das UFs por passo (pares, controle e concordância n/N); % e veredito refeitos."""
    regua_nN = PARES[par][2].replace("_pct", "_n_N")
    cascata = []
    for i, linha in enumerate(ufs[0]["cascata"]):
        assert all(x["cascata"][i]["passo"] == linha["passo"] for x in ufs)
        pares = sum(x["cascata"][i]["pares"] for x in ufs)
        controle = sum(x["cascata"][i]["pares_controle"] or 0 for x in ufs)
        n, N = _n_N([x["cascata"][i][regua_nN] for x in ufs])
        cascata.append({**{k: None for k in linha}, "passo": linha["passo"], "pares": pares, "pares_controle": controle,
                        "pct_acaso": round(100 * controle / pares, 1) if pares else None, regua_nN: f"{n}/{N}",
                        PARES[par][2]: round(100 * n / N, 1) if N else None})  # fmt: skip
    r = [x["r04"] for x in ufs]
    mantidos, controle = sum(x["pares_mantidos"] for x in r), sum(x["pares_controle"] for x in r)
    n, N = _n_N([x["concordancia_n_N"] for x in r])
    pct = round(100 * controle / mantidos, 1)
    r04 = {"pares_mantidos": mantidos, "pares_controle": controle, "pct_acaso": pct, "concordancia": round(100 * n / N, 1),
           "veredito": u.regra(mantidos, pct, 100 * n / N)}  # fmt: skip
    seletiva = None
    if par == "SINASC→SIH":
        seletiva = [
            {
                "passo": "total",
                "pares": sum(x["seletiva"][-1]["pares"] for x in ufs),
                "veredito": None,
            }
        ]
    return {"cascata": cascata, "n": sum(x["n"] for x in ufs), "r04": r04, "seletiva": seletiva}


def avaliar(par: str, dados: dict, e12, uf: str) -> tuple[dict, list[dict]]:
    _, congelada, regua = PARES[par]
    cascata, n, r04 = dados["cascata"], dados["n"], dados["r04"]
    antes, total = cascata[0], cascata[-1]
    passos = [
        {"par": par, **x, "na_cascata": x["passo"].startswith(congelada)} for x in cascata[1:-1]
    ]
    novos = [x for x in passos if x["na_cascata"]]
    ganho, baixo, alto = e12.newcombe_pareado(antes["pares"], total["pares"], n)
    assert (
        antes["pares"] + sum(x["pares"] for x in novos) == total["pares"]
    )  # nenhum par do original se perde
    assert r04["pares_mantidos"] == antes["pares"]
    controle = antes["pares_controle"] + sum(x["pares_controle"] for x in novos)
    pior = max([r04["pct_acaso"] or 0] + [x["pct_acaso"] for x in novos if x["pares"]])
    depois = u.regra(total["pares"], pior, total[regua])

    def reprova(x: dict) -> bool:
        return x["pct_acaso"] > 5 if x["pares"] else x["pares_controle"] > 0

    falham = [x["passo"].split(" ·")[0] for x in novos if reprova(x)]
    falham2 = [x["passo"].split(" ·")[0] for x in novos if reprova(x) and x["pares"] >= N_MINIMO]
    a, b, c = baixo > 0, not falham, ORDEM[depois] >= ORDEM[r04["veredito"]]
    sim = {True: "sim", False: "não"}
    secundario = {"b2_passos_n20": None, "se_repete_secundario": None}
    if uf not in VISTAS:
        secundario = {"b2_passos_n20": sim[True] if not falham2 else f"não ({', '.join(falham2)})",
                      "se_repete_secundario": sim[a and not falham2 and c]}  # fmt: skip
    sens = {}
    if dados["seletiva"] is not None:
        s = dados["seletiva"]
        fora = [x["passo"].split(" ·")[0] for x in s[1:-1] if x["veredito"] != "viável"]
        sens = {
            "sens_pares_depois": s[-1]["pares"],
            "sens_fora": ", ".join(fora),
            "sens_veredito": s[-1]["veredito"],
        }
    return {
        "par": par, "n": n, "pares_antes": antes["pares"], "pares_depois": total["pares"],
        "cobertura_antes": round(100 * antes["pares"] / n, 1), "cobertura_depois": round(100 * total["pares"] / n, 1),
        "ganho_pp": round(100 * ganho, 2), "ic95_baixo": round(100 * baixo, 2), "ic95_alto": round(100 * alto, 2),
        "mcnemar_p": mcnemar_exato(total["pares"] - antes["pares"], 0),
        "acaso_antes_pct": round(100 * antes["pares_controle"] / antes["pares"], 1) if antes["pares"] else None,
        "acaso_depois_pct": round(100 * controle / total["pares"], 1) if total["pares"] else None,
        "pior_passo_pct": pior, "concordancia_antes": r04["concordancia"], "concordancia_depois": total[regua],
        "veredito_antes": r04["veredito"], "veredito_depois": depois,
        "a_ic_exclui_0": sim[a], "b_passos_ate_5pct": sim[b] if b else f"não ({', '.join(falham)})", "c_veredito_nao_piora": sim[c],
        "se_repete": sim[a and b and c], **secundario, **sens,
    }, passos  # fmt: skip


def revisar(uf: str, pasta: Path) -> dict:
    """Checagens de uma UF antes de ler o critério; a última coluna lista as anomalias (não ajustam nada)."""
    origem = pl.read_csv(pasta / "02_origem_dos_dados.csv", infer_schema_length=None)
    r04 = {
        r["par"]: r
        for r in pl.read_csv(pasta / "04_resumo.csv", infer_schema_length=None).iter_rows(
            named=True
        )
    }
    casc = pl.read_csv(pasta / "10_cascata.csv", infer_schema_length=None)
    sem_aih = pl.read_csv(pasta / "10_1_estabelecimentos_sem_aih.csv", infer_schema_length=None)
    n = (
        pl.read_csv(pasta / "10_diagnostico.csv")
        .filter(pl.col("dimensao") == "município de residência")["registros"]
        .sum()
    )
    n_domat = (
        pl.read_csv(pasta / "11_diagnostico.csv")
        .filter(pl.col("dimensao") == "município de residência")["registros"]
        .sum()
    )
    arquivos = origem.filter(pl.col("arquivo").is_not_null())
    falhas = origem.filter(pl.col("motivo_se_vazia").str.starts_with("erro"))
    sih_2023 = arquivos.filter(pl.col("base") == "sih_aih_reduzida (2023)")["linhas"].sum()
    dois = (
        "SIH→SIM",
        "SIM→SINASC",
    )  # nos outros dois, o 1:1 único do 04 tira pares (README do 04)
    cobertura = casc["pares"][0] / n
    anomalias = [nome for nome, sim in (
        ("cobertura antes < 40%", cobertura < 0.40), ("cobertura antes > 90%", cobertura > 0.90),
        ("SIH 2023 vazio", sih_2023 == 0), ("DOMAT com n = 0", n_domat == 0),
    ) if sim]  # fmt: skip
    return {
        "uf": uf, "arquivos": arquivos.height, "do_ftp": (arquivos["origem"] == "ftp").sum(), "escopos_com_falha": falhas.height,
        "ids_iguais_04": all(r04[p]["ids_iguais_03"] == "sim" for p in dois), "controle_igual_04": all(r04[p]["controle_igual_03"] == "sim" for p in dois),
        "so_no_04": sum(int(r04[p]["so_no_04"] or 0) for p in (*dois, "SINASC→SIH")),
        "original_10_igual_04": casc["pares"][0] == r04["SINASC→SIH"]["pares_mantidos"],
        "aih_de_parto_no_motivo_3": int(sem_aih["aih_de_parto"].sum()),
        "cobertura_antes_pct": round(100 * cobertura, 1), "sih_2023_linhas": sih_2023, "n_domat": n_domat,
        "ok": arquivos.height == (arquivos["origem"] == "ftp").sum() and falhas.is_empty()
        and all(r04[p]["ids_iguais_03"] == "sim" and r04[p]["controle_igual_03"] == "sim" for p in dois)
        and casc["pares"][0] == r04["SINASC→SIH"]["pares_mantidos"] and sem_aih["aih_de_parto"].sum() == 0,
        "anomalias": "; ".join(anomalias),
    }  # fmt: skip


def main() -> tuple[pl.DataFrame, pl.DataFrame]:
    e12 = _etapa_12()
    pastas = casos()
    linhas, passos = [], []
    for par in PARES:
        por_uf = {uf: ler(par, pasta) for uf, pasta in pastas.items()}
        por_uf["BR"] = somar(par, list(por_uf.values()))
        for uf, dados in por_uf.items():
            linha, do_par = avaliar(par, dados, e12, uf)
            linhas.append({"uf": uf, "n_ufs": len(pastas) if uf == "BR" else 1, **linha})
            passos += [{"uf": uf, **x} for x in do_par]
    tabela = pl.DataFrame(linhas, infer_schema_length=None)
    tab_passos = pl.DataFrame(passos, infer_schema_length=None).select(
        "uf",
        "par",
        "passo",
        "na_cascata",
        "pares",
        "pares_controle",
        "pct_acaso",
        "capXV_n_N",
        "obito_sih_n_N",
        "municipio_n_N",
        "tipo_parto_n_N",
        "veredito",
    )
    saida = u.TRABALHO / "resultados"
    revisao = pl.DataFrame([revisar(uf, pasta) for uf, pasta in pastas.items()])
    revisao.write_csv(saida / "13_revisao.csv")
    print(revisao)
    tabela.write_csv(saida / "13_replicacao.csv")
    tab_passos.write_csv(saida / "13_passos.csv")
    return tabela, tab_passos


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_rows(60)
    pl.Config.set_tbl_width_chars(250)
    pl.Config.set_fmt_str_lengths(45)
    print(*main(), sep="\n")
