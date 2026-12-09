# Portal FPM

**Site:** https://portal-fpm.pages.dev/ (Cloudflare Pages, só para os e-mails aprovados no Cloudflare Access)

Portal de notícias pessoal que se atualiza sozinho: M&A e deals, mercados, macro, política, internacional e empresas, com resumo, nota de importância, como interpretar e impacto de cada notícia, além de um briefing do dia escrito por IA.

## Como funciona

```
GitHub Actions (4 coletas por dia útil e 3 no fim de semana, mais a cada push das rotinas)
  └─ scripts/build_digest.py
       1. baixa ~28 feeds (Valor, Pipeline, Brazil Journal, InfoMoney, NeoFeed, Exame, The News,
          Estadão, Folha, g1, Bloomberg Línea, Bloomberg, WSJ, FT, Reuters, CNBC, PR Newswire M&A
          + buscas temáticas de M&A/IPO no Google News)
       2. agrupa a mesma notícia publicada em vários veículos (quanto mais veículos, maior o peso)
       3. faz um pré-ranking pelo seu perfil (config/profile.json)
       4. Claude analisa cada notícia (via rotina do Claude Code ou via API, ver abaixo): categoria, nota 1–10 para você, resumo,
          o que envolve, como interpretar, impacto, sentimento, entidades e dados do deal
       5. Claude escreve o briefing: manchete, "o que você precisa saber", parágrafos por
          editoria, radar, conexões entre notícias e uma pergunta para a reunião
       6. busca cotações (Ibovespa, dólar, euro, S&P, Nasdaq, Treasury 10a, Brent, ouro, bitcoin)
  └─ grava site/data/digest.json + histórico em site/data/archive/
  └─ scripts/perfis.py (dados abertos da CVM e cotações do Yahoo, refeitos uma vez por dia)
       FCA, Formulário de Referência, DFP e ITR → ficha, acionistas, administração, financeiro de cada companhia;
       ofertas públicas da Resolução 160; liga notícias, deals e leads às companhias (config/aliases.json)
  └─ scripts/cias.py: todos os documentos entregues à CVM (IPE), com resumo
  └─ publica o site no Cloudflare Pages (atrás do Cloudflare Access)
```

**Edições:** cada edição cobre as 24h até as 08h do seu dia (horário de Brasília). A edição de terça tem tudo o
que foi publicado das 08h de segunda às 08h de terça, e cada notícia aparece numa única edição. O que chega depois
das 08h fica na aba "Desde as 8h" e entra na edição do dia seguinte.

O site (`site/`) é HTML/CSS/JS puro, sem build. Ele confere a cada 5 minutos se há uma edição nova e avisa quando chegam notícias.

### O que dá para fazer no site

