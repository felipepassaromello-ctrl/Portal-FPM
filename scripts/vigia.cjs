// Vigia do Portal FPM: confere o site no ar do jeito que o Felipe usa e lista o que estiver errado, para ser corrigido
// antes de ele perceber. Roda fora do CI (precisa do Playwright com Chromium), pela tarefa agendada do vigia.
//
//   node scripts/vigia.cjs            # imprime os problemas; sai com código 1 se houver algum
//
// Variáveis de ambiente (opcionais):
//   PORTAL_URL                 endereço do portal (o padrão está logo abaixo)
//   CF_ACCESS_CLIENT_ID        Service Token do Cloudflare Access, para o vigia entrar no site protegido;
//   CF_ACCESS_CLIENT_SECRET    os dois cabeçalhos só são mandados para a origem do portal
//
// O que confere:
//   - páginas (index e abas, cias, perfil, mundo) no computador e no iPhone: erro de JavaScript, requisição do próprio
//     site falhando, conteúdo escapando da tela;
//   - edição do dia: digest de hoje (dias úteis, depois das 08:40), com briefing e análise;
//   - e-mail da manhã enviado (dias úteis, depois das 09:00), pelo registro na main (API do GitHub);
//   - áudio do briefing igual ao briefing publicado;
//   - PDFs: cada fato relevante dos últimos 2 dias, entregue antes da última coleta, tem cópia no site
//     (pdf/<protocolo>.pdf) e a cópia abre como PDF;
//   - links "PDF" das companhias apontam para a cópia quando ela existe;
//   - fontes de notícia fora do ar em duas edições seguidas;
//   - execuções recentes do "Atualizar portal" e do e-mail sem falha, e a última coleta da grade feita.
//
// O portal não é mais atualizado de hora em hora. A grade (Brasília) é: dia útil 05:40, 08:01, 13:07 e 18:07; fim de
// semana 09:07, 15:07 e 19:07 (relógio da Cloudflare, worker-relogio/). Entre uma coleta e a próxima o dado fica
// "velho" de propósito: isso não é problema e não é motivo para disparar coleta. O vigia só acusa quando uma coleta
// da grade não aconteceu, falhou ou travou.
const { chromium, devices } = require("playwright");

const PORTAL_PADRAO = "https://portal-fpm.pages.dev";
const SITE = ((process.env.PORTAL_URL || "").trim().replace(/\/+$/, "") || PORTAL_PADRAO) + "/";
const ORIGEM = new URL(SITE).origin;
const API = "https://api.github.com/repos/felipepassaromello-ctrl/Portal-FPM";
const problems = [];
const warn = (area, msg) => problems.push(`[${area}] ${msg}`);

// Cloudflare Access: com o Service Token, o vigia entra sem o código por e-mail. Sem ele (ou com ele vencido), o Access
// redireciona para a tela de login em *.cloudflareaccess.com ou responde 401/403: isso é "o vigia não entrou", não
// "o site caiu".
const ACCESS = process.env.CF_ACCESS_CLIENT_ID && process.env.CF_ACCESS_CLIENT_SECRET
  ? { "CF-Access-Client-Id": process.env.CF_ACCESS_CLIENT_ID, "CF-Access-Client-Secret": process.env.CF_ACCESS_CLIENT_SECRET } : null;
// o token só vai para a origem do portal (comparação pela origem, não pelo começo do texto do endereço)
const doPortal = (u) => { try { return new URL(u).origin === ORIGEM; } catch { return false; } };
const isLogin = (u) => { try { return /(^|\.)cloudflareaccess\.com$/.test(new URL(u).hostname); } catch { return false; } };
let barrado = false;
const barrar = () => { if (!barrado) { barrado = true; warn("acesso", "o vigia não conseguiu entrar (Service Token)"); } };
class Barrado extends Error {}
// todo pedido ao site passa por aqui: leva o Service Token (só para o portal) e reconhece a tela de login do Access.
// O redirecionamento é seguido à mão: o fetch repassaria os cabeçalhos do token ao endereço para onde for mandado.
const siteFetch = async (url, init = {}) => {
  if (barrado) throw new Barrado("sem acesso");
  let r;
  for (let hop = 0, u = url; hop < 5; hop++) {
    r = await fetch(u, { ...init, redirect: "manual", headers: { ...(init.headers || {}), ...(ACCESS && doPortal(u) ? ACCESS : {}) } });
    const loc = r.status >= 300 && r.status < 400 ? r.headers.get("location") : null;
    // com o Service Token, 401 ou 403 da origem do portal é o Access recusando o token (vencido ou fora da política)
    if (ACCESS && doPortal(u) && (r.status === 401 || r.status === 403)) { barrar(); throw new Barrado("sem acesso"); }
    if (!loc) break;
    u = new URL(loc, u).href;
    if (isLogin(u)) { barrar(); throw new Barrado("sem acesso"); }
  }
  return r;
};

