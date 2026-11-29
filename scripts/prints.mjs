#!/usr/bin/env node
// Prints do portal para comparar antes e depois de uma mudança visual.
//
//   cd site && python3 -m http.server 8765      (em outro terminal)
//   node scripts/prints.mjs docs/prints/3a/antes   [http://localhost:8765] [filtro, ex.: "leitor|mundo"]
//
// Tira cada tela no computador (1440x900) e no iPhone 13 (390x844), no tema claro; Briefing, Notícias e o perfil de
// uma companhia saem também no escuro. Companhias, Pessoas e o Mundo precisam de site/data/cias/ (gerado no CI;
// dá para copiar do site publicado). Não mexe em nada do site.
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const out = process.argv[2] || "docs/prints/3a/antes";
const base = (process.argv[3] || "http://localhost:8765").replace(/\/$/, "");
const so = process.argv[4] ? new RegExp(process.argv[4]) : null; // 3º argumento: só as telas cujo nome casa
const CIA = "9512"; // Petrobras
const PESSOA = "rodolfo-villela-marino";

// nome, endereço, o que fazer depois de carregar, sai também no escuro?
const TELAS = [
  ["01-briefing", "index.html", null, true],
  ["02-noticias", "index.html#feed", null, true],
  ["03-leitor", "index.html#feed", (p) => p.locator("#view-feed .news").first().click(), false],
  ["04-deals", "index.html#deals", null, false],
  ["05-leads", "index.html#leads", null, false],
  ["06-base", "index.html#base", null, false],
  ["07-ofertas", "index.html#ofertas", null, false],
  ["08-agenda", "index.html#agenda", null, false],
  ["09-oficiais", "index.html#official", null, false],
  ["16-desde-as-8h", "index.html#later", null, false],
  ["17-fontes", "index.html#sources", null, false],
  ["10-busca", "index.html", (p) => p.evaluate(() => document.querySelector("#cmdk")?.showModal()), false],
  ["11-companhias", "cias.html", null, false],
  ["12-companhia", `cias.html#cia/${CIA}`, null, true],
  ["13-pessoas", "cias.html#pessoas", null, false],
  ["14-pessoa", `cias.html#pessoa/${PESSOA}`, null, false],
  ["15-mundo", "mundo.html", null, false],
];
const APARELHOS = [
  ["desktop", { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 }],
  ["iphone", { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }],
];

mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
let falhas = 0;
async function tirar(ctx, ap, tema, [nome, url, depois]) {
  const page = await ctx.newPage();
  const erros = [];
  page.on("pageerror", (e) => erros.push(e.message));
  try {
    await page.goto(`${base}/${url}`, { waitUntil: "networkidle", timeout: 90000 });
    await page.waitForTimeout(nome.includes("mundo") ? 16000 : 1500);
    // a aba entra com um fade: só fotografa com ela inteira na tela
    await page.waitForFunction(() => { const v = document.querySelector(".view:not([hidden])"); return !v || getComputedStyle(v).opacity === "1"; }, null, { timeout: 15000 }).catch(() => {});
    if (depois) { await depois(page); await page.waitForTimeout(700); }
    const arq = `${out}/${nome}-${ap}${tema === "escuro" ? "-escuro" : ""}.png`;
    await page.screenshot({ path: arq, timeout: 120000 });
    console.log("ok  ", arq, erros.length ? `(erros: ${erros.join(" | ")})` : "");
  } catch (e) { falhas++; console.log("FALHA", nome, ap, tema, e.message.split("\n")[0]); }
  await page.close();
}
const contexto = async (opts, tema) => {
  const ctx = await browser.newContext({ ...opts, colorScheme: tema === "escuro" ? "dark" : "light", locale: "pt-BR", timezoneId: "America/Sao_Paulo" });
  await ctx.addInitScript((t) => { try { localStorage.setItem("n1:theme", JSON.stringify(t)); } catch {} }, tema === "escuro" ? "dark" : "light");
  return ctx;
};
const quer = (t) => !so || so.test(t[0]);
const ehMundo = (t) => t[0].includes("mundo");
for (const [ap, opts] of APARELHOS) {
  for (const tema of ["claro", "escuro"]) {
    const ctx = await contexto(opts, tema);
    for (const t of TELAS) if (quer(t) && !ehMundo(t) && (tema === "claro" || t[3])) await tirar(ctx, ap, tema, t);
    await ctx.close();
  }
}
// o Mundo por último: o 3D ocupa o navegador e atrasaria as telas seguintes
for (const [ap, opts] of APARELHOS) {
  const ctx = await contexto(opts, "claro");
  for (const t of TELAS) if (quer(t) && ehMundo(t)) await tirar(ctx, ap, "claro", t);
  await ctx.close();
}
await browser.close();
process.exit(falhas ? 1 : 0);
