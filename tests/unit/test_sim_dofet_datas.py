"""The eight dates of ``sim_obitos_fetais`` and the eleven DOFET columns the Estrutura leaves out.

The Estrutura do SIM 2025 (sim-b4195ac8e0f8) describes the DO record, fetal deaths
included (TIPOBITO 1 - Fetal), and gives each of the eight dates as ddmmaaaa. The reviewer
read it as covering the DOFET file, and the 29 files of 1996 to 2024 agree with it
(evidence/2026-12-10-sim-dofet-datas/, read from ``SIM/CID10/DOFET`` of the DATASUS
server), so each date's issue ``formato-sem-documento`` is resolved. The eleven columns no
Estrutura lists are described by the SVS Dicionário de dados da tabela DO, and five of them
also by the CGIAE Estrutura with the first year of each field; ``colunas.csv`` counts how
the 29 files fill them, and ``medico`` holds names.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import pytest

import omnisus as sus
from omnisus.metadata import sources_registry
from omnisus.transforms.dictionaries import load_dicionario

ROOT = Path(__file__).parents[1].parent
EVIDENCE = ROOT / "evidence" / "2026-12-10-sim-dofet-datas"
HEADERS = ROOT / "evidence" / "2026-11-18-sim-colunas-do" / "colunas.csv"
FIELDS = ["dtobito", "dtatestado", "dtinvestig", "dtcadastro", "dtrecebim", "dtrecoriga",
          "dtcadinf", "dtconcaso"]  # fmt: skip
OUTSIDE = ["codcart", "codmuncart", "numregcart", "dtregcart", "dtrecorig", "medico",
           "linhaa_o", "linhab_o", "linhac_o", "linhad_o", "linhaii_o"]  # fmt: skip


def _rows() -> list[dict[str, str]]:
    with (EVIDENCE / "datas.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _column(name: str) -> dict:
    columns = sus.describe_dataset("sim_obitos_fetais")["fields"]
    return next(c for c in columns if c["field"]["name"] == name)


def _field(name: str) -> dict:
    fields = load_dicionario("sim_obitos_fetais").raw["schema"]["fields"]
    return next(f for f in fields if f["name"] == name)


def test_the_29_dofet_files_were_read() -> None:
    with (EVIDENCE / "arquivos.csv").open(encoding="utf-8") as f:
        files = list(csv.DictReader(f))
    assert len(files) == 29
    assert sum(int(r["registros"]) for r in files) == 965_292


def test_every_filled_date_is_ddmmaaaa_but_incomplete_dtobito() -> None:
    """No value reads only as aaaammdd. DTOBITO has 468 values of 4 or 6 characters
    (the year, or the month and year), in DOFET96 to DOFET00 and DOFET03."""
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in _rows():
        t = totals[r["campo"]]
        t[0] += int(r["preenchidos"])
        t[1] += int(r["ddmmaaaa"])
        t[2] += int(r["so_aaaammdd"])
    assert all(t[2] == 0 for t in totals.values())
    assert totals["dtobito"][0] - totals["dtobito"][1] == 468
    assert all(t[0] == t[1] for f, t in totals.items() if f != "dtobito")


@pytest.mark.parametrize("name", FIELDS)
def test_the_issue_is_resolved_by_the_estrutura_and_the_29_files(name: str) -> None:
    (issue,) = [i for i in _column(name)["issues"] if i["id"] == "formato-sem-documento"]
    assert issue["status"] == "resolved"
    assert "evidence/2026-12-10-sim-dofet-datas/" in issue["description"]
    assert "TIPOBITO" in issue["description"] and "marcelaqs" in issue["description"]


@pytest.mark.parametrize("name", FIELDS)
def test_the_issue_cites_the_server_header_not_only_the_reviewer(name: str) -> None:
    """That the DO record describes DOFET rests on what the server publishes (AGENTS.md rule
    1): the DOFET23 header holds every column of DOAC2023 and DOSP2023."""
    (issue,) = [i for i in _column(name)["issues"] if i["id"] == "formato-sem-documento"]
    assert "evidence/2026-11-18-sim-colunas-do/" in issue["description"]
    assert "DOFET23" in issue["description"] and "DOSP2023" in issue["description"]
    with (ROOT / "evidence/2026-11-18-sim-colunas-do/colunas.csv").open(encoding="utf-8") as f:
        columns = {r["file"]: set(r["columns"].upper().split()) for r in csv.DictReader(f)}
    fet = columns["DOFET23.dbc"]
    for do in ("DOAC2023.dbc", "DOSP2023.dbc"):
        assert len(columns[do]) == 87 and columns[do] <= fet and len(fet - columns[do]) == 11


@pytest.mark.parametrize("name", FIELDS)
def test_the_format_is_read_in_the_estrutura_and_reviewed(name: str) -> None:
    field = _field(name)
    assert field["type"] == "date" and field["x-format"] == "ddMMyyyy"
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/format"]
    assert (claim["status"], claim["method"], claim["reviewer"]) == (
        "verified_in_source",
        "page-read",
        "marcelaqs",
    )
    assert [e["source_id"] for e in claim["evidence"]] == ["sim-b4195ac8e0f8"]


def test_dtobito_keeps_open_the_values_without_the_day() -> None:
    (issue,) = [i for i in _column("dtobito")["issues"] if i["id"] == "data-sem-dia"]
    assert issue["status"] == "open"
    assert "468" in issue["description"]
    assert "evidence/2026-12-10-sim-dofet-datas/" in issue["description"]


DICIONARIO = "sim-tabdo-5d1852acb228"  # Dicionario_de_Dados_SIM_tabela_DO.pdf, SVS
ESTRUTURA_ANO = "sim-estrutura-ed92a702800e"  # Mortalidade_Geral - Estrutura.pdf, CGIAE
# column -> (page of the Dicionário, description it gives)
DOCUMENTED = {
    "codmuncart": (1, "Código do município do cartório."),
    "codcart": (1, "Código do cartório."),
    "numregcart": (1, "Número do registro do cartório."),
    "dtregcart": (1, "Data do registro do cartório."),
    "medico": (4, "Nome do médico."),
    "linhaa_o": (5, "CIDs informados, originalmente, na Linha A da DO."),
    "linhab_o": (5, "CIDs informados, originalmente, na Linha B da DO."),
    "linhac_o": (5, "CIDs informados, originalmente, na Linha C da DO."),
    "linhad_o": (5, "CIDs informados, originalmente, na Linha D da DO."),
    "linhaii_o": (5, "CIDs informados, originalmente, na Parte II da DO."),
    "dtrecorig": (6, "Data do recebimento original."),
}
# The columns the Mortalidade Geral - Estrutura also lists, with its page.
ALSO_IN_ESTRUTURA_ANO = {"codcart": 1, "codmuncart": 1, "numregcart": 4, "dtregcart": 2,
                         "dtrecorig": 2}  # fmt: skip


def _headers() -> dict[str, tuple[int, int]]:
    """Column -> (DOFET files that have it, other SIM files that have it)."""
    with HEADERS.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    found: dict[str, list[int]] = {name: [0, 0] for name in OUTSIDE}
    for row in rows:
        columns = {c.lower() for c in row["columns"].split()}
        for name in OUTSIDE:
            if name in columns:
                found[name][0 if row["file"].upper().startswith("DOFET") else 1] += 1
    return {name: (dofet, other) for name, (dofet, other) in found.items()}


def _filled() -> dict[str, dict[str, int]]:
    """Column -> {DOFET file: filled values}, for the files that fill it."""
    with (EVIDENCE / "colunas.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 29 * len(OUTSIDE)
    out: dict[str, dict[str, int]] = {name: {} for name in OUTSIDE}
    for r in rows:
        if int(r["preenchidos"]):
            out[r["campo"]][r["arquivo"]] = int(r["preenchidos"])
    return out


def _br(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def test_the_two_documents_are_registered_as_official() -> None:
    sources = {s["id"]: s for s in sources_registry()["sources"]}
    dicionario, estrutura = sources[DICIONARIO], sources[ESTRUTURA_ANO]
    assert dicionario["sha256"].startswith("5d1852acb228") and dicionario["bytes"] == 129_652
    assert (
        dicionario["url"]
        == "https://svs.aids.gov.br/download/Dicionario_de_Dados_SIM_tabela_DO.pdf"
    )
    assert estrutura["sha256"].startswith("ed92a702800e") and estrutura["bytes"] == 577_864
    assert estrutura["url"].startswith("https://diaad.s3.sa-east-1.amazonaws.com/sim/")
    assert {dicionario["authority"], estrutura["authority"]} == {"official"}


@pytest.mark.parametrize("name", OUTSIDE)
def test_the_dicionario_describes_each_column_the_estrutura_leaves_out(name: str) -> None:
    page, description = DOCUMENTED[name]
    field = _field(name)
    assert field["description"] == description
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/description"]
    assert (claim["method"], claim["status"], claim["reviewer"]) == (
        "page-read",
        "verified_in_source",
        "marcelaqs",
    )
    evidence = {e["source_id"]: e["pages"] for e in claim["evidence"]}
    assert evidence[DICIONARIO] == [page]
    if name in ALSO_IN_ESTRUTURA_ANO:
        assert evidence[ESTRUTURA_ANO] == [ALSO_IN_ESTRUTURA_ANO[name]]


@pytest.mark.parametrize("name", OUTSIDE)
def test_the_issue_is_resolved_and_says_which_files_fill_the_column(name: str) -> None:
    dofet, other = _headers()[name]
    filled = _filled()[name]
    assert dofet and filled
    (issue,) = [i for i in _column(name)["issues"] if i["id"] == "fora-da-estrutura-do-sim"]
    assert issue["status"] == "resolved"
    assert DICIONARIO in issue["description"]
    assert "evidence/2026-11-18-sim-colunas-do/" in issue["description"]
    assert "evidence/2026-12-10-sim-dofet-datas/" in issue["description"]
    assert f"{dofet} arquivos DOFET" in issue["description"]
    if other:
        assert f"{other} outros arquivos do SIM" in issue["description"]
    else:
        assert "só nos arquivos DOFET" in issue["description"]
    assert f"{_br(sum(filled.values()))} valores" in issue["description"]
    for file in filled:
        assert file.split(".")[0] in issue["description"]


def test_medico_publishes_names_in_dofet14() -> None:
    filled = _filled()["medico"]
    assert filled == {"DOFET14.dbc": 31_403}
    (issue,) = [i for i in _column("medico")["issues"] if i["id"] == "nome-de-pessoa"]
    assert issue["status"] == "open"
    assert "31.403" in issue["description"] and "DOFET14" in issue["description"]


@pytest.mark.parametrize("name", OUTSIDE)
def test_the_issue_does_not_say_sim_obitos_lacks_a_column_it_declares(name: str) -> None:
    """#322 declared the registry columns in sim_obitos; a DOFET issue that still says
    sim_obitos does not declare one is false."""
    declared = {f["field"]["name"] for f in sus.describe_dataset("sim_obitos")["fields"]}
    (issue,) = [i for i in _column(name)["issues"] if i["id"] == "fora-da-estrutura-do-sim"]
    if name in declared:
        assert "sim_obitos não declara a coluna" not in issue["description"]