const brt = () => new Date(new Date().toLocaleString("en-US", { timeZone: "America/Sao_Paulo" }));
// Grade das coletas, em horário de Brasília: a mesma de worker-relogio/src/index.js. Se mudar lá, mude aqui.
const GRADE = { util: ["05:40", "08:01", "13:07", "18:07"], fds: ["09:07", "15:07", "19:07"] };
// a coleta mais recente da grade que já teve tempo de terminar (folga em minutos), no relógio de Brasília (como brt())
const ultimaColeta = (now, folga = 45) => {
  for (let back = 0; back < 4; back++) {
    const dia = new Date(now.getFullYear(), now.getMonth(), now.getDate() - back);
    const slots = dia.getDay() === 0 || dia.getDay() === 6 ? GRADE.fds : GRADE.util;
    for (const hm of [...slots].reverse()) {
      const [h, m] = hm.split(":").map(Number);
      const t = new Date(dia.getFullYear(), dia.getMonth(), dia.getDate(), h, m);
      if (t.getTime() + folga * 6e4 <= now.getTime()) return t;
    }
  }
  return null;
};
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const { execFileSync } = require("child_process");
const getJson = async (url, accept = "application/vnd.github+json") => {
  if (url.startsWith(API)) {
    // a API do GitHub vai pelo curl: na sessão do vigia, o curl passa pelo proxy autenticado; o fetch do Node sai direto e
    // cai no limite de 60 pedidos por hora sem autenticação (403 "API rate limit exceeded")
    const out = execFileSync("curl", ["-sS", "--max-time", "30", "-H", `Accept: ${accept}`, "-w", "\n%{http_code}", url], { encoding: "utf8" });
    const cut = out.lastIndexOf("\n"), code = out.slice(cut + 1).trim();
    if (code !== "200") throw new Error(`${code} em ${url}`);
    return JSON.parse(out.slice(0, cut));
  }
  const r = await siteFetch(`${url}${url.includes("?") ? "&" : "?"}t=${Date.now()}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${r.status} em ${url}`);
  return r.json();
};