- **Briefing**: o resumo do dia para ler em 2–3 minutos, com mercados, as suas companhias, leads novos, os próximos dias da agenda, os destaques, o mapa do dia e quem está nas notícias. Nomes de companhias no texto levam ao perfil delas.
- **Notícias**: busca, filtro por editoria, região, nota mínima, só não lidas, salvas ou das suas companhias, e ordenação por relevância, nota ou horário. Clique numa notícia para abrir a análise num painel lateral, copiar um resumo para o WhatsApp ou copiar o link da notícia.
- **Agenda**: assembleias convocadas pelas companhias listadas, vencimentos de títulos de dívida acima de R$ 50 milhões e os pontos de atenção do briefing.
- **Deals do dia**, **Leads** e **Base de deals** (com o ranking dos assessores mais citados).
- **Ofertas públicas**: ações, debêntures e notas comerciais registradas na CVM, com volume, coordenador líder e ranking dos coordenadores.
- **Companhias** (`cias.html`): perfil de cada companhia aberta com cotação, valor de mercado e múltiplos, acionistas e controladores (com quem está por trás de cada um), conselho, diretoria e comitês, remuneração, empregados, controladas, demonstrações dos últimos 5 anos e dos últimos 12 meses, títulos de dívida, ofertas, partes relacionadas, notícias, deals e leads ligados a ela, e todos os documentos entregues à CVM com resumo. Marque ☆ para acompanhar.
- **Pessoas** (`cias.html#pessoas`): busca por qualquer conselheiro, diretor, membro de comitê ou acionista (pessoa física ou investidor PJ) das companhias abertas. O perfil mostra em quais empresas a pessoa tem cargo, de quais é acionista e com quanto (direto e estimado pelas holdings), com quem divide conselhos e em que notícias aparece. Também aparece na busca ⌘K do portal.
- **Mundo das companhias** (`mundo.html`): o mapa de quem é dono de quem, desenhado como uma galáxia. Cada companhia aberta é uma estrela (tamanho pelo valor de mercado, cor pelo setor), cada grupo econômico uma constelação, e cada setor ocupa uma fatia do disco, com uma bússola em volta que leva até ele. Acionistas (pessoas, holdings, fundos, governo), cadeias de controle e pessoas que sentam em mais de um conselho aparecem como poeira e filamentos de luz. Clique numa empresa para ver a composição acionária, o controlador final e as participações; abra a **estrutura societária** (quem controla para cima, controladas para baixo); peça **como duas entidades se conectam**; explore os maiores grupos, investidores e conectores. Renderizado em WebGL (milhares de ligações a 60 quadros por segundo), sempre no tema escuro (um céu). Montado por `scripts/mundo.py` (grafo) e `scripts/mundo_layout.mjs` (posições com ForceAtlas2 e continentes por setor, estáveis de um dia para o outro).
- **Busca universal** com `⌘K`: companhias, notícias, leads, deals e abas.
- **Edições anteriores** (setas ao lado da data), tema claro/escuro, impressão do briefing, links compartilháveis (`#leads`, `#n/{id}@{data}`, `cias.html#cia/{código}`) e instalação como app no celular (Compartilhar → Adicionar à Tela de Início).
- **Personalizar**: termos para priorizar ou esconder e peso por editoria. Fica salvo no navegador.
- **Atalhos**: `j`/`k` navegar, `Enter` abrir a análise, `o` abrir a matéria, `m` marcar como lida, `s` salvar, `/` buscar nas notícias, `⌘K` buscar em tudo, `1`–`9` trocar de aba, `r` atualizar, `?` atalhos.

## Análise por IA: dois modos

- **Rotina do Claude Code (modo atual, sem custo extra):** uma sessão agendada do Claude Code, que usa o plano do usuário, roda nos dias úteis por volta das 08:15. Ela segue o [`ROUTINE.md`](ROUTINE.md): lê as notícias coletadas, escreve a análise e o briefing com `scripts/routine.py` e publica `site/data/claude_analysis.json`. A coleta continua pela grade (05:40, 08:01, 13:07 e 18:07), e as notícias que chegam depois da rotina aparecem com nota por palavras-chave e a etiqueta "sem análise".
- **API da Anthropic (opcional, pago à parte):** cadastre o segredo `ANTHROPIC_API_KEY` no repositório e o workflow passa a analisar tudo a cada execução, sem depender da rotina.

## Acesso ao site, publicação e horários

O repositório é **privado** e o site fica no **Cloudflare Pages**, com o **Cloudflare Access** na frente: quem abre o
endereço informa o e-mail, recebe um código e entra. Só entram os e-mails da lista aprovada, e a sessão dura 1 mês.
Nenhum endereço de e-mail fica no repositório: a lista mora no painel da Cloudflare.

```
Cloudflare Worker (worker-relogio/, Cron Triggers)
  └─ dispara o "Atualizar portal" e o "Enviar edição por e-mail" nos horários da grade
GitHub Actions (update.yml)
  └─ coleta, monta o site e publica no Cloudflare Pages por Direct Upload (wrangler)
Cloudflare Access
  └─ só deixa passar os e-mails aprovados e os Service Tokens (vigia e rotinas que leem o site)
```

