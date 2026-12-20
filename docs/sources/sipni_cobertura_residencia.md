# SI-PNI · cobertura vacinal por residência (`sipni_cobertura_residencia`)

## Em uma frase

Doses, denominador e taxa de cobertura por ano, município e imunobiológico, lidos do
arquivo único `Cobertura_Residencia.parquet` que o DATASUS publica em
`Dados_Abertos/SIPNIBD`.

## O que um registro representa

- Uma linha é um imunobiológico em um município em um ano: a chave
  (`co_ano`, `co_uf`, `co_municipio`, `nu_imuno`) não se repete nas 1.088.479 linhas do
  arquivo de 2026-08-04 (`evidence/2026-12-19-sipni-cobertura-residencia.md`, "Chave e
  anos").
- O arquivo é agregado e não tem coluna que identifique pessoa (mesmo registro,
  "Colunas").
- `qt_dose` e `nu_populacao` são inteiros, e `nu_taxa_cobertura` é o quociente dos dois
  com duas casas (mesmo registro, "NU_TAXA_COBERTURA").
- `nu_imuno` é o nome do imunobiológico em texto. O arquivo não traz código (mesmo
  registro, "Colunas" e "NU_IMUNO").
- Os nomes das colunas ficam em minúsculas no lake; os valores ficam como publicados
  (`src/omnisus/sources/sipni/__init__.py`, `read_cobertura`).

## Datas e geografia

- `co_ano` é texto de quatro dígitos, de 2015 a 2026 (registro, "Colunas").
- `co_uf` é a sigla da UF, não o código numérico; os dois primeiros dígitos de
  `co_municipio` são o código da UF da sigla (registro, "Chave e anos").
- `co_municipio` tem 6 dígitos. São 5.570 códigos por ano de 2015 a 2022 e 5.571 de 2023
  em diante: `510183` só tem linhas a partir de 2023 (registro, "Chave e anos").
- `dt_carga` é o texto `01/07/2026` em todas as linhas (registro, "Colunas").
- O servidor data o arquivo de 2026-08-04 08:56
  (`tests/fixtures/listings/dados_abertos_sipnibd.txt.gz`).

## Cobertura e modalidade

Não há arquivos por UF nem por ano: o servidor publica um arquivo só, com todos os anos
([Bases e argumentos](../datasets.md#outras-fontes)). O importador o divide por `co_ano`
e grava uma publicação nacional por ano, todas com o SHA-256 do arquivo inteiro e todas
na mesma transação (`src/omnisus/sources/sipni/__init__.py`,
`import_cobertura_residencia`). Não se escolhe ano na importação: filtre por `co_ano` na
consulta.

O diretório lista também `Doses_Residencia.parquet`, que o omnisus ainda não importa
(issue #344, fase 2).

## Armadilhas

- **A taxa é proporção, não percentual.** `0.62` é 62%. Multiplique por 100 para ler em
  percentual (registro, "NU_TAXA_COBERTURA").
- **A taxa publicada tem duas casas decimais.** `815 / 1304 = 0,625` está como `0.62`. Em 917
  linhas o valor é um centésimo acima da truncagem do quociente exato. Arredondar na
  quarta casa e depois truncar na segunda reproduz todas as taxas com denominador
  positivo. Para mais casas, refaça `qt_dose / nu_populacao` (mesma seção).
- **A taxa passa de 1 em 321.307 linhas**, quase um terço do arquivo. O máximo é `130.50`:
  261 doses de BCG para um denominador de 2 (município `150475`, 2017) (mesma seção).
- **Denominador zero vira taxa zero.** Em 5.628 linhas `nu_populacao` é 0 e a taxa é
  `0.00`, mesmo com doses aplicadas; 5.523 delas são `Meningo C` de 2015. Um `0.00` não
  quer dizer que ninguém foi vacinado: confira `nu_populacao` (mesma seção).
- **`nu_populacao` muda com o imunobiológico.** Em 27.136 pares de município e ano há
  mais de um valor. Não use a coluna como a população do município (mesma seção).
- **Não tire a média das taxas para somar municípios.** Refaça
  `sum(qt_dose) / sum(nu_populacao)` no nível que você quer.
- **O nome do imunobiológico muda entre anos.** `Hepatite B (< 30 dias)` vai de 2015 a
  2022, `Hepatite B (< 30 Dias)` aparece só em 2023 e `Hepatite B (<= 30 dias)` de 2024
  em diante. Em 2024 entram `Poliomielite`, `Pneumocócica Conjugada` e `Meningocócica
  Conjugada`, e `Polio Injetável (VIP)` e `Meningo C` param em 2023. O omnisus não une
  nenhum nome a outro (registro, "NU_IMUNO").
- **O arquivo é republicado inteiro.** No Python, o padrão `skip_same` recusa um arquivo
  alterado. Na CLI, o padrão `append` pode duplicar linhas em uma nova importação.
  Para substituir os anos presentes no arquivo, use `policy="replace"` no Python ou
  `--policy replace` na CLI. Se um ano sumir do arquivo, a publicação anterior dele
  permanece no lake (`src/omnisus/lake/publication.py`, `publish_scope`).

### Em aberto

- Qual nome de 2024 continua qual nome de 2023: o arquivo não traz código, e nenhum
  documento registrado faz a correspondência. Por isso não há categoria harmonizada
  (ADR 0003).
- A definição oficial do numerador, do denominador e do arredondamento: nenhum documento
  do Ministério da Saúde foi lido. O que esta página diz é medida do arquivo.
- O formato de `dt_carga` (`01/07/2026` pode ser 1º de julho ou 7 de janeiro): o arquivo
  tem um valor só e não decide.

## Como usar

```python
import omnisus as sus

alvo = "ducklake:./data/raw/omnisus.ducklake"  # o padrão de Lake.local() e load()
relatorio = sus.import_sipni_cobertura_residencia(target=alvo)
with sus.LakeReader(alvo) as leitor:
    print(leitor.connect().sql("""
        SELECT co_ano, nu_imuno,
               sum(qt_dose) AS doses, sum(nu_populacao) AS denominador,
               round(100.0 * sum(qt_dose) / nullif(sum(nu_populacao), 0), 1) AS cobertura_pct
        FROM lake.sipni_cobertura_residencia
        WHERE co_uf = 'RR' AND co_ano = '2025'
        GROUP BY ALL ORDER BY nu_imuno
    """).pl())
    print(sus.cite(leitor, dataset="sipni_cobertura_residencia").text)
```

Importar de novo o mesmo arquivo dá `skipped`/`unchanged` em cada ano. Esta base ainda
não tem notebook.

## Fontes

- `Cobertura_Residencia.parquet`, DATASUS, Dados Abertos, SIPNIBD:
  <ftp://ftp.datasus.gov.br/dissemin/publicos/Dados_Abertos/SIPNIBD/Cobertura_Residencia.parquet>
  — baixado em 2026-12-19; 5.090.134 bytes, datado de 2026-08-04 08:56 no servidor;
  SHA-256 `f7750915609282f08713c48ea1d6c73eefad2ab5fd9d0e902ffdf641c5c5fd58`. As medidas
  estão em
  [`evidence/2026-12-19-sipni-cobertura-residencia.md`](https://github.com/raphaelfh/omnisus/blob/main/evidence/2026-12-19-sipni-cobertura-residencia.md),
  e o trecho usado nos testes, em `tests/fixtures/FIXTURES.md`.
