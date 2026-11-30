"""Fontes oficiais e públicas: CVM (fatos relevantes), Diário Oficial (atos do Cade) e Banco Central.

Tudo aqui é tolerante a falhas: se uma fonte não responder, a função devolve vazio e um status de erro,
e o resto do portal segue normalmente.
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Safari/537.36"

# Palavras que tornam um "Comunicado ao Mercado" relevante para M&A e mercado de capitais.
CVM_KEYWORDS = re.compile(
    r"aquisi|incorpora|fus[aã]o|cis[aã]o|aliena|venda|compra|opa|oferta|deb[eê]nture|emiss[aã]o|"
    r"reestrutura|recupera[cç][aã]o judicial|controle|participa[cç][aã]o|joint|parceria|cade|"
    r"acordo de investimento|combina[cç][aã]o de neg[oó]cios|fechamento de capital|cancelamento de registro",
    re.I,
)


def _get(url: str, timeout: int = 60) -> bytes:
    """GET com uma nova tentativa: algumas APIs públicas (BCB) falham de forma intermitente."""
    try:
        return _get_once(url, timeout)
    except Exception:  # noqa: BLE001
        import time
        time.sleep(5)
        return _get_once(url, timeout)


def _get_once(url: str, timeout: int) -> bytes:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ---------------------------------------------------------------- CVM: fatos relevantes e comunicados

def cvm_filings(after: date, until: date) -> tuple[list[dict], str | None]:
    """Fatos relevantes (todos) e comunicados ao mercado ligados a M&A/ECM entregues à CVM depois de `after`
    e até `until`. Fonte: dados abertos da CVM, conjunto IPE do ano, que é publicado com alguns dias de atraso;
    por isso cada edição traz o que ficou disponível desde a edição anterior."""
    year = until.year
    base = f"https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{year}"
    try:
        try:
            raw = _get(base + ".zip", timeout=120)
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
                text = z.read(name).decode("latin-1")
        except Exception:  # noqa: BLE001 - alguns anos são publicados só em CSV
            text = _get(base + ".csv", timeout=120).decode("latin-1")
    except Exception as exc:  # noqa: BLE001
        return [], f"{type(exc).__name__}: {exc}"

    out, seen = [], set()
    lo, hi = after.isoformat(), until.isoformat()
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    for row in reader:
        delivered = row.get("Data_Entrega", "")[:10]
        if not (lo < delivered <= hi):
            continue
        cat = row.get("Categoria", "")
        assunto = row.get("Assunto", "") or row.get("Tipo", "")
        is_fato = cat.lower().startswith("fato relevante")
        if not (is_fato or (cat.lower().startswith("comunicado ao mercado") and CVM_KEYWORDS.search(assunto))):
            continue
        key = (row.get("Nome_Companhia"), assunto)
        if key in seen:  # reapresentações (versões) do mesmo documento
            continue
        seen.add(key)
        out.append({
            "kind": "Fato relevante" if is_fato else "Comunicado ao mercado",
            "company": (row.get("Nome_Companhia") or "").strip(),
            "subject": assunto.strip(),
            "date": delivered,
            "link": row.get("Link_Download", ""),
        })
    out.sort(key=lambda r: (r["kind"] != "Fato relevante", r["date"], r["company"]))
    return out, None


ENET = "https://www.rad.cvm.gov.br/ENET/frmConsultaExternaCVM.aspx"


def cvm_realtime(start: datetime, end: datetime) -> tuple[list[dict], str | None]:
    """Fatos relevantes (todos) e comunicados ao mercado ligados a M&A/ECM entregues à CVM em [start, end),
    pela consulta pública do sistema Empresas.NET, que mostra o documento minutos depois do protocolo."""
    import http.cookiejar
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    payload = {"dataDe": f"{start:%d/%m/%Y}", "dataAte": f"{end:%d/%m/%Y}", "empresa": "", "setorAtividade": "-1",
               "categoriaEmissor": "-1", "situacaoEmissor": "-1", "tipoParticipante": "-1", "dataReferencia": "",
               "categoria": "IPE_-1_-1_-1", "periodo": "2", "horaIni": "", "horaFim": "", "palavraChave": "",
               "ultimaDtRef": "false", "tipoEmpresa": "0", "token": "", "versaoCaptcha": ""}
    try:
        opener.open(urllib.request.Request(ENET, headers={"User-Agent": UA}), timeout=40).read()  # cookies de sessão
        req = urllib.request.Request(ENET + "/ListarDocumentos", data=json.dumps(payload).encode(), headers={
            "User-Agent": UA, "Content-Type": "application/json; charset=utf-8", "X-Requested-With": "XMLHttpRequest",
            "Referer": ENET, "Origin": "https://www.rad.cvm.gov.br"})
        resp = json.loads(opener.open(req, timeout=90).read().decode("utf-8", "replace"))["d"]
        if resp.get("temErro") or resp.get("expirouSessao"):
            raise RuntimeError(resp.get("msgErro") or "sessão expirada")
    except Exception as exc:  # noqa: BLE001
        return [], f"{type(exc).__name__}: {exc}"

    lo, hi = start.strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M")
    out, seen = [], set()
    for rec in (resp.get("dados") or "").split("&*"):
        f = rec.split("$&")
        if len(f) < 11:
            continue
        cat = _clean(f[2])
        m = re.search(r"(\d{2})/(\d{2})/(\d{4})\s+(\d{2}:\d{2})", _clean(f[6]))
        if not m:
            continue
        delivered = f"{m[3]}-{m[2]}-{m[1]} {m[4]}"
        if not (lo <= delivered < hi):
            continue
        assunto = _clean(f[11] if len(f) > 11 else "") or _clean(f[4]).strip(" -") or _clean(f[3])
        is_fato = cat.lower().startswith("fato relevante")
        if not (is_fato or (cat.lower().startswith("comunicado ao mercado") and CVM_KEYWORDS.search(assunto))):
            continue
        company = _clean(f[1])
        if (company, assunto) in seen:  # reapresentações (versões) do mesmo documento
            continue
        seen.add((company, assunto))
        prot = re.search(r"NumeroProtocoloEntrega=(\d+)", f[10])
        out.append({
            "kind": "Fato relevante" if is_fato else "Comunicado ao mercado",
            "company": company,
            "subject": assunto,
            "date": delivered[:10],
            "time": delivered[11:],
            "link": f"https://www.rad.cvm.gov.br/ENET/frmExibirArquivoIPEExterno.aspx?NumeroProtocoloEntrega={prot[1]}"
                    if prot else ENET,
        })
    out.sort(key=lambda r: (r["kind"] != "Fato relevante", r["date"], r.get("time", ""), r["company"]))
    return out, None


# ---------------------------------------------------------------- Diário Oficial: atos do Cade

def _clean(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t or "")).strip()


def _article_text(url_title: str) -> str | None:
    """Texto integral de uma publicação do DOU (o resumo da leitura do jornal vem cortado)."""
    try:
        page = _get(f"https://www.in.gov.br/web/dou/-/{url_title}", 30).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r'<div class="texto-dou">(.*?)</div>\s*(?:<div|</div>)', page, re.S)
    return _clean(m.group(1)) if m else None


SUFFIXES = re.compile(r",?\s*\b(?:S\.?\s?/?A\.?|Ltda\.?|LTDA\.?|GmbH|Inc\.?|LLC|L\.?P\.?|Limited|Ltd\.?|B\.V\.|S\.?A\.?R\.?L\.?|"
                      r"Participa[çc][õo]es|Empreendimentos|Holding)\b\.?", re.I)


def short_parties(parties: str) -> str:
    """'Sanofi e Cheplapharm Arzneimittel GmbH' -> 'Sanofi e Cheplapharm Arzneimittel' (nomes legíveis para manchete)."""
    names = [SUFFIXES.sub("", n).strip(" ,.-") for n in re.split(r",\s*|\s+e\s+(?=[A-ZÁÉÍÓÚ0-9])", parties) if n.strip()]
    names = [n for n in names if n]
    if not names:
        return "empresas não identificadas"
    if len(names) > 4:
        return ", ".join(names[:4]) + f" e mais {len(names) - 4}"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]


def explain_act(a: dict) -> tuple[str, str]:
    """Manchete e explicação em linguagem simples para um ato do Cade."""
    who = short_parties(a["parties"])
    nature = (a["nature"] or "").lower()
    if a["kind"] == "Notificação ao Cade":
        head = f"Novo negócio notificado ao Cade: {nature or 'operação'} envolvendo {who}"
        why = ("As empresas informaram o negócio ao Cade (órgão antitruste), que vai analisar se ele prejudica a "
               "concorrência. É sinal de um deal fechado ou perto de fechar, às vezes antes de sair na imprensa.")
    elif a["decision"] == "Aprovação sem restrições":
        head = f"Cade aprova, sem restrições, a operação entre {who}"
        why = "O órgão antitruste liberou o negócio sem exigir nada em troca; a operação agora pode ser concluída."
    elif a["decision"] == "Aprovação com restrições":
        head = f"Cade aprova com restrições a operação entre {who}"
        why = "O negócio foi liberado, mas com condições (por exemplo, venda de ativos ou compromissos de conduta)."
    elif a["decision"] == "Impugnação/reprovação":
        head = f"Cade questiona a operação entre {who}"
        why = "O órgão antitruste viu risco à concorrência; o caso segue para julgamento ou foi barrado."
    else:
        head = f"Cade se manifesta sobre a operação entre {who}"
        why = "Despacho do órgão antitruste sobre o negócio; veja a íntegra no Diário Oficial."
    return head, why


def split_cade_acts(text: str, title: str) -> list[dict]:
    """Separa um bloco do Cade (edital ou despacho) em atos de concentração individuais."""
    acts = []
    for seg in re.split(r"(?=Ato de Concentra[çc][ãa]o n[ºo°.])", text):
        num = re.search(r"Ato de Concentra[çc][ãa]o n[ºo°.]\s*([\d./-]+\d)", seg)
        if not num:
            continue
        def grab(pat):
            m = re.search(pat, seg, re.I)
            return m.group(1).strip(" .;") if m else ""
        parties = grab(r"(?:Requerentes?|Partes|Interessad[oa]s?)\s*:\s*(.+?)\s*(?:Advogad|Natureza|Decis|Assunto|Setor|Procurador|$)")
        nature = grab(r"Natureza da opera[çc][ãa]o\s*:\s*(.+?)(?:\.\s+[A-ZÁÉÍÓÚ][^:.]{0,45}:|$)")
        decision = grab(r"Decis[ãa]o\s*:\s*(.+?)(?:\.\s|$)")
        if not decision:  # despachos costumam trazer a decisão por extenso ("aprovo ... sem restrições")
            if re.search(r"aprov\w*[^.]{0,80}sem restri", seg, re.I):
                decision = "Aprovação sem restrições"
            elif re.search(r"aprov\w*[^.]{0,80}(?:com restri|condiciona|ACC|acordo em controle)", seg, re.I):
                decision = "Aprovação com restrições"
            elif re.search(r"impugna|reprova|veta", seg, re.I):
                decision = "Impugnação/reprovação"
        if "EDITA" in title.upper():
            kind = "Notificação ao Cade"
        elif re.search(r"aprov|sem restri", decision, re.I):
            kind = "Aprovado pelo Cade"
        elif decision:
            kind = "Decisão do Cade"
        else:
            kind = "Despacho do Cade"
        acts.append({"number": num.group(1), "parties": parties, "nature": nature, "decision": decision, "kind": kind})
    return acts


def dou_cade(day: date) -> tuple[list[dict], str | None]:
    """Publicações do Cade no Diário Oficial do dia (seções 1 e 3): notificações de atos de concentração,
    aprovações e outras decisões. Fonte: leitura do jornal no portal da Imprensa Nacional."""
    out, errors, seen = [], [], set()
    for secao in ("do1", "do3"):
        url = f"https://www.in.gov.br/leiturajornal?data={day:%d-%m-%Y}&secao={secao}"
        try:
            page = _get(url).decode("utf-8", "replace")
            m = re.search(r'<script id="params" type="application/json">\s*(\{.*?\})\s*</script>', page, re.S)
            if not m:
                # diz o que veio no lugar (título e tamanho da página), para dar para saber se é manutenção,
                # bloqueio ou mudança de formato sem precisar abrir o portal
                t = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
                ids = ",".join(sorted(set(re.findall(r'<script[^>]+id="([^"]+)"', page)))[:6])
                errors.append(f"{secao}: formato inesperado ({len(page)} bytes; título: {(t.group(1).strip()[:60] if t else 'sem título')!r}; scripts: {ids or 'nenhum com id'})")
                continue
            for art in json.loads(m.group(1)).get("jsonArray", []):
                hier = art.get("hierarchyStr", "") or ""
                if "Defesa Econ" not in hier:
                    continue
                text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", art.get("content", "") or "")).strip()
                title = (art.get("title") or art.get("titulo") or "").strip()
                blob = f"{title} {text}".lower()
                if not any(k in blob for k in ("ato de concentra", "concentração econômica", "aprovação", "aprova")):
                    continue
                if art.get("urlTitle") in seen:
                    continue
                seen.add(art.get("urlTitle"))
                link = f"https://www.in.gov.br/web/dou/-/{art.get('urlTitle', '')}"
                full = _article_text(art.get("urlTitle", "")) or text
                acts = split_cade_acts(full, title)
                for a in acts:
                    head, why = explain_act(a)
                    out.append({
                        "kind": a["kind"],
                        "title": a["parties"] or f"Ato de Concentração nº {a['number']}",
                        "headline": head,
                        "explain": why,
                        "number": a["number"],
                        "summary": " · ".join(x for x in [
                            f"AC nº {a['number']}", a["nature"] and f"Operação: {a['nature']}",
                            a["decision"] and f"Decisão: {a['decision']}"] if x)[:500],
                        "date": day.isoformat(), "section": secao.upper(), "link": link,
                    })
                if not acts:
                    out.append({"kind": "Publicação do Cade", "title": title, "summary": text[:500],
                                "date": day.isoformat(), "section": secao.upper(), "link": link})
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{secao}: {type(exc).__name__}: {exc}")
    # sábado e domingo não há Diário Oficial: a página do dia não existe e o portal responde 404 ou 502.
    # Isso não é falha da fonte (em dia útil, o erro continua aparecendo).
    if day.weekday() >= 5 and errors and all("HTTPError" in e for e in errors):
        errors = []
    return out, ("; ".join(errors) or None) if not out else None


# ---------------------------------------------------------------- Banco Central: Selic, IPCA e Focus

def _sgs_last(code: int) -> dict | None:
    data = json.loads(_get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados/ultimos/1?formato=json", 30))
    if not data:
        return None
    return {"value": float(str(data[-1]["valor"]).replace(",", ".")), "date": data[-1]["data"]}


def _focus(indicator: str, years: list[int]) -> dict:
    flt = f"Indicador eq '{indicator}' and baseCalculo eq 0"
    q = urllib.parse.urlencode({"$filter": flt, "$orderby": "Data desc", "$top": "40", "$format": "json",
                                "$select": "Indicador,Data,DataReferencia,Mediana"}, quote_via=urllib.parse.quote)
    rows = json.loads(_get("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
                           f"ExpectativasMercadoAnuais?{q}", 30)).get("value", [])
    if not rows:
        return {}
    latest = rows[0]["Data"]
    return {"date": latest, **{str(y): r["Mediana"] for y in years for r in rows
                               if r["Data"] == latest and str(r["DataReferencia"]) == str(y)}}


def bcb_macro(today: date) -> tuple[dict, str | None]:
    out, errors = {}, []
    for name, code in (("selic_meta", 432), ("ipca_12m", 13522)):
        try:
            out[name] = _sgs_last(code)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"SGS {code}: {type(exc).__name__}")
    years = [today.year, today.year + 1]
    focus = {}
    for key, ind in (("ipca", "IPCA"), ("selic", "Selic"), ("pib", "PIB Total"), ("cambio", "Câmbio")):
        try:
            focus[key] = _focus(ind, years)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Focus {ind}: {type(exc).__name__}")
    if focus:
        out["focus"] = {"years": [str(y) for y in years], **focus}
    return out, ("; ".join(errors) or None)


def collect_official(edition_date: date, cvm_after: date | None = None, prev_macro: dict | None = None,
                     window: tuple[datetime, datetime] | None = None) -> tuple[dict, list[dict]]:
    """Coleta o que pertence à edição: documentos entregues à CVM na janela da edição (consulta em tempo real;
    se ela falhar, os dados abertos, que atrasam alguns dias) e o Diário Oficial do dia da edição."""
    status = []
    until = edition_date - timedelta(days=1)
    after = cvm_after or (until - timedelta(days=3))
    fatos, err, realtime = [], "sem janela", False
    if window:
        fatos, err = cvm_realtime(*window)
        realtime = err is None
    if not realtime:
        rt_err = err
        fatos, err = cvm_filings(after, until) if after < until else ([], None)
        if err and window:
            err = f"tempo real: {rt_err}; dados abertos: {err}"
    status.append({"id": "cvm-ipe", "name": "CVM (fatos relevantes)", "ok": err is None, "count": len(fatos), "error": err})
    cade, err = dou_cade(edition_date)
    status.append({"id": "dou-cade", "name": "Diário Oficial (Cade)", "ok": err is None, "count": len(cade), "error": err})
    macro, err = bcb_macro(edition_date)
    for k, v in (prev_macro or {}).items():  # se uma série falhou agora, mantém o último valor conhecido
        macro.setdefault(k, v)
    status.append({"id": "bcb", "name": "Banco Central (Selic, IPCA, Focus)", "ok": err is None,
                   "count": len(macro), "error": err})
    cvm_through = until.isoformat() if realtime else max([f["date"] for f in fatos], default=after.isoformat())
    return {"filings": fatos, "cade": cade, "macro": macro, "cvm_through": cvm_through, "cvm_realtime": realtime,
            "fetched_at": datetime.now().isoformat(timespec="minutes")}, status
