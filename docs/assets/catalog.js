// MkDocs Material reuses the window between page visits.
document$.subscribe(async () => {
  const root = document.querySelector("#catalog")
  if (!root || root.dataset.ready) return
  root.dataset.ready = "true"

  const get = id => root.querySelector("#" + id)
  const normalize = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
  const number = n => n.toLocaleString("pt-BR")
  const directory = new URL("./", location.href)
  const status = get("catalog-status")
  const months = "Jan Fev Mar Abr Mai Jun Jul Ago Set Out Nov Dez".split(" ")

  const CATEGORY_KEYWORDS = {
    SIM: "mortalidade obito obitos morte mortes cid10 cid9",
    SIH: "internacao internacoes hospitalar hospital aih",
    SIA: "ambulatorial procedimento procedimentos apac medicamentos",
    SINAN: "notificacao agravo agravos doenca doencas epidemiologia",
    SINASC: "nascimento nascimentos parto nascidos vivos",
    CNES: "estabelecimento estabelecimentos hospital leito leitos equipe equipes",
    "SI-PNI": "vacina vacinacao imunizacao cobertura doses",
  }

  const IBGE_REGIONS = [
    ["Norte", ["AC", "AM", "AP", "PA", "RO", "RR", "TO"]],
    ["Nordeste", ["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"]],
    ["Centro-Oeste", ["DF", "GO", "MS", "MT"]],
    ["Sudeste", ["ES", "MG", "RJ", "SP"]],
    ["Sul", ["PR", "RS", "SC"]],
  ]

  const VOCAB_LABELS = {
    aux_cid10: "CID-10 (aux_cid10)",
    aux_municipios: "Municípios IBGE de 6 dígitos (aux_municipios)",
    aux_ocupacoes: "Ocupações CBO (aux_ocupacoes)",
    aux_paises: "Países (aux_paises)",
    aux_uf: "UFs (aux_uf)",
    aux_cnes: "Estabelecimentos CNES (aux_cnes)",
  }

  const cache = new Map()
  const pending = new Map()
  let index
  let items = []
  let activeIndex = 0
  let activeCategory = "ALL"
  let includeLabels = false
  let renderToken = 0
  let lastEstimateKey = ""
  const timers = new Map()

  function load(name) {
    if (cache.has(name)) return Promise.resolve(cache.get(name))
    if (pending.has(name)) return pending.get(name)
    const p = fetch(new URL(name + ".json", directory))
      .then(res => {
        if (!res.ok) throw Error(String(res.status))
        return res.json()
      })
      .then(json => {
        cache.set(name, json)
        pending.delete(name)
        return json
      })
      .catch(err => {
        pending.delete(name)
        throw err
      })
    pending.set(name, p)
    return p
  }

  function size(bytes) {
    const unit = Math.min(3, Math.floor(Math.log2(Math.max(1, bytes)) / 10))
    return number(Math.round(bytes * 10 / (1024 ** unit)) / 10) + " " + ["B", "KiB", "MiB", "GiB"][unit]
  }

  function encodeState() {
    const payload = {
      i: items.map(it => {
        const o = { d: it.dataset, y: it.years }
        if (it.months.some(m => m !== 0)) o.m = it.months
        if (it.ufs.some(u => u !== "")) o.u = it.ufs
        if (it.fields.length) o.c = it.fields
        const f = Object.fromEntries(Object.entries(it.filters).filter(([, v]) => v.length))
        if (Object.keys(f).length) o.f = f
        return o
      }),
      a: activeIndex,
      l: includeLabels ? 1 : 0,
    }
    const bytes = new TextEncoder().encode(JSON.stringify(payload))
    let bin = ""
    for (const b of bytes) bin += String.fromCharCode(b)
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "")
  }

  function decodeState(hash) {
    if (!hash || !hash.startsWith("#q=")) return null
    try {
      const b64 = hash.slice(3).replace(/-/g, "+").replace(/_/g, "/")
      const pad = b64 + "=".repeat((4 - (b64.length % 4)) % 4)
      const bin = atob(pad)
      const bytes = Uint8Array.from(bin, ch => ch.charCodeAt(0))
      const obj = JSON.parse(new TextDecoder().decode(bytes))
      return obj && Array.isArray(obj.i) ? obj : null
    } catch {
      return null
    }
  }

  function syncHash() {
    if (!items.length) return
    try {
      const next = "#q=" + encodeState()
      if (location.hash !== next) history.replaceState(null, "", next)
    } catch {
      // Ignore history restrictions in sandboxed frames
    }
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
      data.rows.find(([y]) => y === 2024) || data.rows[data.rows.length - 1]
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

  function sanitizeRestored(raw, data) {
    const validYears = new Set(data.rows.map(r => r[0]))
    const validMonths = new Set(data.rows.map(r => r[1]))
    const validUfs = new Set(data.rows.map(r => r[2]))
    const hasMonths = data.rows.some(r => r[1] !== 0)
    const hasUfs = data.rows.some(r => r[2] !== "")
    const fallback = defaultState(raw.d, data)
    const years = Array.isArray(raw.y) ? [...new Set(raw.y.filter(y => validYears.has(y)))] : []
    const ms = hasMonths
      ? (Array.isArray(raw.m) ? [...new Set(raw.m.filter(m => validMonths.has(m)))] : [])
      : [0]
    const ufs = hasUfs
      ? (Array.isArray(raw.u) ? [...new Set(raw.u.filter(u => validUfs.has(u)))] : [])
      : [""]
    const fields = Array.isArray(raw.c)
      ? [...new Set(raw.c.filter(c => typeof c === "string" && Object.hasOwn(data.fields, c)))]
      : []
    const filters = {}
    if (raw.f && typeof raw.f === "object") {
      for (const [k, vals] of Object.entries(raw.f)) {
        if (!Object.hasOwn(data.fields, k) || !Array.isArray(vals)) continue
        const clean = [...new Set(vals.filter(v => typeof v === "string"))]
        if (clean.length) filters[k] = clean
      }
    }
    return {
      dataset: raw.d,
      years: years.length ? years : fallback.years,
      months: ms.length ? ms : fallback.months,
      ufs: ufs.length ? ufs : fallback.ufs,
      fields,
      filters,
    }
  }

  function statsFor(item) {
    const data = cache.get(item.dataset)
    if (!data) return null
    const requested = item.years.length * item.months.length * item.ufs.length
    const presentSet = new Set()
    const rows = []
    for (const row of data.rows) {
      if (item.years.includes(row[0]) && item.months.includes(row[1]) && item.ufs.includes(row[2])) {
        rows.push(row)
        presentSet.add(row[0] + "|" + row[1] + "|" + row[2])
      }
    }
    const missingList = []
    if (requested > rows.length && requested <= 5000) {
      for (const y of [...item.years].sort((a, b) => a - b)) {
        for (const m of [...item.months].sort((a, b) => a - b)) {
          for (const u of [...item.ufs].sort()) {
            if (!presentSet.has(y + "|" + m + "|" + u)) {
              const parts = [String(y)]
              if (m !== 0) parts.push(months[m - 1])
              if (u !== "") parts.push(u)
              missingList.push(parts.join("/"))
            }
          }
        }
      }
    }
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
      missingList,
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

  function filterCount(item) {
    return Object.values(item.filters).reduce((n, vals) => n + vals.length, 0)
  }

  function flashButton(button, originalText, doneText, key) {
    button.textContent = doneText
    button.classList.add("copied")
    clearTimeout(timers.get(key))
    timers.set(key, setTimeout(() => {
      button.textContent = originalText
      button.classList.remove("copied")
    }, 2200))
  }

  function flashCode() {
    const pre = get("query")
    pre.classList.remove("copied-flash")
    void pre.offsetWidth
    pre.classList.add("copied-flash")
    setTimeout(() => pre.classList.remove("copied-flash"), 900)
  }

  function formatYearSpan(years) {
    if (!years.length) return "sem ano"
    if (years.length === 1) return String(years[0])
    return Math.min(...years) + "–" + Math.max(...years)
  }

  function renderCategoryTabs() {
    const container = get("category-tabs")
    container.replaceChildren()
    const counts = new Map()
    for (const meta of Object.values(index.meta)) {
      counts.set(meta.category, (counts.get(meta.category) || 0) + 1)
    }
    const ordered = ["ALL", ...[...counts.keys()].sort()]
    for (const cat of ordered) {
      const btn = document.createElement("button")
      btn.type = "button"
      btn.className = "cat-pill"
      btn.setAttribute("aria-pressed", String(activeCategory === cat))
      const total = cat === "ALL" ? Object.keys(index.datasets).length : counts.get(cat)
      btn.textContent = (cat === "ALL" ? "Todas" : cat) + " (" + total + ")"
      btn.onclick = () => {
        activeCategory = cat
        renderCategoryTabs()
        renderDatasetList()
      }
      container.append(btn)
    }
  }

  function renderDatasetList() {
    const list = get("dataset-list")
    const term = normalize(get("search-base").value.trim())
    const entries = Object.entries(index.datasets).filter(([key, title]) => {
      const meta = index.meta[key]
      if (activeCategory !== "ALL" && meta.category !== activeCategory) return false
      if (!term) return true
      const hay = normalize(key + " " + title + " " + meta.category + " " + (CATEGORY_KEYWORDS[meta.category] || ""))
      return term.split(/\s+/).every(tok => hay.includes(tok))
    })
    get("browser-count").textContent = entries.length + (entries.length === 1 ? " base" : " bases")
    list.replaceChildren()
    if (!entries.length) {
      const empty = document.createElement("div")
      empty.className = "ds-empty"
      empty.textContent = "Nenhuma base encontrada. Tente outro termo ou troque a categoria."
      list.append(empty)
      return
    }
    const basketIndex = new Map(items.map((it, idx) => [it.dataset, idx]))
    for (const [key, title] of entries) {
      const meta = index.meta[key]
      const idx = basketIndex.get(key)
      const inBasket = idx !== undefined
      const row = document.createElement("div")
      row.className = "ds-row" + (inBasket ? " in-basket" : "")
      row.setAttribute("role", "listitem")

      const info = document.createElement("div")
      info.className = "ds-info"
      const titleEl = document.createElement("div")
      titleEl.className = "ds-title"
      titleEl.textContent = title
      const sub = document.createElement("div")
      sub.className = "ds-sub"
      const code = document.createElement("code")
      code.textContent = key
      const geo = meta.single_file ? "Arquivo único · por UF" : (meta.geography === "national" ? "Nacional" : "Por UF")
      const cad = meta.cadence === "monthly" ? "Mensal" : "Anual"
      const span = meta.years[0] === meta.years[1] ? String(meta.years[0]) : meta.years[0] + "–" + meta.years[1]
      const pieces = [meta.category, geo, cad, span]
      if (meta.prelim) pieces.push("preliminares")
      sub.append(code, " · " + pieces.join(" · "))
      info.append(titleEl, sub)

      const actions = document.createElement("div")
      actions.className = "ds-actions"
      if (inBasket) {
        if (idx === activeIndex) {
          const tag = document.createElement("span")
          tag.className = "ds-badge-active"
          tag.textContent = "Editando"
          actions.append(tag)
        } else {
          const openBtn = document.createElement("button")
          openBtn.type = "button"
          openBtn.textContent = "Editar"
          openBtn.onclick = () => switchTo(idx)
          actions.append(openBtn)
        }
      } else {
        const swapBtn = document.createElement("button")
        swapBtn.type = "button"
        swapBtn.textContent = items.length > 1 ? "Trocar ativa" : "Selecionar"
        swapBtn.title = "Substituir a base em edição por " + key
        swapBtn.onclick = () => replaceActiveDataset(key)
        const addBtn = document.createElement("button")
        addBtn.type = "button"
        addBtn.className = "btn-primary"
        addBtn.textContent = "+ Adicionar"
        addBtn.title = "Adicionar " + key + " à consulta sem perder as demais bases"
        addBtn.onclick = () => addDataset(key)
        actions.append(swapBtn, addBtn)
      }
      row.append(info, actions)
      list.append(row)
    }
  }

  function renderBasket() {
    const basket = get("basket")
    basket.replaceChildren()
    for (let i = 0; i < items.length; i++) {
      const item = items[i]
      const st = statsFor(item)
      const isInvalid = st && !st.valid
      const pill = document.createElement("div")
      pill.className = "basket-pill" + (i === activeIndex ? " active" : "") + (isInvalid ? " invalid" : "")

      const btn = document.createElement("button")
      btn.type = "button"
      btn.className = "basket-select"
      if (i === activeIndex) btn.setAttribute("aria-current", "true")
      const fc = filterCount(item)
      const ufPart = item.ufs.some(u => u !== "")
        ? " · " + (item.ufs.length === 1 ? item.ufs[0] : item.ufs.length + " UFs")
        : ""
      btn.textContent = (isInvalid ? "⚠ " : "") + item.dataset + " · " + formatYearSpan(item.years) + ufPart +
        (fc ? " · " + fc + (fc === 1 ? " filtro" : " filtros") : "")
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
    renderDatasetList()
  }

  function renderColumnHint() {
    const data = activeData()
    const col = get("filter-column").value
    const hint = get("filter-hint")
    const valueInput = get("filter-value")
    if (!data || !col) {
      hint.hidden = true
      valueInput.placeholder = "Valor exato (ou a, b)"
      return
    }
    const notes = []
    const fmt = data.formats && data.formats[col]
    if (fmt) {
      const ex = fmt === "ddMMyyyy" ? "01012023" : "20230101"
      notes.push("Formato de data no DBF: " + fmt + " (ex.: " + ex + ").")
      valueInput.placeholder = "Formato " + fmt + " (ex.: " + ex + ")"
    } else {
      valueInput.placeholder = "Valor exato (ou a, b)"
    }
    const ref = data.refs && data.refs[col]
    if (ref) {
      notes.push("Vocabulário oficial: " + (VOCAB_LABELS[ref] || ref) + ".")
    }
    const big = data.large_codes && data.large_codes[col]
    if (big) {
      notes.push("Este campo tem " + number(big) + " códigos no dicionário — digite o código exato.")
    }
    if (notes.length) {
      hint.textContent = notes.join(" ")
      hint.hidden = false
    } else {
      hint.hidden = true
    }
  }

  function renderCodePicker() {
    const item = activeItem()
    const data = activeData()
    const picker = get("code-picker")
    const choices = get("code-choices")
    const searchCodes = get("search-codes")
    choices.replaceChildren()
    renderColumnHint()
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
        tag.textContent = col + " = " + label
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
      clear.className = "btn-ghost"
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
      args.push("filters=" + JSON.stringify(Object.fromEntries(filterEntries)))
    }
    return "consultar(\n    " + args.join(",\n    ") + ",\n)"
  }

  function buildCode(stats) {
    const imports = includeLabels
      ? "import omnisus as sus\nfrom omnisus.catalog import consultar"
      : "from omnisus.catalog import consultar"
    if (stats.length === 1) {
      const s = stats[0]
      const labelLine = includeLabels ? `\ndados = sus.label(${JSON.stringify(s.item.dataset)}, dados)` : ""
      return imports + "\n\ndados, citacao = " +
        formatCall(s.item, s.data) +
        labelLine +
        "\nprint(dados.head())\nprint(citacao)"
    }
    const blocks = stats.map(s => {
      const key = JSON.stringify(s.item.dataset)
      let block = `dados[${key}], citacoes[${key}] = ` + formatCall(s.item, s.data)
      if (includeLabels) block += `\ndados[${key}] = sus.label(${key}, dados[${key}])`
      return block
    })
    return imports + "\n\ndados = {}\ncitacoes = {}\n\n" +
      blocks.join("\n\n") +
      "\n\nfor base, tabela in dados.items():\n" +
      '    print(f"\\n=== {base} ({tabela.height} linhas) ===")\n' +
      "    print(tabela.head())\n" +
      "    print(citacoes[base])"
  }

  function renderMissingScopes(activeStats) {
    const box = get("missing-scopes")
    if (!activeStats || !activeStats.missing) {
      box.hidden = true
      return
    }
    const n = activeStats.missing
    get("missing-summary").textContent = number(n) +
      (n === 1 ? " combinação selecionada não existe no inventário" : " combinações selecionadas não existem no inventário")
    if (activeStats.missingList.length) {
      const shown = activeStats.missingList.slice(0, 30)
      const extra = activeStats.missingList.length - shown.length
      get("missing-list").textContent = "Ausentes: " + shown.join(", ") +
        (extra > 0 ? " e mais " + number(extra) + "." : ".")
    } else {
      get("missing-list").textContent = "O código pula combinações ausentes e importa apenas os escopos publicados."
    }
    box.hidden = false
  }

  function renderOutput() {
    renderBasket()
    syncHash()
    const current = activeItem()
    const data = activeData()
    if (current && data) {
      get("selected").textContent = current.fields.length
        ? current.fields.length + " selecionadas"
        : "Todas (" + Object.keys(data.fields).length + ")"
    }
    const stats = items.map(statsFor)
    if (stats.some(s => !s)) return
    renderMissingScopes(stats[activeIndex])

    const invalid = stats.filter(s => !s.valid)
    const enabled = invalid.length === 0
    const volume = get("volume")
    volume.classList.toggle("invalid", !enabled)
    const breakdown = get("breakdown")
    breakdown.replaceChildren()
    breakdown.hidden = stats.length <= 1

    let estimateLabel = "Download estimado"
    let estimateText = "—"
    let matchesText = ""
    let hintText = ""
    let totalFtpBytes = 0

    if (!enabled) {
      const firstBad = invalid[0]
      matchesText = !firstBad.requested
        ? `Em ${firstBad.item.dataset}, marque pelo menos uma opção por filtro.`
        : `Nenhuma combinação no inventário para ${firstBad.item.dataset}. Ajuste os filtros.`
      hintText = "Corrija a seleção das bases marcadas com ⚠ para gerar a consulta."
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
        totalFtpBytes = s.sum
        estimateLabel = "Download estimado"
        estimateText = size(s.sum)
        matchesText = number(s.rows.length) + (s.rows.length === 1 ? " escopo disponível" : " escopos disponíveis") +
          (s.missing ? " · " + number(s.missing) + " combinações ausentes" : "") +
          (hasColFilters ? " · filtros por coluna reduzem as linhas após o download" : "")
        hintText = "O código confere o FTP e consulta somente os escopos disponíveis. Para grandes volumes, importe em etapas."
      }
    } else {
      const totalBytes = stats.reduce((n, s) => n + (s.isSingleFile ? s.data.bytes : s.sum), 0)
      totalFtpBytes = stats.reduce((n, s) => n + (s.isSingleFile ? 0 : s.sum), 0)
      const ftpScopes = stats.filter(s => !s.isSingleFile).reduce((n, s) => n + s.rows.length, 0)
      const sipniRows = stats.filter(s => s.isSingleFile).reduce((n, s) => n + s.sum, 0)
      const parts = []
      if (ftpScopes) parts.push(number(ftpScopes) + (ftpScopes === 1 ? " escopo FTP" : " escopos FTP"))
      if (sipniRows) parts.push(number(sipniRows) + " registros SI-PNI")
      estimateLabel = `Download total (${stats.length} bases)`
      estimateText = size(totalBytes)
      matchesText = parts.join(" + ")
      hintText = "Cada base é importada no mesmo lake local e devolvida em dados[base] com sua citação em citacoes[base]."
      stats.forEach((s, idx) => {
        const li = document.createElement("li")
        const jump = document.createElement("button")
        jump.type = "button"
        jump.textContent = s.item.dataset
        jump.onclick = () => switchTo(idx)
        const desc = s.isSingleFile
          ? `: ${number(s.sum)} registros · ${size(s.data.bytes)} (arquivo único)`
          : `: ${number(s.rows.length)} ${s.rows.length === 1 ? "escopo" : "escopos"} · ${size(s.sum)}`
        li.append(jump, desc)
        breakdown.append(li)
      })
    }

    const warnEl = get("volume-warning")
    if (enabled && totalFtpBytes >= 2 * 1024 ** 3) {
      warnEl.textContent = "Volume alto (" + size(totalFtpBytes) + " compactados): considere importar por ano ou UF em etapas. No Colab gratuito, disco e memória podem esgotar antes de concluir."
      warnEl.hidden = false
    } else if (enabled && totalFtpBytes >= 500 * 1024 ** 2) {
      warnEl.textContent = "Download acima de 500 MiB compactados: os dados descompactados em memória podem ser bem maiores. Selecionar menos colunas ajuda a reduzir o uso de RAM."
      warnEl.hidden = false
    } else {
      warnEl.hidden = true
    }

    get("estimate-label").textContent = estimateLabel
    get("estimate").textContent = estimateText
    get("matches").textContent = matchesText
    get("hint").textContent = hintText

    const key = estimateText + "|" + matchesText
    if (lastEstimateKey && lastEstimateKey !== key) {
      volume.classList.remove("pulse")
      void volume.offsetWidth
      volume.classList.add("pulse")
    }
    lastEstimateKey = key

    get("query").textContent = enabled ? buildCode(stats) : ""
    get("actions").hidden = get("query").hidden = !enabled
  }

  function renderScopeControls(item, data) {
    const filtersEl = get("filters")
    filtersEl.replaceChildren()

    const addGroup = (id, title, offset, selectedList, isNumber, presets) => {
      const values = [...new Set(data.rows.map(row => row[offset]))].sort()
      if (!values.length || (!values[0] && values.length === 1)) return
      if (offset !== 2) values.sort((a, b) => a - b)
      const valueSet = new Set(values)
      const selectedSet = new Set(selectedList)

      const field = document.createElement("fieldset")
      const head = document.createElement("div")
      head.className = "fieldset-head"
      const legend = document.createElement("legend")
      legend.textContent = title
      const presetBar = document.createElement("div")
      presetBar.className = "fieldset-presets"

      const options = document.createElement("div")
      options.id = id
      options.className = "chips"

      const sync = () => {
        item[id] = Array.from(options.querySelectorAll("input:checked"), el => isNumber ? Number(el.value) : el.value)
        renderOutput()
      }
      const applySet = targetSet => {
        for (const input of options.querySelectorAll("input")) {
          const val = isNumber ? Number(input.value) : input.value
          input.checked = targetSet.has(val)
        }
        sync()
      }

      for (const [label, compute] of presets) {
        const subset = compute(values, valueSet)
        if (!subset) continue
        const button = document.createElement("button")
        button.type = "button"
        button.className = "btn-ghost"
        button.textContent = label
        button.onclick = () => applySet(new Set(subset))
        presetBar.append(button)
      }

      for (const v of values) {
        checkbox(options, v, offset === 1 ? months[v - 1] : v, selectedSet.has(v), sync)
      }
      head.append(legend, presetBar)
      field.append(head, options)
      filtersEl.append(field)
    }

    const yearPresets = [
      ["Último", vals => [vals[vals.length - 1]]],
      ["Últimos 3", vals => vals.length > 3 ? vals.slice(-3) : null],
      ["Últimos 5", vals => vals.length > 5 ? vals.slice(-5) : null],
      ["Todos", vals => vals],
      ["Limpar", () => []],
    ]
    const monthPresets = [
      ["1º sem", vals => vals.filter(m => m <= 6)],
      ["2º sem", vals => vals.filter(m => m >= 7)],
      ["Todos", vals => vals],
      ["Limpar", () => []],
    ]
    const ufPresets = [
      ...IBGE_REGIONS.map(([name, list]) => [
        name,
        (_vals, set) => {
          const hit = list.filter(u => set.has(u))
          return hit.length ? hit : null
        },
      ]),
      ["Todas", vals => vals],
      ["Limpar", () => []],
    ]

    addGroup("years", "Anos", 0, item.years, true, yearPresets)
    addGroup("months", "Meses", 1, item.months, true, monthPresets)
    addGroup("ufs", "UFs", 2, item.ufs, false, ufPresets)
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
      g1.label = "Com códigos do dicionário (" + coded.length + ")"
      for (const [name, label] of coded) g1.append(new Option(label, name))
      colSelect.append(g1)
      const g2 = document.createElement("optgroup")
      g2.label = "Outras colunas — texto exato (" + plain.length + ")"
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
      const row = document.createElement("label")
      const input = document.createElement("input")
      input.type = "checkbox"
      input.value = name
      input.checked = selectedFields.has(name)
      input.onchange = () => {
        item.fields = Array.from(fieldsEl.querySelectorAll("input:checked"), el => el.value)
        renderOutput()
      }
      const textWrap = document.createElement("span")
      const code = document.createElement("span")
      code.className = "field-name"
      code.textContent = name
      textWrap.append(code)
      if (desc !== name) textWrap.append(" · " + desc)
      if (data.codes && data.codes[name]) {
        const t = document.createElement("span")
        t.className = "field-tag"
        t.textContent = "códigos"
        textWrap.append(t)
      } else if (data.formats && data.formats[name]) {
        const t = document.createElement("span")
        t.className = "field-tag"
        t.textContent = data.formats[name]
        textWrap.append(t)
      }
      row.append(input, textWrap)
      fieldsEl.append(row)
    }
    get("search-fields").value = ""
    get("dictionary").open = item.fields.length > 0
  }

  function renderBadges(data) {
    const box = get("meta-badges")
    box.replaceChildren()
    const years = data.rows.map(r => r[0])
    const span = Math.min(...years) === Math.max(...years)
      ? String(years[0])
      : Math.min(...years) + "–" + Math.max(...years)
    const add = (text, accent) => {
      const el = document.createElement("span")
      el.className = "badge" + (accent ? " badge-accent" : "")
      el.textContent = text
      box.append(el)
    }
    add(data.category, true)
    add(data.bytes ? "Arquivo único · por UF" : (data.geography === "national" ? "Nacional" : "Por UF"))
    add(data.cadence === "monthly" ? "Mensal" : "Anual")
    add(span)
    if (data.prelim) add("Inclui preliminares")
    if (data.validated > 0) add(number(data.validated) + " escopos validados")
  }

  async function renderActive() {
    const token = ++renderToken
    const item = activeItem()
    if (!item) return
    get("active-title").textContent = index.datasets[item.dataset] || item.dataset
    get("active-key").textContent = item.dataset
    get("description").textContent = "Carregando informações da base…"
    get("meta-badges").replaceChildren()
    get("source-link").hidden = true
    try {
      const data = await load(item.dataset)
      if (token !== renderToken || activeItem() !== item) return
      get("description").textContent = data.description
      renderBadges(data)
      const sourceLink = get("source-link")
      if (data.source) {
        sourceLink.href = new URL(data.source, directory).href
        sourceLink.hidden = false
      } else {
        sourceLink.hidden = true
      }
      renderScopeControls(item, data)
      renderFieldControls(item, data)
      renderOutput()
    } catch {
      if (token === renderToken) {
        get("description").textContent = "Falha ao carregar os metadados da base. Tente novamente."
      }
    }
  }

  function switchTo(idx) {
    if (idx < 0 || idx >= items.length) return
    activeIndex = idx
    renderActive()
  }

  function removeAt(idx) {
    if (items.length <= 1) return
    items.splice(idx, 1)
    activeIndex = Math.min(activeIndex, items.length - 1)
    renderActive()
  }

  async function addDataset(dataset) {
    const existing = items.findIndex(it => it.dataset === dataset)
    if (existing !== -1) {
      switchTo(existing)
      return
    }
    try {
      const data = await load(dataset)
      if (items.some(it => it.dataset === dataset)) {
        switchTo(items.findIndex(it => it.dataset === dataset))
        return
      }
      items.push(defaultState(dataset, data))
      activeIndex = items.length - 1
      await renderActive()
      get("feedback").textContent = dataset + " adicionada à consulta."
    } catch {
      get("feedback").textContent = "Não foi possível carregar " + dataset + "."
    }
  }

  async function replaceActiveDataset(dataset) {
    const existing = items.findIndex(it => it.dataset === dataset)
    if (existing !== -1) {
      switchTo(existing)
      return
    }
    const targetIdx = activeIndex
    try {
      const data = await load(dataset)
      if (targetIdx >= items.length) return
      items[targetIdx] = defaultState(dataset, data)
      activeIndex = targetIdx
      await renderActive()
    } catch {
      get("feedback").textContent = "Não foi possível carregar " + dataset + "."
    }
  }

  async function copyCode(fromColab) {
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

  async function shareLink() {
    syncHash()
    const url = location.href
    try {
      await navigator.clipboard.writeText(url)
      flashButton(get("share"), "Copiar link", "✓ Link copiado!", "share")
      get("feedback").textContent = "Link da consulta copiado — quem abrir verá os mesmos filtros."
    } catch {
      get("feedback").textContent = "Copie o endereço da barra do navegador."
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

  get("toggle-browser").onclick = () => {
    const panel = get("browser-panel")
    const btn = get("toggle-browser")
    panel.hidden = !panel.hidden
    btn.setAttribute("aria-expanded", String(!panel.hidden))
    btn.textContent = panel.hidden ? "+ Adicionar ou trocar base" : "Recolher lista"
  }
  get("search-base").oninput = renderDatasetList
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
  get("include-labels").onchange = e => {
    includeLabels = e.target.checked
    renderOutput()
  }
  get("copy").onclick = () => copyCode(false)
  get("colab").onclick = () => copyCode(true)
  get("share").onclick = shareLink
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

  renderCategoryTabs()
  get("picker").hidden = false

  // Restore query from #q= deep link if present, else start on sim_obitos (or first dataset)
  const restored = decodeState(location.hash)
  if (restored) {
    const validRaw = restored.i.filter(it => it && typeof it.d === "string" && Object.hasOwn(index.datasets, it.d))
    const seen = new Set()
    const uniqueRaw = validRaw.filter(it => !seen.has(it.d) && seen.add(it.d))
    if (uniqueRaw.length) {
      try {
        const loaded = await Promise.all(uniqueRaw.map(it => load(it.d)))
        items = uniqueRaw.map((raw, i) => sanitizeRestored(raw, loaded[i]))
        activeIndex = Math.min(Math.max(0, Number(restored.a) || 0), items.length - 1)
        includeLabels = Boolean(restored.l)
        get("include-labels").checked = includeLabels
      } catch {
        items = []
      }
    }
  }
  if (!items.length) {
    const initial = Object.hasOwn(index.datasets, "sim_obitos")
      ? "sim_obitos"
      : Object.keys(index.datasets)[0]
    if (initial) {
      const data = await load(initial)
      items = [defaultState(initial, data)]
      activeIndex = 0
    }
  }
  if (items.length) await renderActive()
})
