#!/usr/bin/env python3
"""Gera o digest diário do portal.

Fluxo:
  1. Lê as fontes (config/sources.json) e baixa os RSS em paralelo.
  2. Normaliza, filtra pela janela de tempo e agrupa matérias repetidas
     (mesma notícia em vários veículos vira um único "cluster").
  3. Faz um pré-ranking por palavras-chave do perfil, peso da fonte e cobertura.
  4. Envia os clusters mais relevantes para o Claude, que devolve para cada um:
     categoria, nota de importância para o perfil, resumo, o que envolve,
     como interpretar, impacto e (quando houver) os dados do deal.
  5. Pede ao Claude o "briefing do dia" a partir das notícias analisadas.
  6. Busca cotações de mercado e grava site/data/digest.json + arquivo histórico.

Sem ANTHROPIC_API_KEY, a análise vem da rotina do Claude Code (ver ROUTINE.md), que grava
site/data/claude_analysis.json; o que ainda não foi analisado fica no modo heurístico.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import random
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "site" / "data"
ARCHIVE = DATA / "archive"
CACHE_FILE = DATA / "analysis_cache.json"
ROUTINE_FILE = DATA / "claude_analysis.json"  # escrito pela rotina do Claude Code
DEALS_DB = DATA / "deals_db.json"  # base histórica de deals, acumulada edição a edição
LEADS_DB = DATA / "leads_db.json"  # oportunidades em aberto (rumores, processos de venda, busca de sócio...)

BRT = timezone(timedelta(hours=-3))
UA = "Mozilla/5.0 (compatible; PortalN1/1.0; +https://github.com/)"
MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
MAX_ANALYZE = int(os.environ.get("MAX_ANALYZE", "90"))
BATCH_SIZE = 15
OFFICIAL_VERSION = 5  # mude para forçar uma nova coleta das fontes oficiais na edição corrente
EDITION_CLOSE_HOUR = 8  # cada edição cobre as 24h até as 08h (BRT) do seu dia

CATEGORIES = {
    "mna": "M&A e Deals",
    "mercados": "Mercados e Bolsa",
    "macro": "Macro Brasil",
    "politica": "Política",
    "internacional": "Internacional",
    "empresas": "Empresas",
    "tech": "Tech e Inovação",
    "outros": "Outros",
}

# Heurística de categoria quando não há IA (ordem importa).
CATEGORY_HINTS = [
    ("mna", ["fusão", "aquisição", "adquire", "compra de", "compra fatia", "merger", "acquisition", "acquire", "takeover",
             "buyout", "ipo", "follow-on", "private equity", "venture", "joint venture", "deal", "oferta de ações", "cade"]),
    ("mercados", ["ibovespa", "bolsa", "dólar", "ações", "juros futuros", "treasur", "s&p", "nasdaq", "dow", "stocks",
                  "markets", "petróleo", "brent", "bitcoin", "commodit"]),
    ("macro", ["selic", "copom", "ipca", "inflação", "pib", "banco central", "fiscal", "arcabouço", "haddad", "tesouro"]),
    ("politica", ["lula", "congresso", "senado", "câmara", "stf", "eleição", "ministro", "governo", "planalto"]),
    ("internacional", ["trump", "china", "fed", "europa", "ucrânia", "rússia", "israel", "eua", "u.s.", "world", "tariff"]),
    ("tech", ["inteligência artificial", " ia ", "ai ", "startup", "nvidia", "openai", "tecnologia", "chip"]),
]

MARKET_SYMBOLS = [
    ("^BVSP", "Ibovespa", "pts"),
    ("BRL=X", "Dólar", "R$"),
    ("EURBRL=X", "Euro", "R$"),
    ("^GSPC", "S&P 500", "pts"),
    ("^IXIC", "Nasdaq", "pts"),
    ("^TNX", "Treasury 10a", "%"),
    ("BZ=F", "Brent", "US$"),
    ("GC=F", "Ouro", "US$"),
    ("BTC-USD", "Bitcoin", "US$"),
]


# ---------------------------------------------------------------- utilidades

def edition_window(now: datetime) -> tuple[datetime, datetime]:
    """Janela da edição vigente: das 08h do dia anterior às 08h do dia da edição (BRT).
    Antes das 08h, a edição vigente ainda é a de ontem."""
    end = now.replace(hour=EDITION_CLOSE_HOUR, minute=0, second=0, microsecond=0)
    if now < end:
        end -= timedelta(days=1)
    return end - timedelta(days=1), end


def log(msg: str) -> None:
    print(f"[{datetime.now(BRT):%H:%M:%S}] {msg}", flush=True)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def fold(text: str) -> str:
    """minúsculas e sem acento, para comparação."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


STOP = set("a o e de da do das dos em no na nos nas um uma para por com que se ao à as os the of to in and for on is at by with from as after over".split())


