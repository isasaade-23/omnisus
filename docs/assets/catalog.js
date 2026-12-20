// MkDocs Material reuses the window between page visits.
document$.subscribe(async () => {
  const root = document.querySelector("#catalog")
  if (!root || root.dataset.ready) return
  root.dataset.ready = "true"
  const get = id => root.querySelector("#" + id)
  const normalize = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
  const base = get("base")
  const directory = new URL("./", location.href)
  const status = get("catalog-status")
  const number = n => n.toLocaleString("pt-BR")
  const months = "Jan Fev Mar Abr Mai Jun Jul Ago Set Out Nov Dez".split(" ")
  const cache = new Map()
  let index
  let items = []
  let activeIndex = 0
  let request = 0
  let lastEstimateKey = ""
  let copyTimer = 0
  let saveTimer = 0

  async function load(name) {
    if (cache.has(name)) return cache.get(name)
    const response = await fetch(new URL(name + ".json", directory))
    if (!response.ok) throw Error(response.status)
    const json = await response.json()
    cache.set(name, json)
    return json
  }

  function size(bytes) {
    const unit = Math.min(3, Math.floor(Math.log2(Math.max(1, bytes)) / 10))
    return number(Math.round(bytes * 10 / (1024 ** unit)) / 10) + " " + ["B", "KiB", "MiB", "GiB"][unit]
  }

  function checkbox(container, value, label, checked, onChange) {
    const row = document.createElement("label")
    const input = document.createElement("input")
    input.type = "checkbox"
    input.value = value
    input.checked = checked
    if (onChange) input.onchange = onChange
    const span = document.createElement("span")
    span.textContent = label
    row.append(input, span)
    container.append(row)
  }

  function defaultState(dataset, data) {
    const preferred = data.rows.find(([y, , u]) => y === 2024 && u === "SP") ||
      data.rows.find(([y]) => y === 2024) || data.rows[0]
    const hasMonths = data.rows.some(r => r[1] !== 0)
    const hasUfs = data.rows.some(r => r[2] !== "")
    return {
      dataset,
      years: [preferred[0]],
      months: hasMonths ? [preferred[1]] : [0],
      ufs: hasUfs ? [preferred[2]] : [""],
      fields: [],
      filters: {},
    }
  }

  function statsFor(item) {
    const data = cache.get(item.dataset)
    if (!data) return null
    const requested = item.years.length * item.months.length * item.ufs.length
    const rows = data.rows.filter(([y, m, u]) =>
      item.years.includes(y) && item.months.includes(m) && item.ufs.includes(u))
    const sum = rows.reduce((n, row) => n + row[3], 0)
    const totalRows = data.bytes ? data.rows.reduce((n, row) => n + row[3], 0) : 0
    return {
      item,
      data,
      requested,
      rows,
      sum,
      totalRows,
      missing: requested - rows.length,
      valid: rows.length > 0,
      isSingleFile: !!data.bytes,
    }
  }

  function activeItem() {
    return items[activeIndex]
  }

  function activeData() {
    const item = activeItem()
    return item ? cache.get(item.dataset) : null
  }

  function flashButton(button, originalText, doneText, timerKind) {
    button.textContent = doneText
    button.classList.add("copied")
    const clear = () => {
      button.textContent = originalText
      button.classList.remove("copied")
    }
    if (timerKind === "copy") {
      clearTimeout(copyTimer)
      copyTimer = setTimeout(clear, 2200)
    } else {
      clearTimeout(saveTimer)
      saveTimer = setTimeout(clear, 2200)
    }
  }

  function flashCode() {
    const pre = get("query")
    pre.classList.remove("copied-flash")
    void pre.offsetWidth
    pre.classList.add("copied-flash")
    setTimeout(() => pre.classList.remove("copied-flash"), 900)
  }

  function filterCount(item) {
    return Object.values(item.filters).reduce((n, vals) => n + vals.length, 0)
  }

  function renderBasket() {
    const basket = get("basket")
    basket.replaceChildren()
    for (let i = 0; i < items.length; i++) {
      const item = items[i]
      const pill = document.createElement("div")
      pill.className = "basket-pill" + (i === activeIndex ? " active" : "")
      const btn = document.createElement("button")
      btn.type = "button"
      btn.className = "basket-select"
      btn.setAttribute("role", "tab")
      btn.setAttribute("aria-selected", String(i === activeIndex))
      const yr = item.years.length
        ? (item.years.length === 1 ? String(item.years[0]) : Math.min(...item.years) + "–" + Math.max(...item.years))
        : "sem ano"
      const fc = filterCount(item)
      btn.textContent = item.dataset + " · " + yr + (fc ? " · " + fc + (fc === 1 ? " filtro" : " filtros") : "")
      btn.title = (index.datasets[item.dataset] || item.dataset) + " (" + item.dataset + ")"
      btn.onclick = () => switchTo(i)
      pill.append(btn)
      if (items.length > 1) {
        const drop = document.createElement("button")
        drop.type = "button"
        drop.className = "basket-drop"
        drop.textContent = "×"
        drop.title = "Remover " + item.dataset
        drop.setAttribute("aria-label", "Remover " + item.dataset)
        drop.onclick = () => removeAt(i)
        pill.append(drop)
      }
      basket.append(pill)
    }
    get("remove-base").hidden = items.length <= 1
    get("add-base").disabled = items.length >= Object.keys(index.datasets).length
    syncBaseOptions()
  }

  function syncBaseOptions() {
    const current = activeItem()?.dataset
    const taken = new Set(items.map(it => it.dataset))
    taken.delete(current)
    for (const opt of base.options) opt.disabled = taken.has(opt.value)
  }

  function renderCodePicker() {
    const item = activeItem()
    const data = activeData()
    const picker = get("code-picker")
    const choices = get("code-choices")
    const searchCodes = get("search-codes")
    choices.replaceChildren()
    if (!item || !data) {
      picker.hidden = true
      return
    }
    const col = get("filter-column").value
    const codes = data.codes && data.codes[col]
    if (!codes || !Object.keys(codes).length) {
      picker.hidden = true
      return
    }
    const entries = Object.entries(codes)
    const selected = new Set(item.filters[col] || [])
    searchCodes.hidden = entries.length <= 12
    searchCodes.value = ""
    for (const [code, label] of entries) {
      const display = (code === "" ? "(vazio)" : code) + " · " + label
      checkbox(choices, code, display, selected.has(code), e => {
        toggleFilterValue(col, code, e.target.checked)
      })
    }
    picker.hidden = false
  }

  function renderActiveFilters() {
    const item = activeItem()
    const data = activeData()
    const container = get("active-filters")
    container.replaceChildren()
    if (!item || !data) return
    const entries = Object.entries(item.filters).filter(([, vals]) => vals.length)
    const total = filterCount(item)
    get("filter-count").textContent = total
      ? total + (total === 1 ? " ativo" : " ativos")
      : "Nenhum"
    for (const [col, vals] of entries) {
      const codes = (data.codes && data.codes[col]) || {}
      for (const val of vals) {
        const tag = document.createElement("span")
        tag.className = "filter-tag"
        const label = codes[val] ? val + " (" + codes[val] + ")" : (val === "" ? "(vazio)" : val)
        tag.textContent = col + " = " + label + " "
        const x = document.createElement("button")
        x.type = "button"
        x.textContent = "×"
        x.setAttribute("aria-label", "Remover filtro " + col + " = " + val)
        x.onclick = () => toggleFilterValue(col, val, false)
        tag.append(x)
        container.append(tag)
      }
    }
    if (entries.length) {
      const clear = document.createElement("button")
      clear.type = "button"
      clear.textContent = "Limpar filtros"
      clear.onclick = () => {
        item.filters = {}
        renderCodePicker()
        renderActiveFilters()
        renderOutput()
      }
      container.append(clear)
    }
  }

  function toggleFilterValue(col, value, add) {
    const item = activeItem()
    if (!item) return
    const current = item.filters[col] ? [...item.filters[col]] : []
    if (add) {
      if (!current.includes(value)) current.push(value)
      item.filters[col] = current
    } else {
      const next = current.filter(v => v !== value)
      if (next.length) item.filters[col] = next
      else delete item.filters[col]
    }
    // Sync code-picker checkbox if this column is currently shown
    if (get("filter-column").value === col) {
      for (const input of get("code-choices").querySelectorAll("input")) {
        if (input.value === value) input.checked = add
      }
    }
    renderActiveFilters()
    renderOutput()
  }

  function applyTypedFilter() {
    const col = get("filter-column").value
    const raw = get("filter-value").value
    if (!col || !raw.trim()) return
    const values = raw.split(",").map(v => v.trim()).filter(Boolean)
    for (const v of values) toggleFilterValue(col, v, true)
    get("filter-value").value = ""
  }

  function formatCall(item, data) {
    const args = [JSON.stringify(item.dataset), "years=" + JSON.stringify([...item.years].sort((a, b) => a - b))]
    if (data.rows.some(r => r[1] !== 0)) {
      args.push("months=" + JSON.stringify([...item.months].sort((a, b) => a - b)))
    }
    if (data.rows.some(r => r[2] !== "")) {
      args.push("ufs=" + JSON.stringify([...item.ufs].sort()))
    }
    if (item.fields.length) args.push("columns=" + JSON.stringify(item.fields))
    const filterEntries = Object.entries(item.filters).filter(([, vals]) => vals.length)
    if (filterEntries.length) {
      const obj = Object.fromEntries(filterEntries)
      args.push("filters=" + JSON.stringify(obj))
    }
    return "consultar(\n    " + args.join(",\n    ") + ",\n)"
  }

  function buildCode(stats) {
    if (stats.length === 1) {
      const s = stats[0]
      return "from omnisus.catalog import consultar\n\ndados, citacao = " +
        formatCall(s.item, s.data) +
        "\nprint(dados.head())\nprint(citacao)"
    }
    const blocks = stats.map(s => {
      const key = JSON.stringify(s.item.dataset)
      return `dados[${key}], citacoes[${key}] = ` + formatCall(s.item, s.data)
    })
    return "from omnisus.catalog import consultar\n\ndados = {}\ncitacoes = {}\n\n" +
      blocks.join("\n\n") +
      "\n\nfor base, tabela in dados.items():\n" +
      '    print(f"\\n=== {base} ({tabela.height} linhas) ===")\n' +
      "    print(tabela.head())\n" +
      "    print(citacoes[base])"
  }

  function renderOutput() {
    renderBasket()
    const current = activeItem()
    const data = activeData()
    if (current && data) {
      get("selected").textContent = current.fields.length
        ? current.fields.length + " selecionadas"
        : "Todas (" + Object.keys(data.fields).length + ")"
    }
    const stats = items.map(statsFor)
    if (stats.some(s => !s)) return
    const invalid = stats.filter(s => !s.valid)
    const enabled = invalid.length === 0
    const breakdown = get("breakdown")
    breakdown.replaceChildren()
    breakdown.hidden = stats.length <= 1
    let estimateLabel = "Download estimado"
    let estimateText = "—"
    let matchesText = ""
    let hintText = ""

    if (!enabled) {
      const firstBad = invalid[0]
      matchesText = !firstBad.requested
        ? `Em ${firstBad.item.dataset}, marque pelo menos uma opção por filtro.`
        : `Nenhuma combinação no inventário para ${firstBad.item.dataset}. Ajuste os filtros.`
      hintText = "Corrija a seleção das bases destacadas para gerar a consulta."
    } else if (stats.length === 1) {
      const s = stats[0]
      const hasColFilters = filterCount(s.item) > 0
      if (s.isSingleFile) {
        const pct = ((s.sum / s.totalRows) * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })
        estimateLabel = "Registros na seleção"
        estimateText = number(s.sum) + " registros"
        matchesText = `Download fixo: ${size(s.data.bytes)} (arquivo único · ${pct}% de ${number(s.totalRows)} registros)` +
          (s.missing ? " · " + number(s.missing) + " combinações ausentes" : "") +
          (hasColFilters ? " · filtros por coluna reduzem ainda mais as linhas" : "")
        hintText = "O SI-PNI publica um único arquivo Parquet para todos os anos e UFs. O tamanho do download não muda; ano, UF e filtros selecionam as linhas após a importação."
      } else {
        estimateLabel = "Download estimado"
        estimateText = size(s.sum)
        matchesText = number(s.rows.length) + (s.rows.length === 1 ? " escopo disponível" : " escopos disponíveis") +
          (s.missing ? " · " + number(s.missing) + " combinações ausentes" : "") +
          (hasColFilters ? " · filtros por coluna reduzem as linhas após o download" : "")
        hintText = "O código confere o FTP e consulta somente os escopos disponíveis. Para grandes volumes, importe em etapas."
      }
    } else {
      const totalBytes = stats.reduce((n, s) => n + (s.isSingleFile ? s.data.bytes : s.sum), 0)
      const ftpScopes = stats.filter(s => !s.isSingleFile).reduce((n, s) => n + s.rows.length, 0)
      const sipniRows = stats.filter(s => s.isSingleFile).reduce((n, s) => n + s.sum, 0)
      const parts = []
      if (ftpScopes) parts.push(number(ftpScopes) + (ftpScopes === 1 ? " escopo FTP" : " escopos FTP"))
      if (sipniRows) parts.push(number(sipniRows) + " registros SI-PNI")
      estimateLabel = `Download total (${stats.length} bases)`
      estimateText = size(totalBytes)
      matchesText = parts.join(" + ")
      hintText = "Cada base é importada no mesmo lake local e devolvida em dados[base] com sua citação em citacoes[base]."
      for (const s of stats) {
        const li = document.createElement("li")
        li.textContent = s.isSingleFile
          ? `${s.item.dataset}: ${number(s.sum)} registros · ${size(s.data.bytes)} (arquivo único)`
          : `${s.item.dataset}: ${number(s.rows.length)} ${s.rows.length === 1 ? "escopo" : "escopos"} · ${size(s.sum)}`
        breakdown.append(li)
      }
    }

    get("estimate-label").textContent = estimateLabel
    get("estimate").textContent = estimateText
    get("matches").textContent = matchesText
    get("hint").textContent = hintText
    const key = estimateText + "|" + matchesText
    if (lastEstimateKey && lastEstimateKey !== key) {
      const vol = get("volume")
      vol.classList.remove("pulse")
      void vol.offsetWidth
      vol.classList.add("pulse")
    }
    lastEstimateKey = key

    get("query").textContent = enabled ? buildCode(stats) : ""
    get("actions").hidden = get("query").hidden = !enabled
  }

  function renderScopeControls(item, data) {
    const filtersEl = get("filters")
    filtersEl.replaceChildren()

    const addGroup = (id, title, offset, selectedList, isNumber) => {
      const values = [...new Set(data.rows.map(row => row[offset]))].sort()
      if (!values[0]) return
      if (offset !== 2) values.sort((a, b) => a - b)
      const selectedSet = new Set(selectedList)
      const field = document.createElement("fieldset")
      const legend = document.createElement("legend")
      legend.textContent = title
      const options = document.createElement("div")
      options.id = id
      options.className = "chips"
      const sync = () => {
        const picked = Array.from(options.querySelectorAll("input:checked"), el => isNumber ? Number(el.value) : el.value)
        item[id] = picked
        renderOutput()
      }
      for (const v of values) {
        checkbox(options, v, offset === 1 ? months[v - 1] : v, selectedSet.has(v), sync)
      }
      field.append(legend)
      for (const [label, checked] of [["Marcar tudo", true], ["Limpar", false]]) {
        const button = document.createElement("button")
        button.type = "button"
        button.textContent = label
        button.onclick = () => {
          for (const input of options.querySelectorAll("input")) input.checked = checked
          sync()
        }
        field.append(button)
      }
      field.append(options)
      filtersEl.append(field)
    }

    addGroup("years", "Anos", 0, item.years, true)
    addGroup("months", "Meses", 1, item.months, true)
    addGroup("ufs", "UFs", 2, item.ufs, false)
  }

  function renderFieldControls(item, data) {
    const colSelect = get("filter-column")
    colSelect.replaceChildren()
    const coded = []
    const plain = []
    for (const [name, desc] of Object.entries(data.fields)) {
      const label = name + (desc === name ? "" : " · " + desc)
      if (data.codes && data.codes[name]) coded.push([name, label])
      else plain.push([name, label])
    }
    if (coded.length) {
      const g1 = document.createElement("optgroup")
      g1.label = "Com códigos do dicionário"
      for (const [name, label] of coded) g1.append(new Option(label, name))
      colSelect.append(g1)
      const g2 = document.createElement("optgroup")
      g2.label = "Outras colunas (texto exato)"
      for (const [name, label] of plain) g2.append(new Option(label, name))
      colSelect.append(g2)
    } else {
      for (const [name, label] of plain) colSelect.append(new Option(label, name))
    }
    get("filter-value").value = ""
    renderCodePicker()
    renderActiveFilters()

    const fieldsEl = get("fields")
    fieldsEl.replaceChildren()
    const selectedFields = new Set(item.fields)
    for (const [name, desc] of Object.entries(data.fields)) {
      checkbox(fieldsEl, name, name + (desc === name ? "" : " · " + desc), selectedFields.has(name), () => {
        item.fields = Array.from(fieldsEl.querySelectorAll("input:checked"), el => el.value)
        renderOutput()
      })
    }
    get("search-fields").value = ""
    get("dictionary").open = item.fields.length > 0
  }

  async function renderActive(resetDefaults) {
    const id = ++request
    const item = activeItem()
    if (!item) return
    get("filters").replaceChildren()
    get("fields").replaceChildren()
    get("active-filters").replaceChildren()
    get("code-picker").hidden = true
    get("description").textContent = "Carregando informações da base…"
    get("source-link").hidden = true
    get("period").textContent = item.dataset
    get("dictionary").hidden = get("extra-filters").hidden = get("result").hidden = true
    try {
      const data = await load(item.dataset)
      if (id !== request) return
      if (resetDefaults) {
        const fresh = defaultState(item.dataset, data)
        items[activeIndex] = fresh
      }
      const current = activeItem()
      const years = data.rows.map(row => row[0])
      get("description").textContent = data.description
      get("period").textContent = current.dataset + " · " + Math.min(...years) + "–" + Math.max(...years)
      const sourceLink = get("source-link")
      if (data.source) {
        sourceLink.href = new URL(data.source, directory).href
        sourceLink.hidden = false
      } else {
        sourceLink.hidden = true
      }
      renderScopeControls(current, data)
      renderFieldControls(current, data)
      get("dictionary").hidden = get("extra-filters").hidden = get("result").hidden = false
      renderOutput()
    } catch {
      if (id === request) get("description").textContent = "Falha ao carregar a base. Recarregue a página."
    }
  }

  function populateBaseSelect(term) {
    const norm = normalize(term.trim())
    const matches = Object.entries(index.datasets).filter(([key, title]) =>
      normalize(key + " " + title + (key.startsWith("sipni") ? " vacina vacinação imunização" : "")).includes(norm))
    base.replaceChildren(...matches.map(([key, title]) => new Option(title, key)))
    syncBaseOptions()
    return matches
  }

  function switchTo(idx) {
    activeIndex = idx
    const target = items[activeIndex].dataset
    if (!Array.from(base.options).some(o => o.value === target)) {
      get("search-base").value = ""
      populateBaseSelect("")
    }
    base.value = target
    renderActive(false)
  }

  function removeAt(idx) {
    if (items.length <= 1) return
    items.splice(idx, 1)
    activeIndex = Math.min(activeIndex, items.length - 1)
    switchTo(activeIndex)
  }

  async function addBase() {
    const taken = new Set(items.map(it => it.dataset))
    const next = Object.keys(index.datasets).find(k => !taken.has(k))
    if (!next) return
    items.push({ dataset: next, years: [], months: [0], ufs: [""], fields: [], filters: {} })
    activeIndex = items.length - 1
    get("search-base").value = ""
    populateBaseSelect("")
    base.value = next
    await renderActive(true)
    base.focus()
  }

  async function selectFromDropdown() {
    const chosen = base.value
    if (!chosen) return
    const existing = items.findIndex(it => it.dataset === chosen)
    if (existing !== -1 && existing !== activeIndex) {
      switchTo(existing)
      return
    }
    items[activeIndex] = { dataset: chosen, years: [], months: [0], ufs: [""], fields: [], filters: {} }
    await renderActive(true)
  }

  function onSearchBase() {
    const matches = populateBaseSelect(get("search-base").value)
    if (!matches.length) {
      get("description").textContent = "Nenhuma base encontrada. Tente outro termo."
      get("source-link").hidden = true
      get("period").textContent = ""
      return
    }
    const current = activeItem()?.dataset
    if (current && matches.some(([key]) => key === current)) {
      base.value = current
      return
    }
    const available = matches.find(([key]) => !items.some((it, i) => i !== activeIndex && it.dataset === key))
    if (available) {
      base.value = available[0]
      selectFromDropdown()
    }
  }

  async function copy(fromColab) {
    const text = get("query").textContent
    if (!text) return
    try {
      await navigator.clipboard.writeText(text)
      flashCode()
      if (fromColab) {
        get("feedback").textContent = "Código copiado — cole na segunda célula do Colab."
      } else {
        flashButton(get("copy"), "Copiar código", "✓ Copiado!", "copy")
        get("feedback").textContent = "Código copiado para a área de transferência."
      }
    } catch {
      const range = document.createRange()
      range.selectNodeContents(get("query"))
      window.getSelection().removeAllRanges()
      window.getSelection().addRange(range)
      get("feedback").textContent = "Copie o texto selecionado com Ctrl+C ou Cmd+C."
    }
  }

  try {
    index = await load("index")
  } catch {
    status.textContent = "Não foi possível carregar o inventário. Recarregue a página."
    return
  }
  status.textContent = Object.keys(index.datasets).length + " bases · Inventário do FTP de " +
    index.date.split("-").reverse().join("/") + " · omnisus " + index.version
  get("install").textContent = "pip install omnisus==" + index.version
  get("colab").href = "https://colab.research.google.com/github/raphaelfh/omnisus/blob/v" +
    index.version + "/notebooks/catalogo.ipynb"
  get("copy").onclick = () => copy(false)
  get("colab").onclick = () => copy(true)
  get("save").onclick = () => {
    const filename = items.length === 1 ? items[0].dataset + ".py" : "consulta_omnisus.py"
    const link = document.createElement("a")
    link.href = URL.createObjectURL(new Blob([get("query").textContent + "\n"], { type: "text/plain" }))
    link.download = filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    flashButton(get("save"), "Baixar .py", "✓ Baixado!", "save")
    get("feedback").textContent = "Arquivo " + filename + " baixado."
  }
  get("add-base").onclick = addBase
  get("remove-base").onclick = () => removeAt(activeIndex)
  get("filter-column").onchange = renderCodePicker
  get("apply-filter").onclick = applyTypedFilter
  get("filter-value").onkeydown = e => {
    if (e.key === "Enter") {
      e.preventDefault()
      applyTypedFilter()
    }
  }
  get("search-codes").oninput = e => {
    const term = normalize(e.target.value)
    for (const label of get("code-choices").children) {
      label.hidden = !normalize(label.textContent).includes(term)
    }
  }
  get("search-fields").oninput = e => {
    const term = normalize(e.target.value)
    for (const label of get("fields").children) {
      label.hidden = !normalize(label.textContent).includes(term)
    }
  }
  get("reset-fields").onclick = () => {
    const item = activeItem()
    if (!item) return
    item.fields = []
    for (const input of get("fields").querySelectorAll("input")) input.checked = false
    renderOutput()
  }
  base.onchange = selectFromDropdown
  get("search-base").oninput = onSearchBase
  get("picker").hidden = false
  const matches = populateBaseSelect("")
  if (matches.length) {
    const first = matches[0][0]
    items = [{ dataset: first, years: [], months: [0], ufs: [""], fields: [], filters: {} }]
    activeIndex = 0
    base.value = first
    await renderActive(true)
  }
})
