"""Divide a saída de `routine.py cvm-queue` em lotes de até N documentos (cvmlote1.txt, cvmlote2.txt...),
cada um com o cabeçalho de instruções. Uso: python3 splitcvm.py cvm_full.txt 40"""
import re, sys
src, n = sys.argv[1], int(sys.argv[2])
t = open(src, encoding="utf-8").read()
i = t.find("=== DOCUMENTOS PENDENTES")
head = t[:i] if i >= 0 else ""
body = t[i:].split("\n", 1)[1] if i >= 0 else t
docs = ["--- id" + d for d in re.split(r"^--- id", body, flags=re.M)[1:]]
for k in range(0, max(len(docs), 1), n):
    part = docs[k:k + n]
    if not part:
        break
    out = f"cvmlote{k // n + 1}.txt"
    open(out, "w", encoding="utf-8").write(head + f"=== DOCUMENTOS ({len(part)}) ===\n\n" + "".join(part))
    print(f"{out[:-4]}: {len(part)} documentos, {sum(map(len, part))} caracteres")
