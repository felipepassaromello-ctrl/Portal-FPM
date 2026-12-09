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
  └─ só deixa passar os e-mails aprovados e os Service Tokens (vigia, Radar de Ganchos)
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
GitHub, que atrasa horas e pula execuções. Ficam dois agendamentos de reserva no GitHub, um por dia útil cada: coleta
às 08:20 (só roda se a das 08:01 não aconteceu) e e-mail às 09:40 (só envia se ainda não saiu).

### Orçamento de minutos do GitHub Actions

Repositório privado no plano Free tem **2.000 minutos por mês** (Linux; cada job é arredondado para cima, por minuto).
A conta, com as durações medidas de 02 a 09/12/2026:

| Item | Por mês |
|---|---|
| Coletas da grade: 4 por dia útil e 3 por dia de fim de semana, 5 min cada | ~565 min |
| Textos da CVM concentrados em menos coletas (+6 min por dia útil) | ~130 min |
| Pushes das rotinas em dia útil: manhã (7 min), resumos da CVM depois das coletas das 13h e das 18h (10 min), noite (6 min) | ~500 min |
| Pushes de fim de semana e de melhorias à mão (~10 por semana, 5 min cada) | ~260 min |
| E-mail (08:52, 09:32 e reserva das 09:40) e reserva de coleta das 08:20, 1 min cada | ~85 min |
| Republicação depois de falha, backfill e diagnósticos ocasionais | ~30 min |
| **Total estimado** | **~1.570 min** |
| **Folga** | **~430 min (cerca de 85 publicações extras)** |

Cada execução completa custa de 3 a 5 minutos (média medida de 3,8 sem a etapa de cópias de PDF repetidas, corrigida;
a conta usa 5, com folga para a publicação na Cloudflare). O que pode estourar: muitos pushes na `main` em
`site/`, `config/` ou `scripts/` (5 minutos cada). Acompanhe em *GitHub → Settings → Billing and plans → Actions*; se
passar de 1.700 no mês, o primeiro corte é a coleta das 05:40.

O que **não** pode voltar: job que espera dentro do Actions (`sleep`), agendamento de hora em hora e upload de
artefato a cada execução.

### Passos manuais (na ordem)

Fase 1 (o site antigo continua no ar; nada muda para quem usa):

1. **Cloudflare, projeto Pages**: *Workers & Pages → Create → Pages → Direct Upload*, nome `portal-fpm`, branch de
   produção `main`. (Com outro nome, cadastre a variável `CF_PAGES_PROJECT` no GitHub e ajuste os endereços abaixo.)
2. **Cloudflare, Access, antes de qualquer publicação**: *Zero Trust → Access → Applications → Add → Self-hosted*,
   cobrindo `portal-fpm.pages.dev` **e** `*.portal-fpm.pages.dev` (sem o curinga, o endereço próprio de cada
   publicação fica aberto). Login por código no e-mail (*One-time PIN*), sessão de 1 mês, política *Allow* com os
   três e-mails.
3. **Cloudflare, token de API** para a publicação: permissão *Account → Cloudflare Pages → Edit*.
4. **GitHub → Settings → Secrets and variables → Actions**: segredos `CLOUDFLARE_API_TOKEN` e
   `CLOUDFLARE_ACCOUNT_ID`. A partir daí cada execução publica também na Cloudflare.
5. **Cloudflare, Service Tokens** (*Zero Trust → Access → Service Auth → Create Service Token*): um para o **vigia** e
   outro para o **Radar de Ganchos**, e uma política *Service Auth* na aplicação do passo 2 incluindo os dois. Cada
   token tem um *Client ID* e um *Client Secret*, mostrados uma única vez.
6. **Ambiente das rotinas do Claude Code** (vigia, melhorias): variáveis `CF_ACCESS_CLIENT_ID`,
   `CF_ACCESS_CLIENT_SECRET` e `PORTAL_URL=https://portal-fpm.pages.dev/`, e o endereço do site liberado na rede do
   ambiente.
7. Conferir o site novo (ver "Como testar" no PR) por alguns dias.

Fase 2 (o corte, fora da janela das 07:30 às 09:30):

8. **Worker do relógio**: token fine-grained do GitHub (só este repositório, só *Actions: Read and write*),
   `npx wrangler deploy` e `npx wrangler secret put GITHUB_TOKEN` em `worker-relogio/`
   ([detalhes](worker-relogio/README.md)).
9. **Merge do commit da fase 2** (sai o `relogio.yml`, o GitHub Pages e o job de e-mail dentro do `update.yml`).
   Cancele a execução do "Relógio das coletas" que estiver dormindo (*Actions → Relógio das coletas → Cancel run*).
   Faça os passos 8 e 9 na mesma tarde: com o Worker no ar e o commit da fase 2 ainda fora da `main`, o e-mail do
   dia seguinte sairia às 08:51 em vez de 08:52.
10. **Variável `PORTAL_URL`** no GitHub (*Variables*), só se o endereço não for `https://portal-fpm.pages.dev/`.
11. **Radar de Ganchos**: trocar `https://felipepassaromello-ctrl.github.io/Portal-FPM/data/` por
    `https://portal-fpm.pages.dev/data/` e mandar os cabeçalhos `CF-Access-Client-Id` e `CF-Access-Client-Secret`
    do Service Token dele em cada pedido. Sem os cabeçalhos, a resposta é a tela de login do Access, não o JSON.
12. **Repositório privado**: *Settings → General → Danger Zone → Change visibility → Private*.
13. **Despublicar o GitHub Pages**: *Settings → Pages → ⋯ → Unpublish site*, e conferir que o endereço antigo dá 404.
    (No plano Free o Pages de repositório privado é desligado de qualquer jeito; despublicar à mão garante.)

### Vigia e Service Token

`scripts/vigia.cjs` manda os cabeçalhos do Service Token só para a origem do portal (fontes, cotações e GitHub não
recebem). Se cair na tela de login do Access, ele registra `[acesso] o vigia não conseguiu entrar (Service Token)` e
para por aí, em vez de acusar o site fora do ar: quase sempre é o token vencido ou fora da política.

## E-mail diário

O workflow `Enviar edição por e-mail` manda a edição do dia nos dias úteis, às 08:52, pela conta do Gmail cadastrada. Quem dispara é o relógio da Cloudflare (`worker-relogio/`), às 08:51 e, de reserva, às 09:32. Ele só envia depois que a análise do dia é publicada, nunca envia duas vezes no mesmo dia nem depois das 10:30. O link do e-mail usa a variável `PORTAL_URL` (padrão `https://portal-fpm.pages.dev/`). Endereços e senha ficam em segredos do repositório: `GMAIL_USER`, `GMAIL_APP_PASSWORD` (senha de app do Google), `MAIL_TO` e, opcionalmente, `MAIL_CC`. Para testar, rode o workflow manualmente com `eu` no campo de teste.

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
