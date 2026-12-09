# Relógio do Portal FPM (Cloudflare Worker)

Um Worker com Cron Triggers que dispara, no GitHub Actions, as coletas (`update.yml`) e o envio do e-mail
(`email.yml`). Ele substitui o `relogio.yml`, que mantinha um job do Actions dormindo quase 24 horas por dia: de
graça enquanto o repositório era público, cerca de 44 mil minutos por mês num repositório privado.

O Worker não guarda nem lê dado nenhum do portal. Ele só faz um pedido ao GitHub em cada horário da grade.

## Grade (horário de Brasília)

| Quando | Horário | O que dispara |
|---|---|---|
| Segunda a sexta | 05:40 | coleta (edição da manhã) |
| Segunda a sexta | 08:01 | coleta que fecha a edição do dia, antes da análise das 08:15 |
| Segunda a sexta | 08:51 | `email.yml`, que espera até 08:52 em ponto para enviar |
| Segunda a sexta | 09:32 | `email.yml` de reserva (só envia se o das 08:52 não saiu) |
| Segunda a sexta | 13:07 | coleta |
| Segunda a sexta | 18:07 | coleta |
| Sábado e domingo | 09:07, 15:07, 19:07 | coleta |

O cron da Cloudflare é sempre em UTC, e Brasília é UTC-3 o ano todo (sem horário de verão): 05:40 em Brasília é
08:40 UTC. As expressões em UTC ficam em `wrangler.toml` e só acordam o Worker; o que cada horário faz está na tabela
`GRADE` de `src/index.js`, em horário de Brasília. Para mudar a grade, mude os dois arquivos e rode `npm test`, que
confere se um bate com o outro.

Feriado conta como dia útil para a coleta. O e-mail não sai em feriado porque o `scripts/send_email.py` decide isso,
como sempre.

## Como instalar (uma vez)

1. **Token do GitHub** (fine-grained, o mais restrito possível). Em *GitHub → Settings → Developer settings →
   Personal access tokens → Fine-grained tokens → Generate new token*:
   - *Resource owner*: a conta dona do repositório;
   - *Repository access*: **Only select repositories** → `Portal-FPM`;
   - *Repository permissions*: **Actions: Read and write**. Nada mais (o GitHub marca *Metadata: Read-only* sozinho);
   - *Expiration*: até 1 ano. **Anote a data na agenda**: quando o token vence, as coletas e o e-mail param de ser
     disparados (o aviso aparece nos logs do Worker como `o GitHub respondeu 401`).
2. **Publicar o Worker**, nesta pasta, com a conta da Cloudflare:
   ```bash
   npm install
   ```
   ```bash
   npx wrangler login
   ```
   ```bash
   npx wrangler deploy
   ```
3. **Cadastrar o token como segredo do Worker** (o comando pede o valor; ele não aparece na tela nem fica em arquivo):
   ```bash
   npx wrangler secret put GITHUB_TOKEN
   ```

O token não entra no repositório, nem em `wrangler.toml`, nem nos segredos do GitHub: só no Worker.

## Como testar

- Sem publicar nada: `npm test` (grade, conversão de horário, novas tentativas) e `npx wrangler deploy --dry-run`.
- Depois de publicado: painel da Cloudflare → *Workers & Pages → portal-fpm-relogio → Settings → Trigger Events*
  mostra os três crons e as últimas execuções; em *Logs* cada execução deixa uma linha, por exemplo
  `13:07 coleta: disparado.` No GitHub, a execução aparece em *Actions → Atualizar portal* como disparada à mão
  (workflow_dispatch).
- Para ver o que o Worker faria num horário, sem esperar: `npx wrangler dev --test-scheduled` e, em outro terminal,
  ```bash
  curl "http://localhost:8787/__scheduled?cron=7+16+*+*+*"
  ```
  O teste local usa a hora de agora, não a do cron pedido: fora de um horário da grade, a resposta é `nada na grade`.

## O que acontece quando algo falha

- **O GitHub não responde ou devolve erro passageiro:** o Worker tenta de novo 3 vezes (depois de 5, 15 e 45 segundos).
- **Token vencido ou sem permissão (401, 403, 404, 422):** a execução do Worker termina com erro, que fica nos logs.
  Nesse dia, o `update.yml` tem um agendamento de reserva do próprio GitHub às 08:20 (que só coleta se a das 08:01
  não aconteceu), o `email.yml` tem dois, às 08:52 e às 09:32 (que só enviam se o e-mail ainda não saiu), e o vigia
  avisa que a coleta do horário não rodou. O que acontece em cada caso está no README da raiz, em "Se o Worker ou o
  token dele estiverem fora".
- **A coleta disparada pelo relógio falha na publicação:** o `republicar.yml` dispara de novo uma vez, 5 minutos
  depois (as execuções do relógio aparecem como "Atualizar portal (relogio)").
- **Duas coletas quase juntas** (o relógio e um push de rotina): o `update.yml` percebe que acabou de coletar e a
  segunda termina em segundos, sem gastar a coleta.

## Limites do plano gratuito da Cloudflare

Três Cron Triggers (o plano gratuito aceita 5 por conta) e 10 disparos por dia útil: muito abaixo de qualquer limite
do Workers Free.