async function checkData() {
  const now = brt(), today = iso(now), hhmm = now.getHours() * 100 + now.getMinutes(), weekday = now.getDay() >= 1 && now.getDay() <= 5;
  const digest = await getJson(`${SITE}data/digest.json`).catch((e) => { if (!(e instanceof Barrado)) warn("dados", `digest não abre: ${e.message}`); });
  if (barrado) return { frs: [], idx: null }; // sem entrar no site, o resto só geraria alarme falso
  if (digest) {
    const ed = String(digest.edition || digest.generated_at || digest.date || "").slice(0, 10);
    if (weekday && hhmm >= 840 && ed && ed < today) warn("edição", `o site ainda mostra a edição de ${ed}`);
    if (!digest.brief?.headline) warn("edição", "o digest publicado não tem briefing");
    const items = digest.items || [];
    const sem = items.filter((it) => !it.summary).length;
    // a análise só roda em dias úteis, de manhã: no fim de semana a edição fica sem análise de propósito
    if (weekday && hhmm >= 840 && items.length && sem / items.length > 0.6) warn("edição", `${sem} de ${items.length} notícias sem análise`);
    // fonte de notícia fora do ar em duas edições seguidas: queda de um dia acontece (a Bloomberg voltou sozinha em
    // 09/11), mas se persistir o feed pode ter mudado de endereço
    const down = (d) => new Set((d?.sources || []).filter((x) => !x.ok).map((x) => x.id || x.name));
    const nowDown = down(digest);
    // a edição anterior que conta é a do dia útil anterior: fonte oficial sem expediente no fim de semana aparece como
    // "ok" no sábado e no domingo, e a falha do Diário Oficial, fora desde 27/11, sumia do alerta toda segunda-feira
    if (nowDown.size && digest.date) {
      const name = (id) => (digest.sources.find((x) => (x.id || x.name) === id) || {}).name || id;
      const err = (id) => (digest.sources.find((x) => (x.id || x.name) === id) || {}).error || "sem detalhe";
      const streak = Object.fromEntries([...nowDown].map((id) => [id, { n: 1, since: digest.date }]));
      const day = new Date(`${digest.date}T12:00:00`);
      for (let k = 0, open = [...nowDown]; k < 12 && open.length; k++) {
        day.setDate(day.getDate() - 1);
        if (day.getDay() === 0 || day.getDay() === 6) continue;
        const prev = down(await getJson(`${SITE}data/archive/${iso(day)}.json`).catch(() => null));
        open = open.filter((id) => prev.has(id) && (streak[id].n++, (streak[id].since = iso(day)), true));
      }
      const long = [...nowDown].filter((id) => streak[id].n >= 2);
      if (long.length) warn("fontes", long.map((id) => `fora do ar há ${streak[id].n} edições de dia útil (desde ${streak[id].since.slice(8, 10)}/${streak[id].since.slice(5, 7)}): ${name(id)} (${id}): ${err(id)}`).join("; "));
    }
    const audio = await getJson(`${SITE}audio/briefing.json`).catch(() => null);
    if (digest.brief?.headline && (!audio || audio.headline !== digest.brief.headline))
      warn("áudio", `o áudio é de outro briefing ("${(audio?.headline || "nenhum").slice(0, 60)}"); o portal está usando a voz do navegador`);
  }
  // feriado nacional: o send_email.py não envia de propósito (mesma lista de scripts/holidays.py)
  let feriado = "";
  try {
    feriado = execFileSync("python3", ["-c", "import sys; sys.path.insert(0, 'scripts'); from datetime import date; from holidays import holiday_name; print(holiday_name(date.fromisoformat(sys.argv[1])) or '')", today], { cwd: require("path").join(__dirname, ".."), encoding: "utf8" }).trim();
  } catch { /* sem Python: confere o e-mail como em qualquer dia útil */ }
  if (weekday && hhmm >= 900 && !feriado) {
    // O registro do envio é lido da main, pela API do GitHub, e não do site: o "Registrar envio" do email.yml comita
    // com o token do workflow, que não dispara publicação, e a próxima coleta depois das 08:52 é a das 13:07. Lendo do
    // site, o vigia acusaria "e-mail não enviado" toda manhã. O site fica de reserva, se a API não responder.
    let erroApi = "";
    const naMain = await getJson(`${API}/contents/site/data/email_sent.json?ref=main`, "application/vnd.github.raw").catch((e) => { erroApi = e.message.split(" em ")[0]; return null; });
    const noSite = naMain?.date === today ? null : await getJson(`${SITE}data/email_sent.json`).catch(() => null);
    const sent = [naMain, noSite].find((x) => x?.date === today) || naMain || noSite;
    if (sent?.date !== today) {
      if (naMain) warn("e-mail", `o e-mail de hoje não consta como enviado (último: ${naMain.date || "nenhum"})`);
      else warn("vigia", `não consegui conferir na main se o e-mail de hoje saiu (API do GitHub: ${erroApi || "sem resposta"}); no site o último envio é de ${noSite?.date || "nenhum"}`);
    }
  }
  // PDFs: fatos relevantes dos últimos 2 dias, entregues até 15 minutos antes da última coleta da grade (o que chegou
  // depois só ganha cópia na próxima coleta: não é falha)
  const idx = await getJson(`${SITE}pdf/index.json`).catch(() => null);
  if (!idx) warn("pdf", "pdf/index.json não existe: o site não tem cópias dos PDFs da CVM");
  const month = await getJson(`${SITE}data/cias/mes/${today.slice(0, 7)}.json`).catch(() => []);
  const since = iso(new Date(now.getTime() - 2 * 864e5));
  const coleta = ultimaColeta(now, 30);
  const limit = new Date((coleta ? coleta.getTime() : now.getTime() - 12 * 36e5) - 15 * 6e4);
  const frs = month.filter((d) => d.c === "Fato Relevante" && d.d >= since && new Date(`${d.d}T${d.h || "00:00"}:00`) < limit);
  const missing = frs.filter((d) => !idx || !idx[d.id]);
  if (idx && missing.length) warn("pdf", `${missing.length} de ${frs.length} fatos relevantes recentes sem cópia no site: ${missing.slice(0, 8).map((d) => `${d.n} ${d.id}`).join("; ")}`);
  for (const d of frs.filter((d) => idx?.[d.id]).slice(0, 5)) {
    const r = await siteFetch(`${SITE}pdf/${d.id}.pdf`).catch(() => null);
    if (barrado) break;
    const head = r?.ok ? Buffer.from(await r.arrayBuffer()).subarray(0, 5).toString() : "";
    if (head !== "%PDF-") warn("pdf", `a cópia de ${d.n} (${d.id}) não abre como PDF (HTTP ${r?.status ?? "sem resposta"})`);
  }
  return { frs, idx };
}

