# Manutenção e atualização

## Fluxo de trabalho

1. **Identificar o produto.** Registrar categoria, subtipo, tabela física,
   período, situação preliminar/final e arquivo amostrado. Confirmar o dataset
   correspondente; não associar SIA/PA ao YAML de SIA/BI só pela categoria.
2. **Localizar a referência oficial.** Priorizar leiaute/dicionário do órgão
   produtor para a edição do produto. Tabelas auxiliares oficiais sustentam
   domínios. Material secundário serve como pista e deve ser identificado como
   tal, sem receber a autoridade de uma fonte primária.
3. **Congelar a evidência.** Registrar URL, órgão, título, edição, tamanho,
   SHA-256 e data da obtenção. Arquivos podem ficar em cache fora do Git;
   preservar uma cópia recuperável na infraestrutura do projeto quando existir
   um arquivo institucional autorizado. Uma URL com hash detecta alteração,
   mas não garante que a versão antiga continuará disponível.
4. **Extrair afirmações.** Preencher descrição, domínio, formato e relações com
   página/seção. OCR ou busca de nomes gera candidatos para revisão, não
   confirmação semântica.
5. **Fazer a segunda checagem.** Comparar a extração com o documento renderizado
   e conferir o vínculo com o leiaute/período do arquivo real. Registrar cada
   método e sua evidência. Comparar outra referência oficial aplicável quando
   disponível; uma inconsistência não deve ser resolvida por suposição.
6. **Revisar valores e estrutura.** Comparar nomes, tipos e valores observados
   com a definição, guardando o arquivo/hash/recorte. Frequências observadas
   não completam um domínio documental nem provam vigência histórica.
   Onde nenhum documento dá o **formato** de um campo de data, a leitura do arquivo
   pode fixá-lo, nunca como verificado: o campo declara `type: date` e `x-format`; a
   claim `/field/format` usa `method: fixture-measure`, `status: unreviewed` e
   `reviewer: null`; a issue `formato-sem-documento` fica aberta; e `observations`
   guarda o arquivo do servidor (URL e SHA-256), o recorte e o resultado em `observed`
   (padrão, preenchidos, válidos, menor e maior data, quantos o outro padrão também
   lê). Um campo que nenhuma fixture preenche continua `string`, com a issue
   `formato-sem-valor`. O teste `tests/unit/transforms/test_x_format_fixtures.py`
   confere cada `x-format` contra as fixtures e cada observação contra o
   `FIXTURES.md`.
7. **Validar e publicar uma edição.** Validar contratos, referências, hashes,
   intervalos e cobertura; gerar docs/JSON; revisar o diff. Distribuir os
   metadados com a lib somente após passar pelos critérios abaixo.

“Double check” tem dois resultados independentes: **transcrição conferida** e
**aplicabilidade conferida**. No exemplo SIM, o primeiro foi realizado e o
segundo está pendente para os dados de 2023. Uma revisão por outra pessoa pode
ser registrada com identidade própria; não inventar essa etapa quando não houve.

## Quando atualizar

Rever o produto quando surgir documento com hash novo, campo novo/removido,
tipo incompatível, código fora do domínio ou divergência relatada por usuário.
Antes de cada publicação da lib, gerar o relatório de pendências e conferir as
fontes dos produtos alterados. Como política inicial, revisar trimestralmente o
índice de fontes de produtos ativos; o responsável pode ajustar a cadência por
produto. Nenhuma automação periódica foi instalada por estes documentos.

Uma consulta que encontra os mesmos bytes atualiza `last_checked_on` da fonte,
não a data de revisão de cada afirmação. Novo hash cria **nova revisão** da
fonte e abre a revisão dos campos dependentes. Conservar o histórico anterior.

## Critérios de validação para a integração

