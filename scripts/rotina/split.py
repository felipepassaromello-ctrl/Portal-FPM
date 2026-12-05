"""Divide a fila de notícias (saída de `routine.py queue`) em lotes de até N notícias, cada um com o cabeçalho de
instruções, para analisar em paralelo. Grava loteK.txt no diretório atual.

Uso: python3 split.py fila_full.txt 50"""
import sys

src, n = sys.argv[1], int(sys.argv[2])
lines = open(src, encoding="utf-8").read().splitlines(keepends=True)
i = next(k for k, l in enumerate(lines) if l.startswith("=== NOTÍCIAS"))
head = "".join(lines[:i])
news = [l for l in lines[i + 1:] if l.lstrip().startswith("{")]
for k in range(0, len(news), n):
    part = news[k:k + n]
    open(f"lote{k // n + 1}.txt", "w", encoding="utf-8").write(head + f"=== NOTÍCIAS ({len(part)}) ===\n" + "".join(part))
    print(f"lote{k // n + 1}: {len(part)} notícias")
print(f"total {len(news)}")