A publicação sai do Actions, e não da integração Git da Cloudflare, porque `site/data/cias/` e `site/pdf/` não estão
no repositório: vêm do cache do Actions.

### Grade de coletas (horário de Brasília)

| Dia | Horários |
|---|---|
| Segunda a sexta | 05:40 · 08:01 (fecha a edição do dia, antes da análise das 08:15) · 13:07 · 18:07 |
| Sábado e domingo | 09:07 · 15:07 · 19:07 |

Além da grade, o site é republicado a cada push das rotinas (análise da manhã, resumos da CVM, melhorias). Entre uma
coleta e outra o dado fica parado de propósito. Para atualizar fora de hora: *Actions → Atualizar portal → Run workflow*.

Quem marca a hora é o Worker `worker-relogio/` ([passo a passo](worker-relogio/README.md)), e não o agendador do
GitHub, que atrasa horas e pula execuções. O agendador do GitHub fica só de reserva, em dia útil: uma coleta às 08:20
(só roda se a das 08:01 não aconteceu) e o e-mail às 08:52 e às 09:32 (só envia se ainda não saiu).

### Se o Worker ou o token dele estiverem fora

O Worker pode parar por três motivos: o token do GitHub venceu (até 1 ano de validade), o Worker foi apagado ou
desligado, ou a Cloudflare está com problema. O que acontece nesse dia:

- **E-mail:** sai assim mesmo, pelo agendador do GitHub, às 08:52 (ou às 09:32). A diferença é a pontualidade: o
  agendador do GitHub costuma atrasar alguns minutos e às vezes horas; se entregar depois das 10:30, o e-mail do dia
  não sai (regra de sempre do `send_email.py`).
- **Edição do dia:** a coleta de reserva das 08:20 fecha a edição. Se ela também atrasar, a rotina da manhã dispara a
  coleta à mão às 08:25 (`ROUTINE.md`, passo 1).
- **Coletas das 05:40, 13:07 e 18:07 e as de fim de semana:** não têm reserva automática. O vigia acusa `a coleta
  das HH:MM não rodou` na rodada seguinte e dispara o `update.yml` à mão.
- **Como perceber:** painel da Cloudflare → *Workers & Pages → portal-fpm-relogio → Logs* mostra `o GitHub respondeu
  401` (token vencido); no GitHub, as execuções aparecem como "Atualizar portal (agendamento)" em vez de
  "(relogio)".
- **Como consertar:** gerar um token novo e rodar `npx wrangler secret put GITHUB_TOKEN` em `worker-relogio/`.

### Orçamento de minutos do GitHub Actions

Repositório privado no plano Free tem **2.000 minutos por mês** (Linux; cada job é arredondado para cima, por minuto).
A conta é uma faixa, não um número, porque depende de três coisas que só dá para confirmar depois da virada. Base:
durações medidas de 02 a 09/12/2026.

| Item (min/mês) | Otimista | Esperado | Pessimista |
|---|---|---|---|
| Minutos por execução completa | 4 | 5 | 5 |
| Coletas da grade (4 por dia útil, 3 por dia de fim de semana) | 451 | 565 | 565 |
| Textos da CVM concentrados em menos coletas (+6 min por dia útil) | 130 | 130 | 130 |
| Pushes das rotinas em dia útil: manhã, 3 rodadas de resumos da CVM do vigia (10h, 13h, 18h) e noite | 477 | 586 | 760 |
| Pushes de fim de semana e de melhorias à mão (~10 por semana) | 207 | 260 | 260 |
| E-mail (08:51 do relógio = 2 min; 08:52 e 09:32 agendados e 09:32 do relógio = 1 min cada) e reserva de coleta das 08:20 | 130 | 130 | 130 |
| Republicação depois de falha, backfill e diagnósticos ocasionais | 30 | 30 | 30 |
| **Total** | **~1.425** | **~1.700** | **~1.875** |
| **Sobra** | **~575** | **~300** | **~125** |

