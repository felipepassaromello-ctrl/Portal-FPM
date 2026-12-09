#!/usr/bin/env python3
"""Envia a edição do dia por e-mail (Gmail via SMTP), a partir de site/data/digest.json.

Variáveis de ambiente (cadastradas como segredos no GitHub, nunca no código):
  GMAIL_USER          conta do Gmail que envia
  GMAIL_APP_PASSWORD  senha de app dessa conta
  MAIL_TO             destinatário(s), separados por vírgula
  MAIL_CC             (opcional) cópia, separados por vírgula
  MAIL_TO_OVERRIDE    (opcional) substitui MAIL_TO e MAIL_CC, para testes; "eu" envia só para GMAIL_USER
  PORTAL_URL          (opcional) endereço do portal usado nos links; no Actions vem da variável PORTAL_URL

Só envia se a análise do dia já tiver sido publicada, para nunca mandar o briefing de ontem.
Use --force para ignorar essa checagem e --dry-run para gerar o HTML sem enviar.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import smtplib
import sys
import time
from datetime import datetime, time as dtime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
BRT = timezone(timedelta(hours=-3))
# endereço do portal nos links do e-mail: variável PORTAL_URL (vars.PORTAL_URL no Actions) ou o padrão abaixo
PORTAL_PADRAO = "https://felipepassaromello-ctrl.github.io/Portal-FPM"
SITE_URL = ((os.environ.get("PORTAL_URL") or "").strip().rstrip("/") or PORTAL_PADRAO) + "/"
SENT_FILE = DATA / "email_sent.json"  # evita mandar duas vezes no mesmo dia
SEND_UNTIL = dtime(10, 30)  # depois disso o envio do dia é cancelado (horário de Brasília)
ALERT_FROM = dtime(9, 20)  # o aviso de edição não enviada só sai depois disso

WEEKDAYS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]

# Visual do portal (linguagem 3a): fundo branco, texto preto de cor cheia, sem cor de destaque, filetes cinza-claros
# só como divisória, verde e vermelho contidos apenas na variação dos mercados. Feito para e-mail de verdade:
# - só tabelas e estilo inline, em propriedades longas (o Outlook de mesa usa o motor do Word);
# - cores em hexadecimal, sem imagem, canto arredondado, sombra ou fundo colorido;
# - a Hanken Grotesk do portal não chega ao e-mail (Gmail e Outlook descartam webfont): a pilha abaixo dá uma
#   grotesca em qualquer aparelho;
# - modo escuro: as classes do bloco <style> valem onde o leitor respeita a preferência (Apple Mail, iOS); o Gmail no
#   celular e o Outlook de mesa invertem as cores por conta própria, e preto sobre branco é o caso que inverte limpo.
INK, SEP, WHITE = "#14161a", "#e4e5e7", "#ffffff"
POS, NEG = "#1d7a4c", "#b3382f"
FONT = "'Helvetica Neue', Helvetica, Arial, sans-serif"
DARK_CSS = (":root{color-scheme:light dark;supported-color-schemes:light dark}"
            "@media (prefers-color-scheme:dark){"
            ".bg{background-color:#0f1113 !important}.ink{color:#f2f2f0 !important}.sep{border-color:#2a2d31 !important}"
            ".pos{color:#4fb181 !important}.neg{color:#e37f75 !important}"
            ".btn{background-color:#f2f2f0 !important}.btn a{color:#0f1113 !important}}"
            "@media (max-width:480px){.pad{padding-left:20px !important;padding-right:20px !important}.h1{font-size:28px !important}}")


def font(size: float, weight: int = 400, lh: float = 1.45, color: str = INK) -> str:
    """Texto em propriedades longas: é o que o Outlook de mesa entende sem surpresa."""
    return f"font-family:{FONT};font-size:{size}px;font-weight:{weight};line-height:{lh};color:{color}"


def e(s) -> str:
    return html.escape(str(s or ""))


def fmt_num(v: float, dec: int) -> str:
    s = f"{v:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def long_date(d: datetime) -> str:
    return f"{WEEKDAYS[d.weekday()]}, {d.day} de {MONTHS[d.month - 1]}"


def unique_deals(deals: list[dict], n: int = 6) -> list[dict]:
    seen, out = set(), []
    for it in sorted(deals, key=lambda i: -i["importance"]):
        d = it.get("deal") or {}
        key = re.sub(r"\W+", "", f"{d.get('buyer', '')}{d.get('target', '')}".lower())[:40]
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
        if len(out) == n:
            break
    return out


def parties(*names) -> str:
    """Comprador → alvo, sem os lados que a notícia não revelou."""
    known = [n.strip() for n in names if n and n.strip() and not n.strip().lower().startswith(("não divulgad", "nao divulgad"))]
    return " → ".join(known)


def build(digest: dict, today: datetime) -> tuple[str, str, str]:
    b = digest["brief"]
    subject = f"Briefing FPM · {today:%d/%m} · {b['headline']}"
    if len(subject) > 110:
        subject = subject[:108].rsplit(" ", 1)[0].rstrip(",;:") + "…"

    T = 'role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%"'
    line = f"border-top:1px solid {SEP};"

    def section(title: str, inner: str) -> str:
        """Rótulo pequeno em caixa normal e, embaixo, as linhas separadas por filete."""
        return (f'<tr><td class="ink" style="padding:36px 0 10px;{font(13, 700, 1.3)}">{title}</td></tr>'
                f'<tr><td><table {T}>{inner}</table></td></tr>')

    def row(inner: str, pad: str = "12px 0") -> str:
        return f'<tr><td class="ink sep" style="{line}padding:{pad};{font(15.5)}">{inner}</td></tr>'

    small = lambda t: f'<span class="ink" style="{font(13.5)}">{t}</span>'  # noqa: E731
    strong = lambda t: f'<span class="ink" style="{font(15.5, 700, 1.4)}">{t}</span>'  # noqa: E731

    # mercados: uma linha por ativo, valor à direita e a variação em verde ou vermelho contido (a única cor do e-mail)
    market = {q["name"]: q for q in digest.get("market", [])}
    mk_rows = ""
    for name in ["Ibovespa", "Dólar", "S&P 500", "Treasury 10a", "Brent"]:
        q = market.get(name)
        if not q:
            continue
        dec = 2 if q["unit"] == "R$" else 0 if q["price"] > 1000 else 2
        up = q["change_pct"] >= 0
        mk_rows += (
            f'<tr><td class="ink sep" style="{line}padding:9px 0;{font(15, 700, 1.3)}">{e(name)}</td>'
            f'<td class="ink sep" align="right" style="{line}padding:9px 16px 9px 0;{font(15, 400, 1.3)};white-space:nowrap">'
            f'{"R$ " if q["unit"] == "R$" else ""}{fmt_num(q["price"], dec)}</td>'
            f'<td class="{"pos" if up else "neg"} sep" align="right" width="72" style="{line}padding:9px 0;'
            f'{font(15, 700, 1.3, POS if up else NEG)};white-space:nowrap">{"+" if up else "−"}{fmt_num(abs(q["change_pct"]), 2)}%</td></tr>')
    market_html = section("Mercados", mk_rows) if mk_rows else ""

    # o essencial: numerado, um por linha
    tldr = "".join(
        f'<tr><td class="ink sep" valign="top" width="30" style="{line}padding:13px 0;{font(14, 700, 1.6)}">{n}</td>'
        f'<td class="ink sep" style="{line}padding:13px 0;{font(16, 400, 1.45)}">{e(t)}</td></tr>'
        for n, t in enumerate(b.get("tldr", []), 1))

    deal_rows = ""
    for it in unique_deals(digest.get("deals", [])):
        d = it["deal"]
        meta = " · ".join(e(x) for x in [d.get("type"), d.get("value"), d.get("stage"), d.get("sector")] if x)
        nota = f'Nota {int(it["importance"])}/10' if it.get("importance") else ""
        deal_rows += row(f'{strong(e(parties(d.get("buyer"), d.get("target"))))}<br>{small(meta)}'
                         + (f'<br>{small(nota)}' if nota else ""))
    deals_html = section("Deals do dia", deal_rows) if deal_rows else ""

    # Sexta-feira: resumo "M&A da semana" a partir da base histórica de deals.
    week_html = ""
    if today.weekday() == 4:
        db = json.loads((DATA / "deals_db.json").read_text(encoding="utf-8")) if (DATA / "deals_db.json").exists() else {}
        since = (today.date() - timedelta(days=6)).isoformat()
        week = [x for x in db.get("deals", {}).values() if x.get("first_seen", "") >= since]
        moved = [x for x in db.get("deals", {}).values() if x.get("first_seen", "") < since
                 and any(t["date"] >= since for t in x.get("timeline", []))]
        if week or moved:
            sectors: dict[str, int] = {}
            for x in week:
                sectors[x.get("sector") or "Outros"] = sectors.get(x.get("sector") or "Outros", 0) + 1
            top_sec = ", ".join(f"{k} ({n})" for k, n in sorted(sectors.items(), key=lambda kv: -kv[1])[:4])
            rows = row(strong(f"{len(week)} deals novos e {len(moved)} mudanças de estágio nos últimos 7 dias.")
                       + (f'<br>{small("Setores mais ativos: " + e(top_sec))}' if top_sec else ""))
            rows += "".join(
                row(f'{strong(e(parties(x.get("buyer"), x.get("target"))))}<br>'
                    + small(" · ".join(e(v) for v in [x.get("type"), x.get("value") or "valor não divulgado", x.get("stage")] if v)))
                for x in sorted(week, key=lambda x: -x.get("importance", 0))[:8])
            week_html = section("M&amp;A da semana", rows)

    # leads que apareceram nesta edição: empresas com transação em aberto (para a equipe abordar)
    leads_db = json.loads((DATA / "leads_db.json").read_text(encoding="utf-8")) if (DATA / "leads_db.json").exists() else {}
    fresh_leads = sorted([x for x in leads_db.get("leads", {}).values() if x.get("first_seen") == digest.get("date") and x.get("status") == "Em aberto"],
                         key=lambda x: -x.get("importance", 0))[:6]
    leads_html = ""
    if fresh_leads:
        rows = "".join(
            row(f'{strong(e(x.get("company")))} {small("· " + e(x.get("signal")))}<br>{e(x.get("why"))}'
                + (f'<br>{small("Contraparte: " + e(x.get("counterparty")) + " · Assessores: " + e(x.get("advisors") or "não divulgado"))}'
                   if x.get("counterparty") and x.get("counterparty") != "não divulgado" else ""))
            for x in fresh_leads)
        leads_html = section("Leads novos", rows)

    def bullets(title: str, items: list[str]) -> str:
        return section(title, "".join(row(e(w)) for w in items)) if items else ""

    watch_html = bullets("No radar", b.get("watchlist", []))
    conn_html = bullets("Conexões", b.get("connections", []))
    link = f"{SITE_URL}?e={today:%Y%m%d}"

    body = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark"><title>{e(subject)}</title>
<style>{DARK_CSS}</style></head>
<body class="bg" bgcolor="{WHITE}" style="margin:0;padding:0;background-color:{WHITE};-webkit-text-size-adjust:100%;-ms-text-size-adjust:100%">
<table {T} class="bg" bgcolor="{WHITE}" style="background-color:{WHITE}"><tr><td align="center" class="pad" style="padding:28px 32px 40px">
<!--[if mso]><table role="presentation" cellspacing="0" cellpadding="0" border="0" width="600" align="center"><tr><td><![endif]-->
<table {T} style="max-width:600px">
<tr><td class="sep" style="padding:0 0 14px;border-bottom:1px solid {SEP}">
  <table {T}><tr>
    <td class="ink" style="{font(15, 700, 1.3)}">Portal FPM</td>
    <td class="ink" align="right" style="{font(13, 400, 1.3)}">{e(long_date(today))}</td>
  </tr></table>
</td></tr>
<tr><td class="ink" style="padding:34px 0 0;{font(13, 700, 1.3)}">Manchete</td></tr>
<tr><td class="ink h1" style="padding:12px 0 16px;{font(32, 700, 1.1)};letter-spacing:-.6px">{e(b["headline"])}</td></tr>
<tr><td class="ink" style="{font(18, 400, 1.45)}">{e(b.get("mood"))}</td></tr>
{section("O essencial", tldr)}
{market_html}
{week_html}
{deals_html}
{leads_html}
{watch_html}
{conn_html}
<tr><td style="padding:40px 0 0">
  <table role="presentation" cellspacing="0" cellpadding="0" border="0"><tr><td class="btn" bgcolor="{INK}" style="background-color:{INK}">
    <a href="{link}" style="display:inline-block;padding:13px 22px;{font(15, 700, 1.2, WHITE)};text-decoration:none">Abrir a edição completa no portal</a>
  </td></tr></table>
</td></tr>
<tr><td class="ink sep" style="padding:16px 0 0;margin:0;{font(12.5, 400, 1.5)}">
  <div style="margin-top:28px;padding-top:16px;border-top:1px solid {SEP}" class="sep">Resumo gerado automaticamente a partir de {digest["stats"]["sources_ok"]} veículos nacionais e internacionais.
  As análises são feitas por IA; confira a fonte original antes de usar.</div></td></tr>
</table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table></body></html>"""

    text = "\n".join([
        f"PORTAL FPM · {long_date(today)}", "", b["headline"], b.get("mood", ""), "", "O ESSENCIAL",
        *[f"{n:02d}. {t}" for n, t in enumerate(b.get("tldr", []), 1)], "",
        *(["LEADS NOVOS", *[f"- {x.get('company')} ({x.get('signal')}): {x.get('why')}" for x in fresh_leads], ""] if fresh_leads else []),
        *(["NO RADAR", *[f"- {w}" for w in b.get("watchlist", [])], ""] if b.get("watchlist") else []),
        *(["CONEXÕES", *[f"- {c}" for c in b.get("connections", [])], ""] if b.get("connections") else []),
        f"Edição completa: {link}", "",
        "Resumo gerado automaticamente. As análises são feitas por IA; confira a fonte original antes de usar.",
    ])
    return subject, body, text


