# Cinco direções visuais para a home (Briefing)

Maquetes para o Felipe escolher o rumo do redesenho. Não fazem parte do site: `docs/` não é publicado. Cada página é um
HTML estático com os dados reais da edição de 29/11/2026 (`dados.js`, copiado do portal por `dados.py`). Para ver, abra o
arquivo `opcao-N.html` no navegador.

O que foi descartado antes, a pedido dele: bege, serifa de jornal, texto secundário em cinza claro, etiquetas com borda
em volta de rótulos e cartões de canto arredondado com sombra. Em todas as opções o texto é sempre de cor cheia e a
hierarquia vem de tamanho, peso e espaço.

| | Nome | Ideia | Referência | Fontes |
| --- | --- | --- | --- | --- |
| 1 | **Ilha** | A home é um pedaço do Mundo visto de cima: mar, areia, gramado, quadras com meio-fio na cor da editoria e os mercados como prédios da maquete, com a altura da variação. | O próprio Mundo das companhias; mapas ilustrados da Monocle | Bricolage Grotesque, IBM Plex Mono (a das placas do Mundo) |
| 2 | **Pregão** | Tela de terminal: preto, texto sempre aceso, barras de título em cor cheia, menu numerado pelos atalhos e os mercados numa faixa de mapa de calor. A mais densa. | Terminal Bloomberg | Martian Mono |
| 3 | **Número** | O portal amanhece da cor da bolsa: uma faixa de cor cheia (verde se subiu, laranja se caiu) com um número gigante e uma linha; embaixo, branco e texto preto grande. | Robinhood | Unbounded, Hanken Grotesk |
| 4 | **Aparelho** | O briefing como instrumento de mesa: corpo de alumínio, visor preto de matriz de pontos com a manchete e os mercados, e um teclado de teclas quadradas que é a navegação. | Teenage Engineering, Nothing OS | Doto, Schibsted Grotesk |
| 5 | **Cartaz** | Cada edição é um cartaz: campos de cor chapada encostados, sem moldura, e a manchete em caixa alta condensada do tamanho que couber. A cor muda com a editoria da manchete. | Capas da Bloomberg Businessweek, cartaz suíço das revistas de design | Big Shoulders Display, Archivo |

## Prints

`prints/opcao-N-desktop.png` (1440×900) e `prints/opcao-N-iphone.png` (390×844) mostram a primeira tela;
`-inteira` mostra a página toda. Para refazer: `node docs/opcoes/prints.mjs`.

## Limites

- São maquetes de uma tela só. Navegação, busca e links não funcionam.
- O domingo 29/11 não teve a análise da manhã, então a manchete e "o essencial" são os do briefing automático, e várias
  notícias estão com o título original em inglês.
- Os gráficos de mercado usam os 5 pregões que o portal guarda hoje.
- As fontes são todas de licença aberta (OFL) e estão em `fonts/`.

## Segunda rodada: três variações da opção 3

O Felipe achou as cinco "poluídas, gritando" e gostou só da metade de baixo da opção 3. As variações `opcao-3a`, `3b` e
`3c` partem dela: fundo branco, uma grotesca só, texto preto de cor cheia, verde e vermelho contidos apenas na variação
dos mercados, nenhum acento, rótulos pequenos em caixa normal. Saíram a faixa laranja e o número gigante; o Ibovespa é
um mercado como os outros. A home tem manchete, o essencial, mercados, próximos dias, desde as 8h e deals.

| | Nome | O que muda | Fonte |
| --- | --- | --- | --- |
| 3a | **Duas colunas** | A mais próxima do que ele aprovou: leitura à esquerda, mercados em lista com a linha da semana à direita. | Hanken Grotesk |
| 3b | **Uma coluna** | A mais arejada: manchete maior e mais leve, mercados numa única linha de números no alto (sem gráfico), o resto em três colunas embaixo. | Instrument Sans |
| 3c | **Índice ao lado** | A mais compacta: navegação como índice de texto à esquerda, mercados em tabela alinhada (linha, valor e variação). Cabe mais na primeira tela. | Schibsted Grotesk |

As três leem os mesmos dados por `opcao-3x.js`; o desenho de cada uma está no CSS da própria página.