- **Otimista:** cada execução custa 4 minutos (a média medida, sem a etapa de cópias de PDF repetidas, foi de 3,8).
- **Esperado:** 5 minutos por execução (1 de folga para a publicação na Cloudflare, ainda não medida), e a Guarda
  junta os dois pushes da manhã (08:18 e 08:19) e os dois da noite (21:20 e 21:21) em uma publicação cada.
- **Pessimista:** a Guarda não junta esses pushes (eles chegam com mais de 40 segundos de diferença) e cada um vira
  uma execução completa.

**Cenário que não cabe:** se a correção das cópias de PDF da CVM não reduzir a etapa "Baixar o texto dos documentos da
CVM" e cada execução continuar em ~9 minutos (10 com a Cloudflare), o total vai a **~3.060 minutos (faltam ~1.060)**,
ou ~3.450 se a Guarda também não juntar os pushes. Por isso a redução tem de ser confirmada na fase 1, com o
repositório ainda público (passo 2 abaixo): **não torne o repositório privado antes de ver a etapa abaixo de 2
minutos.** Se não cair, avise antes do corte: a saída é tirar essa etapa das execuções de push e deixá-la só nas
coletas da grade.

O que mais pesa são os pushes na `main` em `site/`, `config/` ou `scripts/` (uma execução completa cada). Acompanhe em
*GitHub → Settings → Billing and plans → Actions*. Se o mês passar de 1.700 minutos, o primeiro corte é a coleta das
05:40 (~110 min) e o segundo é o vigia juntar os resumos da CVM em duas rodadas (~110 min).

O que **não** pode voltar: job que espera dentro do Actions (`sleep`), agendamento de hora em hora e upload de
artefato a cada execução.

### Passos manuais (na ordem)

Fase 1 (o site antigo continua no ar; nada muda para quem usa):

1. **Mergear o PR da fase 1** (fora da janela das 07:30 às 09:30). Sem os segredos, a publicação na Cloudflare é
   pulada e nada muda.
2. **Conferir a etapa das cópias de PDF**: nas execuções seguintes do "Atualizar portal", a etapa "Baixar o texto dos
   documentos da CVM" deve cair de ~6 minutos para menos de 2 (a primeira execução ainda leva o tempo de antes; do
   segundo dia em diante só sobram os documentos novos). É a condição para o orçamento fechar.
3. **Cloudflare, projeto Pages**: *Workers & Pages → Create → Pages → Direct Upload*, nome `portal-fpm`, branch de
   produção `main`, enviando **um arquivo qualquer** (um `index.html` vazio serve): o projeto só passa a existir, e a
   aparecer para o Access, depois da primeira publicação. Anote o endereço que a Cloudflare deu. **Se
   `portal-fpm.pages.dev` já estiver ocupado**, o endereço real vem com um sufixo: use esse endereço em todos os
   passos abaixo e cadastre a variável `CF_PAGES_PROJECT` no GitHub com o nome do projeto.
4. **Cloudflare, Access, logo em seguida e antes de cadastrar os segredos**: *Zero Trust → Access → Applications →
   Add → Self-hosted*, cobrindo o endereço do projeto **e** o curinga dele (`portal-fpm.pages.dev` e
   `*.portal-fpm.pages.dev`; sem o curinga, o endereço próprio de cada publicação fica aberto). Login por código no
   e-mail (*One-time PIN*), sessão de 1 mês, política *Allow* com os três e-mails. Confira numa janela anônima que o
   endereço já pede o e-mail.
5. **Conferir que os destinatários do e-mail diário estão na lista do Access**: os endereços dos segredos `MAIL_TO`
   e `MAIL_CC` têm de estar na política *Allow*. Quem recebe o e-mail e não está na lista clica no link e não entra.
6. **Cloudflare, token de API** para a publicação: permissão *Account → Cloudflare Pages → Edit*.
7. **GitHub → Settings → Secrets and variables → Actions**: segredos `CLOUDFLARE_API_TOKEN` e
   `CLOUDFLARE_ACCOUNT_ID`. A partir daí cada execução publica também na Cloudflare.
