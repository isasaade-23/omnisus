"""Every `sinasc_nascidos_vivos` field says what the official layout documents say about it.

The Estrutura do SINASC that DATASUS publishes with the files (12/2019,
`sinasc-9ac143d5eae6`) was read page by page; each field takes the text of its "Descrição"
column, with spelling corrected, and a `/field/description` claim that cites the page. Where
that edition is wrong or says little (CONSPRENAT, PARIDADE, DIFDATA) or does not list the
field (CONTADOR), the text is the one of the Estrutura de 1996 a 2019
(`sinasc-0ffc45994687`). Three fields also cite the Manual de instruções da DN, 4ª ed.
(`sinasc-5956ea4d8e89`), for the wording of the DN itself. An agent transcribed; marcelaqs
checked every description against the cited page on 2026-12-16, so the claims are
`verified_in_source`. The columns the library adds (`ano`, `uf`, `_source_release`) are not in
any document and stay without a description.
"""

from __future__ import annotations

import hashlib

import pytest

from omnisus.metadata import canonical_json, sources_registry
from omnisus.transforms.dictionaries import load_dicionario

DATASET = "sinasc_nascidos_vivos"
REVIEWER = "marcelaqs"
LIBRARY_COLUMNS = ["ano", "uf", "_source_release"]

