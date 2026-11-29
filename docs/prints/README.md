# Prints do portal

Registro visual para comparar antes e depois de cada etapa do redesenho (`docs/redesign-plano.md`). Esta pasta fica
fora de `site/`, então nada daqui é publicado.

- `antes/`: o portal em 29/11/2026, antes de qualquer mudança (edição de 29/11, dados reais).
- `etapa-1/`: depois da Etapa 1 (tokens), com as mesmas telas e a mesma edição. Inclui `prova-serifa.png`, a manchete
  em Newsreader e em Source Serif 4 lado a lado, para o Felipe escolher.
- Cada etapa seguinte grava a sua pasta com as mesmas telas.

Telas: 01 Briefing, 02 Notícias, 03 leitor aberto, 04 Deals do dia, 05 Leads, 06 Base de deals, 07 Ofertas públicas,
08 Agenda, 09 Oficiais, 10 busca ⌘K, 11 Companhias, 12 perfil da Petrobras, 13 Pessoas, 14 perfil de uma pessoa,
15 Mundo das companhias.

Cada tela sai em `-desktop` (1440×900) e `-iphone` (390×844, iPhone 13). Briefing, Notícias e o perfil da companhia
saem também em `-escuro`.

## Como refazer

```bash
cd site && python3 -m http.server 8765
```

```bash
node scripts/prints.mjs docs/prints/antes
```

Companhias, Pessoas e o Mundo leem `site/data/cias/`, que é gerado no CI e não fica no repositório. Para os prints,
copie do site publicado `index.json`, `resumo.json`, `pessoas.json`, `agenda.json`, `alias.json`, `ofertas.json`,
`mundo.json`, `perfil/9512.json`, `emp/9512.json`, `mes/AAAA-MM.json` e `pessoa/rod.json`.

O Mundo é desenhado sem placa de vídeo no navegador de teste: a imagem sai fiel, mas não mede fluidez.