8. **Cloudflare, Service Tokens** (*Zero Trust → Access → Service Auth → Create Service Token*): um para o **vigia** e
   um para cada rotina que lê o site, e uma política *Service Auth* na aplicação do passo 4 incluindo todos. Cada
   token tem um *Client ID* e um *Client Secret*, mostrados uma única vez. Anote a validade.
9. **Ambiente das rotinas do Claude Code** (vigia, melhorias): variáveis `CF_ACCESS_CLIENT_ID`,
   `CF_ACCESS_CLIENT_SECRET` e `PORTAL_URL` (o endereço real do passo 3, com a barra no fim), e esse endereço liberado
   na rede do ambiente.
10. Conferir o site novo por alguns dias (lista em "Como testar", no PR da fase 1).

Fase 2 (o corte; os passos 12 a 14 na mesma tarde, fora da janela das 07:30 às 09:30):

11. **Variável `PORTAL_URL` no GitHub** (*Settings → Secrets and variables → Actions → Variables*), com o endereço
    real do passo 3. É ela que troca o link do e-mail diário. Obrigatória se o endereço não for
    `https://portal-fpm.pages.dev/`; nesse caso o mesmo endereço tem de estar no ambiente das rotinas (passo 9), ou
    o vigia vai conferir o site errado.
12. **Worker do relógio**: token fine-grained do GitHub (só este repositório, só *Actions: Read and write*),
    `npx wrangler deploy` e `npx wrangler secret put GITHUB_TOKEN` em `worker-relogio/`
    ([detalhes](worker-relogio/README.md)).
13. **Merge do PR da fase 2** (sai o `relogio.yml`, o GitHub Pages e o job de e-mail dentro do `update.yml`). Com o
    Worker no ar e a fase 2 ainda fora da `main`, o e-mail do dia seguinte sairia às 08:51 em vez de 08:52: por isso
    os dois passos na mesma tarde.
14. **Relógio antigo parado**: em *Actions → Relógio das coletas*, cancele a execução que estiver dormindo e confira
    que não sobrou **nenhuma execução em andamento**. Uma execução esquecida continuaria dormindo por até 6 horas, e
    num repositório privado cada minuto dela é cobrado da franquia.
15. **Rotinas que leem o site**: trocar o endereço antigo (`…github.io/Portal-FPM/data/`) pelo novo
    (`<endereço real>/data/`) e mandar os cabeçalhos `CF-Access-Client-Id` e `CF-Access-Client-Secret` do Service
    Token em cada pedido. Sem os cabeçalhos, a resposta é a tela de login do Access, não o JSON.
16. **Repositório privado**: *Settings → General → Danger Zone → Change visibility → Private*, só depois do passo 14.
17. **Despublicar o GitHub Pages**: *Settings → Pages → ⋯ → Unpublish site*, e conferir que o endereço antigo dá 404.
    (No plano Free o Pages de repositório privado é desligado de qualquer jeito; despublicar à mão garante.)
18. **Orçamento de Actions**: em *Settings → Billing and plans → Budgets and alerts*, conferir que o orçamento de
    Actions está em US$ 0 com "parar o uso ao atingir o limite" (assim nada é cobrado: se a franquia acabar, as
    execuções param até o mês virar) e ligar o alerta por e-mail em 75% e 90%.
19. **Três dias depois**: abrir *Settings → Billing and plans → Actions* e conferir os minutos usados. O ritmo esperado
    é de 55 a 65 minutos por dia útil e 15 a 20 por dia de fim de semana; três dias úteis acima de 200 minutos pedem
    revisão (ver os cortes em "Orçamento").

### Vigia e Service Token

`scripts/vigia.cjs` manda os cabeçalhos do Service Token só para a origem do portal (fontes, cotações e GitHub não
recebem). Se cair na tela de login do Access, ele registra `[acesso] o vigia não conseguiu entrar (Service Token)` e
para por aí, em vez de acusar o site fora do ar: quase sempre é o token vencido ou fora da política.