async function checkRuns() {
  for (const wf of ["update.yml", "email.yml"]) {
    const j = await getJson(`${API}/actions/workflows/${wf}/runs?per_page=20`).catch((e) => { warn("vigia", `não consegui ler as execuções de ${wf}: ${e.message}`); return null; });
    if (!j) continue;
    const bad = j.workflow_runs.filter((r) => r.conclusion === "failure" && Date.now() - new Date(r.created_at) < 864e5);
    for (const r of bad) warn("execução", `${r.name} #${r.run_number} falhou (${r.html_url})`);
    const stuck = j.workflow_runs.filter((r) => r.status !== "completed" && Date.now() - new Date(r.created_at) > 45 * 6e4);
    for (const r of stuck) warn("execução", `${r.name} #${r.run_number} está há mais de 45 minutos sem terminar (${r.html_url})`);
    if (wf === "update.yml") {
      // A última coleta da grade aconteceu? Vale qualquer execução criada desde 10 minutos antes do horário (a do
      // relógio, a de um push de rotina ou uma à mão) que deu certo ou ainda está rodando. Dado "velho" entre duas
      // coletas da grade não é problema: só a coleta que não rodou é.
      const now = brt(), slot = ultimaColeta(now);
      if (slot) {
        const desde = Date.now() - (now.getTime() - slot.getTime()) - 10 * 6e4;
        const rodou = j.workflow_runs.some((r) => new Date(r.created_at).getTime() >= desde && (r.status !== "completed" || r.conclusion === "success"));
        const quando = `${iso(slot) === iso(now) ? "" : `de ${String(slot.getDate()).padStart(2, "0")}/${String(slot.getMonth() + 1).padStart(2, "0")} `}das ${String(slot.getHours()).padStart(2, "0")}:${String(slot.getMinutes()).padStart(2, "0")}`;
        if (!rodou) warn("execução", `a coleta ${quando} não rodou (relógio da Cloudflare ou GitHub Actions com problema): dispare o update.yml à mão`);
      }
    }
  }
}

