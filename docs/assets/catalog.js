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
  let index, data, request = 0

  async function load(name) {
    const response = await fetch(new URL(name + ".json", directory))
    if (!response.ok) throw Error(response.status)
    return response.json()
  }

  function checkbox(container, value, label, checked) {
    const row = document.createElement("label")
    const input = document.createElement("input")
    input.type = "checkbox"
    input.value = value
    input.checked = checked
    const span = document.createElement("span")
    span.textContent = label
    row.append(input, span)
    container.append(row)
  }

  function choices(id, title, offset, initial) {
    const values = [...new Set(data.rows.map(row => row[offset]))].sort()
    if (!values[0]) return
    if (offset !== 2) values.sort((a, b) => a - b)
    const field = document.createElement("fieldset")
    const legend = document.createElement("legend")
    legend.textContent = title
    const options = document.createElement("div")
    options.id = id
    options.className = "chips"
    for (const v of values) checkbox(options, v, offset === 1 ? months[v-1] : v, v === initial)
    field.append(legend)
    for (const [label, checked] of [["Marcar tudo",true], ["Limpar",false]]) {
      const button = document.createElement("button")
      button.textContent = label
      button.onclick = () => {
        for (const input of options.querySelectorAll("input")) input.checked = checked
        render()
      }
      field.append(button)
    }
    field.append(options)
    get("filters").append(field)
  }

  function selection(id) {
    return Array.from(get(id).querySelectorAll("input:checked"), el => el.value)
  }

  function size(bytes) {
    const unit = Math.min(3, Math.floor(Math.log2(Math.max(1, bytes)) / 10))
    return number(Math.round(bytes * 10 / (1024 ** unit)) / 10) + " " + ["B","KiB","MiB","GiB"][unit]
  }

  function render() {
    if (!data) return
    const years = selection("years").map(Number)
    const ms = get("months") ? selection("months").map(Number) : [0]
    const ufs = get("ufs") ? selection("ufs") : [""]
    const fields = selection("fields")
    const requested = years.length * ms.length * ufs.length
    const rows = data.rows.filter(([y,m,u]) => years.includes(y) && ms.includes(m) && ufs.includes(u))
    const sum = rows.reduce((n, row) => n + row[3], 0)
    const missing = requested - rows.length
    const enabled = !!rows.length
    get("feedback").textContent = ""
    get("estimate").textContent = enabled ? size(data.bytes || sum) : "—"
    get("matches").textContent = !requested ? "Marque pelo menos uma opção por filtro." :
      !enabled ? "Nenhuma combinação no inventário. Ajuste os filtros." :
      (data.bytes ? number(sum) + " registros no arquivo" : number(rows.length) + " escopos disponíveis") +
      (missing ? " · " + number(missing) + " combinações ausentes" : "")
    get("hint").textContent = data.bytes ?
      "O SI-PNI baixa um único arquivo. O ano e a UF filtram as linhas após o download." :
      "O código confere o FTP e consulta somente os escopos disponíveis. Para grandes volumes, importe em etapas."
    get("selected").textContent = fields.length ? fields.length + " selecionadas" : "Todas (" + Object.keys(data.fields).length + ")"
    const args = [JSON.stringify(base.value), "years=" + JSON.stringify(years)]
    if (get("months")) args.push("months=" + JSON.stringify(ms))
    if (get("ufs")) args.push("ufs=" + JSON.stringify(ufs))
    if (fields.length) args.push("columns=" + JSON.stringify(fields))
    get("query").textContent = enabled ?
      "from omnisus.catalog import consultar\n\ndados, citacao = consultar(\n    " +
      args.join(",\n    ") + ",\n)\nprint(dados.head())\nprint(citacao)" : ""
    get("actions").hidden = get("query").hidden = !enabled
  }

  async function selectBase() {
    const id = ++request
    data = null
    get("filters").replaceChildren()
    get("fields").replaceChildren()
    get("dictionary").open = false
    get("dictionary").hidden = get("result").hidden = true
    get("search-fields").value = ""
    get("period").textContent = base.value ? "Consultando o inventário…" : "Nenhum resultado. Tente outro termo."
    if (!base.value) return
    try {
      const response = await load(base.value)
      if (id !== request) return
      data = response
      const years = data.rows.map(row => row[0])
      get("period").textContent = base.value + " · " + Math.min(...years) + "–" + Math.max(...years)
      // Pick an observed combination, including for series that start mid-year.
      const preferred = data.rows.find(([y,,u]) => y === 2024 && u === "SP") ||
        data.rows.find(([y]) => y === 2024) || data.rows[0]
      choices("years", "Anos", 0, preferred[0])
      choices("months", "Meses", 1, preferred[1])
      choices("ufs", "UFs", 2, preferred[2])
      for (const [name, description] of Object.entries(data.fields)) {
        checkbox(get("fields"), name, name + (description === name ? "" : " · " + description), false)
      }
      get("dictionary").hidden = get("result").hidden = false
      render()
    } catch {
      if (id === request) get("period").textContent = "Falha ao carregar a base. Recarregue a página."
    }
  }

  function search() {
    const term = normalize(get("search-base").value.trim())
    const matches = Object.entries(index.datasets).filter(([key, title]) =>
      normalize(key + " " + title + (key.startsWith("sipni") ? " vacina vacinação imunização" : "")).includes(term))
    base.replaceChildren(...matches.map(([key,title]) => new Option(title,key)))
    selectBase()
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(get("query").textContent)
      get("feedback").textContent = "Código copiado."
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
  get("copy").onclick = get("colab").onclick = copy
  get("save").onclick = () => {
    const link = document.createElement("a")
    link.href = URL.createObjectURL(new Blob([get("query").textContent+"\n"], {type:"text/plain"}))
    link.download = base.value + ".py"
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href),1000)
  }
  get("search-fields").oninput = e => {
    const term = normalize(e.target.value)
    for (const label of get("fields").children) label.hidden = !normalize(label.textContent).includes(term)
  }
  get("reset-fields").onclick = () => {
    for (const input of get("fields").querySelectorAll("input")) input.checked = false
    render()
  }
  get("fields").onchange = get("filters").onchange = render
  base.onchange = selectBase
  get("search-base").oninput = search
  get("picker").hidden = false
  search()
})
