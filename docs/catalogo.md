---
hide:
  - toc
  - navigation
---

# Catálogo de dados

<div id="catalog">
  <div id="catalog-status" role="status">Carregando o inventário do DATASUS…</div>
  <noscript>Ative o JavaScript para gerar a consulta ou consulte Bases e argumentos.</noscript>
  <div id="picker" hidden>
    <section>
      <h2>1. Escolha a base</h2>
      <input type="search" id="search-base" placeholder="Buscar por tema, sigla ou nome" aria-label="Buscar base">
      <select id="base" aria-label="Base"></select>
      <div id="period" class="note"></div>
      <div id="filters"></div>
      <details id="dictionary">
        <summary>2. Variáveis <span id="selected"></span></summary>
        <p class="note">Sem seleção, o resultado inclui todas as colunas. Escolher variáveis reduz a tabela retornada. O download continua inteiro.</p>
        <input type="search" id="search-fields" placeholder="Buscar código ou descrição" aria-label="Buscar variável">
        <button id="reset-fields" type="button">Limpar seleção</button>
        <div id="fields"></div>
      </details>
    </section>
    <section id="result">
      <h2>3. Sua consulta</h2>
      <div id="volume" aria-live="polite">
        <span>Download estimado</span>
        <strong id="estimate"></strong>
        <div id="matches"></div>
      </div>
      <p id="hint" class="note"></p>
      <div id="actions">
        <button id="copy" type="button">Copiar código</button>
        <a id="colab" target="_blank" rel="noopener">Abrir no Colab ↗</a>
        <button id="save" type="button">Baixar .py</button>
      </div>
      <pre id="query" tabindex="0"></pre>
      <div id="feedback" role="status"></div>
      <p class="note">No Colab, rode a instalação e cole a consulta na segunda célula de código. O botão tenta copiar o código ao abrir o notebook.</p>
      <p class="note">No computador, instale com <code id="install"></code>. A consulta salva os arquivos no lake local. Guarde o código e a citação impressa com o resultado.</p>
    </section>
  </div>
</div>

## Como interpretar a estimativa

Os filtros combinam os anos, meses e UFs marcados. A estimativa soma os arquivos
compactados listados na data acima, incluindo todas as partes de um mês.
O servidor pode republicar ou retirar arquivos. Ao executar, a consulta confere
o inventário e importa os escopos disponíveis. A transferência real depende
também do que já está no lake. O espaço em disco e a memória podem ser maiores.

O [SI-PNI](sources/sipni_cobertura_residencia.md) fornece um arquivo para todos
os anos. O filtro por UF seleciona registros após a importação. A taxa é uma
proporção. As demais bases nacionais usam um arquivo para o Brasil, sem filtro
de UF na importação.

O inventário foi registrado em `evidence/catalogo.json.gz` por
`scripts/catalog_inventory.py`, com SHA-256 das listagens e do Parquet do SI-PNI.
Confira também [Bases e argumentos](datasets.md) e o [dicionário](dicionario/index.md).
