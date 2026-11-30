/* Painéis — funções comuns (busca de dados, gráficos, tabelas, KPIs). */
(function () {
  "use strict";

  const raiz = document.querySelector(".painel");
  if (!raiz) return;

  // ---------------------------------------------------------------- formatos
  const nf0 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
  const nf1 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const nf2 = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const nfMoeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
  const nfMoedaCurta = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1 });
  const vazio = (v) => v === null || v === undefined || Number.isNaN(v);

  const fmt = {
    int: (v) => (vazio(v) ? "—" : nf0.format(v)),
    dec1: (v) => (vazio(v) ? "—" : nf1.format(v)),
    dec2: (v) => (vazio(v) ? "—" : nf2.format(v)),
    pct: (v) => (vazio(v) ? "—" : nf1.format(v) + "%"),
    moeda: (v) => (vazio(v) ? "—" : nfMoeda.format(v)),
    moedaCurta: (v) => (vazio(v) ? "—" : nfMoedaCurta.format(v)),
    horas: (v) => (vazio(v) ? "—" : nf1.format(v) + " h"),
    dias: (v) => (vazio(v) ? "—" : nf0.format(v) + (Math.abs(v) === 1 ? " dia" : " dias")),
    texto: (v) => (vazio(v) || v === "" ? "—" : String(v)),
    mes: (v) => {
      if (!v) return "—";
      const [a, m] = v.split("-");
      const nome = new Date(+a, +m - 1, 1).toLocaleDateString("pt-BR", { month: "short" }).replace(".", "");
      return `${nome}/${a.slice(2)}`;
    },
    data: (v) => (v ? new Date(v + (v.length === 10 ? "T00:00:00" : "")).toLocaleDateString("pt-BR") : "—"),
    semana: (v) => (v ? new Date(v + "T00:00:00").toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" }) : "—"),
  };

  const cor = (nome) => getComputedStyle(raiz).getPropertyValue(nome).trim();
  const SERIES = ["--serie-1", "--serie-2", "--serie-3", "--serie-4", "--serie-5"];
  const ORDINAL = ["--ordinal-1", "--ordinal-2", "--ordinal-3", "--ordinal-4", "--ordinal-5"];

  // ---------------------------------------------------------------- gráficos
  const graficos = {};
  const semMovimento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function opcoesBase({ formato = "int", horizontal = false, empilhado = false, legenda = false, max }) {
    const f = fmt[formato] || fmt.int;
    const fEixo = formato === "moeda" ? fmt.moedaCurta : f;  // eixo em R$ compacto (R$ 1,2 mil)
    const eixoValor = {
      beginAtZero: true,
      stacked: empilhado,
      max,
      grid: { color: cor("--grade"), drawTicks: false },
      border: { display: false },
      ticks: { color: cor("--texto-mudo"), padding: 6, callback: (v) => fEixo(v), precision: formato === "int" ? 0 : undefined,
               maxTicksLimit: horizontal ? 6 : 8, maxRotation: 0 },
    };
    const eixoCategoria = {
      stacked: empilhado,
      grid: { display: false },
      border: { color: cor("--eixo") },
      ticks: { color: cor("--texto-2"), autoSkip: true, maxRotation: 0 },
    };
    return {
      responsive: true,
      maintainAspectRatio: false,
      indexAxis: horizontal ? "y" : "x",
      animation: semMovimento ? false : { duration: 250 },
      transitions: { resize: { animation: { duration: 0 } } },
      interaction: { mode: "index", intersect: false, axis: horizontal ? "y" : "x" },
      layout: { padding: { top: 4, right: 8 } },
      plugins: {
        legend: {
          display: legenda,
          position: "top",
          align: "start",
          labels: { color: cor("--texto-2"), usePointStyle: true, pointStyle: "rectRounded", boxWidth: 8, boxHeight: 8, padding: 14 },
        },
        tooltip: {
          backgroundColor: cor("--superficie"),
          titleColor: cor("--texto"),
          bodyColor: cor("--texto-2"),
          borderColor: cor("--eixo"),
          borderWidth: 1,
          padding: 10,
          boxPadding: 4,
          usePointStyle: true,
          callbacks: { label: (c) => ` ${c.dataset.label}: ${f(horizontal ? c.parsed.x : c.parsed.y)}` },
        },
      },
      scales: horizontal ? { x: eixoValor, y: eixoCategoria } : { x: eixoCategoria, y: eixoValor },
    };
  }

  /**
   * Gráfico de barras.
   * series: [{ nome, dados, cor? }]  — cor = nome do token CSS (padrão: ordem fixa das séries)
   */
  function barras(id, { rotulos, series, formato, horizontal, empilhado, max, coresPorBarra }) {
    const superficie = cor("--superficie");
    const datasets = series.map((s, i) => s.tipo === "linha" ? {
      // série em linha sobre as barras (ex.: estoque em aberto)
      type: "line",
      label: s.nome,
      data: s.dados,
      borderColor: cor(s.cor || SERIES[i]),
      backgroundColor: cor(s.cor || SERIES[i]),
      borderWidth: 2,
      pointRadius: 0,
      pointHoverRadius: 5,
      pointHoverBorderWidth: 2,
      pointHoverBorderColor: superficie,
      order: -1,
    } : {
      label: s.nome,
      data: s.dados,
      backgroundColor: coresPorBarra ? coresPorBarra.map(cor) : cor(s.cor || SERIES[i]),
      borderColor: superficie,
      borderWidth: series.length > 1 || coresPorBarra ? 1 : 0,
      borderRadius: !empilhado || i === series.length - 1 ? 4 : 0,
      borderSkipped: "start",
      maxBarThickness: 28,
      categoryPercentage: 0.7,
      barPercentage: 0.9,
    });
    return desenhar(id, {
      type: "bar",
      data: { labels: rotulos, datasets },
      options: opcoesBase({ formato, horizontal, empilhado, max, legenda: series.length > 1 }),
    });
  }

  function linha(id, { rotulos, series, formato }) {
    const datasets = series.map((s, i) => ({
      label: s.nome,
      data: s.dados,
      borderColor: cor(s.cor || SERIES[i]),
      backgroundColor: cor(s.cor || SERIES[i]),
      borderWidth: 2,
      pointRadius: 0,
      pointHoverRadius: 5,
      pointHoverBorderWidth: 2,
      pointHoverBorderColor: cor("--superficie"),
      spanGaps: true,
    }));
    const opcoes = opcoesBase({ formato, legenda: series.length > 1 });
    opcoes.scales.y.beginAtZero = false;
    return desenhar(id, { type: "line", data: { labels: rotulos, datasets }, options: opcoes });
  }

  function desenhar(id, config) {
    const cartao = document.getElementById(id);
    const area = cartao.querySelector(".grafico");
    let canvas = area.querySelector("canvas");
    area.querySelector(".vazio")?.remove();
    if (!canvas) {
      canvas = document.createElement("canvas");
      area.appendChild(canvas);
    }
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", cartao.querySelector("h2")?.textContent || "Gráfico");
    graficos[id]?.destroy();
    graficos[id] = new Chart(canvas, config);
    return graficos[id];
  }

  function semDados(id, mensagem = "Sem dados no período.") {
    const area = document.getElementById(id).querySelector(".grafico");
    graficos[id]?.destroy();
    delete graficos[id];
    area.innerHTML = `<p class="vazio">${mensagem}</p>`;
  }

  // ---------------------------------------------------------------- tabelas
  /** colunas: [{ campo, titulo, formato? }] — gera a tabela dentro do cartão (ou de um container) */
  function tabela(alvo, colunas, linhas, { destacar } = {}) {
    const el = typeof alvo === "string" ? document.getElementById(alvo) : alvo;
    let corpo = el.querySelector(".tabela-rolagem");
    if (!corpo) {
      const det = document.createElement("details");
      det.className = "tabela";
      det.innerHTML = '<summary>Ver tabela</summary><div class="tabela-rolagem"></div>';
      el.appendChild(det);
      corpo = det.querySelector(".tabela-rolagem");
    }
    if (!linhas.length) {
      corpo.innerHTML = '<p class="vazio">Sem dados.</p>';
      return;
    }
    const numerico = (c) => c.formato && c.formato !== "texto" && c.formato !== "data";
    const esc = (s) => String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
    corpo.innerHTML =
      "<table><thead><tr>" +
      colunas.map((c) => `<th${numerico(c) ? ' class="num"' : ""} scope="col">${esc(c.titulo)}</th>`).join("") +
      "</tr></thead><tbody>" +
      linhas
        .map(
          (l) =>
            `<tr${destacar && destacar(l) ? ' class="alerta"' : ""}>` +
            colunas
              .map((c) => `<td${numerico(c) ? ' class="num"' : ""}>${esc((fmt[c.formato] || fmt.texto)(l[c.campo]))}</td>`)
              .join("") +
            "</tr>"
        )
        .join("") +
      "</tbody></table>"
  }

  /** tabela já aberta (listas de cobrança, pendências etc.) */
  function lista(id, colunas, linhas, opcoes) {
    tabela(id, colunas, linhas, opcoes);
    document.getElementById(id).querySelector("details.tabela")?.setAttribute("open", "");
  }

  /**
   * Gráfico + "Ver tabela" + mensagem de vazio, num passo só.
   * rotulo: campo da categoria (ou função); rotuloFormato: "mes" | "data" | "texto"
   * series: [{ campo, nome, cor?, tipo? }]   colunas: opcional (padrão = rótulo + séries)
   */
  function grafico(id, { linhas, rotulo, rotuloTitulo = "", rotuloFormato = "texto", series, colunas, vazio,
                         horizontal, empilhado, formato = "int", max, linhaSimples, cortar = 38, destacar }) {
    const nomeDe = typeof rotulo === "function" ? rotulo
      : (l) => { const v = l[rotulo]; const t = (fmt[rotuloFormato] || fmt.texto)(v); return t.length > cortar ? t.slice(0, cortar - 2) + "…" : t; };
    if (!linhas || !linhas.length) semDados(id, vazio);
    else {
      const opcoes = { rotulos: linhas.map(nomeDe), formato, horizontal, empilhado, max,
        series: series.map((s) => ({ nome: s.nome, cor: s.cor, tipo: s.tipo, dados: linhas.map((l) => l[s.campo]) })) };
      (linhaSimples ? linha : barras)(id, opcoes);
    }
    tabela(id, colunas || [
      ...(typeof rotulo === "string" ? [{ campo: rotulo, titulo: rotuloTitulo, formato: rotuloFormato }] : []),
      ...series.map((s) => ({ campo: s.campo, titulo: s.nome, formato: s.formato || formato })),
    ], linhas || [], { destacar });
  }

  // ---------------------------------------------------------------- avisos
  /** dias entre uma data (aaaa-mm-dd ou ISO) e hoje */
  function diasDesde(v) {
    if (!v) return null;
    return Math.floor((Date.now() - new Date(v.slice(0, 10) + "T00:00:00")) / 86400000);
  }
  /** caixa de aviso no topo; recebe uma lista de frases (vazia = esconde) */
  function avisar(frases) {
    const caixa = raiz.querySelector("[data-aviso]");
    if (!caixa) return;
    const lista = (frases || []).filter(Boolean);
    caixa.hidden = !lista.length;
    caixa.textContent = lista.join(" ");
  }
  /** frase de aviso se a data for mais antiga que `limite` dias */
  function seAntigo(data, oque, limite = 30) {
    const dias = diasDesde(data);
    return dias !== null && dias > limite
      ? `${oque} foram atualizados pela última vez em ${fmt.data(data.slice(0, 10))} (${dias} dias atrás).` : "";
  }

  // ---------------------------------------------------------------- KPIs
  function kpi(nome, valor, nota) {
    const el = raiz.querySelector(`[data-kpi="${nome}"]`);
    if (!el) return;
    el.querySelector(".kpi-valor").textContent = valor;
    el.querySelector(".kpi-nota").textContent = nota || "";
  }

  // ---------------------------------------------------------------- carga
  const api = raiz.dataset.api;
  const intervalo = Math.max(60, Number(raiz.dataset.atualizar) || 300) * 1000;
  const status = raiz.querySelector("[data-status]");
  const caixaErro = raiz.querySelector("[data-erro]");
  let ultimosDados = null;
  let parametros = new URLSearchParams(window.location.search);

  async function carregar() {
    raiz.classList.add("atualizando");
    try {
      const resp = await fetch(`${api}?${parametros}`, { headers: { Accept: "application/json" }, credentials: "same-origin" });
      if (!resp.ok) {
        let msg = resp.status === 403 ? "Sem permissão para ver este painel." : `Erro ${resp.status} ao buscar os dados.`;
        try { msg = (await resp.json()).erro || msg; } catch (_) { /* resposta não era JSON */ }
        throw new Error(msg);
      }
      ultimosDados = await resp.json();
      caixaErro.hidden = true;
      renderizar();
      const hora = new Date(ultimosDados.gerado_em).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
      status.textContent = `Dados de ${hora} · atualiza a cada ${Math.round(intervalo / 60000)} min`;
    } catch (e) {
      caixaErro.textContent = `Não foi possível atualizar: ${e.message} Os números exibidos podem estar desatualizados.`;
      caixaErro.hidden = false;
      status.textContent = "Falha na última atualização";
    } finally {
      raiz.classList.remove("atualizando");
    }
  }

  function renderizar() {
    if (ultimosDados && typeof window.Painel.render === "function") {
      Chart.defaults.font.family = getComputedStyle(raiz).fontFamily;
      window.Painel.render(ultimosDados);
    }
  }

  raiz.querySelector("[data-atualizar-agora]")?.addEventListener("click", carregar);
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", renderizar);
  new MutationObserver(renderizar).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  setInterval(() => { if (!document.hidden) carregar(); }, intervalo);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) carregar(); });

  window.Painel = {
    fmt, barras, linha, semDados, tabela, lista, grafico, kpi, avisar, seAntigo, diasDesde, SERIES, ORDINAL,
    render: null,
    /** troca parâmetros da URL (ex.: ciclo) e recarrega */
    filtrar(chave, valor) {
      parametros.set(chave, valor);
      history.replaceState(null, "", `?${parametros}`);
      carregar();
    },
    iniciar(render) {
      this.render = render;
      carregar();
    },
  };
})();
