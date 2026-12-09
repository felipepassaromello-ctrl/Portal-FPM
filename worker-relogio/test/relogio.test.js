import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { GRADE, tarefaDe, disparar } from "../src/index.js";

const utc = (s) => Date.parse(s + "Z");

test("horários de Brasília viram a tarefa certa", () => {
  // 09/12/2026 é quarta-feira; 12/12 é sábado; 13/12 é domingo
  assert.deepEqual(tarefaDe(utc("2026-12-09T08:40:00")), { hhmm: "05:40", tarefa: "coleta" });
  assert.equal(tarefaDe(utc("2026-12-09T11:01:00")).tarefa, "coleta");
  assert.equal(tarefaDe(utc("2026-12-09T11:51:00")).tarefa, "email");
  assert.equal(tarefaDe(utc("2026-12-09T12:32:00")).tarefa, "email-reserva");
  assert.equal(tarefaDe(utc("2026-12-09T16:07:00")).tarefa, "coleta");
  assert.equal(tarefaDe(utc("2026-12-09T21:07:00")).tarefa, "coleta");
  assert.equal(tarefaDe(utc("2026-12-12T12:07:00")).tarefa, "coleta");
  assert.equal(tarefaDe(utc("2026-12-13T22:07:00")).tarefa, "coleta");
});

test("horário acordado fora da grade não faz nada", () => {
  assert.equal(tarefaDe(utc("2026-12-09T12:07:00")).tarefa, null); // 09:07 de dia útil
  assert.equal(tarefaDe(utc("2026-12-09T11:32:00")).tarefa, null); // 08:32
  assert.equal(tarefaDe(utc("2026-12-09T12:01:00")).tarefa, null); // 09:01
  assert.equal(tarefaDe(utc("2026-12-12T16:07:00")).tarefa, null); // 13:07 de sábado
  assert.equal(tarefaDe(utc("2026-12-12T11:51:00")).tarefa, null); // sem e-mail no fim de semana
});

// expande "a,b" e "MON-FRI" das expressões do wrangler.toml e simula uma semana inteira, minuto a minuto
test("os crons do wrangler.toml acordam o Worker em todos os horários da grade, e em nenhum outro que faça algo", () => {
  const toml = readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8");
  const crons = [...toml.split("[triggers]")[1].matchAll(/^\s*"([^"]+)"/gm)].map((m) => m[1]);
  assert.ok(crons.length >= 1 && crons.length <= 5, "no máximo 5 Cron Triggers no plano gratuito");
  const DIAS = { SUN: 0, MON: 1, TUE: 2, WED: 3, THU: 4, FRI: 5, SAT: 6 };
  const lista = (campo, max, nomes) => {
    if (campo === "*") return null;
    const out = new Set();
    for (const parte of campo.split(",")) {
      const [a, b] = parte.split("-").map((x) => (nomes && x in nomes ? nomes[x] : Number(x)));
      assert.ok(Number.isInteger(a) && a <= max, `campo de cron não entendido: ${campo}`);
      for (let v = a; v <= (b ?? a); v++) out.add(v);
    }
    return out;
  };
  const regras = crons.map((c) => {
    const [mi, h, dom, mon, dow] = c.split(/\s+/);
    assert.equal(dom, "*"); assert.equal(mon, "*");
    // dia da semana só por nome: na Cloudflare os números vão de 1 (domingo) a 7, diferente do cron comum
    assert.ok(dow === "*" || /^[A-Z,-]+$/.test(dow), `use nomes de dia da semana: ${c}`);
    return { mi: lista(mi, 59), h: lista(h, 23), dow: lista(dow, 6, DIAS) };
  });
  const feitos = [];
  const ini = utc("2026-12-07T00:00:00"); // segunda-feira, 00:00 UTC
  for (let m = 0; m < 7 * 24 * 60; m++) {
    const ts = ini + m * 60000, d = new Date(ts);
    const acorda = regras.some((r) => (!r.mi || r.mi.has(d.getUTCMinutes())) && (!r.h || r.h.has(d.getUTCHours())) && (!r.dow || r.dow.has(d.getUTCDay())));
    const { hhmm, tarefa } = tarefaDe(ts);
    const b = new Date(ts - 3 * 3600e3).getUTCDay();
    const naGrade = (b === 0 || b === 6 ? GRADE.fds : GRADE.util)[hhmm];
    if (naGrade) assert.ok(acorda, `nenhum cron acorda o Worker às ${hhmm} (dia ${b})`);
    if (acorda && tarefa) feitos.push(tarefa);
  }
  const n = (t) => feitos.filter((x) => x === t).length;
  assert.equal(n("coleta"), 5 * 4 + 2 * 3);
  assert.equal(n("email"), 5);
  assert.equal(n("email-reserva"), 5);
});

const envFalso = { GITHUB_REPO: "dono/repo", GITHUB_REF: "main", GITHUB_TOKEN: "segredo-de-teste" };
const resposta = (status, headers = {}) => ({ status, headers: new Headers(headers) });

test("dispara o workflow certo, com os campos certos", async () => {
  const pedidos = [];
  const fetchFn = async (url, init) => { pedidos.push({ url, init }); return resposta(204); };
  assert.equal(await disparar(envFalso, "coleta", { fetchFn }), 204);
  assert.equal(await disparar(envFalso, "email-reserva", { fetchFn }), 204);
  assert.equal(pedidos[0].url, "https://api.github.com/repos/dono/repo/actions/workflows/update.yml/dispatches");
  assert.deepEqual(JSON.parse(pedidos[0].init.body), { ref: "main", inputs: { origem: "relogio" } });
  assert.equal(pedidos[0].init.headers.Authorization, "Bearer segredo-de-teste");
  assert.equal(pedidos[1].url, "https://api.github.com/repos/dono/repo/actions/workflows/email.yml/dispatches");
  assert.deepEqual(JSON.parse(pedidos[1].init.body), { ref: "main", inputs: { reserva: "true" } });
});

test("tenta de novo em erro passageiro e desiste em erro de permissão", async () => {
  let n = 0;
  const instavel = async () => { n++; if (n === 1) throw new Error("rede"); return resposta(n === 2 ? 502 : 204); };
  assert.equal(await disparar(envFalso, "coleta", { fetchFn: instavel, pausas: [0, 0, 0] }), 204);
  assert.equal(n, 3);
  n = 0;
  assert.equal(await disparar(envFalso, "coleta", { fetchFn: async () => { n++; return resposta(401); }, pausas: [0, 0, 0] }), 401);
  assert.equal(n, 1);
  n = 0;
  assert.equal(await disparar(envFalso, "coleta", { fetchFn: async () => { n++; return resposta(500); }, pausas: [0, 0, 0] }), 500);
  assert.equal(n, 4);
});
