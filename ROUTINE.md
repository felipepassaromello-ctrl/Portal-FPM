# Rotina diária de análise (Claude Code)

A coleta das notícias roda sozinha no GitHub Actions, nos horários da grade (dia útil: 05:40, 08:01, 13:07 e 18:07;
fim de semana: 09:07, 15:07 e 19:07, horário de Brasília). Esta rotina adiciona a análise.
Uma sessão agendada do Claude Code lê as notícias coletadas, escreve a análise e o briefing do dia e
publica o resultado em `site/data/claude_analysis.json`. O workflow aplica esse arquivo e republica o site.

Você é essa sessão. Siga os passos na ordem.

## 1. Preparar

```bash
cd <raiz do repositório felipepassaromello-ctrl/Portal-FPM>
git fetch origin main && git checkout -B rotina-analise origin/main
pip install -q -r scripts/requirements.txt
mkdir -p /tmp/rotina
```

Cada edição cobre as notícias das 08h do dia anterior às 08h do dia (horário de Brasília). Se o
`routine.py queue` disser que a edição de hoje ainda não foi gerada, a coleta das 08:01 ainda não terminou: espere
2 minutos, rode `git pull --rebase origin main` e tente de novo. Se às 08:25 ela ainda não tiver aparecido, a coleta
falhou de verdade (o relógio da Cloudflare dispara às 08:01 e o GitHub tem uma reserva às 08:20): dispare o workflow
**Atualizar portal** à mão uma vez, espere terminar e siga. Mencione isso no resumo final.

## 2. Analisar as notícias

```bash
python scripts/routine.py queue --limit 60 > /tmp/rotina/fila.txt
```

Leia `/tmp/rotina/fila.txt` inteiro. Ele traz o papel (perfil do leitor), as instruções de cada campo e as
notícias pendentes, ordenadas por relevância. Escreva a análise de **todas** elas em `/tmp/rotina/analises.json`, no
formato `{"items": [...]}` descrito no arquivo. Siga as regras do papel: português, específico, sem inventar fatos,
valores ou nomes que não estejam no título, no trecho ou nos outros títulos.

Preencha o campo opcional `lead` sempre que a notícia indicar uma transação ainda em aberto envolvendo empresa brasileira (avalia venda, contratou banco, busca investidor, prepara IPO, reestruturação, negociação em curso): ele alimenta a aba Leads.

Se a fila for grande, escreva em partes (por exemplo `analises1.json`, `analises2.json`) e grave cada uma no passo 3.
Para dividir em lotes e analisar em paralelo com subagentes, use os auxiliares de `scripts/rotina/` (o
`README.md` de lá tem os comandos). Eles ficam no repositório porque o servidor da sessão pode ser recriado e apagar o `/tmp`.

## 3. Gravar e validar

```bash
python scripts/routine.py merge-analyses /tmp/rotina/analises.json
```

Se aparecerem erros de validação, corrija só os itens apontados e rode de novo. Os itens válidos já ficam gravados.

## 4. Escrever o briefing do dia

```bash
python scripts/routine.py brief-input > /tmp/rotina/brief_input.txt
```

Leia o arquivo e escreva o briefing em `/tmp/rotina/brief.json`. Depois rode:

```bash
python scripts/routine.py merge-brief /tmp/rotina/brief.json
```

## 5. Resumir os documentos da CVM

O workflow baixa o texto dos fatos relevantes, comunicados e avisos das companhias abertas e deixa em
`site/data/cvm_fila.json`. Resuma todos:

```bash
python scripts/routine.py cvm-queue > /tmp/rotina/cvm.txt
```

Leia o arquivo, escreva `/tmp/rotina/cvm.json` no formato indicado e rode:

```bash
python scripts/routine.py merge-cvm /tmp/rotina/cvm.json
```

A fila traz só os documentos novos (fatos relevantes, comunicados e avisos das listadas). Resuma todos: se passar
de 80, repita `cvm-queue`, novo arquivo, `merge-cvm` até zerar. Não resuma o histórico antigo, a não ser que o
Felipe peça (`cvm-queue --hist`).

## 6. Publicar

