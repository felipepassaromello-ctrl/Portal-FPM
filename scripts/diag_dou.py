"""Diagnóstico da leitura do Diário Oficial (Cade): mostra o que o portal da Imprensa Nacional devolve hoje, para
adaptar o coletor quando o formato muda. Roda à mão pelo workflow "Diagnóstico do DOU"; não grava nada.

Uso: python scripts/diag_dou.py [AAAA-MM-DD]"""
import json
import re
import sys
from datetime import date, datetime, timedelta

from official import _get_once

day = datetime.strptime(sys.argv[1], "%Y-%m-%d").date() if len(sys.argv) > 1 and sys.argv[1] else date.today()
while day.weekday() >= 5:
    day -= timedelta(days=1)
print("dia", day)


def show(url: str, body_chars: int = 0) -> str:
    try:
        page = _get_once(url, 60).decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        print(f"\n### {url}\n  ERRO {type(exc).__name__}: {exc}")
        return ""
    t = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    print(f"\n### {url}\n  {len(page)} bytes; título: {(t.group(1).strip()[:80] if t else '-')!r}")
    scripts = re.findall(r"<script([^>]*)>(.*?)</script>", page, re.S)
    for attrs, body in scripts:
        if 'src=' in attrs:
            print("  script src:", re.search(r'src="([^"]+)"', attrs).group(1)[:140])
        else:
            flat = " ".join(body.split())[:260]
            print(f"  script inline {attrs.strip()[:70]!r}: {len(body)} chars | {flat!r}")
    for pat in (r"jsonArray", r"urlTitle", r"hierarchyStr", r"Defesa Econ", r"leiturajornal", r"/api/[\w/.-]+", r"https?://[\w.-]*in\.gov\.br/[\w/.-]*(?:api|json|servic)[\w/.?=&-]*",
                r"portlet[\w-]*", r"data-[\w-]*(?:url|api|endpoint)[\w-]*=\"[^\"]+\""):
        found = sorted(set(re.findall(pat, page)))
        if found:
            print(f"  achou {pat!r}: {len(found)} | {found[:8]}")
    if body_chars:
        txt = re.sub(r"\s+", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S))
        txt = re.sub(r"<[^>]+>", " ", txt)
        print("  texto:", re.sub(r"\s+", " ", txt)[:body_chars])
    return page


d = f"{day:%d-%m-%Y}"
page = show(f"https://www.in.gov.br/leiturajornal?data={d}&secao=do3", 700)
show(f"https://www.in.gov.br/leiturajornal?data={d}&secao=do1", 300)
show("https://www.in.gov.br/leiturajornal", 300)
show(f"https://www.in.gov.br/consulta/-/buscar/dou?q=%22Conselho+Administrativo+de+Defesa+Econ%C3%B4mica%22&s=todos&exactDate=dia&sortType=0", 500)
show(f"https://www.in.gov.br/servicos/diario-oficial-da-uniao", 200)
# blocos JSON grandes embutidos no HTML (estado inicial de aplicação React)
for m in re.finditer(r">\s*(\{.{2000,}?\}|\[.{2000,}?\])\s*</script>", page, re.S):
    blob = m.group(1)
    try:
        obj = json.loads(blob)
        print("\nJSON embutido:", type(obj).__name__, list(obj)[:15] if isinstance(obj, dict) else len(obj))
    except Exception:  # noqa: BLE001
        print("\nbloco tipo JSON que não abre:", blob[:200])

# endereços e padrão extras, passados pelo workflow (DIAG_URLS separados por espaço; DIAG_PADRAO é uma regex)
import os  # noqa: E402

pad = os.environ.get("DIAG_PADRAO", "").strip() or r"https?:[\\/\w.%-]*(?:dou|diario|leitura|pesquisa|inlabs|jornal)[\\/\w.%?=&-]*"
urls = sorted(set(u.replace("\\u002F", "/").replace("\\/", "/") for u in re.findall(pad, page, re.I)))
print(f"\n=== endereços na página nova que casam com o padrão ({len(urls)}) ===")
for u in urls[:150]:
    print(" ", u[:200])
labels = sorted(set(re.findall(r'"title":"([^"]{3,80})","(?:description|@id|url|href)', page)))
print(f"\n=== títulos de itens na página nova ({len(labels)}) ===\n ", " | ".join(labels[:120])[:4000])
for u in os.environ.get("DIAG_URLS", "").split():
    show(u, 600)
