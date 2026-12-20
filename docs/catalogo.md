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
      <div class="section-head">
        <h2>1. Escolha as bases</h2>
        <div class="basket-actions">
          <button id="add-base" type="button">+ Adicionar base</button>
          <button id="remove-base" type="button" hidden>Remover base</button>
        </div>
      </div>
      <div id="basket" role="tablist" aria-label="Bases na consulta"></div>
      <input type="search" id="search-base" placeholder="Buscar por tema, sigla ou nome" aria-label="Buscar base">
      <select id="base" aria-label="Base"></select>
      <div id="about">
        <p id="description"></p>
        <div class="meta-line">
          <span id="period" class="note"></span>
          <a id="source-link" hidden>Perfil da base ↗</a>
        </div>
      </div>
      <div id="filters"></div>
      <details id="extra-filters" open>
        <summary>Filtros por coluna <span id="filter-count"></span></summary>
        <p class="note">Filtra valores exatos antes de selecionar colunas. O download do escopo continua inteiro e fica salvo no lake.</p>
        <div class="filter-controls">
          <select id="filter-column" aria-label="Coluna para filtrar"></select>
          <input type="text" id="filter-value" placeholder="Valor exato (ou a, b)" aria-label="Valor do filtro">
          <button id="apply-filter" type="button">Adicionar filtro</button>
        </div>
        <div id="code-picker" hidden>
          <div class="code-picker-head">
            <span class="note">Códigos do dicionário (clique para marcar):</span>
            <input type="search" id="search-codes" placeholder="Filtrar códigos" aria-label="Filtrar códigos do dicionário" hidden>
          </div>
          <div id="code-choices" class="chips"></div>
        </div>
        <div id="active-filters"></div>
      </details>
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
        <span id="estimate-label">Download estimado</span>
        <strong id="estimate"></strong>
        <div id="matches"></div>
        <ul id="breakdown" hidden></ul>
      </div>
      <p id="hint" class="note"></p>
      <div id="actions">
        <button id="copy" type="button">Copiar código</button>
        <a id="colab" target="_blank" rel="noopener">Abrir no Colab ↗</a>
        <button id="save" type="button">Baixar .py</button>
      </div>
      <pre id="query" tabindex="0"></pre>
      <div id="feedback" role="status" aria-live="polite"></div>
      <p class="note">No Colab, rode a instalação e cole a consulta na segunda célula de código. O botão tenta copiar o código ao abrir o notebook.</p>
      <p class="note">No computador, instale com <code id="install"></code>. A consulta salva os arquivos no lake local. Guarde o código e a citação impressa com o resultado.</p>
    </section>
  </div>
</div>

## Como interpretar a estimativa

Os filtros combinam os anos, meses e UFs marcados em cada base da consulta. Nas
bases do FTP, a estimativa soma os arquivos compactados listados na data acima,
incluindo todas as partes de um mês. Quando você adiciona várias bases, o painel
soma os downloads e detalha cada base separadamente. O servidor pode republicar
ou retirar arquivos. Ao executar, a consulta confere o inventário e importa os
escopos disponíveis. A transferência real depende também do que já está no lake.
O espaço em disco e a memória podem ser maiores.

O [SI-PNI](sources/sipni_cobertura_residencia.md) fornece um arquivo único
(4,9 MiB) com todos os anos e UFs: por isso o download não muda com os filtros,
e o destaque mostra quantos registros do arquivo correspondem à seleção. A taxa
é uma proporção. As demais bases nacionais usam um arquivo para o Brasil, sem
filtro de UF na importação.

Os **filtros por coluna** (`filters=...`) comparam texto exato (preservando zeros
à esquerda) e aceitam múltiplos valores por campo. Colunas com códigos no
dicionário oferecem seleção rápida com rótulos oficiais.

O inventário foi registrado em `evidence/catalogo.json.gz` por
`scripts/catalog_inventory.py`, com SHA-256 das listagens e do Parquet do SI-PNI.
Confira também [Bases e argumentos](datasets.md) e o [dicionário](dicionario/index.md).