| Verificação | Resultado esperado |
| --- | --- |
| Contrato | JSON/YAML válido e versão suportada |
| Referências | IDs únicos; todos os IDs de fontes/domínios resolvidos |
| Evidência | Afirmação verificada com fonte oficial, localizador, responsável, método e data |
| Mudança editorial | Hash do valor checado coincide com o valor publicado |
| Identidade | Campo pertence ao produto e à edição corretos |
| Vigência | Sem ambiguidades silenciosas para o mesmo recorte |
| Domínio | Códigos string únicos, sem perda de zeros; desconhecidos preservados |
| Observação | Arquivo e hash identificados; diferenças explicitadas |
| Cobertura | Denominador por tabela/edição; campo ausente não desaparece do relatório |
| Compatibilidade | Decodificadores existentes e ingestão não mudam por edição bibliográfica |
| Distribuição | JSON, Arrow/Parquet e recursos no wheel conferidos |

Separar cobertura de descoberta, de descrição verificada, de códigos verificados
e de aplicabilidade confirmada. Não somar menções textuais com campos validados.
A contagem de ocorrências considera cada tabela; campos homônimos em tabelas
diferentes não são deduplicados globalmente.

## Falhas e conflitos

Quando não houver documentação, manter o campo com significado desconhecido e
registrar onde se procurou e a data. “Não encontrado” não significa “não existe”.
Em conflito, registrar as duas referências, as afirmações concorrentes e o
recorte afetado; impedir interpretação automática nova até resolução. Não
substituir o valor bruto por um palpite ou descartar códigos desconhecidos.

## Versão do dicionário

Toda mudança no conteúdo de um dicionário — inclusive a saída de `gerar_decode_cnv.py`,
`gerar_sinan.py`, `gerar_subconjuntos_sim.py`, `gerar_colunas_lib.py` e `validar_fonte.py --accept` — exige
trocar a `x-version` do dicionário por uma maior e rodar
`uv run python scripts/metadados/travar_versoes.py`, que registra o SHA-256 do conteúdo
da nova versão em `src/omnisus/data/dicionarios/versoes.json`. O teste
`tests/unit/scripts/test_travar_versoes.py` falha enquanto isso não é feito. O script
para se o conteúdo mudou sem trocar a `x-version`, se a nova versão é menor que uma já
travada ou se a `x-version` volta a uma versão anterior.

`versoes.json` só cresce. Um conflito nele quer dizer que duas mudanças reivindicaram a
mesma versão do mesmo dicionário: resolve-se trocando de novo a `x-version` e rodando o
script, nunca editando ou apagando entradas à mão. O script não percebe uma entrada
apagada e regerada; por isso, na revisão, recusar todo diff que remove ou altera uma
linha de `versoes.json`.

## Colunas que o import acrescenta

`ano`, `uf`, `mes`, `_source_ano` e `_source_release` não são campos do DBF: o import as
grava a partir do nome e do diretório do arquivo. `library_columns(dataset)`
(`src/omnisus/sources/datasus_ftp/library_columns.py`) diz quais cada linha do registro
recebe e com que tipo; o runner a usa, o staging tira os tipos do mesmo módulo, e
`uv run python scripts/metadados/gerar_colunas_lib.py` as declara em cada dicionário com
`x-metadata.derivation` (`kind: source_partition` ou `publication`). Um campo com essa
`derivation` é da biblioteca; os testes que comparam o inventário do dicionário com o DBF
só contam os outros (`is_library_field`). Uma coluna que o DBF também publica, como o
`ANO` C(4) e o `MES` C(2) do ER, guarda `physical_name` e `physical_type` e declara o tipo
que o lake grava. Mudou a regra ou o tipo: rode o script, troque a `x-version` de cada
dicionário que mudou e rode `travar_versoes.py`; `gerar_colunas_lib.py --check` falha
enquanto o texto dos dicionários diverge.

## Regenerar os rótulos

Para os rótulos gerados de CNV do TabWin (`method: cnv-parse`), regenerar com:

```bash
uv run --locked python scripts/metadados/gerar_decode_cnv.py
```

Um campo ligado a um DBF relacionado (TabWin.pdf p. 88) também entra em `campos`,
com o membro `.dbf`, e é escrito com `method: dbf-parse`. `largura` (por dataset, por
campo) guarda só os códigos com esse número de caracteres: `MOTERRO.dbf` tem uma série de 4
caracteres com texto em CP850, que o gerador recusaria pelo byte C1, e os arquivos ER só
publicam a de 6.

