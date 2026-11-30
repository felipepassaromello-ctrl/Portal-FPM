// Preenche as variações 3a, 3b e 3c com os dados do dia (dados.js). O desenho de cada uma fica no CSS da página.
(() => {
  const D = window.DADOS, $ = (s) => document.querySelector(s), c = D.contagem;
  const por = (id, html) => { const el = $(id); if (el) el.innerHTML = html; };
  const pct = (x) => (x > 0 ? "+" : "−") + Math.abs(x).toFixed(2).replace(".", ",") + "%";
  const curto = (v) => v.replace("cerca de ", "").replace(/ \(.*/, "").replace("bilhões", "bi").replace("milhões", "mi").replace(/^Dívida de (\S+ \S+).*/, "$1");
  const abas = [["Briefing"], ["Notícias", c.noticias], ["Desde as 8h", D.desde8_total], ["Agenda"], ["Deals"], ["Leads", c.leads], ["Companhias"], ["Mundo"]];
  por("#nav", abas.map(([n, q], i) => `<a href="#"${i ? "" : ' aria-current="page"'}>${n}${q != null ? `<span>${q}</span>` : ""}</a>`).join(""));
  por("#quando", `${D.dataLonga}, edição fechada às ${D.atualizado}`);
  por("#m-rotulo", `Manchete · ${D.manchete_cat}`);
  por("#m-titulo", D.manchete);
  por("#m-resumo", `${D.manchete_resumo} ${D.manchete_porque}`);
  por("#m-pe", `${D.manchete_fonte}, ${D.manchete_hora}`);
  por("#essencial", D.essencial.slice(1, 7).map((e, i) => `<li><span class="n">${i + 2}</span><span class="t">${e.t}<small>${e.fonte}</small></span></li>`).join(""));
  const W = 88, H = 26;
  const linha = (s) => { const lo = Math.min(...s), hi = Math.max(...s); return s.map((v, i) => `${((i / (s.length - 1)) * W).toFixed(1)},${(H - 2 - ((v - lo) / (hi - lo || 1)) * (H - 4)).toFixed(1)}`).join(" "); };
  por("#mercados", D.mercados.map((m) => `<li class="${m.chg >= 0 ? "sobe" : "cai"}"><span class="nm">${m.n}<small>${m.v}</small></span><svg viewBox="0 0 ${W} ${H}" aria-hidden="true"><polyline points="${linha(m.spark)}"/></svg><span class="vl">${m.v}</span><span class="ch">${pct(m.chg)}</span></li>`).join(""));
  por("#agenda", D.agenda.map((a) => `<li><span class="d">${a.data}</span><span class="t">${a.cia}</span><span class="v">${a.tipo}</span></li>`).join(""));
  por("#desde8", D.desde8.slice(0, 4).map((n) => `<li><span class="d">${n.hora}</span><span class="t">${n.t}<small>${n.fonte}</small></span></li>`).join(""));
  const vistos = new Set();
  por("#deals", D.deals.filter((x) => x.comprador.length < 20 && !vistos.has(x.comprador) && vistos.add(x.comprador)).slice(0, 4)
    .map((x) => `<li><span class="d">${x.data}</span><span class="t">${x.comprador} compra ${x.alvo}</span><span class="v">${curto(x.valor)}</span></li>`).join(""));
  por("#mais-noticias", `Todas as ${c.noticias} notícias`);
  por("#mais-desde8", `Todas as ${D.desde8_total}`);
  por("#mais-deals", `${c.deals_semana} deals na semana`);
})();