# Field -> (description, (source, page) of the text, and (source, page) of any other document
# the claim cites).
DESCRIBED = {
    "dtnasc": ("Data do nascimento do recém-nascido.", ("sinasc-9ac143d5eae6", 1)),
    "horanasc": (
        "Horário exato ou aproximado do nascimento do recém-nascido.",
        ("sinasc-9ac143d5eae6", 1),
    ),
    "sexo": ("Sexo do recém-nascido.", ("sinasc-9ac143d5eae6", 1)),
    "racacor": ("Cor ou raça do recém-nascido.", ("sinasc-9ac143d5eae6", 1)),
    "peso": (
        "Peso em gramas verificado até a 5ª hora após o nascimento.",
        ("sinasc-9ac143d5eae6", 1),
    ),
    "apgar1": (
        "Valor do índice de Apgar, medido no 1º minuto de vida.",
        ("sinasc-9ac143d5eae6", 1),
    ),
    "apgar5": (
        "Valor do índice de Apgar, medido no 5º minuto de vida.",
        ("sinasc-9ac143d5eae6", 1),
    ),
    "idanomal": (
        "Anomalia congênita identificada no momento do nascimento.",
        ("sinasc-9ac143d5eae6", 1),
    ),
    "locnasc": ("Local onde ocorreu o nascimento.", ("sinasc-9ac143d5eae6", 2)),
    "codmunnasc": ("Código do município de nascimento.", ("sinasc-9ac143d5eae6", 2)),
    "escmae": (
        "Escolaridade, em anos de estudo concluídos. Código agregado da escolaridade da mãe para o modelo antigo da DN.",
        ("sinasc-9ac143d5eae6", 2),
    ),
    "escmae2010": ("Escolaridade 2010.", ("sinasc-9ac143d5eae6", 2)),
    "seriescmae": ("Série escolar da mãe.", ("sinasc-9ac143d5eae6", 2)),
    "codocupmae": (
        "Código da ocupação habitual da mãe, de acordo com a Classificação Brasileira de Ocupações (CBO).",
        ("sinasc-9ac143d5eae6", 2),
        ("sinasc-5956ea4d8e89", 26),
    ),
    "dtnascmae": ("Data de nascimento da mãe.", ("sinasc-9ac143d5eae6", 2)),
    "naturalmae": (
        "Se a mãe for estrangeira, constará o código do país de nascimento.",
        ("sinasc-9ac143d5eae6", 2),
    ),
    "estcivmae": ("Situação conjugal da mãe.", ("sinasc-9ac143d5eae6", 3)),
    "racacormae": ("Tipo de raça e cor da mãe.", ("sinasc-9ac143d5eae6", 3)),
    "codmunres": ("Código do município de residência.", ("sinasc-9ac143d5eae6", 3)),
    "idadepai": ("Idade do pai.", ("sinasc-9ac143d5eae6", 3)),
    "qtdgestant": ("Número de gestações anteriores.", ("sinasc-9ac143d5eae6", 3)),
    "qtdpartnor": ("Número de partos vaginais.", ("sinasc-9ac143d5eae6", 3)),
    "qtdpartces": ("Número de partos cesáreos.", ("sinasc-9ac143d5eae6", 3)),
    "qtdfilvivo": ("Número de filhos vivos.", ("sinasc-9ac143d5eae6", 3)),
    "qtdfilmort": ("Número de perdas fetais e abortos.", ("sinasc-9ac143d5eae6", 3)),
    "dtultmenst": ("Data da última menstruação (DUM).", ("sinasc-9ac143d5eae6", 3)),
    "gestacao": ("Semanas de gestação, agrupadas.", ("sinasc-9ac143d5eae6", 4)),
    "semagestac": ("Número de semanas de gestação.", ("sinasc-9ac143d5eae6", 4)),
    "tpmetestim": (
        "Método utilizado para verificar o número de semanas de gestação.",
        ("sinasc-9ac143d5eae6", 4),
    ),
    "consultas": ("Número de consultas de pré-natal, agrupado.", ("sinasc-9ac143d5eae6", 4)),
    "consprenat": ("Número de consultas de pré-natal.", ("sinasc-0ffc45994687", 2)),
    "mesprenat": ("Mês de gestação em que iniciou o pré-natal.", ("sinasc-9ac143d5eae6", 4)),
    "gravidez": ("Tipo de gravidez.", ("sinasc-9ac143d5eae6", 4)),
    "tpapresent": ("Tipo de apresentação do recém-nascido.", ("sinasc-9ac143d5eae6", 4)),
    "sttrabpart": (
        "O trabalho de parto foi induzido?",
        ("sinasc-9ac143d5eae6", 4),
        ("sinasc-5956ea4d8e89", 34),
    ),
    "parto": ("Tipo de parto.", ("sinasc-9ac143d5eae6", 4)),
    "stcesparto": (
        "Cesárea ocorreu antes do trabalho de parto iniciar?",
        ("sinasc-9ac143d5eae6", 4),
        ("sinasc-5956ea4d8e89", 34),
    ),
    "tpnascassi": (
        "Formação da pessoa que assistiu ao parto. Em partos assistidos por equipe multiprofissional, formação da pessoa que coordenou os trabalhos.",
        ("sinasc-9ac143d5eae6", 5),
    ),
    "dtdeclarac": ("Data do preenchimento da declaração.", ("sinasc-9ac143d5eae6", 5)),
    "tpfuncresp": (
        "Função exercida pelo responsável pelo preenchimento da declaração.",
        ("sinasc-9ac143d5eae6", 5),
    ),
    "tpdocresp": (
        "Tipo de documento do responsável pelo preenchimento da declaração.",
        ("sinasc-9ac143d5eae6", 5),
    ),
    "escmaeagr1": ("Escolaridade 2010 agregada.", ("sinasc-9ac143d5eae6", 5)),
    "stdnepidem": (
        "Status de DN epidemiológica. Campo interno do sistema.",
        ("sinasc-9ac143d5eae6", 5),
    ),
    "stdnnova": ("Status de DN nova. Campo interno do sistema.", ("sinasc-9ac143d5eae6", 5)),
    "codpaisres": ("Código do país de residência.", ("sinasc-9ac143d5eae6", 5)),
    "tprobson": ("Código do Grupo de Robson, gerado pelo sistema.", ("sinasc-9ac143d5eae6", 6)),
    "paridade": (
        "Define se é a primeira gravidez ou se teve mais de uma. Variável calculada pelo sistema.",
        ("sinasc-0ffc45994687", 2),
    ),
    "kotelchuck": (
        "Códigos de classificação de adequação ao pré-natal (índice de Kotelchuck), gerados pelo sistema.",
        ("sinasc-9ac143d5eae6", 6),
    ),
    "codufnatu": ("Código da UF de naturalidade da mãe.", ("sinasc-9ac143d5eae6", 6)),
    "codmunnatu": ("Código do município de naturalidade da mãe.", ("sinasc-9ac143d5eae6", 6)),
    "dtrecoriga": (
        "Data de recebimento original calculada pelo sistema: copia DTRECORIG; se nula, DTRECEBIM; se esta também for nula, DTCADASTRO. Campo interno do sistema.",
        ("sinasc-9ac143d5eae6", 6),
    ),
    "difdata": (
        "Diferença entre a data de nascimento e a data do recebimento original da DN ([DTNASC] – [DTRECORIGA]). Campo interno do sistema.",  # noqa: RUF001
        ("sinasc-0ffc45994687", 1),
    ),
    "dtrecebim": (
        "Data do último recebimento do lote, dada pelo Sisnet.",
        ("sinasc-9ac143d5eae6", 7),
    ),
    "versaosist": ("Versão do sistema. Campo interno do sistema.", ("sinasc-9ac143d5eae6", 7)),
    "numerolote": ("Número do lote. Campo interno do sistema.", ("sinasc-9ac143d5eae6", 7)),
    "dtcadastro": (
        "Data do cadastro da DN no sistema. Campo interno do sistema.",
        ("sinasc-9ac143d5eae6", 7),
    ),
    "origem": ("Banco de dados de origem. Campo interno do sistema.", ("sinasc-9ac143d5eae6", 7)),
    "contador": ("Número identificador do registro.", ("sinasc-0ffc45994687", 1)),
}


def _field(name: str) -> dict:
    return load_dicionario(DATASET).field_def(name)


@pytest.mark.parametrize("name", sorted(DESCRIBED))
def test_a_described_field_cites_the_page_and_says_who_reviewed_it(name: str) -> None:
    text, *cited = DESCRIBED[name]
    field = _field(name)
    assert field["description"] == text
    (claim,) = [c for c in field["x-metadata"]["claims"] if c["target"] == "/field/description"]
    assert claim["status"] == "verified_in_source"
    assert claim["reviewer"] == REVIEWER
    assert claim["value_sha256"] == hashlib.sha256(canonical_json(text)).hexdigest()
    assert [(e["source_id"], e["pages"]) for e in claim["evidence"]] == [
        (source, [page]) for source, page in cited
    ]


def test_every_field_but_the_library_columns_has_a_description() -> None:
    fields = load_dicionario(DATASET).fields
    without = sorted(f["name"] for f in fields if not f.get("description"))
    assert without == sorted(LIBRARY_COLUMNS)


def test_every_cited_document_is_registered() -> None:
    registered = {s["id"] for s in sources_registry()["sources"]}
    cited = {source for _, *pairs in DESCRIBED.values() for source, _ in pairs}
    assert cited <= registered
