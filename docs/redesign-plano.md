# Redesenho visual do portal: diagnóstico e plano

Status: **proposta, Fase 1**. Nada do site muda neste PR. Nenhuma etapa vai para o ar sem o ok do Felipe, nada é
publicado entre 07h30 e 09h30, e e-mail e rotinas ficam de fora.

Pedido (29/11): o Mundo das companhias ficou pensado e profissional; o resto do portal (index.html, cias.html,
barra lateral, cartões, abas) tem cara de IA genérica. O conteúdo fica. Mudam design, layout, mecânica e acabamento.

---

## 1. O que o Mundo é, e por que ele funciona

A cena 3D (`src/mundo/map.js`) tem uma ideia só, levada até o fim: **maquete de arquitetura à luz do dia**.

- Massa branca e fosca (`groundMat`, `bldMat`: `0xffffff`, rugosidade 0,7 a 0,94), como papel-pluma de maquete.
- Luz de sol morna (`0xfff1dd`), névoa azul-acinzentada (`0xd3e4ee`), sombra de contato no pé dos prédios.
- Vidro azul-acinzentado e concreto em grelha. Nenhum brilho, nenhum neon.
- Cor só com função: filete do setor em volta do bairro e no alto do prédio; **verde = controle, azul = participação**.
  As cores de setor são tons de pó (`SECTOR` em `src/mundo/main.js`: `#8fb8e8`, `#e3bb72`, `#d99090`...), não cores de sistema.
- Hierarquia por escala física (altura = valor de mercado), não por enfeite.

Isso é o que o resto do portal não tem: um material, uma luz, uma regra de cor.

