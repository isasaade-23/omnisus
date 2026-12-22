"""02 · Baixar as bases de RR 2022 do linkage.py sem depender do FTP do DATASUS.

O que faz:
  1. Para cada base da célula de download de notebooks/linkage.py (UF=RR, ANO=2022,
     mais SIH RD de 2023), lista os arquivos pelo FTP; se der FtpUnavailable, lista o
     espelho HTTPS (mesmo caminho do FTP sem /dissemin/publicos).
  2. Baixa cada arquivo pelo FTP; se der FtpUnavailable, baixa do espelho.
  3. Confere o SHA-256 de DORR2022.dbc e DNRR2022.dbc contra tests/fixtures/FIXTURES.md
     (para tudo se não bater).
  4. Carrega no lake pelo mesmo caminho dos testes (fake_datasus.serve + sus.load).

ATENÇÃO: o que vier do espelho NÃO veio do servidor oficial → lake NÃO citável.

Como rodar (venv do benchmark):
    python -I -B -X utf8 02_dados_espelho_https.py

Outra UF, ou RR sem o espelho: OMNISUS_CASO = rr_oficial, ac, ms ou a sigla da UF em minúsculas.
Nesses casos só vale o FTP oficial: se ele cair, o script para (nada vem do espelho), e o lake é
citável. Fora de RR, AC e MS, o modo mínimo (utils_linkage.MINIMO) baixa só as bases dos 4 pares e a
RAAS psicossocial e a menor APAC publicada na UF, sem as quais o linkage.py quebra.

Rodar de novo só baixa o que ainda não está no lake.
Saídas: lake em ~/omnisus_dados/espelho; resultados/02_origem_dos_dados.csv (um arquivo por linha:
base, arquivo, origem, SHA-256, linhas; base vazia com o motivo).
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import sys
import urllib.parse
import urllib.request
import warnings
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import utils_linkage as u

REPO = u.REPO
sys.path.insert(0, str(REPO))  # para importar tests.support

import polars as pl  # noqa: E402
import pytest  # noqa: E402
from tests.support import fake_datasus  # noqa: E402

import omnisus as sus  # noqa: E402
from omnisus.sources.datasus_ftp import fetch, inventory  # noqa: E402
from omnisus.sources.datasus_ftp.datasets import resolve  # noqa: E402
from omnisus.sources.datasus_ftp.inventory import FtpEntry, Listing, sources_for  # noqa: E402

warnings.filterwarnings("ignore", message=".*harmonised categories left out.*")
pl.Config.set_tbl_rows(40)
pl.Config.set_tbl_width_chars(140)

UF, ANO = u.UF, u.ANO
LAKE, RESULTADOS = u.LAKE_ESPELHO, u.RESULTADOS
LAKE.mkdir(parents=True, exist_ok=True)
RESULTADOS.mkdir(parents=True, exist_ok=True)
SO_FTP = u.CASO != "rr"  # só o servidor oficial; o espelho só serviu ao lake "rr"
ESPELHO = "https://datasus-ftp-mirror.nyc3.cdn.digitaloceanspaces.com"
INDISPONIVEL = (inventory.FtpUnavailable, fetch.FtpUnavailable)

# --- 1. Bases e escopos (iguais à célula de download do linkage.py) ----------
NACIONAIS, POR_UF = u.NACIONAIS, u.POR_UF
PEDIDOS = [(b, ANO) for b in POR_UF + NACIONAIS] + [("sih_aih_reduzida", ANO + 1)]

# SHA-256 de referência: tests/fixtures/FIXTURES.md (arquivos completos do servidor oficial)
FIXTURES = (REPO / "tests" / "fixtures" / "FIXTURES.md").read_text(encoding="utf-8")
SHA_REF = {
    nome: re.search(rf"/{nome} \| [^|]+ \| ([0-9a-f]{{64}}) \|", FIXTURES).group(1)
    for nome in ("DORR2022.dbc", "DNRR2022.dbc")
}


# --- 2. Listar: FTP, ou o espelho se o FTP estiver fora -----------------------
def listar_espelho(diretorio: str, prefixo: str) -> Listing:
    """Listagem S3 do espelho, convertida em FtpEntry com o caminho do FTP."""
    pasta = diretorio.removeprefix("/dissemin/publicos/").rstrip("/") + "/"
    entradas, token = [], None
    while True:
        q = {"list-type": "2", "prefix": pasta + prefixo}
        if token:
            q["continuation-token"] = token
        with urllib.request.urlopen(f"{ESPELHO}/?{urllib.parse.urlencode(q)}", timeout=60) as r:
            raiz = ET.fromstring(r.read())
        ns = {"s3": raiz.tag.split("}")[0].strip("{")}
        for c in raiz.findall("s3:Contents", ns):
            nome = c.find("s3:Key", ns).text.removeprefix(pasta)
            if "/" in nome:
                continue  # subpasta: não é deste diretório
            entradas.append(
                FtpEntry(
                    name=nome,
                    path=f"{diretorio.rstrip('/')}/{nome}",
                    parent=diretorio.rstrip("/"),
                    is_dir=False,
                    size_bytes=int(c.find("s3:Size", ns).text),
                    modified=datetime.fromisoformat(
                        c.find("s3:LastModified", ns).text.replace("Z", "")
                    ),
                )
            )
        token = raiz.findtext("s3:NextContinuationToken", namespaces=ns)
        if not token:
            return Listing(entries=tuple(entradas), skipped=0, path=diretorio)


def fontes(base: str, ano: int):
    """Escopos da UF (ou do Brasil) no ano, e de onde veio a listagem."""
    d = resolve(base)
    try:
        todas, origem = inventory.list_sources(d), "ftp"
    except INDISPONIVEL as erro:
        if SO_FTP:
            sys.exit(f"PARE: FTP oficial fora do ar ao listar {base}: {erro}")
        todas = sources_for(
            d, {rel: listar_espelho(dir_, d.prefix) for rel, dir_ in d.directories().items()}
        )
        origem = "espelho"
    uf = None if base in NACIONAIS else UF
    escolhidas = {
        e: s
        for e, s in todas.items()
        if e.ano == ano and e.uf == uf and (base != "cnes_estabelecimentos" or e.mes == 12)
    }
    return escolhidas, origem


# --- 3. Baixar: FTP, ou o espelho se o FTP estiver fora ----------------------
# Só com o FTP oficial: cada arquivo baixado fica em disco (na pasta do lake), para que
# rodar de novo não baixe outra vez os meses que já vieram (o FTP oficial recusou parte das
# conexões de dados em 2026-12-22). Vale o arquivo com o tamanho da listagem do servidor.
BAIXADOS = LAKE / "_baixados_do_ftp"


def baixar(entrada: FtpEntry) -> tuple[bytes, str]:
    guardado = BAIXADOS / entrada.name
    if SO_FTP and guardado.exists() and guardado.stat().st_size == entrada.size_bytes:
        return guardado.read_bytes(), "ftp"
    try:
        # 8 tentativas: o FTP oficial recusa parte das conexões de dados (2026-12-22)
        raw = asyncio.run(fetch.fetch_dbc_bytes(entrada, timeout_seconds=30, max_retries=8))
        if SO_FTP:
            BAIXADOS.mkdir(exist_ok=True)
            guardado.with_suffix(".parcial").write_bytes(raw)
            guardado.with_suffix(".parcial").replace(guardado)
        return raw, "ftp"
    except INDISPONIVEL as erro:
        if SO_FTP:
            sys.exit(f"PARE: FTP oficial fora do ar ao baixar {entrada.path}: {erro}")
        url = f"{ESPELHO}/{entrada.path.removeprefix('/dissemin/publicos/')}"
        with urllib.request.urlopen(url, timeout=300) as r:
            return r.read(), "espelho"


# --- 4. Carregar no lake pelo caminho dos testes -----------------------------
def carregar(base: str, ano: int, payloads: dict, release: str) -> pl.DataFrame:
    meses = sorted({e.mes for e in payloads if e.mes is not None})
    with pytest.MonkeyPatch.context() as patch:
        fake_datasus.block_ftp_listing(patch)
        fake_datasus.serve(patch, base, payloads, release=release)
        return sus.load(
            base,
            years=[ano],
            ufs=None if base in NACIONAIS else [UF],
            months=meses or None,
            target=f"ducklake:{LAKE}/lake.ducklake",
        )


# --- 5. Origem de cada arquivo -------------------------------------------------
# O lake guarda o SHA-256 de cada arquivo, mas não a origem (até os do espelho ficam
# com URI ftp://). A origem vem do CSV anterior ou, na 1ª vez, do log de 2026-11-29:
# arquivo com "datasus_ftp.fetched" no log veio do FTP; os demais, do espelho.
CSV = RESULTADOS / "02_origem_dos_dados.csv"
LOG_ANTERIOR = RESULTADOS / "02_execucao_2026-11-29.log"


def origens_anteriores() -> dict[str, str]:
    if CSV.exists():
        anterior = pl.read_csv(CSV).filter(pl.col("caminho_ftp").is_not_null())
        return dict(zip(anterior["caminho_ftp"], anterior["origem"], strict=True))
    if not LOG_ANTERIOR.exists():
        return {}
    texto = LOG_ANTERIOR.read_text(encoding="utf-8", errors="replace")
    pelo_ftp = set(re.findall(r"datasus_ftp\.fetched .*?path=(\S+)", texto))
    return {"ftp": pelo_ftp}  # marcador: os ausentes daqui são "espelho"


def no_lake() -> list[dict]:
    if not (LAKE / "lake-catalog.sqlite").exists():  # 1ª execução
        return []
    with sus.LakeReader(f"ducklake:{LAKE}/lake.ducklake") as lake:
        return [p for p in lake.publications() if p["active"]]


def menor_apac() -> str:
    """A APAC com menos bytes publicados na UF no ano (pela listagem do servidor)."""
    tamanhos = {}
    for base in u.APAC:
        escopos, _ = fontes(base, ANO)
        if escopos:
            tamanhos[base] = sum(e.size_bytes for f in escopos.values() for e in f.files)
    print(
        "APAC publicadas (bytes):", dict(sorted(tamanhos.items(), key=lambda x: x[1])), flush=True
    )
    return min(tamanhos, key=tamanhos.get)


if u.MINIMO:  # só as bases dos 4 pares, a RAAS psicossocial e a menor APAC (utils_linkage.MINIMO)
    apac_no_lake = sorted({p["dataset"] for p in no_lake()} & set(u.APAC))  # rodada anterior
    apac = apac_no_lake[0] if apac_no_lake else menor_apac()
    PEDIDOS = [(b, a) for b, a in PEDIDOS if b in u.BASES_MINIMAS or b == apac]
    print(
        f"Modo mínimo: {len(PEDIDOS)} pedidos ({', '.join(u.BASES_MINIMAS)}, {apac})", flush=True
    )

ORIGEM = origens_anteriores()  # caminho_ftp → ftp/espelho
ja_no_lake = {(p["dataset"], p["scope"].ano) for p in no_lake()}
vazias = {}  # rótulo → motivo

# --- 6. Rodar só o que falta (o que já está no lake não é baixado de novo) ------
for base, ano in PEDIDOS:
    rotulo = base if ano == ANO else f"{base} ({ano})"
    if (base, ano) in ja_no_lake:
        continue
    print(f"\n→ {rotulo}", flush=True)
    try:
        escopos, origem_lista = fontes(base, ano)
        if not escopos:
            vazias[rotulo] = f"não publicada no servidor (listagem: {origem_lista})"
            continue
        payloads = {}
        for escopo, fonte in escopos.items():
            partes = []
            for entrada in fonte.files:
                raw, origem = baixar(entrada)
                ORIGEM[entrada.path] = origem
                partes.append(raw)
                if (
                    entrada.name in SHA_REF
                    and hashlib.sha256(raw).hexdigest() != SHA_REF[entrada.name]
                ):
                    sys.exit(
                        f"PARE: SHA-256 de {entrada.name} ({origem}) não bate com FIXTURES.md"
                    )
            payloads[escopo] = partes
        releases = {f.release for f in escopos.values()}
        carregar(base, ano, payloads, "final" if "final" in releases else "prelim")
    except Exception as erro:  # uma base com problema não derruba as outras
        vazias[rotulo] = f"erro: {type(erro).__name__}: {erro}"[:200]

# --- 7. Tabela por arquivo (todas as bases, inclusive as já carregadas) -------
pelo_ftp = ORIGEM.pop("ftp", None)  # só existe quando a origem veio do log
por_arquivo = []
for p in sorted(no_lake(), key=lambda p: (p["dataset"], p["scope"].ano, p["scope"].mes or 0)):
    base = (
        p["dataset"]
        if (p["dataset"], p["scope"].ano) != ("sih_aih_reduzida", ANO + 1)
        else f"sih_aih_reduzida ({ANO + 1})"
    )
    if (p["dataset"], p["scope"].ano) not in PEDIDOS:
        continue
    for fonte in p["sources"]:
        caminho = fonte["source_uri"].removeprefix("ftp://ftp.datasus.gov.br")
        if SO_FTP:
            origem = "ftp"
        elif caminho in ORIGEM:
            origem = ORIGEM[caminho]
        elif pelo_ftp is not None:
            origem = "ftp" if caminho in pelo_ftp else "espelho"
        else:
            origem = "?"
        nome = caminho.rsplit("/", 1)[-1]
        por_arquivo.append(
            {
                "base": base,
                "arquivo": nome,
                "caminho_ftp": caminho,
                "origem": origem,
                "sha256": fonte["source_sha256"],
                "sha_confere": ("sim" if fonte["source_sha256"] == SHA_REF[nome] else "NÃO")
                if nome in SHA_REF
                else "sem referência",
                # linhas são por escopo; com arquivo em partes, ficam na 1ª parte
                "linhas": p["rows"] if fonte["ordinal"] == 0 else None,
                "motivo_se_vazia": None,
            }
        )
for rotulo, motivo in vazias.items():
    por_arquivo.append(
        {
            "base": rotulo,
            "arquivo": None,
            "caminho_ftp": None,
            "origem": None,
            "sha256": None,
            "sha_confere": None,
            "linhas": 0,
            "motivo_se_vazia": motivo,
        }
    )

tabela = pl.DataFrame(por_arquivo, infer_schema_length=None)
tabela.write_csv(CSV)

ordem = {(b if a == ANO else f"{b} ({a})"): i for i, (b, a) in enumerate(PEDIDOS)}
resumo = (
    tabela.group_by("base")
    .agg(
        pl.col("arquivo").count().alias("arquivos"),
        (pl.col("origem") == "ftp").sum().alias("FTP"),
        (pl.col("origem") == "espelho").sum().alias("espelho"),
        pl.col("sha_confere").drop_nulls().first().alias("SHA confere"),
        pl.col("linhas").sum().alias("linhas"),
        pl.col("motivo_se_vazia").first().alias("motivo se vazia"),
    )
    .sort(pl.col("base").replace_strict(ordem, default=99, return_dtype=pl.Int32))
)
print(f"\nOrigem dos dados ({UF} {ANO}) — por base; por arquivo em {CSV}")
print(resumo)
if (tabela["origem"] == "espelho").any():
    print("\n⚠️ Parte dos dados veio do espelho, não do servidor oficial: este lake NÃO é citável.")
if any(motivo.startswith("erro") for motivo in vazias.values()):
    sys.exit("PARE: base com erro (ver acima); rodar de novo só baixa o que falta")
