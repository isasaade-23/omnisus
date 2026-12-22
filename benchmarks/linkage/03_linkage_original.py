"""03 · Roda o notebooks/linkage.py original no lake do 02 e guarda o que ele achou.

O notebook do branch roda inteiro via `app.run`, com EXECUTAR = True e LAKE = o lake do
02 (sem baixar nada), duas vezes (redesenho pós-auditoria, 2026-12-09):

- com o controle negativo do repo (nascimento + 7 dias): método `original`, para checar
  contra o repo e a evidence (checagem_03.md, contra o esperado.csv);
- com nascimento + 35 dias (−35 no SIM → SINASC para quem nasceu depois de 26/11):
  método `original_reproduzido`, a linha que entra na comparação com o Splink (07).
  Para isso, a célula `ferramentas_de_linkage` é trocada em memória por ela mesma com
  outro deslocamento padrão; o repo não é alterado. O SIM → SINASC é reconhecido por ser
  o único dos quatro pares com o peso no 1º passo.

Os pares achados não dependem do controle: as duas execuções têm de dar os mesmos IDs
(métrica `pares_iguais_7_e_35`). Concordância e veredito pela régua (utils_linkage.avaliar:
só nos pares mantidos, n/N); a validação e o veredito do notebook ficam ao lado.

Daqui saem:
- resultados/03_resultado.csv: por par e método, os passos do notebook (pares, controle,
  % por acaso), o total pela régua e o resumo do notebook;
- <DERIVADOS>/03_*.parquet: as tabelas padronizadas do notebook (sim_p, nv_p, sih_p,
  óbitos maternos, capítulo da CID-10), que 04, 05 e 06 usam como entrada, e os pares
  que o notebook achou.

O lake do 02 não é citável (parte dos arquivos veio do espelho HTTPS).

Rodar (venv do benchmark):
    python -I -B -X utf8 03_linkage_original.py
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import polars as pl  # noqa: E402
import utils_linkage as u  # noqa: E402

# Bases que o notebook não lê (separadas por vírgula), se faltar memória; nenhuma entra nos 4 pares
PULAR = {b for b in os.environ.get("OMNISUS_PULAR", "").split(",") if b}


def fora_do_minimo(lake: str) -> set[str]:
    """No modo mínimo (utils_linkage.MINIMO), as bases do linkage.py que o 02 não baixou."""
    if not u.MINIMO:
        return set()
    import omnisus as sus

    with sus.LakeReader(lake) as leitor:
        no_lake = {p["dataset"] for p in leitor.publications() if p["active"]}
    return set(u.POR_UF + u.NACIONAIS) - no_lake


# nome do par → (passos, pares, resumo) no notebook
NO_NOTEBOOK = {
    "SIH→SIM": ("passos_sih_sim", "pares_sih_sim", "resumo_sih_sim"),
    "SIM→SINASC": ("passos_sim_nv", "pares_sim_nv", "resumo_sim_nv"),
    "SINASC→SIH": ("passos_nv_sih", "pares_nv_sih", "resumo_nv_sih"),
    "DOMAT→SIH": (None, None, "resumo_domat_sih"),  # os passos do DOMAT são locais da célula
}


def celula_do_erro(erro: BaseException, app) -> tuple[str, set[str]] | None:
    """A célula do notebook em que o erro aconteceu (pelo arquivo do traceback) e as suas definições."""
    ids = []
    tb = erro.__traceback__
    while tb is not None:
        achado = re.search(r"__marimo__cell_(\w+?)_\.py$", tb.tb_frame.f_code.co_filename)
        if achado:
            ids.append(achado.group(1))
        tb = tb.tb_next
    if not ids:
        return None
    celulas = {d.cell_id: d for d in app._cell_manager.cell_data()}
    # O primeiro quadro é a célula que rodava; os seguintes podem ser funções de outras células.
    dados = celulas.get(ids[0])
    if dados is None or dados.cell is None:
        return None
    return ids[0], set(dados.cell.defs)


def neutro(nome: str):
    """O valor de uma definição pulada: a seção 5 do notebook junta os resumo_* e resumos_*."""
    if nome.startswith("resumos_"):
        return []
    if nome.startswith("resumo_"):
        return {"linkage": nome, "veredito": "célula pulada (modo tolerante)"}
    return None


def ferramentas_com_controle(modulo, dias: int) -> dict:
    """As definições da célula `ferramentas_de_linkage` com o controle de `dias` dias
    como padrão de `ligar_em_passos` (o resto da célula fica igual)."""
    _, defs = modulo.ferramentas_de_linkage.run(pl=pl)
    original = defs["ligar_em_passos"]

    def ligar_em_passos(a, b, passos, deslocar="nasc", delta=None):
        if delta is None and deslocar == "nasc":
            delta = u.delta_controle(dias, recua_no_fim_do_ano="peso" in passos[0])
        return original(a, b, passos, deslocar, delta)

    return {**defs, "ligar_em_passos": ligar_em_passos}


def rodar_notebook(
    lake: str,
    substituir: dict | None = None,
    tolerante: bool = False,
    dias: int = u.DIAS_CONTROLE_REPO,
) -> dict:
    """Executa o linkage.py do repo e devolve as definições das células.

    `dias`: o deslocamento do nascimento no controle (7 = o do repo). `substituir`:
    definições que trocam células inteiras. `tolerante`: uma célula que quebra é pulada
    (as definições dela viram None) e a execução recomeça; a lista das puladas é
    impressa. Só os testes usam os dois: no lake real o notebook roda inteiro.
    """
    caminho = u.REPO / "notebooks" / "linkage.py"
    spec = importlib.util.spec_from_file_location("linkage_original", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    parametros = {
        "UF": u.UF,
        "ANO": u.ANO,
        "EXECUTAR": True,
        "PULAR": PULAR | fora_do_minimo(lake),
        "LAKE": lake,
        "executar": True,
    }
    fixas = {**parametros, **(substituir or {})}  # troca a célula de parâmetros
    if dias != u.DIAS_CONTROLE_REPO:
        fixas.update(ferramentas_com_controle(modulo, dias))
    pulados = []
    for _ in range(40):
        try:
            _, defs = modulo.app.run(defs=fixas)
            break
        except Exception as erro:
            celula = celula_do_erro(erro, modulo.app) if tolerante else None
            if celula is None:
                raise
            pulados.append(
                f"{celula[0]} ({', '.join(sorted(celula[1])) or 'só exibe'}): {type(erro).__name__}: {erro}"
            )
            print("Célula pulada (modo tolerante):", pulados[-1][:300])
            fixas.update({nome: neutro(nome) for nome in celula[1]})
            if not celula[1]:  # uma célula sem definições não pode ser trocada
                raise
    else:
        raise RuntimeError("células demais com erro")
    if pulados:
        print("Células puladas (modo tolerante):", *pulados, sep="\n  ")
    return dict(defs)


def commit_do_repo() -> str:
    r = subprocess.run(
        ["git", "-C", str(u.REPO), "rev-parse", "--short", "HEAD"], capture_output=True, text=True
    )
    return r.stdout.strip() or "?"


def passos_do_notebook(passos: pl.DataFrame) -> pl.DataFrame:
    """A tabela de passos do notebook nos nomes da régua."""
    return u.tabela_passos(
        passos.select(
            "passo",
            "chaves",
            "pares",
            pl.col("pares no controle negativo").alias("pares_controle"),
        ).to_dicts()
    )


def numero_da_validacao(texto: str | None) -> float | None:
    """'município igual em 85.9%' → 85.9."""
    achado = re.search(r"(-?\d+(?:\.\d+)?)%", texto or "")
    return float(achado.group(1)) if achado else None


def resultado_do_par(
    nome: str, defs: dict, metodo: str, par: u.Par | str
) -> tuple[list[dict], pl.DataFrame | None]:
    """Os números do notebook num par. Com a tabela de passos, o total sai da régua
    (utils_linkage.avaliar, concordância só nos mantidos); o resumo do notebook fica ao lado."""
    nome_passos, nome_pares, nome_resumo = NO_NOTEBOOK[nome]
    resumo = defs.get(nome_resumo)
    if resumo is None:
        return u.nao_executado(nome, metodo, f"{nome_resumo} não foi definido"), None
    if "pares" not in resumo:  # nao_executado do notebook: só o motivo
        return u.nao_executado(nome, metodo, resumo.get("veredito", "não executado")), None
    validacao = numero_da_validacao(resumo.get("validação"))
    extras = {
        "validacao_notebook": resumo.get("validação"),
        "concordancia_notebook": validacao,
        "passos_reprovados_notebook": resumo.get("passos reprovados"),
        "veredito_notebook": resumo.get("veredito"),
    }
    if nome_passos is not None and not isinstance(par, str):
        passos = passos_do_notebook(defs[nome_passos])
        pares = defs[nome_pares].select(
            pl.col("id").cast(pl.UInt32), pl.col("id_b").cast(pl.UInt32), "passo"
        )
        linhas, pares = u.avaliar(par, metodo, pares, passos)
        return linhas + u.linhas(nome, metodo, None, extras), pares
    # Sem a tabela de passos (DOMAT: os passos são locais da célula): o resumo do notebook.
    # Sem passo reprovado, tudo é mantido.
    total = {
        "registros_A": resumo["registros em A"],
        "pares": resumo["pares"],
        "pct_A_ligado": resumo["% de A ligado"],
        "concordancia": validacao,
    }
    if resumo.get("passos reprovados") == "—":
        total.update(
            {
                "pares_mantidos": resumo["pares"],
                "pares_controle": resumo["pares no controle negativo"],
                "pct_acaso": resumo["% estimado por acaso"],
                "veredito": u.regra(resumo["pares"], resumo["% estimado por acaso"], validacao),
            }
        )
    total["validacao"] = resumo.get("validação")
    return u.linhas(nome, metodo, None, {**total, **extras}), None


def gravar_tabelas(defs: dict, derivados: Path) -> None:
    derivados.mkdir(parents=True, exist_ok=True)
    tabelas = {
        "sim_p": defs["sim_p"],
        "nv_p": defs["nv_p"],
        "sih_p": defs["sih_p"],
        "obitos_maternos": defs.get("obitos_maternos"),
        "capitulo_cid": defs["cid10"]
        .select(pl.col("codigo").str.slice(0, 3).alias("categoria"), "capitulo")
        .unique(),
    }
    for nome, tabela in tabelas.items():
        arquivo = derivados / f"03_{nome}.parquet"
        if tabela is None:
            arquivo.unlink(missing_ok=True)  # não deixar a tabela de uma execução anterior
        else:
            tabela.write_parquet(arquivo)


def main(
    lake: str,
    derivados: Path,
    resultados: Path,
    substituir: dict | None = None,
    tolerante: bool = False,
) -> pl.DataFrame:
    print(f"linkage.py de {u.REPO} (commit {commit_do_repo()}); lake {lake}")
    todas = []
    pares_7 = {}
    for metodo, dias in (
        ("original", u.DIAS_CONTROLE_REPO),
        ("original_reproduzido", u.DIAS_CONTROLE),
    ):
        print(f"\n=== {metodo}: controle com nascimento + {dias} dias")
        defs = rodar_notebook(lake, substituir, tolerante, dias)
        if metodo == "original":
            u.limpar(derivados, "03")
            gravar_tabelas(defs, derivados)
            pares_regua = u.montar_pares(u.ler_tabelas(derivados))
        for nome in u.PARES:
            linhas, pares = resultado_do_par(nome, defs, metodo, pares_regua[nome])
            todas += linhas
            if pares is None:
                continue
            if metodo == "original":
                pares_7[nome] = pares
                pares.write_parquet(derivados / f"03_pares_{u.slug(nome)}.parquet")
            elif nome in pares_7:
                chave = ["id", "id_b", "passo"]
                iguais = (
                    pares.select(chave).sort(chave).equals(pares_7[nome].select(chave).sort(chave))
                )
                todas += u.linhas(
                    nome, metodo, None, {"pares_iguais_7_e_35": "sim" if iguais else "não"}
                )
    tabela = u.gravar_resultado(todas, resultados / "03_resultado.csv")
    print(u.resumo_largo(tabela))
    return tabela


if __name__ == "__main__":
    pl.Config.set_tbl_cols(-1)
    pl.Config.set_tbl_width_chars(200)
    main(f"ducklake:{u.LAKE_ESPELHO}/lake.ducklake", u.DERIVADOS, u.RESULTADOS)
