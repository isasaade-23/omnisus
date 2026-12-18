"""Every `sinasc_1994_1995` field says what NASC98.HLP says about it.

NASC98.HLP (`sinasc-c3dbcc8a407b`), the help file of the CD-ROM Nascidos Vivos 1994 a 1998,
which the dictionary already cited in `dictionary_url`, has a topic "Definição dos registros
de nascidos vivos" with the 30 fields of the DNR files. Each field takes the text of its
description there, with spelling corrected and the "conforme a tabela" of coded fields left
out; RACCOR and INSTR_MAE correct two slips the note of each claim records ("do falecido",
"do pai"). A help file has no pages: the locator names the field in the topic. An agent
transcribed; marcelaqs checked every description against the help text on 2026-12-16, so the
claims are `verified_in_source`. The topic has no CONTADOR: its first field is CODIGO, "Número
da DN", while the files count records (1, 2, 3...), so `contador` gets a `not_found` claim.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from omnisus.metadata import canonical_json, sources_registry
from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe
from omnisus.transforms.dictionaries import load_dicionario

DATASET = "sinasc_1994_1995"
HLP = "sinasc-c3dbcc8a407b"
TOPIC = "tópico 'Definição dos registros de nascidos vivos'"
LIBRARY_COLUMNS = ["ano", "uf", "_source_release"]

# Field -> (description, the field's name in the topic).
DESCRIBED = {
    "cartorio": ("Código do cartório onde o nascimento foi registrado.", "CARTORIO"),
    "data_cart": (
        "Data do registro em cartório, no formato aaaammdd. Nos arquivos originais do sistema, o campo é do tipo DATE.",
        "DATA_CART",
    ),
    "local_ocor": ("Local de ocorrência.", "LOCAL_OCOR"),
    "muni_ocor": (
        "Município de ocorrência do nascimento, conforme a codificação do IBGE.",
        "MUNI_OCOR",
    ),
    "crs_ocor": (
        "Regional de ocorrência do nascimento. Este código é atribuído por cada estado e/ou município, não fazendo parte da base nacional.",
        "CRS_OCOR",
    ),
    "estab_ocor": (
        "Estabelecimento onde ocorreu o nascimento. Este código é atribuído por cada estado e/ou município, não fazendo parte da base nacional.",
        "ESTAB_OCOR",
    ),
    "data_nasc": ("Data de nascimento, no formato aaaammdd.", "DATA_NASC"),
    "sexo": ("Sexo.", "SEXO"),
    "peso": ("Peso ao nascer, em gramas.", "PESO"),
    "raccor": ("Raça/cor do recém-nascido.", "RACACOR"),
    "etnia": (
        "Código para etnia indígena, caso o código de RACACOR seja 3, conforme a tabela de etnias.",
        "ETNIA",
    ),
    "apgar1": ("Índice de Apgar no primeiro minuto.", "APGAR1"),
    "apgar5": ("Índice de Apgar no quinto minuto.", "APGAR5"),
    "gestacao": ("Semanas de gestação.", "GESTACAO"),
    "tipo_grav": ("Tipo de gravidez.", "TIPO_GRAV"),
    "tipo_parto": ("Tipo de parto.", "TIPO_PARTO"),
    "pre_natal": ("Número de consultas de pré-natal.", "PRE_NATAL"),
    "idade_mae": ("Idade da mãe, em anos completos.", "IDADE_MAE"),
    "instr_mae": ("Instrução da mãe.", "INSTR_MAE"),
    "area": (
        "Área de residência da mãe. Este código é atribuído por cada estado e/ou município, não fazendo parte da base nacional.",
        "AREA",
    ),
    "bairro_mae": (
        "Bairro de residência da mãe. Este código é atribuído por cada estado e/ou município, não fazendo parte da base nacional.",
        "BAIRRO_MAE",
    ),
    "muni_mae": ("Município de residência da mãe.", "MUNI_MAE"),
    "crs_mae": (
        "Regional de Saúde de residência da mãe. Este código é atribuído por cada estado e/ou município, não fazendo parte da base nacional.",
        "CRS_MAE",
    ),
    "fil_vivos": (
        "Número de filhos vivos. O valor 99 corresponde a ignorado. Nenhum filho vivo está codificado como zero.",
        "FIL_VIVOS",
    ),
    "fil_mortos": (
        "Número de filhos mortos, não incluindo o próprio. O valor 99 corresponde a ignorado. Nenhum filho morto está codificado como zero.",
        "FIL_MORTOS",
    ),
    "fil_abort": (
        "Número de abortos. O valor 99 corresponde a ignorado. Nenhum aborto está codificado como zero.",
        "FIL_ABORT",
    ),
    "num_export": ("Dado para controle interno.", "NUMEXPORT"),
    "critica": ("Dado para controle interno.", "CRITICA"),
    "ufinform": (
        "UF que coletou e informou o nascimento, conforme a Tabela de Unidades da Federação.",
        "UFINFORM",
    ),
}


def _field(name: str) -> dict:
    return load_dicionario(DATASET).field_def(name)


def test_the_help_file_is_registered_with_its_hash() -> None:
    (source,) = [s for s in sources_registry()["sources"] if s["id"] == HLP]
    assert source["url"].endswith("/SINASC/1994_1995/Doc/NASC98.HLP")
    assert source["sha256"].startswith("c3dbcc8a407b")
    assert load_dicionario(DATASET).raw["x-evidence"]["dictionary_url"] == source["url"]


@pytest.mark.parametrize("name", sorted(DESCRIBED))
def test_a_described_field_cites_the_help_topic_and_says_who_reviewed_it(name: str) -> None:
    text, physical = DESCRIBED[name]
    field = _field(name)
    assert field["description"] == text
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/description"]
    assert claim["status"] == "verified_in_source"
    assert claim["reviewer"] == "marcelaqs"
    assert claim["value_sha256"] == hashlib.sha256(canonical_json(text)).hexdigest()
    (evidence,) = claim["evidence"]
    assert evidence["source_id"] == HLP and evidence["pages"] == []
    assert evidence["locator"] == f"{physical}, {TOPIC}"


@pytest.mark.parametrize(("name", "slip"), [("raccor", "do falecido"), ("instr_mae", "do pai")])
def test_the_two_slips_of_the_help_file_are_recorded(name: str, slip: str) -> None:
    (claim,) = [
        c for c in _field(name)["x-metadata"]["claims"] if c["target"] == "/field/description"
    ]
    assert slip in claim["note"]


def test_contador_is_not_the_dn_number_of_the_help_file(dbc_fixture) -> None:
    frame = dbc_bytes_to_lazyframe(
        Path(dbc_fixture("sinasc_rr_1995_mini")).read_bytes(), dataset=DATASET
    ).collect()
    assert frame["contador"].head(3).to_list() == ["1", "2", "3"]
    field = _field("contador")
    assert not field.get("description")
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/description"]
    assert claim["status"] == "not_found"
    assert "CODIGO" in claim["note"]


@pytest.mark.parametrize("name", ["data_cart", "data_nasc"])
def test_the_date_issues_cite_the_help_file(name: str) -> None:
    (issue,) = [i for i in _field(name)["x-metadata"]["issues"] if i["id"] == "data-incompleta"]
    assert HLP in issue["description"]
    assert "não está registrado" not in issue["description"]


def test_every_field_but_contador_and_the_library_columns_has_a_description() -> None:
    without = sorted(
        f["name"] for f in load_dicionario(DATASET).fields if not f.get("description")
    )
    assert without == sorted(["contador", *LIBRARY_COLUMNS])
