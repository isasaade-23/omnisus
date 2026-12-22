"""99_1 · Roda a melhoria do determinístico em um ou mais casos: 02 → 03 → 04 → 10 → 10_1 → 11.

Caso = uma UF e um lake (utils_linkage.CASO): rr_oficial ou a sigla da UF em minúsculas (ac, ms,
sp...), só com o FTP oficial. Cada caso usa as suas pastas: ~/omnisus_dados/<caso>,
~/omnisus_dados/benchmark/<caso> e resultados/<caso>. Num caso, para na primeira etapa com erro
e passa ao caso seguinte. O 02 tenta até 30 vezes, com 1 min de pausa (o FTP oficial às vezes recusa
a conexão de dados; rodar de novo só baixa o que falta).

Vigia de memória: se a memória livre do computador ficar abaixo de 1 GB, encerra a etapa que ele
mesmo iniciou (e só ela), e o caso conta como erro.

Rodar (venv do benchmark, terminal separado); as etapas são opcionais:
    python -I -B -X utf8 99_1_rodar_uf.py ac
    python -I -B -X utf8 99_1_rodar_uf.py ac 10 10_1 11
    python -I -B -X utf8 99_1_rodar_uf.py ro,am,pa
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import psutil

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))
from utils_linkage import CODIGOS_IBGE  # noqa: E402

ETAPAS = {
    "02": "02_dados_espelho_https.py",
    "03": "03_linkage_original.py",
    "04": "04_cascata_todas_bases.py",
    "10": "10_melhoria_sinasc_sih.py",
    "10_1": "10_1_estabelecimentos_sem_aih.py",
    "11": "11_melhoria_domat_sih.py",
}
CASOS = {"rr_oficial", *(uf.lower() for uf in CODIGOS_IBGE)} - {
    "rr"
}  # o rr do espelho roda pelo 99
MEMORIA_MINIMA = 1024**3  # 1 GB livre
TENTATIVAS_02, PAUSA_02 = 30, 60


def rodar_com_vigia(comando: list[str], log, env: dict) -> int:
    """Roda o comando; se a memória livre cair abaixo de 1 GB, encerra ele e os filhos dele."""
    processo = subprocess.Popen(comando, stdout=log, stderr=subprocess.STDOUT, env=env)
    while processo.poll() is None:
        if psutil.virtual_memory().available < MEMORIA_MINIMA:
            for filho in psutil.Process(processo.pid).children(recursive=True):
                filho.kill()
            processo.kill()
            processo.wait()
            log.write("\nVIGIA: memória livre abaixo de 1 GB; etapa encerrada.\n")
            return -9
        time.sleep(2)
    return processo.returncode


def rodar_caso(caso: str, so: list[str]) -> str:
    """As etapas de um caso; devolve "ok" ou a etapa e o motivo da parada."""
    resultados = Path(os.environ.get("OMNISUS_RESULTADOS", PASTA.parent / "resultados" / caso))
    resultados.mkdir(parents=True, exist_ok=True)
    for etapa in so or ETAPAS:
        for tentativa in range(1, (TENTATIVAS_02 if etapa == "02" else 1) + 1):
            log = resultados / f"{etapa}_execucao_{date.today().isoformat()}.log"
            inicio = time.time()
            with log.open("a" if tentativa > 1 else "w", encoding="utf-8") as arquivo:
                comando = [sys.executable, "-I", "-B", "-X", "utf8", str(PASTA / ETAPAS[etapa])]
                codigo = rodar_com_vigia(comando, arquivo, {**os.environ, "OMNISUS_CASO": caso})
            situacao = (
                "ok"
                if codigo == 0
                else ("MEMÓRIA (vigia)" if codigo == -9 else f"ERRO (código {codigo})")
            )
            print(
                f"{caso} {etapa}: {situacao} em {time.time() - inicio:.0f} s (tentativa {tentativa}); {log}",
                flush=True,
            )
            if codigo == 0 or codigo == -9:
                break
            if etapa == "02" and tentativa < TENTATIVAS_02:
                time.sleep(PAUSA_02)
        if codigo:
            return f"{etapa}: {situacao}"
    return "ok"


def main(casos: list[str], so: list[str]) -> None:
    fora = [c for c in casos if c not in CASOS]
    if fora:
        sys.exit(f"caso desconhecido: {fora}; use um de {sorted(CASOS)}")
    situacoes = {caso: rodar_caso(caso, so) for caso in casos}
    print("\nResumo:", *(f"{c}: {s}" for c, s in situacoes.items()), sep="\n")
    if any(s != "ok" for s in situacoes.values()):
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("uso: 99_1_rodar_uf.py <caso[,caso...]> [etapas]")
    main(sys.argv[1].split(","), sys.argv[2:])
