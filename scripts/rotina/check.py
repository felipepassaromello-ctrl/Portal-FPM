"""Confere as análises de um lote com o mesmo esquema que o `routine.py merge-analyses` usa.

Uso: python3 check.py analises1.json lote1.txt"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_digest import ANALYSIS_SCHEMA  # noqa: E402
from routine import validate  # noqa: E402

data = json.load(open(sys.argv[1], encoding="utf-8"))
ids = re.findall(r'^\{"id": "([0-9a-f]+)"', open(sys.argv[2], encoding="utf-8").read(), flags=re.M)
errs = validate(data, ANALYSIS_SCHEMA)
got = [a.get("id") for a in data.get("items", [])]
missing = [i for i in ids if i not in got]
odd = [i for i in got if i not in ids]
print(f"{len(got)} itens, {len(errs)} erros, faltando {len(missing)}, ids estranhos {len(odd)}")
for e in errs[:30]:
    print(" -", e)
if missing:
    print(" faltando:", missing)
if odd:
    print(" estranhos:", odd)
sys.exit(1 if errs or missing or odd else 0)
