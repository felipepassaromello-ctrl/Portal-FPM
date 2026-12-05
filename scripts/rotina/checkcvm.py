"""Confere o JSON de resumos contra o lote: ids conhecidos, campos e temas válidos.
Uso: python3 checkcvm.py cvm1.json cvmlote1.txt"""
import json, re, sys
TEMAS = {"M&A", "Mercado de capitais", "Dívida", "Proventos", "Resultados", "Governança", "Assembleia", "Operacional",
         "Regulatório e jurídico", "Reestruturação", "Outros"}
items = json.load(open(sys.argv[1], encoding="utf-8"))["items"]
ids = re.findall(r"^--- id (\S+)", open(sys.argv[2], encoding="utf-8").read(), flags=re.M)
errs = []
seen = set()
for it in items:
    i = it.get("id")
    if i not in ids: errs.append(f"{i}: id fora do lote")
    if i in seen: errs.append(f"{i}: repetido")
    seen.add(i)
    if not (it.get("resumo") or "").strip() or len(it["resumo"]) < 40: errs.append(f"{i}: resumo vazio ou curto")
    if not isinstance(it.get("pontos", []), list) or len(it.get("pontos", [])) > 3: errs.append(f"{i}: pontos")
    if it.get("tema") not in TEMAS: errs.append(f"{i}: tema {it.get('tema')!r}")
missing = [i for i in ids if i not in seen]
print(f"{len(items)} resumos, {len(errs)} erros; sem resumo (ok só se o texto for ilegível ou vazio): {', '.join(missing) or 'nenhum'}")
for e in errs: print(" -", e)
sys.exit(1 if errs else 0)
