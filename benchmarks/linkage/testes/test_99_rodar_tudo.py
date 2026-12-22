"""99 sem rodar o benchmark: o esperado.csv tem fonte em toda linha, a checagem classifica
certo, e uma etapa que quebra gera a checagem e não para o 99."""

import polars as pl
import utils_linkage as u

from conftest import etapa


def test_99_esperado_tem_fonte_em_toda_linha():
    esperado = u.ler_csv_texto(u.ESPERADO)
    quatro = esperado.filter(pl.col("metodo") != "padrao_ouro")
    assert set(quatro["par"]) == set(u.PARES)
    assert set(esperado["metodo"]) == {
        "original",
        "cascata",
        "splink",
        "pos_processado",
        "padrao_ouro",
    }
    assert (esperado["fonte"] != "").all()
    sem_valor = esperado.filter(pl.col("valor_esperado") == "")
    assert (sem_valor["fonte"] == "sem referência").all()
    com_valor = esperado.filter(pl.col("valor_esperado") != "")
    assert (com_valor["fonte"] != "sem referência").all()


def test_99_checar_classifica():
    esperado = pl.DataFrame(
        {
            "par": ["P", "P", "P", "P"],
            "metodo": ["m"] * 4,
            "passo": ["total"] * 4,
            "metrica": ["pares", "pct_acaso", "veredito", "concordancia"],
            "valor_esperado": ["10", "1.9", "viável", ""],
            "tolerancia": ["0", "0.05", "", ""],
            "fonte": ["x", "x", "x", "sem referência"],
        }
    )
    obtido = pl.DataFrame(
        {
            "par": ["P", "P", "P", "P", "P"],
            "metodo": ["m"] * 5,
            "passo": ["total"] * 5,
            "metrica": ["pares", "pct_acaso", "veredito", "concordancia", "aviso"],
            "valor": ["11", "1.94", "viável", "90.0", "texto"],
        }
    )
    checagem = u.checar(obtido, esperado, ["m"])
    por_metrica = dict(zip(checagem["metrica"], checagem["veredito"], strict=True))
    assert por_metrica == {
        "pares": "DIVERGE",
        "pct_acaso": "COERENTE",
        "veredito": "COERENTE",
        "concordancia": "SEM REFERÊNCIA",
        "aviso": "SEM REFERÊNCIA",
    }


def test_99_etapa_que_quebra_grava_checagem(tmp_path):
    script = tmp_path / "quebra.py"
    script.write_text("raise SystemExit(3)\n", encoding="utf-8")
    esperado = u.ler_csv_texto(u.ESPERADO)
    rodar_etapa = etapa("99_rodar_tudo.py").rodar_etapa
    linha = rodar_etapa("04", script, "teste", ["cascata"], tmp_path, esperado)
    assert "ERRO (código 3)" in linha
    texto = (tmp_path / "checagem_04.md").read_text(encoding="utf-8")
    assert "não obtido" in texto and "DIVERGE" in texto