Um arquivo publicado byte a byte em mais de um pacote (ou duas vezes no mesmo) fica
empacotado uma vez só. Os outros membros de `membros` não têm arquivo e dizem
`"mesmo_que": "<chave do membro empacotado>"`; cada um guarda sua `fonte`, seu `membro` e
seu `sha256`, e o gerador lê os bytes do membro nomeado e confere o hash contra o
`sha256` próprio. O membro nomeado não pode ter `mesmo_que`.

`def` é sempre uma lista de DEF. Quando vários pacotes publicam os mesmos vínculos, a
lista tem um DEF por pacote, o primeiro sendo o que já servia de base (é o caso de
`sih_aih_reduzida_1992_1997` e `sih_aih_reduzida_1998_2007`, cada um com os três `RD.DEF` das eras); um campo ligado a DBF aceita
um DEF só, porque a coluna de descrição é lida de um DEF. Para cada DEF da lista o
gerador procura o membro na mesma posição relativa à pasta do DEF, exige o mesmo
`sha256` do membro de `campos`, confere que aquele DEF liga o campo a ele na posição 1
e escreve uma evidência por pacote, na ordem da lista; `checked_at` é a data de coleta
mais recente entre essas fontes.

`fora_do_pacote` (no topo de `vinculos.json`) lista, com o motivo, o membro que o pacote
de um DEF da lista não publica, embora o DEF o ligue ao campo. O `RD.DEF` do
`TAB_SIH_200308-200712.zip` liga `COBRANCA` a `COBRDETS.CNV`, que esse pacote não traz
(`evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv`): o mapa de `cobranca` cita só
os outros dois pacotes (#306). O gerador recusa a entrada que `membros` também lista e a
que nenhum vínculo alcança; um membro que falta sem estar na lista continua recusado.

Um campo de `campos` pode nomear uma lista de dois ou mais CNV, quando o DEF liga o campo
a tabelas de larguras diferentes. O `RD.DEF` da era liga `ESPEC` a `ESPECIAL1D.CNV` (um
caractere, de 1998-01 a 1999-12) e a `ESPECIAL.CNV` (dois, de 2000-01 em diante), e
`CAR_INT` a `CARINT1D.CNV` e `CARINT.CNV`: o mapa de `sih_aih_reduzida_1998_2007` é a
união dos dois, e a claim cita as linhas de cada um. O gerador recusa tabelas com chave em
comum, porque uma chave teria dois rótulos (#306).

`def_do_campo` (por dataset, por campo) nomeia o DEF que liga um campo quando os DEF do
dataset não o ligam pelo nome que os arquivos publicam. O `APAC_Dados_Comuns.DEF` liga
`AP_NATJUR` a `NATJURC.CNV`; o DEF de cada APAC escreve `AP_NAT_JUR`, nome que nenhum
arquivo lido tem, ou não tem linha para o campo
(`evidence/2026-11-19-apac-ap-natjur/README.md`). A evidência do campo é a linha do DEF
nomeado, e o gerador recusa um DEF que não ligue o campo ao membro na posição 1.

Rodar de novo não muda nada quando os vínculos e os membros empacotados não
mudaram; em revisão, usar `--check`, que falha se algum dicionário mudaria. Um
arquivo TabWin republicado entra no registro com um novo id e novos membros —
não sobrescreve o registro existente. `vinculos.json`
(`sources/cnv/vinculos.json`) é o único lugar
onde o CNV de um campo é escolhido; o gerador não decide isso sozinho.

O gerador só escreve campo sem claim `/field/codes`; o mapa anterior que discorda
fica no issue `cnv-difere-do-mapa-anterior`. Uma claim de códigos já existente nunca
é descartada: se o método não é `cnv-parse` (por exemplo, rótulos lidos de uma página),
o gerador para e nomeia dataset, campo, método e evidência; se é `cnv-parse` e o CNV
dá o mesmo mapa, só `evidence` e `checked_at` podem mudar: o gerador é dono dos dois e
reescreve uma edição à mão (as outras chaves da claim ficam), então `--check` falha
nela. Essa reescrita muda o conteúdo do dicionário e por isso pede subir a `x-version`
e rodar `scripts/metadados/travar_versoes.py` (o teste da trava cobra); se o mapa
difere, ele para e lista os códigos que mudaram.
Nos dois casos de parada, a mudança é revista e escrita à mão.
Um `conflicting` de `cnv-parse` cujo mapa anterior não tinha fonte também se resolve à
mão: a claim passa a `verified_in_source` e o issue `cnv-difere-do-mapa-anterior` passa a
`resolved`, guardando o texto do mapa anterior.

Um código que uma norma inclui na tabela e o CNV não lista não entra pelo gerador. O campo
sai de `campos` e ganha um motivo em `sem_cnv`; o mapa passa a ser mantido à mão, com
todas as linhas do CNV e mais esse código, e a claim `/field/codes` usa
`method: cnv-read`, com uma evidência por fonte e uma nota que diz qual código vem de
qual. É o caso de `espec` no RD e no RJ do SIH: o `17` vem da Portaria SAES/MS nº 245/2020
(issue #254, decisão 4). Como `gerar_decode_cnv.py --check` deixa de conferir o campo,
`tests/unit/transforms/test_sih_rd_fields.py` compara o mapa com o `LEITOS.CNV` empacotado.

O mesmo vale para um código que o CNV lista com um rótulo e dois documentos registrados
escrevem com outro: o mapa guarda as linhas do CNV e troca só o rótulo desse código. É o
caso de `locnasc` no SINASC: `LOCOCOR.CNV` junta o `5` aos ignorados
(`Ignorado 0,5,6,7,8,9`), e o manual de preenchimento da DN (p. 23) e o SINASC - Estrutura
(p. 1) escrevem aldeia indígena (pull request #246, decisão 1 do mantenedor).
`tests/unit/test_codes_claims.py` compara o mapa com o `LOCOCOR.CNV` empacotado.
Também é o caso de `am_gestant` em `sia_apac_medicamentos`: `GESTANTE.CNV` escreve o `N`
como "Nao - (O paciente é gestante)", que contradiz o código; o Informe Técnico SIASUS
2019-07 (p. 7) dá "N = Não", e a fixture `sia_am_rr_2024_01_mini.dbc` traz `N` em 841
pacientes do sexo masculino. Aqui há um documento, não dois, porque o próprio CNV se
contradiz; o mesmo teste compara o mapa com o `GESTANTE.CNV` empacotado.

Os campos de `sim_obitos_infantis`, `sim_obitos_maternos` e `sim_obitos_externos` são os
de `sim_obitos` (os registros são do DO), menos a `derivation` de `idade`: sem
`x-analytics`, os subconjuntos não criam as colunas harmonizadas. Depois de mudar `sim_obitos.yaml`,
regenerar com `uv run --locked python scripts/metadados/gerar_subconjuntos_sim.py`; o teste
`tests/unit/scripts/test_gerar_subconjuntos_sim.py` falha enquanto não se regenera.

Para os campos comuns da Notificação Individual do SINAN (`method: page-read`),
escritos uma vez em `scripts/metadados/sinan_bloco_comum.yaml`, regenerar com:

```bash
uv run --locked python scripts/metadados/gerar_sinan.py
```

Rodar de novo não muda nada quando o bloco comum não mudou; em revisão, usar
`--check`, que falha se algum dicionário SINAN mudaria. Um código só entra em
`x-decode` depois de entrar na lista `codigos` de uma entrada de `fontes`, com a
página do dicionário oficial que o cita ou o CNV empacotado de `TAB_SINANNET` que o
lista; o gerador para se a união dos `codigos` de todas as fontes de um campo não for
exatamente o conjunto de chaves de `x-decode`, ou se um código citado por uma fonte
com `membro` não estiver naquele CNV. Um campo do bloco nunca é também um campo de
`campos` em `sources/cnv/vinculos.json`: cada campo SINAN tem exatamente uma fonte de
decodificação, a página ou o CNV, nunca as duas.

Numa entrada de `agravo.<dataset>`, o campo substitui, só naquele dicionário, a entrada
de `comum` de mesmo nome (é o caso de `sinan_tuberculose.doenca_tra`). Os dois geradores
têm campos disjuntos e podem rodar em qualquer ordem, mas mover um campo de um para o
outro é barrado nos dois sentidos. Do bloco comum para o CNV: se o campo sair do bloco (ou
de `agravo.<dataset>`) e entrar em `campos` de `vinculos.json` sem apagar a claim
`/field/codes` antiga à mão, os dois geradores param —
`gerar_decode_cnv.regenerate` recusa uma claim cujo `method` não é `cnv-parse` ("review
it by hand before the CNV map may replace it"), e `gerar_sinan.generate` recusa uma
claim `page-read` sem entrada no bloco. Do CNV para o bloco comum, também: `gerar_sinan.
generate` recusa escrever um campo do bloco cuja claim atual tem `method: cnv-parse`
("review it by hand before the block may replace it"). Nos dois sentidos, quem move o
campo apaga a claim antiga à mão e confere o campo regenerado.

## Linhas X do DEF

O TabWin.pdf (`tabwin-bb98cff14765`, p. 87) lista as funções de linha de um DEF (A, R, S,
L, C, Q, D, T, I e G) e diz que uma linha iniciada por caractere sem função definida é
tratada como comentário; `X` não está na lista, em maiúscula nem em minúscula (#210). O
repositório lê uma linha `X` ou `x` que nomeia um CNV como lê as linhas que ligam um campo
a uma tabela (p. 88): `parse_def` aceita na coluna 1 qualquer letra menos A, I, G e R e
guarda a letra como escrita, e a claim `/field/codes` cita a linha com ela.

Nenhum documento registrado define a linha `X`. O que sustenta a leitura é uma medida, não
um documento (`evidence/2026-12-06-def-linha-x/`):

- Os 39 DEF de `sources/cnv/` têm 2.243 linhas que começam com `X` e 78 com `x`. Dos 424
  campos que `vinculos.json` liga, 343 vêm de uma linha `X` (339) ou `x` (4): os 21 do
  SINASC, 73 dos 75 do CNES, 121 dos 167 do SIA, 55 dos 86 do SIH, os 70 do SIM e 3
  dos 5 do SINAN.
- Nas 43 fixtures DBC de `tests/unit/transforms/test_decode_coverage.py`, os campos
  ligados por linha `X` ou `x` têm 982.487 valores não brancos; 4.893 não são chave do
  mapa, `etnia` `X389`, `fonte_orc` `00`, `gestor_cod` `00000` e os `gestor_cod` de três
  caracteres de 2006 e 2007, cada um com issue aberto. A medida vale só para essas
  fixtures.
- Nos 186 arquivos DO de #184 (`evidence/2026-11-18-sim-valores-do/`), os 30 campos de
  `sim_obitos` ligados por linha `X` ou `x` têm 28.630.246 valores não brancos; 18.368
  (0,06%) não são chave do mapa, todos listados em `tests/unit/test_sim_valores_medidos.py`.

Isso mostra que os valores publicados caem nas chaves do CNV que a linha nomeia. Não se
sabe o que o TabWin faz com uma linha `X`, nem se algum documento do DATASUS a define;
fora do SIM, os arquivos do servidor não foram medidos. O mapa do CNV fica. A ressalva
está aqui e no issue `def-liga-por-linha-x` de `seriescfal` e `seriescmae` em
`sim_obitos`, que a estende a todo campo ligado por linha `X`; não se repete em cada claim.
Um documento que defina a linha entra no registro de fontes e muda este texto.
`tests/unit/test_def_linha_x.py` confere as tabelas da pasta contra os DEF, os dicionários
e as fixtures.
