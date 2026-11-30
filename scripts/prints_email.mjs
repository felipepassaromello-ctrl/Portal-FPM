#!/usr/bin/env node
// Prints da prévia do e-mail: node scripts/prints_email.mjs docs/prints/email/depois
// Fotografa cada .html da pasta em 700 px (computador) e 390 px (celular), no claro e no escuro. Não envia nada.
// O escuro aqui é o que um leitor que respeita a preferência mostra (Apple Mail, iOS); o Gmail no celular e o
// Outlook de mesa invertem as cores por conta própria e não dá para simular isso no navegador.
import { createRequire } from "node:module";
import { readdirSync } from "node:fs";
import path from "node:path";
const { chromium } = createRequire(import.meta.url)("playwright");
const dir = path.resolve(process.argv[2] || "docs/prints/email/depois");
const browser = await chromium.launch();
for (const arq of readdirSync(dir).filter((f) => f.endsWith(".html"))) {
  for (const [nome, w, dsf] of [["desktop", 700, 1], ["celular", 390, 2]]) {
    for (const tema of ["claro", "escuro"]) {
      const ctx = await browser.newContext({ viewport: { width: w, height: 800 }, deviceScaleFactor: dsf, colorScheme: tema === "escuro" ? "dark" : "light" });
      const page = await ctx.newPage();
      await page.goto("file://" + path.join(dir, arq));
      const out = path.join(dir, `${arq.replace(".html", "")}-${nome}-${tema}.png`);
      await page.screenshot({ path: out, fullPage: true });
      console.log("ok", path.relative(process.cwd(), out));
      await ctx.close();
    }
  }
}
await browser.close();