def tokens(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", fold(title)) if len(w) > 2 and w not in STOP}


def item_id(link: str, title: str) -> str:
    return hashlib.sha1((link or title).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- coleta

def gnews_url(query: str, lang: str = "pt", when: str = "2d") -> str:
    if lang == "en":
        params = {"q": f"{query} when:{when}", "hl": "en-US", "gl": "US", "ceid": "US:en"}
    else:
        params = {"q": f"{query} when:{when}", "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)


def entry_time(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    for key in ("published", "updated"):
        if entry.get(key):
            try:
                return parsedate_to_datetime(entry[key]).astimezone(timezone.utc)
            except (TypeError, ValueError):
                pass
    return None


def fetch_source(src: dict, cutoff: datetime) -> tuple[dict, list[dict], str | None]:
    src, items, err = _fetch_source(src, cutoff)
    if (err or not items) and src.get("url") and src["url"].startswith("http"):
        # RSS direto falhou ou veio vazio: tenta o mesmo veículo via Google News.
        domain = urllib.parse.urlparse(src["url"]).hostname.removeprefix("www.").removeprefix("feeds.")
        domain = {"folha.uol.com.br": "folha.uol.com.br", "a.dj.com": "wsj.com", "bloomberg.com": "bloomberg.com"}.get(domain, domain)
        fb = {**src, "gnews": f"site:{domain}"}
        fb.pop("url")
        _, fb_items, fb_err = _fetch_source(fb, cutoff)
        if fb_items:
            return src, fb_items, None
        err = err or fb_err
    return src, items, err


def _fetch_source(src: dict, cutoff: datetime) -> tuple[dict, list[dict], str | None]:
    import feedparser
    url = src.get("url") or gnews_url(src["gnews"], src.get("lang", "pt"), src.get("when", "2d"))
    if src.get("lookback_hours"):  # fontes de baixo volume podem olhar mais para trás
        cutoff = datetime.now(timezone.utc) - timedelta(hours=src["lookback_hours"])
    try:
        if url.startswith("file:") or os.path.exists(url):
            parsed = feedparser.parse(url.removeprefix("file://"))
        else:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, */*"})
            # o Google News devolve 429 (limite de pedidos) quando muitas buscas saem juntas: em 23/11 o Radar M&A
            # Brasil ficou de fora por isso. 429 e erro 5xx são temporários: tenta de novo, com espera crescente
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        parsed = feedparser.parse(resp.read())
                    break
                except urllib.error.HTTPError as exc:
                    if attempt == 2 or not (exc.code == 429 or exc.code >= 500):
                        raise
                    time.sleep(4 * (attempt + 1) + random.random() * 3)
    except Exception as exc:  # noqa: BLE001 - qualquer falha de rede não pode derrubar o digest
        return src, [], f"{type(exc).__name__}: {exc}"

    items = []
    is_gnews = "gnews" in src
    for e in parsed.entries[:60]:
        title = strip_html(e.get("title", ""))
        if not title:
            continue
        published = entry_time(e)
        if published and published < cutoff:
            continue
        outlet = src["name"]
        if is_gnews:
            # Google News: "Título - Veículo"
            m = re.match(r"^(.*)\s+-\s+([^-]{2,60})$", title)
            if m:
                title, gn_outlet = m.group(1).strip(), m.group(2).strip()
                if src["id"].startswith("q-"):
                    outlet = gn_outlet
            src_name = (e.get("source") or {}).get("title")
            if src_name and src["id"].startswith("q-"):
                outlet = src_name
        snippet = strip_html(e.get("summary", ""))[:600]
        if is_gnews:
            snippet = ""  # o resumo do Google News só repete o título
        items.append({
            "id": item_id(e.get("link", ""), title),
            "title": title,
            "link": e.get("link", ""),
            "source": outlet,
            "source_id": src["id"],
            "region": src.get("region", "BR"),
            "weight": src.get("weight", 1.0),
            "published": (published or datetime.now(timezone.utc)).isoformat(),
            "snippet": snippet,
        })
    return src, items, None


def collect(sources_cfg: dict) -> tuple[list[dict], list[dict]]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=sources_cfg.get("lookback_hours", 30))
    all_items, status = [], []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for src, items, err in pool.map(lambda s: fetch_source(s, cutoff), sources_cfg["sources"]):
            status.append({"id": src["id"], "name": src["name"], "ok": err is None, "count": len(items), "error": err})
            all_items.extend(items)
            log(f"{'OK ' if err is None else 'ERR'} {src['id']:<20} {len(items):>3} itens {err or ''}")
    return all_items, status


# ---------------------------------------------------------------- agrupamento e ranking

def cluster(items: list[dict]) -> list[dict]:
    """Junta a mesma notícia publicada em veículos diferentes (similaridade de Jaccard nos títulos)."""
    items = sorted(items, key=lambda i: -i["weight"])
    clusters: list[dict] = []
    for it in items:
        tk = tokens(it["title"])
        best, best_sim = None, 0.0
        for c in clusters:
            inter = len(tk & c["_tokens"])
            if not inter:
                continue
            sim = inter / len(tk | c["_tokens"])
            if sim > best_sim:
                best, best_sim = c, sim
        if best and best_sim >= 0.5:
            if all(o["link"] != it["link"] for o in best["outlets"]):
                best["outlets"].append({"source": it["source"], "link": it["link"], "title": it["title"]})
            best["published"] = min(best["published"], it["published"])
            if not best["snippet"] and it["snippet"]:
                best["snippet"] = it["snippet"]
            best["region_set"].add(it["region"])
            best["member_ids"].append(it["id"])
            continue
        clusters.append({
            **it,
            "_tokens": tk,
            "outlets": [{"source": it["source"], "link": it["link"], "title": it["title"]}],
            "region_set": {it["region"]},
            "member_ids": [it["id"]],
        })
    for c in clusters:
        c.pop("_tokens")
        c["region"] = "BR" if "BR" in c.pop("region_set") else "INTL"
    return clusters


def has_word(kw: str, text: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(fold(kw)) + r"(?![a-z0-9])", text) is not None


def prescore(c: dict, profile: dict) -> float:
    text = fold(f"{c['title']} {c['snippet']}")
    score = c["weight"] * 2
    for kw, w in profile.get("keywords_boost", {}).items():
        if has_word(kw, text):
            score += w
    for kw in profile.get("deprioritize", []):
        if has_word(kw, text):
            score -= 4
    score += min(len({o["source"] for o in c["outlets"]}) - 1, 4) * 1.5
    return round(score, 2)


def guess_category(c: dict) -> str:
    text = f" {fold(c['title'] + ' ' + c['snippet'])} "
    for cat, words in CATEGORY_HINTS:
        if any(fold(w) in text for w in words):
            return cat
    return "empresas" if c["region"] == "BR" else "internacional"


# ---------------------------------------------------------------- IA (Claude)

LEAD_SIGNALS = ["Venda", "Entrada de investidor", "Captação", "IPO", "Reestruturação", "Aquisição"]
LEAD_ALIASES = {"Busca de sócio": "Entrada de investidor"}  # nomes antigos

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "headline": {"type": "string"},
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "importance": {"type": "integer"},
                    "importance_reason": {"type": "string"},
                    "summary": {"type": "string"},
                    "involves": {"type": "string"},
                    "interpretation": {"type": "string"},
                    "impact": {"type": "string"},
                    "sentiment": {"type": "string", "enum": ["positivo", "negativo", "neutro", "misto"]},
                    "entities": {"type": "array", "items": {"type": "string"}},
                    "tags": {"type": "array", "items": {"type": "string"}},
                    "is_deal": {"type": "boolean"},
                    "deal": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string"},
                            "buyer": {"type": "string"},
                            "target": {"type": "string"},
                            "value": {"type": "string"},
                            "stage": {"type": "string"},
                            "sector": {"type": "string"},
                            "advisors": {"type": "string"},
                        },
                        "required": ["type", "buyer", "target", "value", "stage", "sector", "advisors"],
                        "additionalProperties": False,
                    },
                    "lead": {  # opcional: sinal de transação que ainda pode ser disputada por assessores
                        "type": "object",
                        "properties": {
                            "signal": {"type": "string", "enum": LEAD_SIGNALS},
                            "company": {"type": "string"},
                            "counterparty": {"type": "string"},
                            "advisors": {"type": "string"},
                            "why": {"type": "string"},
                        },
                        "required": ["signal", "company", "counterparty", "advisors", "why"],
                        "additionalProperties": False,
                    },
                },
                "required": ["id", "headline", "category", "importance", "importance_reason", "summary", "involves",
                             "interpretation", "impact", "sentiment", "entities", "tags", "is_deal", "deal"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}

BRIEF_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "mood": {"type": "string"},
        "tldr": {"type": "array", "items": {"type": "string"}},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "text": {"type": "string"},
                    "item_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["category", "text", "item_ids"],
                "additionalProperties": False,
            },
        },
        "watchlist": {"type": "array", "items": {"type": "string"}},
        "connections": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["headline", "mood", "tldr", "sections", "watchlist", "connections"],
    "additionalProperties": False,
}


def system_prompt(profile: dict) -> str:
    return f"""Você é o editor-chefe e analista sênior de um portal de notícias pessoal, escrito para uma única pessoa.

Leitor: {profile.get('name', 'o leitor')} — {profile.get('role', '')}.
Contexto do leitor: {profile.get('description', '')}
Prioridades (em ordem): {'; '.join(profile.get('priorities', []))}.
Baixa prioridade: {', '.join(profile.get('deprioritize', []))}.

Seu trabalho é poupar o tempo do leitor: ele precisa chegar ao escritório sabendo o que importa, por que importa e o que observar.
Escreva sempre em português do Brasil, em tom de analista de banco de investimento: direto, específico, sem floreios e sem clichês.
Use números, nomes de empresas, pessoas e valores sempre que a fonte trouxer. Nunca invente fatos, valores ou nomes que não estejam no material;
quando algo não estiver claro, diga que a informação não foi divulgada. Interpretação e impacto são análise sua, e devem ser tratados como tal."""


ANALYSIS_INSTRUCTIONS = """Analise cada notícia abaixo (título, veículos que publicaram e trecho) e devolva um objeto por notícia, com o mesmo "id".

Campos:
- headline: título em português, claro e informativo (traduza se estiver em inglês), até 110 caracteres.
- category: mna (fusões, aquisições, IPOs, follow-ons, PE/VC, dívida corporativa, reestruturações), mercados (bolsa, câmbio, juros, commodities), macro (economia brasileira, BC, fiscal), politica (política brasileira), internacional (geopolítica e economia global), empresas (resultados e estratégia corporativa sem deal), tech, outros.
- importance: 1 a 10, para ESTE leitor. 9-10 = muda o dia dele ou o mercado (deal grande no Brasil, decisão de juros, choque político/geopolítico); 7-8 = precisa saber antes da primeira reunião; 5-6 = vale saber; 3-4 = periférico; 1-2 = ruído. Notícia coberta por vários veículos tende a ser mais importante.
- importance_reason: uma frase curta explicando a nota.
- summary: 2 a 3 frases com o fato principal e os números.
- involves: quem e o quê está envolvido (empresas, pessoas, órgãos, valores, setor).
- interpretation: como ler a notícia; o que ela sinaliza, o contexto que falta no título, se é rotina ou ponto de inflexão.
- impact: quem ganha, quem perde, efeito provável em ativos, setores ou no mercado brasileiro; para M&A, implicações para concorrentes, múltiplos e pipeline de deals.
- sentiment: para o mercado/empresas envolvidas.
- entities: até 6 nomes próprios relevantes (empresas, pessoas, órgãos).
- tags: até 4 palavras-chave curtas.
- is_deal: true se for uma transação (M&A, IPO, follow-on, emissão relevante, investimento de PE/VC, venda de ativo, JV, reestruturação).
- deal: se is_deal, preencha tipo (ex.: Aquisição, Fusão, IPO, Follow-on, Venda de ativo, Investimento PE, Rodada VC, Emissão de dívida, Reestruturação), comprador/investidor, alvo, valor (com moeda, ou "não divulgado"), estágio (Rumor, Em negociação, Anunciado, Aprovado pelo Cade, Concluído, Cancelado), setor e assessores (ou "não divulgado"). Se não for deal, preencha todos com string vazia.
- lead (opcional; inclua só quando houver): sinal de uma transação que ainda não foi fechada e em que um escritório de advocacia de M&A pode se oferecer para assessorar uma das partes. Exemplos: empresa contratou banco ou "avalia venda", fundo procura comprador para ativo, empresa busca investidor ou novo sócio, plano de IPO ou follow-on, reestruturação ou recuperação judicial, empresa anuncia que quer comprar no setor, negociação exclusiva em andamento. Não use para deal já anunciado, assinado ou concluído, nem para notícias fora do Brasil sem empresa brasileira envolvida. Campos: signal (um de: Venda, Entrada de investidor, Captação, IPO, Reestruturação, Aquisição; use Entrada de investidor quando um fundo ou investidor vai entrar no capital, com aporte ou compra de participação), company (a empresa ou ativo no centro da oportunidade), counterparty (contraparte conhecida, ou "não divulgado"), advisors (bancos, assessores ou escritórios já citados, ou "não divulgado"), why (1 a 2 frases: por que é uma oportunidade e quem faria sentido abordar).

Notícias:
"""

BRIEF_INSTRUCTIONS = """Com base nas notícias analisadas abaixo (já ordenadas por importância), escreva o briefing matinal do leitor — a newsletter que substitui todas as outras.

- headline: a manchete do dia em uma frase forte.
- mood: uma frase sobre o clima do dia (ex.: "Dia de aversão a risco com Fed e fiscal no radar").
- tldr: 5 a 7 tópicos com o essencial; cada um com 1-2 frases, específico, com números.
- sections: um parágrafo curto (3-5 frases) por categoria que tenha notícias relevantes, conectando os fatos e dizendo o que significam; item_ids = ids das notícias citadas.
- watchlist: 3 a 6 pontos para acompanhar hoje/nos próximos dias (agenda, decisões, desdobramentos de deals).
- connections: 2 a 4 conexões não óbvias entre notícias diferentes (ex.: como um fato internacional afeta um deal ou setor no Brasil).

Fontes oficiais: cite no briefing só fatos relevantes da CVM que tratem de M&A ou mercado de capitais (aquisição, fusão, venda de ativo, oferta de ações, OPA, fechamento de capital), dizendo que vieram de fato relevante. Não cite fatos relevantes rotineiros, atos do Cade nem dados do Banco Central: eles têm aba própria no portal.

Notícias com "ja_noticiado_em" tratam de um deal que já saiu em edição anterior, sem mudança de estágio: não as trate como novidade nem as repita no tldr. Notícias com "atualizacao_de_estagio" são desdobramentos de um deal já noticiado: mencione como atualização (ex.: "aprovado pelo Cade", "concluído").

Notícias analisadas:
"""


def claude_client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    return anthropic.Anthropic(max_retries=4, timeout=600)


def call_claude(client, profile: dict, instructions: str, payload: str, schema: dict, effort: str) -> dict | None:
    """Uma chamada com saída estruturada. Usa fallback de servidor caso o modelo recuse."""
    try:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            thinking={"type": "adaptive"},
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            system=system_prompt(profile),
            messages=[{"role": "user", "content": instructions + payload}],
        )
    except Exception as exc:  # noqa: BLE001
        log(f"Claude falhou: {type(exc).__name__}: {exc}")
        return None
    if resp.stop_reason == "refusal":
        log("Claude recusou este lote; seguindo sem análise para ele.")
        return None
    if resp.stop_reason == "max_tokens":
        log("Resposta truncada por max_tokens; lote descartado.")
        return None
    text = "".join(b.text for b in resp.content if b.type == "text")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        log("JSON inválido devolvido pelo modelo.")
        return None


def analyze(client, profile: dict, clusters: list[dict], cache: dict) -> int:
    pending = [c for c in clusters if c["id"] not in cache]
    log(f"Análise IA: {len(clusters) - len(pending)} em cache, {len(pending)} novas.")
    batches = [pending[i:i + BATCH_SIZE] for i in range(0, len(pending), BATCH_SIZE)]

    def run(batch):
        lines = []
        for c in batch:
            outlets = ", ".join(sorted({o["source"] for o in c["outlets"]}))
            alt = " | ".join(o["title"] for o in c["outlets"][1:3])
            lines.append(json.dumps({"id": c["id"], "titulo": c["title"], "veiculos": outlets,
                                     "outros_titulos": alt, "trecho": c["snippet"][:500],
                                     "regiao": c["region"]}, ensure_ascii=False))
        return call_claude(client, profile, ANALYSIS_INSTRUCTIONS, "\n".join(lines), ANALYSIS_SCHEMA, "low")

    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(run, batches):
            for a in (result or {}).get("items", []):
                cache[a["id"]] = a
    return len(pending)


def build_brief(client, profile: dict, items: list[dict]) -> dict | None:
    top = [i for i in items if i.get("ai")][:45]
    if not top:
        return None
    payload = "\n".join(json.dumps({
        "id": i["id"], "categoria": i["category"], "nota": i["importance"], "titulo": i["headline"],
        "resumo": i["summary"], "impacto": i["impact"], "veiculos": [o["source"] for o in i["outlets"]],
    }, ensure_ascii=False) for i in top)
    return call_claude(client, profile, BRIEF_INSTRUCTIONS, payload, BRIEF_SCHEMA, "medium")


def heuristic_brief(items: list[dict]) -> dict:
    top = items[:7]
    return {
        "headline": top[0]["headline"] if top else "Sem notícias coletadas",
        "mood": "Briefing automático por palavras-chave: a análise do dia pelo Claude ainda não rodou.",
        "tldr": [f"{i['headline']} ({i['outlets'][0]['source']})" for i in top],
        "sections": [],
        "watchlist": [],
        "connections": [],
    }


# ---------------------------------------------------------------- mercado

def fetch_quote(symbol: str) -> dict | None:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range=5d&interval=1d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as resp:
            res = json.load(resp)["chart"]["result"][0]
        meta = res["meta"]
        closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
        price = meta.get("regularMarketPrice") or closes[-1]
        prev = meta.get("chartPreviousClose") if len(closes) < 2 else closes[-2]
        if price == closes[-1] and len(closes) >= 2:
            prev = closes[-2]
        return {"price": price, "change_pct": (price / prev - 1) * 100 if prev else 0.0, "spark": closes[-5:]}
    except Exception:  # noqa: BLE001
        return None


def fetch_market() -> list[dict]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        quotes = list(pool.map(lambda s: fetch_quote(s[0]), MARKET_SYMBOLS))
    return [{"symbol": s, "name": n, "unit": u, **q} for (s, n, u), q in zip(MARKET_SYMBOLS, quotes) if q]


# ---------------------------------------------------------------- montagem

def deal_key(deal: dict | None) -> str:
    """Identifica o mesmo deal entre matérias e edições (comprador + alvo, normalizados)."""
    if not deal:
        return ""
    buyer = re.sub(r"\(.*?\)", "", deal.get("buyer", ""))
    target = re.sub(r"\(.*?\)", "", deal.get("target", ""))
    return re.sub(r"[^a-z0-9]+", "", fold(buyer + "|" + target))[:48]


def norm_stage(stage: str) -> str:
    return re.sub(r"\s*\(.*?\)", "", fold(stage or "")).strip()


def previous_deals(edition_date: str, days: int = 10) -> dict[str, dict]:
    """Deals publicados nas edições anteriores (mais recente primeiro), por chave."""
    seen: dict[str, dict] = {}
    for path in sorted(ARCHIVE.glob("????-??-??.json"), reverse=True):
        if path.stem >= edition_date:
            continue
        if (datetime.fromisoformat(edition_date) - datetime.fromisoformat(path.stem)).days > days:
            break
        for it in load_json(path, {}).get("deals", []):
            k = deal_key(it.get("deal"))
            if k and k not in seen:
                deal = it.get("deal") or {}
                seen[k] = {"date": path.stem, "stage": deal.get("stage", ""), "buyer": deal.get("buyer", ""),
                           "target": deal.get("target", ""), "type": deal.get("type", "")}
    return seen


def mark_deal_repeats(items: list[dict], prev: dict[str, dict]) -> list[dict]:
    """Marca deals já noticiados (sem mudança de estágio) e devolve a lista de deals únicos desta edição.
    O mesmo deal escrito de outro jeito também conta ("Uber -> Mottu" e "Uber (líder), Valor Capital -> Mottu"),
    pela mesma regra que junta os registros da Base de deals (same_deal)."""
    best: dict[str, dict] = {}
    deals = [it for it in items if it.get("is_deal") and it.get("deal") and deal_key(it["deal"])]
    for it in deals:
        k = deal_key(it["deal"])
        old = prev.get(k) or next((p for p in prev.values() if p.get("target") and same_deal(p, it["deal"])), None)
        if old and norm_stage(old["stage"]) == norm_stage(it["deal"].get("stage", "")):
            it["repeat"] = {"date": old["date"]}
            continue
        if old:
            it["update"] = {"date": old["date"], "from": old["stage"]}
        same = k if k in best else next((x for x in best if same_deal(best[x]["deal"], it["deal"])), None)
        if same:  # mesmo deal em várias matérias desta edição: fica a de maior nota
            it["dup_of"] = best[same]["id"]
            continue
        best[k] = it
    # alvo sem nome ("empresa brasileira (nome não divulgado)") com o mesmo comprador e o mesmo tipo de outro deal desta
    # edição: é a mesma transação contada por um veículo que não deu o nome
    first = lambda d: (fold(d.get("type", "")).split() or [""])[0]
    for k, it in list(best.items()):
        d = it["deal"]
        buyer = deal_words(d.get("buyer", ""))
        if not buyer or deal_words(d.get("target", "")):
            continue
        named = [o for o in deals if o is not it and deal_words(o["deal"].get("target", ""))
                 and deal_words(o["deal"].get("buyer", "")) == buyer and first(o["deal"]) == first(d)]
        if len(named) != 1 and len({deal_key(o["deal"]) for o in named}) != 1:
            continue
        o = named[0]
        if o.get("repeat") and norm_stage(o["deal"].get("stage", "")) == norm_stage(d.get("stage", "")):
            it["repeat"] = dict(o["repeat"])
            it.pop("update", None)
        else:
            it["dup_of"] = o.get("dup_of") or o["id"]
        del best[k]
    return list(best.values())


def update_deals_db(items: list[dict], edition_date: str) -> dict:
    """Acumula os deals de cada edição numa base única: um registro por deal (comprador + alvo), com a linha do
    tempo de estágios. Repetições no mesmo estágio só atualizam a data da última menção."""
    db = load_json(DEALS_DB, {"deals": {}})
    deals = db.setdefault("deals", {})
    if not deals and not db.get("backfilled"):
        db["backfilled"] = True  # primeira vez: carrega os deals das edições já arquivadas
        write_json(DEALS_DB, db)
        for path in sorted(ARCHIVE.glob("????-??-??.json")):
            if path.stem < edition_date:
                update_deals_db(load_json(path, {}).get("items", []), path.stem)
        db = load_json(DEALS_DB, {"deals": {}})
        deals = db["deals"]
    for it in sorted(items, key=lambda i: -i.get("importance", 0)):
        d = it.get("deal") if it.get("is_deal") and it.get("ai") else None
        k = deal_key(d)
        if not k:
            continue
        if k not in deals:  # o deal pode ter sido juntado a outro registro (dedupe_deals): usa o que tem k como apelido
            k = next((x for x, v in deals.items() if k in v.get("aliases", [])), k)
        e = deals.setdefault(k, {"key": k, "first_seen": edition_date, "timeline": [], "mentions": 0, "ids": []})
        if it["id"] in e["ids"]:
            continue  # a mesma matéria já foi contada numa coleta anterior
        e["ids"] = (e["ids"] + [it["id"]])[-30:]
        e["mentions"] += 1
        for f in ("type", "buyer", "target", "sector"):
            if d.get(f):
                e[f] = d[f]
        for f in ("value", "advisors"):
            if d.get(f) and fold(d[f]) != "nao divulgado":
                e[f] = d[f]
            e.setdefault(f, d.get(f, ""))
        e["importance"] = max(e.get("importance", 0), it.get("importance", 0))
        e["last_seen"] = max(e.get("last_seen", edition_date), edition_date)
        e.setdefault("headline", it["headline"])
        e.setdefault("link", it["link"])
        last = e["timeline"][-1] if e["timeline"] else None
        if not last or norm_stage(last["stage"]) != norm_stage(d.get("stage", "")):
            e["timeline"].append({"date": edition_date, "stage": d.get("stage", ""), "headline": it["headline"],
                                  "link": it["link"], "source": it["outlets"][0]["source"]})
            e["stage"] = d.get("stage", "")
    dedupe_deals(deals)
    if len(deals) > 1500:  # guarda os mais recentes
        keep = sorted(deals.values(), key=lambda x: x.get("last_seen", ""), reverse=True)[:1500]
        db["deals"] = {x["key"]: x for x in keep}
    db["updated_at"] = datetime.now(BRT).isoformat()
    write_json(DEALS_DB, db)
    return db


DEAL_GENERIC = {"credores", "credor", "investidores", "investidor", "acionistas", "oferta", "publica", "ipo", "emissao",
                "primaria", "devedor", "emissora", "destino", "minoritaria", "participacao", "fatia", "ate", "group",
                "grupo", "ag", "inc", "corp", "holdings", "the", "of", "nao", "divulgado", "informado", "identificado"}


SOVEREIGN_BR = re.compile(r"^(?:o |a )?(?:tesouro nacional|republica federativa do brasil|governo (?:federal|brasileiro|do brasil)|uniao)\b")


def deal_words(name: str) -> set[str]:
    """Palavras que identificam a parte de um deal, sem parênteses, conectivos e termos genéricos
    ("Lumiar (Lumiar Healthcare)" -> {lumiar}; "Credores da Braskem" -> {braskem})."""
    if is_unknown(name):
        return set()
    if SOVEREIGN_BR.search(fold(name or "")):  # emissão soberana: "Tesouro Nacional" e "República Federativa do Brasil"
        return {"tesouro", "nacional"}
    words = re.findall(r"[a-z0-9&+]+", fold(re.sub(r"\(.*?\)", " ", name or "")))
    return {w for w in words if w not in LEAD_GENERIC and w not in DEAL_GENERIC and len(w) >= 2}


def same_deal(a: dict, b: dict) -> bool:
    """O mesmo deal escrito de outro jeito: os nomes de um lado estão contidos nos do outro, no comprador e no alvo
    ("Air Liquide -> Grupo Lumiar" e "Air Liquide -> Lumiar Healthcare"; "Claro -> Desktop" e "Claro NXT
    Telecomunicações -> Desktop"). Comprador sem nome (credores, investidores) só junta com o mesmo tipo de deal."""
    ta, tb = deal_words(a.get("target", "")), deal_words(b.get("target", ""))
    # fusão não tem lado: "Tesla -> SpaceX", "SpaceX -> Tesla" e "Tesla / SpaceX -> SpaceX / Tesla" são o mesmo negócio
    fus = lambda d: fold(d.get("type", "")).startswith("fus")
    if fus(a) and fus(b):
        ua, ub = deal_words(a.get("buyer", "")) | ta, deal_words(b.get("buyer", "")) | tb
        if len(ua) >= 2 and ua == ub:
            return True
    small = min(ta, tb, key=len)
    if not small or not (ta <= tb or tb <= ta) or not any(len(w) >= 4 for w in small):
        return False
    if ta != tb:
        # "OpenAI" dentro de "Anthropic e OpenAI" é outro deal: o nome maior lista mais de uma empresa
        big = a.get("target", "") if len(ta) > len(tb) else b.get("target", "")
        if re.search(r"\s(?:e|and)\s|[/,;&]", re.sub(r"\(.*?\)", " ", big)):
            return False
    ba, bb = deal_words(a.get("buyer", "")), deal_words(b.get("buyer", ""))
    if not ba and not bb:
        # sem comprador conhecido (oferta pública, credores): só com o mesmo alvo e o mesmo tipo de deal
        same_type = (fold(a.get("type", "")).split() or [""])[0] == (fold(b.get("type", "")).split() or [""])[0]
        return ta == tb and same_type
    return bool(ba) and bool(bb) and (ba <= bb or bb <= ba)


def _merge_deal(into: dict, other: dict) -> None:
    into["first_seen"] = min(into.get("first_seen", ""), other.get("first_seen", "")) or into.get("first_seen", "")
    into["last_seen"] = max(into.get("last_seen", ""), other.get("last_seen", ""))
    into["importance"] = max(into.get("importance", 0), other.get("importance", 0))
    into["mentions"] = into.get("mentions", 0) + other.get("mentions", 0)
    into["ids"] = list(dict.fromkeys(into.get("ids", []) + other.get("ids", [])))[-30:]
    tl = {(t.get("date"), norm_stage(t.get("stage", ""))): t for t in into.get("timeline", []) + other.get("timeline", [])}
    into["timeline"] = sorted(tl.values(), key=lambda t: t.get("date", ""))
    if into["timeline"]:
        into["stage"] = into["timeline"][-1].get("stage", into.get("stage", ""))
    for f in ("value", "advisors"):
        if is_unknown(into.get(f)) and not is_unknown(other.get(f)):
            into[f] = other[f]
    into["aliases"] = sorted(set(into.get("aliases", [])) | set(other.get("aliases", [])) | {other["key"]})
    # os outros nomes do alvo ("Unidade de níquel da Anglo American no Brasil"): a aba Leads acha o lead por eles
    names = {into.get("target", "")} | set(into.get("target_aliases", [])) | {other.get("target", "")} | set(other.get("target_aliases", []))
    into["target_aliases"] = sorted(n for n in names if n and n != into.get("target"))


def dedupe_deals(deals: dict) -> int:
    """Junta os deals da base que são o mesmo com nomes escritos de outro jeito; fica a chave do mais antigo."""
    order = sorted(deals, key=lambda k: (deals[k].get("first_seen", ""), k))
    kept: list[str] = []
    merged = 0
    for k in order:
        target = next((x for x in kept if same_deal(deals[x], deals[k])), None)
        if target:
            _merge_deal(deals[target], deals.pop(k))
            merged += 1
        else:
            kept.append(k)
    return merged


EARLY_STAGES = {"rumor", "em negociacao", "em negociacoes", "negociacao", "em analise", "em estudo", "processo de venda"}
CLOSED_STAGES = {"anunciado", "aprovado pelo cade", "aprovado", "concluido", "assinado", "fechado"}
DEAL_TYPE_SIGNAL = {"ipo": "IPO", "follow-on": "Captação", "follow on": "Captação", "emissao": "Captação",
                    "rodada": "Captação", "investimento": "Entrada de investidor", "reestruturacao": "Reestruturação",
                    "recuperacao": "Reestruturação", "venda": "Venda", "desinvestimento": "Venda"}


UNKNOWN = ("nao divulgad", "nao identificad", "nao aplica", "nao informad", "empresas ")


def is_unknown(text: str) -> bool:
    t = fold(text or "").strip()
    return not t or any(u in t for u in UNKNOWN)


def lead_key(company: str) -> str:
    if is_unknown(company):
        return ""
    company = re.sub(r"\(.*?\)", "", company or "")
    return re.sub(r"[^a-z0-9]+", "", fold(company))[:40]


LEAD_STOP = {"grupo", "e", "da", "de", "do", "das", "dos", "sa", "s", "a", "ltda", "holding", "participacoes", "cia",
             "companhia"}


def lead_norm(company: str) -> str:
    """Nome da empresa do lead para achar o mesmo lead escrito de outro jeito: sem o que está entre parênteses, sem
    "Grupo", "S.A." e conectivos ("Grupo Casas Bahia" = "Casas Bahia"; "Giga+ (ex-Alloha) e Sky" = "Giga+ / Sky")."""
    if is_unknown(company):
        return ""
    words = re.findall(r"[a-z0-9]+", fold(re.sub(r"\(.*?\)", " ", company or "")))
    return "".join(w for w in words if w not in LEAD_STOP)[:40]


def _merge_lead(into: dict, other: dict) -> None:
    """Junta dois registros do mesmo lead; fica a chave do mais antigo, e a outra vira apelido (o portal acha nela o
    status e a anotação que o Felipe já tinha dado)."""
    into["first_seen"] = min(into.get("first_seen", ""), other.get("first_seen", "")) or into.get("first_seen", "")
    into["last_seen"] = max(into.get("last_seen", ""), other.get("last_seen", ""))
    into["importance"] = max(into.get("importance", 0), other.get("importance", 0))
    into["ids"] = list(dict.fromkeys(into.get("ids", []) + other.get("ids", [])))[-30:]
    ev = {(e.get("date"), e.get("link")): e for e in into.get("events", []) + other.get("events", [])}
    into["events"] = sorted(ev.values(), key=lambda e: e.get("date", ""))[-12:]
    into["aliases"] = sorted(set(into.get("aliases", [])) | set(other.get("aliases", [])) | {other["key"]})
    # os outros nomes do alvo ("Unidade de níquel da Anglo American no Brasil"): a aba Leads acha o lead por eles
    names = {into.get("target", "")} | set(into.get("target_aliases", [])) | {other.get("target", "")} | set(other.get("target_aliases", []))
    into["target_aliases"] = sorted(n for n in names if n and n != into.get("target"))
    if other.get("last_seen", "") >= into.get("last_seen", "") or not into.get("why"):
        for f in ("signal", "why", "sector"):
            if other.get(f):
                into[f] = other[f]
    for f in ("counterparty", "advisors"):
        if not is_unknown(other.get(f)) and is_unknown(into.get(f)):
            into[f] = other[f]


LEAD_GENERIC = LEAD_STOP | {"participacao", "fatia", "na", "no", "nas", "nos", "em", "o", "brasil", "unidade", "unidades",
                             "ativos", "ativo", "projeto", "projetos", "negocio", "operacao", "operacoes", "empresa",
                             "empresas", "parte", "controle", "com", "para"}


def lead_words(company: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9+]+", fold(re.sub(r"\(.*?\)", " ", company or ""))) if w not in LEAD_GENERIC and len(w) >= 2}


def same_deal_lead(a: dict, b: dict) -> bool:
    """O mesmo negócio descrito com nomes diferentes ("Fatia da BP na maior descoberta em 25 anos" x "Participação da
    BP em bloco offshore no Brasil"): mesmo sinal, mesma contraparte conhecida e um nome em comum."""
    if is_unknown(a.get("counterparty")) or is_unknown(b.get("counterparty")):
        return False
    if {a.get("signal"), b.get("signal")} == {"Venda", "Aquisição"}:
        # o mesmo negócio visto de cada lado ("Fatia da BP..." à venda, contraparte Petrobras; "Petrobras / participação
        # da BP...", aquisição, contraparte BP): a contraparte de um aparece no nome do outro, e vice-versa
        wa, wb = lead_words(a.get("company", "")), lead_words(b.get("company", ""))
        ca, cb = lead_words(a["counterparty"]), lead_words(b["counterparty"])
        return bool(ca) and bool(cb) and ca <= wb and cb <= wa
    if a.get("signal") != b.get("signal"):
        return False
    if re.sub(r"[^a-z0-9]", "", fold(a["counterparty"])) != re.sub(r"[^a-z0-9]", "", fold(b["counterparty"])):
        return False
    return bool(lead_words(a.get("company", "")) & lead_words(b.get("company", "")))


def same_company_lead(a: dict, b: dict) -> bool:
    """A mesma empresa com o nome mais curto ou mais longo ("Fictor" x "Grupo Fictor (RJ) e braço de consignado fora da
    RJ"; "Vivo" x "Vivo / operadora de fibra alvo"): mesmo sinal, e todas as palavras de um nome estão no outro."""
    if not a.get("signal") or a.get("signal") != b.get("signal"):
        return False
    wa, wb = lead_words(a.get("company", "")), lead_words(b.get("company", ""))
    small = min(wa, wb, key=len)
    return bool(small) and any(len(w) >= 4 for w in small) and (wa <= wb or wb <= wa)


def dedupe_leads(leads: dict) -> int:
    """Junta os leads da base que são o mesmo com nomes escritos de outro jeito. Devolve quantos foram juntados."""
    first: dict[str, str] = {}
    merged = 0
    for k in sorted(leads, key=lambda x: (leads[x].get("first_seen", ""), x)):
        n = lead_norm(leads[k].get("company", ""))
        if len(n) < 4:
            continue
        if n in first and first[n] in leads:
            _merge_lead(leads[first[n]], leads.pop(k))
            merged += 1
            continue
        older = next((x for x in first.values() if x in leads and (same_deal_lead(leads[x], leads[k]) or same_company_lead(leads[x], leads[k]))), None)
        if older:
            _merge_lead(leads[older], leads.pop(k))
            merged += 1
        else:
            first[n] = k
    return merged


LEAD_FIELD_SINCE = "2026-10-19"  # a partir desta edição a análise marca os leads; antes, eles vêm dos deals


def lead_from_item(it: dict, edition_date: str = "") -> dict | None:
    """Oportunidade da matéria: o campo lead da análise ou, em edições antigas, um deal ainda em estágio inicial."""
    if it.get("lead") and it["lead"].get("company"):
        lead = dict(it["lead"])
        lead["signal"] = LEAD_ALIASES.get(lead.get("signal"), lead.get("signal"))
        return lead
    if edition_date >= LEAD_FIELD_SINCE:
        return None
    d = it.get("deal") if it.get("is_deal") and it.get("ai") else None
    if not d or norm_stage(d.get("stage", "")) not in EARLY_STAGES or not d.get("target") or it.get("region") != "BR":
        return None
    t = fold(d.get("type", ""))
    signal = next((v for k, v in DEAL_TYPE_SIGNAL.items() if k in t), "Venda")
    return {"signal": signal, "company": d["target"], "counterparty": d.get("buyer") or "não divulgado",
            "advisors": d.get("advisors") or "não divulgado", "why": it.get("interpretation", "")}


def update_leads_db(items: list[dict], edition_date: str, deals_db: dict) -> dict:
    """Acumula as oportunidades por empresa, com a linha do tempo das matérias, e marca as que viraram deal."""
    db = load_json(LEADS_DB, {"leads": {}})
    leads = db.setdefault("leads", {})
    if not leads and not db.get("backfilled"):
        db["backfilled"] = True  # primeira vez: carrega os sinais das edições arquivadas dos últimos 90 dias
        for path in sorted(ARCHIVE.glob("????-??-??.json")):
            if path.stem < edition_date and (datetime.fromisoformat(edition_date)
                                             - datetime.fromisoformat(path.stem)).days <= 90:
                _add_leads(leads, load_json(path, {}).get("items", []), path.stem)
    _add_leads(leads, items, edition_date)
    dedupe_leads(leads)
    for e in leads.values():  # renomeia sinais antigos
        e["signal"] = LEAD_ALIASES.get(e.get("signal"), e.get("signal"))
        for ev in e.get("events", []):
            ev["signal"] = LEAD_ALIASES.get(ev.get("signal"), ev.get("signal"))
    # status: virou deal anunciado/concluído ou foi cancelado?
    closed = {}
    for d in (deals_db or {}).get("deals", {}).values():
        st = norm_stage(d.get("stage", ""))
        if st in CLOSED_STAGES or st == "cancelado":
            for t in [d.get("target", ""), *d.get("target_aliases", [])]:
                closed[lead_key(t)] = ("Cancelado" if st == "cancelado" else "Virou deal", d.get("last_seen", ""))
    for k, e in leads.items():
        st = closed.get(k) or next((closed[a] for a in e.get("aliases", []) if a in closed), None)
        e["status"] = st[0] if st and st[1] >= e.get("first_seen", "") else "Em aberto"
    if len(leads) > 800:
        keep = sorted(leads.values(), key=lambda x: x.get("last_seen", ""), reverse=True)[:800]
        db["leads"] = {x["key"]: x for x in keep}
    db["updated_at"] = datetime.now(BRT).isoformat()
    write_json(LEADS_DB, db)
    return db


def _add_leads(leads: dict, items: list[dict], edition_date: str) -> None:
    for it in sorted(items, key=lambda i: -i.get("importance", 0)):
        lead = lead_from_item(it, edition_date)
        k = lead_key(lead["company"]) if lead else ""
        if not k:
            continue
        # mesma empresa escrita de outro jeito ("Grupo Casas Bahia" x "Casas Bahia") ou com nome mais curto ou mais
        # longo ("Ri Happy" x "Ri Happy Brinquedos")
        n = lead_norm(lead["company"])
        k = next((x for x in leads if len(n) >= 4 and lead_norm(leads[x].get("company", "")) == n), None) or \
            next((x for x in leads if min(len(x), len(k)) >= 5 and (x.startswith(k) or k.startswith(x))), k)
        e = leads.setdefault(k, {"key": k, "company": lead["company"], "first_seen": edition_date,
                                 "events": [], "ids": [], "importance": 0})
        if it["id"] in e["ids"]:
            continue
        e["ids"] = (e["ids"] + [it["id"]])[-30:]
        e["signal"] = lead["signal"]
        for f in ("counterparty", "advisors"):
            if not is_unknown(lead.get(f)):
                e[f] = lead[f]
            e.setdefault(f, "não divulgado")
        if lead.get("why"):
            e["why"] = lead["why"]
        if (it.get("deal") or {}).get("sector"):
            e["sector"] = it["deal"]["sector"]
        e["importance"] = max(e["importance"], it.get("importance", 0))
        e["last_seen"] = max(e.get("last_seen", edition_date), edition_date)
        e["events"] = (e["events"] + [{"date": edition_date, "headline": it["headline"], "link": it["link"],
                                       "source": it["outlets"][0]["source"], "signal": lead["signal"]}])[-12:]


def merge_item(c: dict, a: dict | None, base_score: float) -> dict:
    out = {
        "id": c["id"],
        "title": c["title"],
        "link": c["link"],
        "published": c["published"],
        "region": c["region"],
        "outlets": c["outlets"],
        "ids": c.get("member_ids", [c["id"]]),
        "snippet": c["snippet"],
        "prescore": base_score,
    }
    if a:
        out.update({k: a[k] for k in ("headline", "category", "importance", "importance_reason", "summary", "involves",
                                      "interpretation", "impact", "sentiment", "entities", "tags", "is_deal")})
        out["importance"] = max(1, min(10, int(out["importance"])))
        out["deal"] = a["deal"] if a.get("is_deal") else None
        if a.get("lead"):
            out["lead"] = a["lead"]
        out["ai"] = True
    else:
        imp = max(1, min(10, round(base_score / 1.6)))
        out.update({"headline": c["title"], "category": guess_category(c), "importance": imp,
                    "importance_reason": "Nota estimada por palavras-chave (sem IA).",
                    "summary": c["snippet"][:400], "involves": "", "interpretation": "", "impact": "",
                    "sentiment": "neutro", "entities": [], "tags": [], "is_deal": False, "deal": None, "ai": False})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-ai", action="store_true", help="não chama o Claude (modo heurístico)")
    ap.add_argument("--no-market", action="store_true")
    ap.add_argument("--no-official", action="store_true", help="não consulta CVM, Diário Oficial e Banco Central")
    ap.add_argument("--sources", default=str(CONFIG / "sources.json"))
    args = ap.parse_args()

    started = time.time()
    sources_cfg = load_json(Path(args.sources), {"sources": []})
    profile = load_json(CONFIG / "profile.json", {})
    now = datetime.now(BRT)
    win_start, win_end = edition_window(now)
    today = win_end.strftime("%Y-%m-%d")  # data da edição vigente

    raw, status = collect(sources_cfg)
    all_clusters = cluster(raw)
    for c in all_clusters:
        c["prescore"] = prescore(c, profile)
    all_clusters.sort(key=lambda c: -c["prescore"])
    # Cada notícia pertence a uma única edição, pela hora da primeira publicação.
    ts = lambda c: datetime.fromisoformat(c["published"])
    clusters = [c for c in all_clusters if win_start <= ts(c) < win_end]
    upcoming = [c for c in all_clusters if ts(c) >= win_end]
    log(f"{len(raw)} itens brutos -> {len(all_clusters)} notícias únicas; edição {today}: {len(clusters)}, "
        f"desde o fechamento: {len(upcoming)}")

    client = None if args.no_ai else claude_client()
    cache_all = load_json(CACHE_FILE, {})
    cache = cache_all.get(today, {})
    # Reaproveita análises de ontem para notícias que continuam no ar (evita custo repetido).
    for day, entries in cache_all.items():
        if day != today:
            for k, v in entries.items():
                cache.setdefault(k, v)

    to_analyze = clusters[:MAX_ANALYZE]
    new_count = 0
    if client:
        new_count = analyze(client, profile, to_analyze, cache)
    else:
        log("Sem ANTHROPIC_API_KEY (ou --no-ai): modo heurístico.")

    # Análises feitas pela rotina do Claude Code (sem API). Procura por qualquer matéria do grupo,
    # porque o id do grupo pode mudar quando um veículo de peso maior passa a cobrir a notícia.
    routine = load_json(ROUTINE_FILE, {"items": {}, "brief": None})
    analyzed_ids = {c["id"] for c in to_analyze}

    def analysis_for(c: dict) -> dict | None:
        for i in [c["id"], *c.get("member_ids", [])]:
            if c["id"] in analyzed_ids and i in cache:
                return cache[i]
            if i in routine["items"]:
                return routine["items"][i]
        return None

    def build_items(cs: list[dict]) -> list[dict]:
        out = [merge_item(c, analysis_for(c), c["prescore"]) for c in cs]
        out = [i for i in out if i["ai"] or i["prescore"] > 0]
        out.sort(key=lambda i: i["published"], reverse=True)
        out.sort(key=lambda i: (-i["importance"], -i["prescore"]))
        return out

    items = build_items(clusters)
    upcoming_items = build_items(upcoming)
    unique_deals = mark_deal_repeats(items, previous_deals(today))
    log(f"Deals: {len(unique_deals)} únicos; {sum(1 for i in items if i.get('repeat'))} já noticiados antes.")
    db = update_deals_db(items, today)
    log(f"Base de deals: {len(db['deals'])} registros.")
    ldb = update_leads_db(items, today, db)
    log(f"Leads: {sum(1 for x in ldb['leads'].values() if x['status'] == 'Em aberto')} em aberto, {len(ldb['leads'])} no total.")

    previous = load_json(DATA / "digest.json", {})

    # Fontes oficiais: consulta uma vez por edição e repete só enquanto alguma delas não tiver respondido.
    official, official_status = {}, []
    prev_off = previous.get("official") or {}
    if args.no_official:
        pass
    elif previous.get("date") == today and prev_off.get("complete") and prev_off.get("v") == OFFICIAL_VERSION:
        official, official_status = prev_off, previous.get("official_status", [])
        log("Fontes oficiais: reaproveitadas da coleta anterior desta edição.")
    else:
        from official import collect_official
        # CVM: começa logo depois do último documento mostrado em edições anteriores (os dados abertos atrasam).
        shown = [load_json(pth, {}).get("official", {}).get("cvm_through") for pth in ARCHIVE.glob("????-??-??.json")
                 if pth.stem < today]
        shown = max([x for x in shown if x], default=None)
        official, official_status = collect_official(
            win_end.date(), datetime.fromisoformat(shown).date() if shown else None,
            prev_off.get("macro"), (win_start, win_end))
        # CVM e Diário Oficial são pesados; o BC falha às vezes e já tem o último valor como reserva.
        official["complete"] = all(s["ok"] for s in official_status if s["id"] != "bcb")
        official["v"] = OFFICIAL_VERSION
        for st in official_status:
            log(f"{'OK ' if st['ok'] else 'ERR'} {st['id']:<20} {st['count']:>3} {st['error'] or ''}")
    brief = None
    if client and new_count == 0 and previous.get("date") == today and previous.get("mode") == "ai" and not previous.get("demo"):
        brief = previous.get("brief")  # nada novo: reaproveita o briefing e economiza uma chamada
        log("Sem notícias novas: briefing anterior reaproveitado.")
    if client and not brief:
        brief = build_brief(client, profile, items)
    rb = routine.get("brief") or {}
    if not brief and rb.get("date") == today:
        brief = {k: v for k, v in rb.items() if k != "date"}
    brief = brief or heuristic_brief(items)

    used = {i["id"] for i in items}
    write_json(CACHE_FILE, {today: {k: v for k, v in cache.items() if k in used}})

    digest = {
        "generated_at": now.isoformat(),
        "date": today,
        "window": {"start": win_start.isoformat(), "end": win_end.isoformat()},
        "mode": "ai" if any(i["ai"] for i in items) else "heuristic",
        "model": MODEL if client else None,
        "analysis": {"by": "api" if client else "rotina", "updated_at": None if client else routine.get("updated_at"),
                     "analyzed": sum(i["ai"] for i in items)},
        "categories": CATEGORIES,
        "brief": brief,
        "market": [] if args.no_market else fetch_market(),
        "items": items[:300],
        "deals": unique_deals,
        "upcoming": upcoming_items[:150],
        "sources": status + official_status,
        "official": official,
        "official_status": official_status,
        "stats": {
            "raw": len(raw),
            "unique": len(clusters),
            "unique_all": len(all_clusters),
            "sources_ok": sum(s["ok"] for s in status),
            "sources_total": len(status),
            "seconds": round(time.time() - started, 1),
        },
    }
    write_json(DATA / "digest.json", digest)
    write_json(ARCHIVE / f"{today}.json", digest)
    days = sorted((p.stem for p in ARCHIVE.glob("????-??-??.json")), reverse=True)[:90]
    for old in ARCHIVE.glob("????-??-??.json"):
        if old.stem not in days:
            old.unlink()
    write_json(ARCHIVE / "index.json", days)
    log(f"Digest gravado: {len(digest['items'])} notícias, {len(digest['deals'])} deals, modo {digest['mode']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
