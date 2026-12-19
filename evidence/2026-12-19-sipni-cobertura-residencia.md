# Cobertura_Residencia.parquet do SI-PNI: o que o arquivo inteiro contém. 2026-12-19

O dicionário `src/omnisus/data/dicionarios/sipni_cobertura_residencia.yaml` e a página
`docs/sources/sipni_cobertura_residencia.md` citam contagens do arquivo inteiro, que o
trecho de teste (855 linhas) não mostra. Este registro guarda o que foi lido e como
(issue #344).

## O arquivo

Baixado por FTP anônimo de
`ftp://ftp.datasus.gov.br/dissemin/publicos/Dados_Abertos/SIPNIBD/Cobertura_Residencia.parquet`
em 2026-12-19.

| Item | Valor |
| --- | --- |
| Linha do `LIST` | `08-04-26  08:56AM              5090134 Cobertura_Residencia.parquet` |
| Tamanho | 5.090.134 bytes |
| SHA-256 | `f7750915609282f08713c48ea1d6c73eefad2ab5fd9d0e902ffdf641c5c5fd58` |
| Linhas (rodapé Parquet) | 1.088.479, em 11 row groups |
| `created_by` do rodapé | `12.2386.17.parquet-cpp-arrow version 18.1.0` |

O SHA-256 é o de `tests/fixtures/FIXTURES.md` para
`sipni/Cobertura_Residencia_excerpt.parquet`. O diretório lista só mais um arquivo,
`Doses_Residencia.parquet` (1.171.749.532 bytes, `08-04-26 09:13AM`), que não foi lido
aqui (`tests/fixtures/listings/dados_abertos_sipnibd.txt.gz`).

## Colunas

Do esquema Parquet, todas opcionais:

| Coluna | Tipo | Nulos | Mínimo | Máximo |
| --- | --- | ---: | --- | --- |
| `CO_ANO` | string | 0 | `2015` | `2026` |
| `CO_UF` | string | 0 | `AC` | `TO` |
| `CO_MUNICIPIO` | string | 0 | `110001` | `530010` |
| `NU_IMUNO` | string | 0 | `BCG` | `dTpa Adulto` |
| `QT_DOSE` | int32 | 0 | 0 | 192.464 |
| `NU_POPULACAO` | int32 | 0 | 0 | 175.842 |
| `NU_TAXA_COBERTURA` | decimal(18, 2) | 0 | 0.00 | 130.50 |
| `DT_CARGA` | string | 0 | `01/07/2026` | `01/07/2026` |

Nenhuma coluna identifica pessoa. Nenhum texto é vazio nem tem espaço nas pontas;
`CO_ANO` tem sempre quatro dígitos e `CO_MUNICIPIO` sempre seis.

## Chave e anos

`(CO_ANO, CO_UF, CO_MUNICIPIO, NU_IMUNO)` tem 1.088.479 combinações distintas: é única.

| `CO_ANO` | Linhas | Municípios | Valores de `NU_IMUNO` |
| --- | ---: | ---: | ---: |
| 2015 | 77.643 | 5.570 | 14 |
| 2016 | 77.201 | 5.570 | 14 |
| 2017 | 71.748 | 5.570 | 13 |
| 2018 | 72.031 | 5.570 | 13 |
| 2019 | 72.027 | 5.570 | 13 |
| 2020 | 77.687 | 5.570 | 14 |
| 2021 | 77.583 | 5.570 | 14 |
| 2022 | 77.896 | 5.570 | 14 |
| 2023 | 105.835 | 5.571 | 19 |
| 2024 | 122.562 | 5.571 | 22 |
| 2025 | 116.991 | 5.571 | 21 |
| 2026 | 139.275 | 5.571 | 25 |

São 27 valores de `CO_UF` e 5.571 de `CO_MUNICIPIO`. `510183` tem 5 linhas em 2023, 22
em 2024, 21 em 2025 e 25 em 2026, e nenhuma antes.

`CO_UF` é a sigla. Cada sigla aparece com um só par de primeiros dígitos de
`CO_MUNICIPIO`, e o par é o código da UF em `omnisus.sources._base.UF_CODES` (RO 11, AC
12, AM 13, RR 14, PA 15, AP 16, TO 17, MA 21, PI 22, CE 23, RN 24, PB 25, PE 26, AL 27,
SE 28, BA 29, MG 31, ES 32, RJ 33, SP 35, PR 41, SC 42, RS 43, MS 50, MT 51, GO 52,
DF 53).

## NU_IMUNO

Os 36 valores, com o primeiro e o último ano e o número de linhas:

| `NU_IMUNO` | De | Até | Linhas |
| --- | --- | --- | ---: |
| `BCG` | 2015 | 2026 | 66.775 |
| `DTP` | 2023 | 2023 | 5.571 |
| `DTP (1° Reforço)` | 2023 | 2026 | 22.283 |
| `DTP (2° Reforço)` | 2024 | 2026 | 16.713 |
| `dTpa Adulto` | 2023 | 2023 | 5.570 |
| `Febre Amarela` | 2015 | 2026 | 64.355 |
| `Febre Amarela (Reforço)` | 2024 | 2026 | 16.713 |
| `Hepatite A Infantil` | 2015 | 2026 | 66.827 |
| `Hepatite B` | 2023 | 2023 | 5.571 |
| `Hepatite B (< 30 dias)` | 2015 | 2022 | 44.362 |
| `Hepatite B (< 30 Dias)` | 2023 | 2023 | 5.570 |
| `Hepatite B (<= 1 dia)` | 2024 | 2026 | 16.713 |
| `Hepatite B (<= 2 dias)` | 2024 | 2026 | 16.713 |
| `Hepatite B (<= 30 dias)` | 2024 | 2026 | 16.713 |
| `Meningo C` | 2015 | 2023 | 16.446 |
| `Meningo C (1° Reforço)` | 2023 | 2023 | 5.570 |
| `Meningocócica Conjugada` | 2024 | 2026 | 16.713 |
| `Meningocócica Conjugada (1° Reforço)` | 2015 | 2026 | 61.247 |
| `Penta (DTP/HepB/Hib)` | 2015 | 2026 | 66.839 |
| `Pneumo 10` | 2015 | 2026 | 55.697 |
| `Pneumo 10 (1° Reforço)` | 2015 | 2026 | 55.643 |
| `Pneumo 20` | 2026 | 2026 | 5.571 |
| `Pneumo 20 (1° Reforço)` | 2026 | 2026 | 5.571 |
| `Pneumocócica Conjugada` | 2024 | 2026 | 16.713 |
| `Pneumocócica Conjugada (1° Reforço)` | 2024 | 2026 | 16.713 |
| `Polio Injetável (VIP)` | 2015 | 2023 | 50.128 |
| `Polio Injetável (VIP) (Reforço)` | 2015 | 2022 | 44.526 |
| `Polio Oral Bivalente` | 2023 | 2023 | 5.570 |
| `Poliomielite` | 2024 | 2026 | 16.713 |
| `Poliomielite (1° Reforço)` | 2024 | 2026 | 16.713 |
| `Poliomielite (2° Reforço)` | 2024 | 2024 | 5.571 |
| `Rotavírus` | 2015 | 2026 | 66.839 |
| `Tríplice Viral - 1° Dose` | 2015 | 2026 | 66.836 |
| `Tríplice Viral - 2° Dose` | 2015 | 2026 | 66.716 |
| `Varicela` | 2020 | 2026 | 38.982 |
| `Varicela - 2° dose` | 2024 | 2026 | 16.713 |

"De" e "Até" são o menor e o maior `CO_ANO` do valor, não a prova de que ele está em
todos os anos entre os dois. Este registro não diz qual nome de 2024 continua qual nome
de 2023: o arquivo não traz código de imunobiológico, e nenhum documento registrado faz
essa correspondência.

## NU_TAXA_COBERTURA

Medido com aritmética inteira (`HUGEINT` do DuckDB), sem ponto flutuante.

| Medida | Linhas |
| --- | ---: |
| `NU_POPULACAO > 0` | 1.082.851 |
| ... em que a taxa é `floor(100 * QT_DOSE / NU_POPULACAO) / 100` (truncagem do quociente exato) | 1.081.934 |
| ... em que a taxa é o quociente arredondado na 4ª casa e depois truncado na 2ª | 1.082.851 |
| ... em que a taxa é o quociente arredondado na 2ª casa | 576.906 |
| `NU_POPULACAO = 0` | 5.628 |
| ... com taxa `0.00` | 5.628 |
| `NU_TAXA_COBERTURA > 1` | 321.307 |

A taxa é uma proporção truncada: `815 / 1304 = 0,625` está como `0.62` (2023, SP,
`351350`, `dTpa Adulto`). Nas 917 linhas que a truncagem do quociente exato não explica
(1.082.851 − 1.081.934), o quociente fica a menos de 0,00005 do centésimo seguinte e o
arquivo traz esse centésimo: `3255 / 6643 = 0,48999...` está como `0.49` (2023, RO,
`110020`, `Tríplice Viral - 2° Dose`). Há de 58 a 103 dessas linhas em cada ano.

As três maiores taxas são do município `150475` em 2017, com denominador 2: `BCG` 261
doses (`130.50`), `Penta (DTP/HepB/Hib)` 250 (`125.00`) e `Pneumo 10` 241 (`120.50`).

As linhas com denominador 0 têm de 0 a 36.719 doses: 5.536 em 2015 (5.523 delas `Meningo
C`), 24 em 2023, 22 em 2024, 21 em 2025 e 25 em 2026.

`NU_POPULACAO` não é um valor por município e ano: 27.136 pares `(CO_ANO, CO_MUNICIPIO)`
têm mais de um valor. Em 2024, `140010` tem 6.904 em 18 linhas e 8.195 em 4 (`DTP (2°
Reforço)`, `Febre Amarela (Reforço)`, `Poliomielite (2° Reforço)`, `Varicela - 2° dose`).

## O que não foi lido

- `Doses_Residencia.parquet`, a fase 2 da issue #344.
- Os arquivos `.def` do TabNetBD que a issue #344 cita. Nada neste repositório afirma o
  que eles contêm.
- Nenhum documento do Ministério da Saúde que defina o numerador, o denominador ou a
  regra de arredondamento. O que está acima é medida do arquivo, não a definição oficial.