```bash
git add site/data/claude_analysis.json site/data/cvm_resumos.json.gz site/data/cvm_fila.json site/data/cvm_fila_hist.json.gz
git commit -m "Análise do dia $(TZ=America/Sao_Paulo date +'%Y-%m-%d %H:%M')"
git pull --rebase origin main && git push origin HEAD:main
```

Se o push para `main` for recusado (por exemplo, porque a sessão só pode enviar para branches `claude/*`), publique
o arquivo pela ferramenta do GitHub. Use `mcp__github__create_or_update_file` no repositório
`felipepassaromello-ctrl/Portal-FPM`, branch `main`, caminho `site/data/claude_analysis.json`, com o conteúdo do
arquivo local e o `sha` atual do arquivo em `main` (obtenha com `mcp__github__get_file_contents`; se o arquivo
ainda não existir, omita o `sha`).

O push dispara o workflow **Atualizar portal**, que aplica a análise e republica o site em 3 a 5 minutos.
Não abra pull request.

Faça **um push só**, com tudo (análise e resumos da CVM no mesmo commit, ou em commits enviados juntos). O repositório
é privado e cada execução do workflow gasta minutos da franquia do GitHub: três pushes seguidos são três execuções.

## 7. Encerrar

Responda com um resumo curto: quantas notícias foram analisadas, quantos documentos da CVM foram resumidos, a manchete do dia e qualquer problema
(fontes falhando, coleta atrasada, push recusado).

## Grade de coletas, orçamento e vigia (vale para todas as rotinas)

O repositório é privado e o GitHub Actions tem 2.000 minutos por mês. O portal **não** é mais atualizado de hora em
hora. Regras para a rotina da manhã, o vigia e a rotina de melhorias:

- **Dado "velho" não é falha.** Entre duas coletas da grade (por exemplo, das 08:01 às 13:07) o portal fica parado de
  propósito. Não dispare o **Atualizar portal** por causa do horário da última atualização.
- **Só dispare coleta à mão em falha real:** `scripts/vigia.cjs` acusou que a coleta de um horário da grade não rodou,
  uma execução falhou ou travou, ou o site ainda mostra a edição de ontem depois das 08:40 (o horário a partir do
  qual o `vigia.cjs` acusa). A rotina da manhã age antes, às 08:25 (passo 1), porque é ela que precisa da edição
  para a análise chegar ao e-mail das 08:52. Uma vez, e confira o resultado.
- **Junte os pushes.** Cada push na `main` em `site/`, `config/` ou `scripts/` republica o site (3 a 5 minutos da
  franquia). Resumos da CVM do vigia: um push por rodada, e só quando há resumo novo. A fila da CVM
  (`site/data/cvm_fila.json`) só enche nas coletas da grade: a rodada das 10h resume o que as coletas das 05:40 e
  das 08:01 enfileiraram depois da rotina da manhã, e as rodadas depois das 13:07 e das 18:07 pegam o resto. Entre
  uma coleta e outra a fila não ganha documento novo.
- **E-mail do dia:** o registro do envio (`site/data/email_sent.json`) é lido da `main`, não do site: o site só
  mostra o envio das 08:52 depois da coleta das 13:07. O `vigia.cjs` já faz isso.
- **Nada de espera dentro do Actions.** Nenhum workflow novo com `sleep`, agendamento de hora em hora ou job que fica
  esperando horário. Quem marca a hora é o relógio da Cloudflare (`worker-relogio/`).
- **Site atrás do Cloudflare Access.** Para abrir `https://portal-fpm.pages.dev/` a sessão precisa das variáveis
  `CF_ACCESS_CLIENT_ID` e `CF_ACCESS_CLIENT_SECRET` (Service Token) e de `PORTAL_URL`. O `vigia.cjs` já manda os
  cabeçalhos. Se ele disser `[acesso] o vigia não conseguiu entrar (Service Token)`, o site não caiu: avise o Felipe
  que o token venceu ou saiu da política, e não tente consertar o site.
- **Janela protegida:** nada é publicado na `main` entre 07:30 e 09:30, fora a análise da manhã.