## E-mail diário

O workflow `Enviar edição por e-mail` manda a edição do dia nos dias úteis, às 08:52, pela conta do Gmail cadastrada. Quem dispara é o relógio da Cloudflare (`worker-relogio/`), às 08:51 e, de reserva, às 09:32; o agendador do GitHub repete os dois horários, para o caso de o relógio falhar. Ele só envia depois que a análise do dia é publicada, nunca envia duas vezes no mesmo dia nem depois das 10:30. O link do e-mail usa a variável `PORTAL_URL` (padrão `https://portal-fpm.pages.dev/`). Endereços e senha ficam em segredos do repositório: `GMAIL_USER`, `GMAIL_APP_PASSWORD` (senha de app do Google), `MAIL_TO` e, opcionalmente, `MAIL_CC`. Para testar, rode o workflow manualmente com `eu` no campo de teste.

## Personalização

- `config/profile.json`: quem você é, suas prioridades, o que ignorar e palavras-chave com peso. A IA usa isso para dar a nota de importância **para você**.
- `config/sources.json`: fontes. Use `url` para RSS direto ou `gnews` para uma busca no Google News (serve para veículos sem RSS ou com paywall, como Valor, Pipeline e Estadão). Se um RSS direto falhar, o script tenta automaticamente o mesmo veículo pelo Google News.
- Variáveis opcionais (*Settings → Secrets and variables → Actions → Variables*):
  - `CLAUDE_MODEL`: o padrão é `claude-opus-5-5`. Use `claude-sonnet-5-5` para gastar cerca de metade.
  - `MAX_ANALYZE`: quantas notícias por execução vão para a IA (padrão 90).

## Custo

Coleta e site cabem na franquia gratuita: 2.000 minutos por mês do GitHub Actions em repositório privado (orçamento acima) e os planos gratuitos do Cloudflare Pages, Access (até 50 usuários) e Workers. A rotina do Claude Code consome a cota do plano do Claude. Só o modo API tem custo à parte, descrito a seguir.

No modo API, cada notícia é analisada uma única vez. As análises ficam em cache, e as execuções seguintes só processam o que é novo. Quando não há nada novo, o briefing anterior é reaproveitado e nenhuma chamada é feita. A ordem de grandeza com Opus 5.5 é de alguns dólares por dia, e o custo depende do volume de notícias. Acompanhe pelo console da Anthropic e, se quiser reduzir, mude `CLAUDE_MODEL` para Sonnet 5.5, diminua `MAX_ANALYZE` ou espace os horários.

As chamadas usam `fallbacks: "default"`: se o modelo recusar um lote, a API repete a chamada em outro modelo automaticamente.

## Skills de design

`.claude/skills/` traz as skills de interface de [emilkowalski/skills](https://github.com/emilkowalski/skills) (MIT):
animação, princípios da Apple, sensação de app no celular e teste com dados extremos. O Claude Code usa essas skills
sozinho quando mexe em `site/`. A lista e o motivo de cada uma estão em `.claude/skills/README.md`.

## Rodar localmente

```bash
pip install -r scripts/requirements.txt
export ANTHROPIC_API_KEY=...        # opcional
python scripts/build_digest.py      # ou --no-ai / --no-market
cd site && python -m http.server 8000   # abra http://localhost:8000
```

`python scripts/make_demo.py` recria os dados de exemplo.

## Limitações

- Veículos com paywall (Valor, Pipeline, WSJ, Bloomberg, FT) entregam só título e trecho. A IA trabalha com isso e com o cruzamento entre veículos, e o link leva à matéria completa.
- Alguns feeds podem mudar de endereço ou bloquear robôs. A aba **Fontes** mostra o que falhou, e o fallback pelo Google News cobre a maioria dos casos.
- As cotações vêm de um endpoint público do Yahoo Finance e podem falhar sem aviso. Nesse caso a faixa de cotações simplesmente some.