**Achado importante:** o próprio Mundo está dividido. A cena virou diurna (#96, #97), mas a interface por cima
(`site/mundo.css`) continua na linguagem da versão noturna (#94): vidro escuro `rgba(9,13,25,.62)`, acento neon
`#3cf0b4` com `box-shadow: 0 0 10px` (brilho), cantoneiras de "instrumento", vinheta escura, rótulos mono em caixa alta
espaçada (13 ocorrências de `text-transform: uppercase`). Quando digo "o Mundo manda", é a **cena** que manda,
não esse painel. O painel do Mundo entra no plano (Etapa 6).

## 2. Diagnóstico: o que denuncia "cara de IA" hoje

Levantado no código (`site/styles.css`, 1.165 linhas). Os prints do "antes" não puderam ser tirados nesta sessão
(o servidor local foi bloqueado pelo modo de permissão); eles são a Etapa 0.

1. **É um kit da Apple, não uma identidade.** O cabeçalho do CSS diz: "Linguagem de app da Apple: fundo agrupado,
   cartões brancos com cantos contínuos, barra lateral translúcida". Fundo `#f5f5f7`, tinta `#1d1d1f`, acento `#0071e3`,
   cinzas `rgba(60,60,67,…)` e as cores de sistema do iOS (`#ff3b30`, `#ff9500`, `#5e5ce6`, `#af52de`) são os valores
   exatos do apple.com e das diretrizes do iOS. Fonte: `-apple-system` com Inter de reserva. É o visual padrão que todo
   gerador de interface produz.
2. **Tudo é cartão branco flutuando.** `--shadow-1` aparece 23 vezes: briefing, widgets, seções do briefing, notícias,
   leads, tabelas, fontes, estado vazio, chips. Quando tudo flutua igual, nada tem peso. Raios de 16 a 22 px
   (`--r-xl` 16 usos, `--r` e `--r-sm` mais 15) e pílulas de 999 px em chips, botões, filtros e status.
3. **Grades de cartões iguais.** `.brief-sections`, `.leads`, `.week-grid`, `.cia-grid` e `.sources` são todos
   `repeat(auto-fill, minmax(…))`: blocos do mesmo tamanho, sem manchete, sem leitura em ordem. Notícia, lead e
   companhia têm o mesmo "formato de cartão".
4. **Arco-íris de categorias.** Oito editorias com oito cores de sistema saturadas (`--c-mna` ... `--c-outros`), usadas
   como bolinha, quadradinho, barra e etiqueta. Cor sem significado estável, competindo com verde/vermelho de mercado.
5. **Azul em tudo que é clicável e em tudo que é enfeite.** Ícones da barra lateral, numeração do "O essencial" em
   círculos azuis, marcadores de lista (`.list-plain li::before`), etiquetas de deal, estágio, segmento, chip
   selecionado, ⌘K selecionado. O acento deixou de sinalizar alguma coisa.
6. **Assinaturas emprestadas.** A nota da notícia como "anel de progresso" é o anel do Apple Fitness. Mercados "no
   estilo do app Ações" com pílulas verdes e vermelhas cheias. Interruptor verde `#34c759` do iOS. Logo em squircle
   com degradê preto. São citações, não decisões do portal.
7. **Ícone em cada item de navegação e nenhum ritmo tipográfico.** 35 ícones no estilo SF Symbols em `index.html`, um em cada aba.
   Os títulos são todos o mesmo peso 700 com tracking negativo (`-.03em`); não há uma voz editorial (a manchete do
   briefing tem o mesmo tratamento do título "Fontes").
8. **Números sem tratamento de dado.** `tnum` está ligado no corpo, mas valores, variações, notas e contagens usam a
   mesma família e peso do texto, sem alinhamento à direita consistente, sem coluna de números.
9. **Densidade de app de celular no computador.** Padding de 30 a 34 px nos blocos, linhas de 15 px de notícia com
   anel de 40 px: cabem cerca de 9 notícias numa tela de 900 px. Um terminal ou o Valor PRO mostram o dobro sem cansar.
10. **O que já está certo** (para não estragar): movimento contido (troca de aba só com fade de 150 ms, ⌘K sem
    animação, painéis interrompíveis, `prefers-reduced-motion` respeitado), atalhos de teclado completos, toque de
    app no iPhone. Também **não há emoji** na interface (só `☆` em cias.js) e só 2 rótulos em caixa alta no portal.
    Esses itens da lista de suspeitos não são o problema aqui.

## 3. A direção: "prancha de arquitetura"

Proposta do Grok: jornal financeiro com alma de terminal (Source Serif 4 + IBM Plex Sans, fundo `#FAFAF8`, bordô
`#7A1F2E`, raio 0, home editorial, tabelas densas). Concordo com a estrutura e discordo da roupa.

**Concordo:**
- Um acento só; verde, vermelho e âmbar só com significado.
- Home editorial com hierarquia (uma manchete, secundárias, lista, tabela de deals) no lugar de grade de cartões.
- Tabelas densas, `tabular-nums`, números alinhados à direita.
- Escala de espaço de 4 px e grade de 12 colunas.
- Raio pequeno; movimento só em resposta a ação, de 100 a 240 ms (o portal já está quase lá).

**Discordo:**
- **Bordô e "cara de FT/Economist"** trocam um clichê por outro: salmão, serifa e vinho são o uniforme do "jornal
  premium" gerado por IA. E o bordô não existe em lugar nenhum do Mundo.
- **O acento não deve ser uma cor.** No Mundo, a cor é sempre informação (setor, controle, participação). Se o portal
  usar uma cor de marca para links e seleção, ela vai brigar com essas cores na mesma tela. Proposta: o "acento" é a
  **tinta grafite**. Link é tinta com sublinhado; seleção é tinta invertida (fundo grafite, texto papel); foco é um
  contorno de tinta de 2 px. Cor fica livre para significar.
- **Serifa só onde há voz editorial**: manchete do briefing, título no leitor, nome da companhia no perfil. Nunca em
  rótulo, botão, tabela ou navegação. Candidatas: Source Serif 4 e Newsreader (desenhada para notícia, com tamanho
  óptico); decidir por print lado a lado na Etapa 1.
- **Raio 0 puro fica brutalista na tela de retina.** Maquete é papel cortado a estilete: canto vivo mas não agressivo.
  Proposta: 2 px em blocos, campos e botões; 0 em tabelas e filetes; nada de pílula.

**A minha versão.** Se o Mundo é a maquete, o resto do portal é **a prancha do projeto**: o conjunto de folhas que o
escritório de arquitetura entrega junto com a maquete. Planta, quadro de áreas, memorial, carimbo. Mesmo papel, mesma
luz, mesmo grafite, mesmas cores de setor. Isso dá ao portal uma linguagem que é dele (vem do Mundo), e não de um
gênero (Apple ou jornal).

| Elemento | Hoje | Proposta | De onde vem |
| --- | --- | --- | --- |
| Fundo | `#f5f5f7` cinza Apple | papel `#F6F5F1`, folha `#FCFBF8` | a massa branca da maquete sob sol morno |
| Texto | `#1d1d1f` | grafite `#1A1D21`; 2º nível `#4A4F57`; apoio `#80858C` | lápis e nanquim |
| Linhas | sombra em tudo | filete de 1 px `#DCD9D2`; filete forte `#1A1D21` sob títulos de seção | traço de desenho técnico |
| Acento | azul `#0071e3` | tinta grafite (ver acima) | — |
| Significado | 8 cores iOS + azul | alta `#2F7D4F`, queda `#B3261E`, atenção `#B7791F`; controle = verde do Mundo, participação = azul do Mundo | as cores de ligação do Mundo |
| Editorias | arco-íris saturado | tons de pó do `SECTOR` do Mundo, só como filete de 3 px | o meio-fio do bairro |
| Elevação | `--shadow-1` em 23 lugares | sem sombra em bloco; uma sombra curta e nítida só no que flutua (leitor, ⌘K, menus) | a sombra de contato da maquete |
| Tipo | SF/Inter | IBM Plex Sans (interface e texto), IBM Plex Mono (números, cotas, códigos, horários), serifa só editorial | o Plex Mono já é a fonte de dados do Mundo |
| Raio | 6 a 22 px e pílulas | 2 px; 0 em tabelas | papel cortado |

Detalhes que dão personalidade com função (não enfeite):
- **Carimbo da prancha** no topo de cada página: edição, data, hora do fechamento, número de notícias, fontes ativas,
  em Plex Mono pequeno e alinhado numa linha com filetes, como o carimbo de uma folha técnica. Substitui o
  "dateline" solto e o `status-pill`.
- **Índice numerado na barra lateral**: `01 Briefing`, `02 Notícias`... no lugar dos ícones. Os números são os atalhos
  `1`–`9` que já existem, então o enfeite ensina o atalho.
- **Nota da notícia como cota**: número em Plex Mono numa caixinha de filete; em negrito e com filete de cor só a
  partir de 8. Sai o anel.
- **Mercados como quadro de áreas**: nome, último, variação, em colunas alinhadas, variação colorida no texto (sem
  pílula cheia).

## 4. Plano em etapas

Cada etapa é um PR separado, com prints antes/depois, e só vai para o ar com o ok do Felipe, fora de 07h30 a 09h30.

### Etapa 0. Registro do "antes" (sem mudar nada)
- [ ] Script de captura (Playwright) em `scripts/prints.mjs`: Briefing, Notícias, leitor aberto, Deals, Leads, Base,
      Agenda, Ofertas, Companhias, perfil da PETR4, Pessoas, ⌘K aberto, Mundo.
- [ ] Desktop 1440×900 e iPhone 13 (390×844), claro e escuro. Guardar em `docs/prints/antes/` (fora do site publicado).

### Etapa 1. Tokens
- [ ] Reescrever o `:root` de `styles.css` com a tabela da seção 3: papel, folha, grafite, filetes, significado,
      editorias (importadas da paleta `SECTOR` do Mundo, para as duas partes usarem os mesmos valores).
- [ ] Escala de espaço de 4 px (`--s-1` 4 ... `--s-12` 48); escala de tipo com 6 degraus (12, 13, 15, 17, 22, 32/40).
- [ ] Fontes auto-hospedadas em `site/fonts/` (Plex Sans 400/500/600, Plex Mono 400/500, serifa 400/600), com
      `font-display: swap` e `size-adjust` para não pular a página. Sai o Google Fonts do Inter.
- [ ] Prova de fonte: manchete real do briefing em Source Serif 4 e em Newsreader, lado a lado. Felipe escolhe.
- [ ] Remover aliases mortos (`--glass`, `--side`, `--shadow-2`, cores iOS).

### Etapa 2. Base
- [ ] Grade de 12 colunas no `.main` (largura útil de 1240 px, calha de 24 px); briefing 8+4, perfil 3+9.
- [ ] Ritmo vertical: seções separadas por filete forte + título, não por caixas.
- [ ] Links: grafite sublinhado (`text-underline-offset: 3px`, 1 px); foco: contorno grafite de 2 px.
- [ ] Barra lateral sólida (papel), sem `backdrop-filter`; índice numerado; marca em texto ("FPM" em Plex Mono
      600 + "Portal" em Plex Sans), sem squircle.
- [ ] Barra superior: carimbo da edição.

### Etapa 3. Componentes
- [ ] **Linha de notícia** (substitui `.card.news`): cota | editoria em filete + fonte + hora (mono) | título 17 px |
      resumo 2 linhas. Altura menor, cerca de 14 notícias por tela. Ações aparecem no foco, como hoje.
- [ ] **Tabela** única para Deals, Base, Ofertas, Leads (modo lista), Companhias, Fontes: cabeçalho em Plex Sans 12
      500 sem caixa alta, números em mono à direita, linha zebrada nunca, filete de 1 px, linha fixa no topo.
- [ ] **Bloco** (substitui `.widget`, `.bsec`, `.card`): sem fundo próprio nem sombra; título com filete.
- [ ] **Botões**: primário grafite cheio, secundário com filete, terciário só texto. 32 px de altura no desktop,
      44 px no toque. Raio 2 px.
- [ ] **Filtros**: chips viram um controle segmentado de texto (sublinhado no selecionado); o interruptor iOS vira
      checkbox de filete.
- [ ] **Etiquetas**: texto pequeno com filete à esquerda na cor do significado; sem pílula colorida cheia.
- [ ] **Leitor e folhas**: papel, sombra curta, barra com carimbo; título na serifa editorial.
- [ ] **⌘K**: lista com grupos em texto, item selecionado em grafite invertido, sem vidro.
- [ ] **Esqueleto de carregamento**: filetes cinza parados, sem brilho correndo (`shimmer` sai).

### Etapa 4. Página por página
- [ ] **Briefing (home)** como primeira página: manchete na serifa em 8 colunas, "como está o dia" como linha fina,
      "O essencial" com numerais pendurados em mono (sem círculos azuis); coluna de 4 com mercados em quadro de
      áreas, suas companhias e agenda; abaixo, as 3 notícias de maior nota como secundárias, depois as editorias em
      texto corrido (não 6 cartões), e a tabela de deals do dia. "Mapa do dia" vira barras finas monocromáticas com
      a cor só no filete.
- [ ] **Notícias**: linha de notícia, filtros numa barra única, contagem em mono.
- [ ] **Deals / Base / Ofertas**: tabela única; "Maiores da semana" vira uma faixa de 3 números grandes em mono, não
      3 cartões.
- [ ] **Leads**: lista-tabela com status como texto colorido; o detalhe (fatos, eventos, nota) abre no leitor.
- [ ] **Agenda**: linha do tempo por dia, data em mono na margem.
- [ ] **Companhias**: busca + tabela ordenável (nome, código, setor com filete do Mundo, valor de mercado, variação,
      notícias), no lugar da grade de cartões com hover que sobe.
- [ ] **Perfil da companhia** como ficha técnica: nome na serifa, carimbo com código, setor, valor e cotação;
      indicadores num quadro de áreas (rótulo | valor mono) em vez de 8 caixinhas; acionistas e controle usando o
      verde/azul do Mundo, com link "ver no Mundo".
- [ ] **Pessoas**: mesmo padrão do perfil.
- [ ] **Assistente** (`assistente.css`): alinhar a botões, folha e tipo novos.

### Etapa 5. Escuro e celular
- [ ] Escuro como "prancha à noite": grafite `#141618` (não preto puro), folha `#1B1E21`, texto `#E9E6DF`, filetes
      `#2C3035`; cores de significado reajustadas para contraste AA. Sem vidro.
- [ ] `theme-color` e ícone de status seguindo o papel/grafite.
- [ ] Celular: barra de abas inferior com rótulos de texto e o índice; linha de notícia sem cota grande; tabelas com
      colunas prioritárias e o resto no leitor (nada de rolagem lateral nas principais); alvos de 44 px; 16 px nos
      campos (o iOS não amplia).
- [ ] Testar com a skill `break-ui` (nomes enormes, listas vazias, números grandes) e `mobile-native`.

### Etapa 6. Mundo: trazer o painel para a luz do dia
- [ ] Trocar o vidro escuro do `mundo.css` por cartões de papel com filete e sombra de contato curta, iguais aos do
      portal; tirar o neon `#3cf0b4` e os brilhos (`box-shadow: 0 0 Npx var(--c)`); rótulos de ligação em grafite com
      a cor só no filete; vinheta escura sai.
- [ ] Verde de controle e azul de participação passam a ser os mesmos tokens do portal.
- [ ] **Não mexer na cena 3D.** Esta etapa só pede o ok depois das outras, porque o Felipe gosta do Mundo como está.

## 5. Checklist anti "cara de IA"

Rodar em cada PR. Qualquer "sim" bloqueia.

- [ ] Algum valor copiado de um sistema conhecido (`#0071e3`, `#f5f5f7`, `#1d1d1f`, cores iOS, `#34c759`)?
- [ ] Inter, SF ou `system-ui` como fonte visível?
- [ ] Bloco com sombra que não flutua sobre outro conteúdo?
- [ ] Raio acima de 4 px, ou pílula de 999 px?
- [ ] Grade de cartões do mesmo tamanho onde a ordem importa?
- [ ] Ícone ao lado de um rótulo que já se explica?
- [ ] Cor sem significado (decorativa) ou acento usado em enfeite?
- [ ] Degradê, brilho (`glow`), vidro (`backdrop-filter`) fora do Mundo?
- [ ] Rótulo em caixa alta com tracking largo?
- [ ] Emoji na interface?
- [ ] Animação de entrada que não responde a uma ação, ou duração acima de 240 ms numa ação repetida?
- [ ] Números sem `tabular-nums` ou desalinhados à direita em tabela?
- [ ] Título com o mesmo tratamento em níveis diferentes da hierarquia?
- [ ] Texto da interface com cara de gerado ("Descubra", "Explore insights", "✨")?

## 6. Critério de pronto

Uma etapa está pronta quando:
1. Prints antes/depois de todas as telas afetadas, desktop e iPhone, claro e escuro, estão no PR.
2. O checklist da seção 5 passa sem nenhum "sim".
3. Nenhuma funcionalidade some: atalhos (`j`/`k`, `Enter`, `o`, `m`, `s`, `/`, `⌘K`, `1`–`9`, `r`, `?`), links
   compartilháveis, impressão do briefing, instalação no celular.
4. Contraste AA em texto e em cor de significado, nos dois temas; `prefers-reduced-motion` e
   `prefers-contrast` respeitados.
5. Zero erro de console e nada escapando da tela nas 11 páginas, no computador e no iPhone (a mesma conferência da
   rotina da noite).
6. O Felipe aprovou os prints.

O redesenho inteiro está pronto quando, com o Mundo aberto numa aba e o Briefing na outra, as duas parecem do mesmo
escritório.
