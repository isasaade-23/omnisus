# Linhas `X` dos DEF do TabWin: contagem e valores (#210)

O TabWin.pdf (`tabwin-bb98cff14765`, p. 87) lista as funções de linha de um DEF (A, R,
S, L, C, Q, D, T, I e G) e diz que uma linha iniciada por caractere sem função definida é
tratada como comentário; `X` não está na lista, em maiúscula nem em minúscula (issue #210
e issue `def-liga-por-linha-x` de `seriescfal` em `sim_obitos`). O PDF não está no
repositório: este registro não lê o manual, só os arquivos abaixo. Ele mede quanto dos
vínculos campo → CNV do repositório vem de uma linha `X` ou `x` e se os valores dos
arquivos são chaves do mapa que esse vínculo dá. Não diz o que a linha `X` significa.

## O que foi lido

Só arquivos do repositório, em 2026-12-06 e de novo em 2026-12-10 (#318, que troca o DEF e
os CNV do `sim_obitos_cid9` pelos do pacote do CID-9), com `medir.py`
(`uv run --locked python evidence/2026-12-06-def-linha-x/medir.py`):

- os 39 DEF de `sources/cnv/` (12 do CNES, 13 do SIA, 7 do SIH, 2 do SIM, 4 do SINAN, 1 do
  SINASC), cada um conferido contra o SHA-256 que `sources/cnv/vinculos.json` registra
  para o membro; `linhas.csv` repete o SHA-256 em cada linha;
- `sources/cnv/vinculos.json`, com as funções de `scripts/metadados/gerar_decode_cnv.py`
  (`defs_for` e `evidence_for`), que acham a linha do DEF citada na claim `/field/codes`;
- as 44 fixtures DBC cujas lacunas `tests/unit/transforms/test_decode_coverage.py` fixa
  em `REMAINING` (mais a do ER, que o mesmo arquivo lê para `co_erro`), cada uma com o
  SHA-256 dos bytes commitados em `fixtures.csv` e a proveniência em
  `tests/fixtures/FIXTURES.md`;
- `evidence/2026-11-18-sim-valores-do/valores.csv`, a contagem de #184 em 186 arquivos DO
  do servidor (SHA-256 de cada um em `arquivos.csv` daquela pasta).

## Tabelas

- `linhas.csv`: por DEF, quantas linhas começam com cada caractere (`""` é linha vazia).
- `vinculos.csv`: os 474 vínculos de `vinculos.json` (432 campos de dataset; os dois RD de
  1992 a 2007 citam três DEF por campo, menos `cobranca`, cujo COBRDETS.CNV só dois pacotes
  publicam, e `espec` e `car_int` de 1998-2007 citam dois CNV, #306), com o DEF e o caractere inicial da linha citada.
- `fixtures.csv`: por fixture e campo ligado por linha `X` ou `x`, registros com valor não
  branco (`preenchidos`), registros em branco (`brancos`) e registros não brancos cujo
  valor não é chave do `x-decode` do campo (`fora_do_mapa`, com os valores em
  `valores_fora`). As chaves que faltam vêm de `decode_coverage`, que compara o texto exato.
  O `x-decode` de um campo de `vinculos.json` é o mapa do CNV: `gerar_decode_cnv.py --check`
  falha se diferir. DOEXT, DOINF e DOMAT usam os vínculos de `sim_obitos`.
- `sim_valores_do.csv`: a mesma conta para os 30 campos de `sim_obitos` ligados por linha
  `X` ou `x`, sobre os registros de `valores.csv` de #184.

## Resultado

**Linhas.** Os 39 DEF têm 2.243 linhas que começam com `X` e 78 com `x`:

| Sistema | DEF | Linhas `X` | Linhas `x` | Campos ligados | Por linha `X` | Por linha `x` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CNES | 12 | 479 | 0 | 75 | 73 | 0 |
| SIA | 13 | 995 | 10 | 175 | 126 | 0 |
| SIH | 7 | 319 | 0 | 86 | 55 | 0 |
| SIM | 2 | 235 | 16 | 70 | 67 | 3 |
| SINAN | 4 | 166 | 52 | 5 | 2 | 1 |
| SINASC | 1 | 49 | 0 | 21 | 21 | 0 |
| Total | 39 | 2.243 | 78 | 432 | 344 | 4 |

Dos 432 campos ligados, 348 (344 por `X`, 4 por `x`) vêm de uma linha que o manual não
define; os outros 84 vêm de linhas `L` (41), `T` (20), `C` (17), `D` (5) e `S` (1). Nos
dois RD de 1992 a 2007, as três linhas de cada campo (uma por DEF) começam com a mesma
letra. No `Obito_1996_CID10.def`, os 30
vínculos de `sim_obitos` são 28 linhas `X` e 2 `x` (`seriescfal`, `seriescmae`); os 18 de
`sim_obitos_fetais`, 17 e 1. No `OBITO.DEF` do pacote do CID-9, os 22 de `sim_obitos_cid9`
são todos linhas `X`. Os DEF também têm linhas que começam com `H`, `V`, `U`, `l`,
`?`, `*`, `:`, `_` e espaço; nenhum vínculo vem delas.

**Fixtures.** Nas 44 fixtures, os campos ligados por linha `X` ou `x` têm 982.490 valores
não brancos; 977.597 são chaves do mapa e 4.893 não são, todos já com issue aberto:
`etnia` `X389` (2 registros de `sih_rd_rr_2025_01_excerpt`, issue
`etnia-x389-x401-sem-fonte`), `fonte_orc` `00` (30 de `sih_rd_rr_2025_03_excerpt`, issue
`fonte_orc-00-sem-fonte`), `gestor_cod` `00000` (3.365 em três fixtures do RD, issue
`gestor_cod-00000-sem-rotulo`, ligado em 2026-12-10) e `gestor_cod` `000`, `001` e `002`
(1.496 de `sih_rd_rr_2007_12_mini`, issue `gestor_cod-tres-caracteres-sem-rotulo`, #306).
343 dos 348 campos têm valor não branco em alguma fixture
(`cirurgia` e `exame` de `sim_obitos` só nos excertos de DOEXT, DOINF e DOMAT); `infehosp`
do RD e do RJ só tem branco. Uma chave pode vir de um intervalo do CNV
(`0-9`, `00-99`), que rotula todo código da largura; `RANGE_ONLY` em
`test_decode_coverage.py` lista os valores das fixtures rotulados só assim.

**SIM, #184.** Nos 186 arquivos DO, os 30 campos têm 28.630.246 valores não brancos; 18.368
(0,06%) não são chave do mapa, todos entre os valores que
`tests/unit/test_sim_valores_medidos.py` lista (`0`, `8`, `A` e outros).

## O que fica de fora

As fixtures são arquivos pequenos ou excertos, cada um de uma UF (a maioria RR) ou do
Brasil e de um mês ou ano; a medida vale só para elas. Os arquivos do servidor só foram medidos no SIM (#184). Esta contagem mostra que os
valores publicados caem nas chaves do CNV que a linha `X` nomeia; não mostra o que o
TabWin faz com a linha, nem que um documento a define. Nenhum documento do DATASUS que
defina a linha `X` foi encontrado; a busca no servidor não foi feita aqui.
