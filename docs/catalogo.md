---
hide:
  - toc
  - navigation
---

# Catálogo de dados

<div id="catalog">
  <div id="catalog-status" role="status" aria-live="polite">Carregando o inventário do DATASUS…</div>
  <noscript>Ative o JavaScript para gerar a consulta ou consulte <a href="../datasets/">Bases e argumentos</a>.</noscript>
  <div id="picker" hidden>
    <div id="builder">
      <section class="cat-card" aria-labelledby="h-bases">
        <div class="section-head">
          <h2 id="h-bases">1. Bases na consulta</h2>
          <button id="toggle-browser" type="button" aria-expanded="true" aria-controls="browser-panel">Recolher lista</button>
        </div>
        <div id="basket" aria-label="Bases na consulta"></div>
        <div id="browser-panel">
          <div id="category-tabs" class="cat-pills" role="group" aria-label="Filtrar por sistema"></div>
          <div class="search-row">
            <input type="search" id="search-base" placeholder="Buscar por tema, sigla ou nome (não altera sua seleção)" aria-label="Buscar base no catálogo">
            <span id="browser-count" class="note" aria-live="polite"></span>
          </div>
          <div id="dataset-list" role="list" aria-label="Bases disponíveis"></div>
        </div>
      </section>

      <section id="active-panel" class="cat-card" aria-labelledby="active-title">
        <div class="section-head">
          <div class="active-heading">
            <h2 id="active-title">2. Escopo e filtros</h2>
            <code id="active-key"></code>
          </div>
          <button id="remove-base" type="button" hidden>Remover base</button>
        </div>
        <div id="about">
          <p id="description"></p>
          <div class="meta-line">
            <div id="meta-badges" class="badges"></div>
            <a id="source-link" hidden>Perfil da base ↗</a>
          </div>
        </div>

        <div id="filters"></div>
        <details id="missing-scopes" class="cat-details cat-warn-details" hidden>
          <summary id="missing-summary"></summary>
          <p id="missing-list" class="note"></p>
        </details>

        <details id="extra-filters" class="cat-details" open>
          <summary>Filtros por coluna <span id="filter-count"></span></summary>
          <div class="details-body">
            <p class="note">Filtra valores antes de selecionar colunas. Espaços extras do DBF são ignorados; zeros à esquerda e maiúsculas/minúsculas são preservados. O download do escopo continua inteiro e fica salvo no lake.</p>
            <div class="filter-controls">
              <select id="filter-column" aria-label="Coluna para filtrar"></select>
              <input type="text" id="filter-value" placeholder="Valor exato (ou a, b)" aria-label="Valor do filtro">
              <button id="apply-filter" type="button">Adicionar</button>
            </div>
            <p id="filter-hint" class="note" hidden></p>
            <div id="code-picker" hidden>
              <div class="code-picker-head">
                <span class="note">Códigos do dicionário (clique para marcar):</span>
                <input type="search" id="search-codes" placeholder="Filtrar códigos" aria-label="Filtrar códigos do dicionário" hidden>
              </div>
              <div id="code-choices" class="chips"></div>
            </div>
            <div id="active-filters"></div>
          </div>
        </details>

        <details id="dictionary" class="cat-details">
          <summary>Variáveis <span id="selected"></span></summary>
          <div class="details-body">
            <p class="note">Sem seleção, o resultado inclui todas as colunas. Escolher variáveis reduz a tabela retornada; colunas do dicionário ausentes no DBF de um ano retornam como nulas. O download continua inteiro.</p>
            <div class="fields-toolbar">
              <input type="search" id="search-fields" placeholder="Buscar código ou descrição" aria-label="Buscar variável">
              <button id="reset-fields" type="button">Limpar seleção</button>
            </div>
            <div id="fields"></div>
          </div>
        </details>
      </section>
    </div>

    <section id="result" class="cat-card" aria-labelledby="h-query">
      <h2 id="h-query">3. Sua consulta</h2>
      <div id="volume" aria-live="polite">
        <span id="estimate-label">Download estimado</span>
        <strong id="estimate"></strong>
        <div id="matches"></div>
        <ul id="breakdown" hidden></ul>
      </div>
      <div id="volume-warning" class="cat-alert" role="note" hidden></div>
      <p id="hint" class="note"></p>
      <label class="option-toggle">
        <input type="checkbox" id="include-labels">
        <span>Decodificar rótulos do dicionário (<code>sus.label</code>)</span>
      </label>
      <div id="actions">
        <button id="copy" type="button">Copiar código</button>
        <a id="colab" target="_blank" rel="noopener">Abrir no Colab ↗</a>
        <button id="save" type="button">Baixar .py</button>
        <button id="share" type="button">Copiar link</button>
      </div>
      <pre id="query" tabindex="0" aria-label="Código Python gerado"></pre>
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

Os **filtros por coluna** (`filters=...`) comparam texto exato ignorando espaços
extras que arquivos DBF adicionam aos códigos, preservando zeros à esquerda e
maiúsculas/minúsculas. Colunas com códigos no dicionário oferecem seleção rápida
com rótulos oficiais.

O inventário foi registrado em `evidence/catalogo.json.gz` por
`scripts/catalog_inventory.py`, com SHA-256 das listagens e do Parquet do SI-PNI.
Confira também [Bases e argumentos](datasets.md) e o [dicionário](dicionario/index.md).