async function checkPages(pdf) {
  if (barrado) return;
  const b = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const pages = ["index.html", "index.html#feed", "index.html#deals", "index.html#leads", "index.html#ofertas", "index.html#base",
    "index.html#official", "index.html#agenda", "cias.html", "cias.html#cia/9512", "mundo.html", "mundo.html#n/k9512"];
  const fr = pdf.frs.find((d) => pdf.idx?.[d.id]);
  if (fr) pages.push(`cias.html#cia/${fr.k}`);
  for (const [dev, opts] of [["computador", { viewport: { width: 1440, height: 900 } }], ["iPhone", { ...devices["iPhone 13"], deviceScaleFactor: 1 }]]) {
    // Sem service worker: depois de instalado, o sw.js do portal refaz os pedidos por conta própria, fora do route()
    // abaixo, e eles sairiam sem o Service Token (cairiam na tela de login do Access). O vigia testa o site no ar, a
    // cada visita com o navegador limpo; o modo offline, que é o que o service worker dá, nunca foi conferido aqui.
    const ctx = await b.newContext({ ...opts, serviceWorkers: "block" });
    // o Service Token vai só nos pedidos ao portal (extraHTTPHeaders no contexto mandaria também para fontes e cotações)
    if (ACCESS) await ctx.route((u) => u.origin === ORIGEM, (route) => route.continue({ headers: { ...route.request().headers(), ...ACCESS } }));
    for (const url of pages) {
      // o Mundo é pesado sem placa de vídeo: uma carga por aparelho (o mapa no computador, o link de companhia no iPhone)
      if (url.startsWith("mundo.html") && (url.includes("#n/") ? dev !== "iPhone" : dev === "iPhone")) continue;
      const p = await ctx.newPage();
      const errs = [], failed = [];
      p.on("pageerror", (e) => errs.push(e.message.slice(0, 140)));
      p.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|ERR_|CERT|fonts\.g|brapi/.test(m.text())) errs.push(m.text().slice(0, 140)); });
      p.on("response", (r) => { if (r.url().startsWith(SITE) && r.status() >= 400) failed.push([r.status(), r.url()]); });
      try {
        const resp = await p.goto(SITE + url, { waitUntil: "load", timeout: 45000 });
        await p.waitForTimeout(3500);
        if (isLogin(p.url()) || (ACCESS && resp && (resp.status() === 401 || resp.status() === 403))) { barrar(); await p.close(); break; }
      } catch (e) {
        warn("página", `${url} (${dev}) não carregou: ${e.message.slice(0, 100)}`);
        await p.close();
        continue;
      }
      const wide = await p.evaluate(() => {
        const W = document.documentElement.clientWidth;
        if (document.documentElement.scrollWidth <= W + 1) return "";
        const el = [...document.querySelectorAll("body *")].find((n) => { const r = n.getBoundingClientRect(); return r.width > 0 && r.right > W + 2 && getComputedStyle(n).position !== "fixed"; });
        return el ? `${el.tagName.toLowerCase()}.${String(el.className).split(" ")[0]}` : "?";
      });
      if (url.startsWith("mundo.html")) {
        // o Mundo pode falhar sem erro de JavaScript (mapa não monta, aviso de WebGL, link que não abre o painel)
        await p.waitForTimeout(6000);
        const m = await p.evaluate(() => ({
          loading: document.body.classList.contains("loading"),
          empty: !document.querySelector("#m-empty")?.hidden ? (document.querySelector("#m-empty")?.textContent || "").slice(0, 90) : "",
          sub: document.querySelector("#m-sub")?.textContent || "",
          panel: document.querySelector("#m-panel") && !document.querySelector("#m-panel").hidden ? document.querySelector("#m-panel h2")?.textContent || "" : "",
          canvas: document.querySelector("#map")?.width || 0,
        }));
        if (m.empty) warn("mundo", `${url} (${dev}): o mapa não abriu: "${m.empty}"`);
        else if (m.loading || !m.canvas || !/companhias/.test(m.sub)) warn("mundo", `${url} (${dev}): o mapa não terminou de montar`);
        else if (url.includes("#n/") && !m.panel) warn("mundo", `${url} (${dev}): o link da companhia não abriu o painel`);
      }
      if (errs.length) warn("página", `${url} (${dev}): erro de JavaScript: ${[...new Set(errs)].slice(0, 2).join(" | ")}`);
      // a hospedagem às vezes devolve 503 por um instante: só vale a falha que se repete numa segunda tentativa
      const still = [];
      for (const [code, u] of failed) {
        await new Promise((ok) => setTimeout(ok, 5000));
        const r2 = await siteFetch(u, { cache: "no-store" }).catch(() => null);
        if (barrado) break;
        if (!r2 || r2.status >= 400) still.push(`${r2 ? r2.status : code} ${u.replace(SITE, "")}`);
      }
      if (still.length) warn("página", `${url} (${dev}): ${[...new Set(still)].slice(0, 3).join(", ")}`);
      if (wide) warn("página", `${url} (${dev}): conteúdo escapando da tela (${wide})`);
      if (fr && url === `cias.html#cia/${fr.k}` && dev === "iPhone") {
        // o link "PDF" do fato relevante tem de abrir a cópia do site, não a CVM
        const link = p.locator(`a[href*="${fr.id}"]:visible`).first(); // o perfil repete o link em abas escondidas
        if (await link.count()) {
          const [pop] = await Promise.all([ctx.waitForEvent("page", { timeout: 15000 }).catch(() => null), link.click().catch(() => null)]);
          await p.waitForTimeout(1500);
          const href = await link.getAttribute("href");
          if (!String(href).includes(`pdf/${fr.id}.pdf`)) warn("pdf", `o link "PDF" de ${fr.n} (${fr.id}) ainda abre a CVM, não a cópia do site`);
          if (pop) await pop.close();
        }
      }
      await p.close();
    }
    await ctx.close();
    if (barrado) break;
  }
  await b.close();
}

(async () => {
  const pdf = await checkData().catch((e) => { warn("vigia", `checagem de dados falhou: ${e.message}`); return { frs: [], idx: null }; });
  await checkRuns().catch((e) => warn("vigia", `checagem das execuções falhou: ${e.message}`));
  await checkPages(pdf).catch((e) => warn("vigia", `checagem das páginas falhou: ${e.message}`));
  if (!problems.length) {
    console.log("Vigia: nenhum problema encontrado.");
    return;
  }
  console.log(`Vigia: ${problems.length} problema(s):`);
  for (const p of problems) console.log(" - " + p);
  process.exitCode = 1;
})();
