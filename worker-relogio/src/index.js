// Relógio do Portal FPM.
//
// Dispara, por workflow_dispatch, as coletas (update.yml) e o envio do e-mail (email.yml) nos horários da GRADE.
// Substitui o relogio.yml (um job do Actions que dormia quase 24h por dia) e os agendamentos do próprio GitHub, que
// atrasam horas e pulam execuções. Aqui não se gasta nenhum minuto do Actions para esperar.
//
// Segredo: GITHUB_TOKEN (token fine-grained, só este repositório, só Actions: Read and write). Ver README.md.
// O log traz só horário, tarefa e código de resposta. O token nunca é escrito em log.

// Horários de Brasília. "util" = segunda a sexta (feriado conta como dia útil: a coleta roda, e é o send_email.py
// que decide não enviar em feriado). "fds" = sábado e domingo.
export const GRADE = {
  util: {
    "05:40": "coleta",
    "08:01": "coleta",        // fecha a edição do dia antes da análise das 08:15
    "08:51": "email",         // o email.yml espera até 08:52 em ponto para enviar
    "09:32": "email-reserva", // só envia se o das 08:52 não saiu; avisa a própria conta se a edição não existe
    "13:07": "coleta",
    "18:07": "coleta",
  },
  fds: {
    "09:07": "coleta",
    "15:07": "coleta",
    "19:07": "coleta",
  },
};

const TAREFAS = {
  coleta: { workflow: "update.yml", inputs: { origem: "relogio" } },
  email: { workflow: "email.yml", inputs: {} },
  "email-reserva": { workflow: "email.yml", inputs: { reserva: "true" } },
};

const BRT_MS = -3 * 60 * 60 * 1000; // Brasília = UTC-3, sem horário de verão desde 2019

/** O que fazer no instante agendado (ms desde 1970, UTC): nome da tarefa ou null. */
export function tarefaDe(scheduledTime) {
  const t = new Date(scheduledTime + BRT_MS); // os campos UTC deste objeto são a hora de Brasília
  const dia = t.getUTCDay(); // 0 = domingo
  const hhmm = `${String(t.getUTCHours()).padStart(2, "0")}:${String(t.getUTCMinutes()).padStart(2, "0")}`;
  const grade = dia === 0 || dia === 6 ? GRADE.fds : GRADE.util;
  return { hhmm, tarefa: grade[hhmm] || null };
}

const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));

/** workflow_dispatch com até 4 tentativas (espera de 5, 15 e 45 s). Devolve o último código de resposta. */
export async function disparar(env, nome, { fetchFn = fetch, pausas = [5000, 15000, 45000] } = {}) {
  const { workflow, inputs } = TAREFAS[nome];
  const url = `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${workflow}/dispatches`;
  let status = 0;
  for (let i = 0; i <= pausas.length; i++) {
    try {
      const r = await fetchFn(url, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GITHUB_TOKEN}`,
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "portal-fpm-relogio",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ ref: env.GITHUB_REF || "main", inputs }),
      });
      status = r.status;
      if (r.status === 204) return status;
      // 401, 403, 404 e 422: token vencido ou sem permissão, workflow ou campo que não existe. Repetir não resolve.
      if ([401, 403, 404, 422].includes(r.status) && !r.headers.get("retry-after")) break;
    } catch {
      status = 0; // falha de rede
    }
    if (i < pausas.length) await espera(pausas[i]);
  }
  return status;
}

export default {
  async scheduled(controller, env, ctx) {
    const { hhmm, tarefa } = tarefaDe(controller.scheduledTime);
    if (!tarefa) {
      console.log(`${hhmm}: nada na grade.`);
      return;
    }
    if (!env.GITHUB_TOKEN) throw new Error("Falta o segredo GITHUB_TOKEN (npx wrangler secret put GITHUB_TOKEN).");
    const status = await disparar(env, tarefa);
    if (status !== 204) {
      // o erro aparece no painel da Cloudflare (Workers → portal-fpm-relogio → Logs) como invocação com falha
      throw new Error(`${hhmm} ${tarefa}: o GitHub respondeu ${status || "sem resposta"}.`);
    }
    console.log(`${hhmm} ${tarefa}: disparado.`);
  },

  // sem endereço público (workers_dev = false); se alguém ligar uma rota por engano, não responde nada útil
  async fetch() {
    return new Response("Not found", { status: 404 });
  },
};
