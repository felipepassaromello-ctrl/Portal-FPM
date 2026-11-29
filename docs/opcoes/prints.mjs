#!/usr/bin/env node
// Prints das maquetes de direção visual: node docs/opcoes/prints.mjs [números, ex.: 1 3]
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";
const { chromium } = createRequire(import.meta.url)("playwright");
const aqui = path.dirname(fileURLToPath(import.meta.url));
const quais = process.argv.slice(2).length ? process.argv.slice(2) : ["1", "2", "3", "4", "5", "3a", "3b", "3c"];
const browser = await chromium.launch();
for (const n of quais) {
  for (const [ap, opts] of [["desktop", { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 }], ["iphone", { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }]]) {
    const page = await (await browser.newContext(opts)).newPage();
    page.on("pageerror", (e) => console.log("ERRO", n, e.message));
    await page.goto("file://" + path.join(aqui, `opcao-${n}.html`));
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(400);
    await page.screenshot({ path: path.join(aqui, "prints", `opcao-${n}-${ap}.png`) });
    await page.screenshot({ path: path.join(aqui, "prints", `opcao-${n}-${ap}-inteira.png`), fullPage: true });
    await page.context().close();
  }
  console.log("ok", n);
}
await browser.close();
