"""Cópias de PDF da CVM (save_pdfs em scripts/cias.py) com downloads simulados: nada é baixado de verdade.

    python3 scripts/tests/test_copias_pdf.py
"""
import sys, tempfile, pathlib, time, urllib.error, json
from datetime import datetime, timedelta
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import cias
tmp = pathlib.Path(tempfile.mkdtemp())
cias.PDF_DIR = tmp; cias.PDF_INDEX = tmp/"index.json"; cias.PDF_SKIP = tmp/"sem_copia.json"; cias.KEEP_PDFS = True
cias.log = lambda *a: None
REAL = datetime.now(cias.BRT)
class Relogio(datetime):
    dias = 0
    @classmethod
    def now(cls, tz=None): return (REAL + timedelta(days=cls.dias)).astimezone(tz) if tz else REAL.replace(tzinfo=None) + timedelta(days=cls.dias)
cias.datetime = Relogio
dia = lambda n: (REAL + timedelta(days=n)).strftime("%Y-%m-%d")
small = b"%PDF-1.4 " + b"x"*100; big = b"%PDF-1.4 " + b"x"*7_000_000
calls = []
def fake_get(url, timeout=0, tries=0):
    calls.append(url)
    if url == "ok": return small
    if url == "big": return big
    if url == "html": return b"<html><title>Em processamento</title></html>"
    if url in ("404", "410", "503", "429"): raise urllib.error.HTTPError(url, int(url), "x", {}, None)
    raise TimeoutError("x")
cias.get = fake_get
velho = dia(-3)  # entregue há 3 dias: não é "recente"
C = lambda i, u, d=velho, c="Fato Relevante", h="10:00": {"id": i, "u": u, "d": d, "h": h, "c": c, "nome": "X"}
def run(c):
    calls.clear(); cias._pdf_index = None; cias.save_pdfs(c, time.time()+60); return sorted(calls)
sk = lambda: json.loads((tmp/"sem_copia.json").read_text())

# 1. documentos antigos: cópia feita, grande demais e 404 não voltam; passageiros só uma vez por dia, 3 dias
c = [C(1,"ok"), C(2,"big"), C(3,"html"), C(4,"404"), C(5,"503"), C(6,"429")]
assert run(c) == sorted(["ok","big","html","404","503","429"])
assert run(c) == [], calls                        # mesmo dia: nada é baixado de novo
assert run(c) == []
assert sk()["5"]["n"] == 1 and sk()["4"].get("f") == 1 and sk()["2"].get("g") == 1
Relogio.dias = 1; assert run(c) == ["429","503","html"], calls   # dia seguinte: só os passageiros
assert run(c) == []
Relogio.dias = 2; assert run(c) == ["429","503","html"]
Relogio.dias = 3; assert run(c) == [], calls      # 3 dias diferentes com erro: abandona
assert (tmp/"1.pdf").exists() and "1" in json.loads((tmp/"index.json").read_text())

# 2. Fato Relevante com menos de 24 h: tentado em toda coleta e nunca abandonado, nem com 404 nem com 5 erros
Relogio.dias = 0; (tmp/"sem_copia.json").unlink()
novo = [C(20,"404",d=dia(0),h="00:01"), C(21,"503",d=dia(0),h="00:01"), C(22,"big",d=dia(0),h="00:01")]
for _ in range(5): r = run(novo)
assert r == ["404","503"], r                      # o grande demais saiu na primeira; os outros continuam
# ... e depois de 24 h passam a valer as regras normais
Relogio.dias = 2; assert run(novo) == ["503"], calls   # 404 é definitivo; 503 está no 2º dia contado
Relogio.dias = 3; assert run(novo) == ["503"]
Relogio.dias = 4; assert run(novo) == []

# 3. outro documento com menos de 24 h (não é FR): tentado em toda coleta, mas abandona com 404
Relogio.dias = 0; (tmp/"sem_copia.json").unlink()
outro = [C(30,"404",d=dia(0),h="00:01",c="Comunicado ao Mercado"), C(31,"html",d=dia(0),h="00:01",c="Comunicado ao Mercado")]
assert run(outro) == ["404","html"]
assert run(outro) == ["html"]

# 4. CVM fora do ar: para em 3 e não conta as tentativas
(tmp/"sem_copia.json").unlink()
d = [C(40+i,"down") for i in range(6)]
for _ in range(5): assert run(d) == ["down"]*3, calls
assert not any(str(40+i) in sk() for i in range(6)), sk()
# um só documento que nunca responde (os outros respondem): conta um dia por vez e é abandonado no 4º dia
m = [C(50,"down"), C(51,"ok")]
for n in (0, 1, 2):
    Relogio.dias = n; assert run(m)[0] == "down"; assert run(m) == []
Relogio.dias = 3; assert run(m) == []
print("ok: cópias de PDF")