def send_alert(today: datetime, digest: dict, routine: dict) -> None:
    """Avisa o próprio dono da conta quando a edição do dia não saiu a tempo."""
    user, password = os.environ.get("GMAIL_USER", "").strip(), os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if not (user and password):
        return
    brief_date = (routine.get("brief") or {}).get("date", "?")
    msg = EmailMessage()
    msg["Subject"] = f"⚠️ Portal FPM: a edição de {today:%d/%m} não foi enviada"
    msg["From"] = formataddr(("Portal FPM", user))
    msg["To"] = user
    msg.set_content(
        f"A edição de hoje ({today:%d/%m}) não foi enviada porque a análise do dia não estava pronta até as 09:32.\n\n"
        f"- Coleta: edição {digest.get('date')} gerada em {digest.get('generated_at', '?')[:16]}\n"
        f"- Último briefing da rotina: {brief_date}\n\n"
        f"Abra a conversa do Claude Code do Portal FPM e peça para rodar a análise de hoje. "
        f"Depois dá para mandar o e-mail manualmente.\n\n{SITE_URL}")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    print("Aviso de edição não publicada enviado para a própria conta.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="envia mesmo sem a análise de hoje")
    ap.add_argument("--dry-run", metavar="ARQ.html", help="só grava o HTML, sem enviar")
    ap.add_argument("--wait-until", metavar="HH:MM",
                    help="se a edição está pronta antes desse horário, espera até ele para enviar (no máximo 45 min)")
    ap.add_argument("--alert-if-missing", action="store_true",
                    help="se a edição de hoje não saiu, manda um aviso para a própria conta (GMAIL_USER)")
    args = ap.parse_args()

    today = datetime.now(BRT)
    digest = json.loads((DATA / "digest.json").read_text(encoding="utf-8"))
    routine = json.loads((DATA / "claude_analysis.json").read_text(encoding="utf-8")) if (DATA / "claude_analysis.json").exists() else {}
    fresh = (routine.get("brief") or {}).get("date") == today.date().isoformat() and digest.get("date") == today.date().isoformat()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from holidays import holiday_name
    hol = holiday_name(today.date())
    if hol and not args.force and not os.environ.get("MAIL_TO_OVERRIDE", "").strip():
        print(f"Feriado ({hol}): e-mail não enviado.")
        return 0
    if not fresh and not args.force:
        print("A análise de hoje ainda não foi publicada; e-mail não enviado.")
        # o agendador do GitHub às vezes entrega a execução das 09:32 fora de hora (em 02/12, às 08:13, antes da
        # análise da manhã): o aviso só vale depois do horário em que ela já deveria ter saído
        if args.alert_if_missing and today.time() >= ALERT_FROM:
            send_alert(today, digest, routine)
        elif args.alert_if_missing:
            print(f"Antes das {ALERT_FROM:%H:%M}: sem aviso (execução adiantada do agendador).")
        return 0
    # a análise de hoje já está no repositório, mas a edição ainda não foi refeita com ela (o briefing da edição é o
    # automático): quem envia é a próxima execução, que monta a edição com a análise. Em 10/11 uma execução começou o
    # envio segundos depois da análise chegar e mandaria a edição sem análise.
    if not args.force and (digest.get("brief") or {}).get("headline") != routine["brief"].get("headline"):
        print("A edição ainda não foi refeita com a análise de hoje; o envio fica para a próxima execução.")
        return 0

    override = os.environ.get("MAIL_TO_OVERRIDE", "").strip()
    # o e-mail é da manhã: o agendador do GitHub às vezes roda com horas de atraso, e aí não envia mais
    if today.time() > SEND_UNTIL and not (override or args.force or args.dry_run):
        print(f"Já passou das {SEND_UNTIL:%H:%M}: e-mail de hoje não enviado (agendamento atrasado).")
        return 0
    sent = json.loads(SENT_FILE.read_text()) if SENT_FILE.exists() else {}
    if sent.get("date") == today.date().isoformat() and not (override or args.force or args.dry_run):
        print("A edição de hoje já foi enviada.")
        return 0
    if args.wait_until and not override:
        h, m = map(int, args.wait_until.split(":"))
        target = today.replace(hour=h, minute=m, second=0, microsecond=0)
        wait = (target - today).total_seconds()
        if wait > 45 * 60:
            print(f"Cedo demais para o envio das {args.wait_until}; fica para a próxima execução.")
            return 0
        if wait > 0:
            print(f"Edição pronta; esperando até {args.wait_until} para enviar.")
            time.sleep(wait)
            today = datetime.now(BRT)

    subject, body, text = build(digest, today)
    if args.dry_run:
        Path(args.dry_run).write_text(body, encoding="utf-8")
        print(f"Assunto: {subject}\nHTML gravado em {args.dry_run}")
        return 0

    user, password = os.environ.get("GMAIL_USER", "").strip(), os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if override.lower() == "eu":  # teste: manda só para a própria conta, sem expor o endereço no log
        override = user
    to = override or os.environ.get("MAIL_TO", "").strip()
    cc = "" if override else os.environ.get("MAIL_CC", "").strip()
    missing = [n for n, v in [("GMAIL_USER", user), ("GMAIL_APP_PASSWORD", password), ("MAIL_TO", to)] if not v]
    if missing:
        print(f"Faltam os segredos: {', '.join(missing)}. Cadastre em Settings → Secrets and variables → Actions.")
        return 1

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("Portal FPM", user))
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    msg.set_content(text)
    msg.add_alternative(body, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    total = len([a for a in (to + "," + cc).split(",") if a.strip()])
    print(f"E-mail enviado para {total} destinatário(s): {subject}")
    if not override:
        SENT_FILE.write_text(json.dumps({"date": today.date().isoformat(), "at": today.isoformat()}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
