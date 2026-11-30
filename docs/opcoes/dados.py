#!/usr/bin/env python3
"""Copia os dados reais da edição do dia para docs/opcoes/dados.js, que as maquetes de direção visual leem.
Rodar na raiz do repositório. A agenda vem de site/data/cias/agenda.json (gerado no CI)."""
import json, re
from datetime import datetime, timedelta

d = json.load(open('site/data/digest.json'))
cats = d['categories']
hhmm = lambda s: (datetime.fromisoformat(s) - timedelta(hours=3)).strftime('%H:%M')
fonte = lambda it: it['outlets'][0]['source'].split(' - ')[0].replace('Investing.com Brasil', 'Investing.com')
items = []
for it in d['items'][:16]:
    t = it.get('headline') or it['title']
    t = re.sub(r'\s+-\s+Investing.*$', '', t)
    items.append(dict(t=t, cat=cats.get(it.get('category'), ''), ck=it.get('category'), fonte=fonte(it), hora=hhmm(it['published']),
                      nota=it.get('importance'), resumo=(it.get('summary') or '')[:260]))

def fmt(m):
    p, u = m['price'], m['unit']
    br = lambda s: s.replace(',', 'X').replace('.', ',').replace('X', '.')
    if u == 'pts': return br(f"{p:,.0f}")
    if u == 'R$': return 'R$ ' + br(f"{p:.2f}")
    if u == '%': return br(f"{p:.2f}") + '%'
    return 'US$ ' + br(f"{p:,.0f}" if p > 1000 else f"{p:,.2f}")
mk = [dict(n=m['name'], v=fmt(m), chg=round(m['change_pct'], 2), spark=[round(x, 4) for x in m['spark']]) for m in d['market']]

ag = json.load(open('site/data/cias/agenda.json'))['eventos']
nomes = {'EMBRAER': 'Embraer', 'TIM': 'TIM', 'ENGIE BRASIL': 'Engie Brasil', 'MAGAZINE LUIZA': 'Magazine Luiza', 'ISA ENERGIA': 'ISA Energia', 'WHIRLPOOL': 'Whirlpool'}
agenda = []
for w, nome in nomes.items():
    e = next((e for e in ag if e['tipo'] == 'assembleia' and e['n'].startswith(w) and e['data'] >= d['date']), None)
    if e: agenda.append(dict(data=e['data'][8:] + '/' + e['data'][5:7], cia=nome, tipo=e['t'], pauta=(e.get('s') or '')[:110]))

db = list(json.load(open('site/data/deals_db.json'))['deals'].values())
semana = (datetime.fromisoformat(d['date']) - timedelta(days=7)).strftime('%Y-%m-%d')
rec = [x for x in db if x.get('first_seen', '') >= semana]
deals = [dict(data=x['first_seen'][8:] + '/' + x['first_seen'][5:7], comprador=x['buyer'], alvo=x['target'], valor=x['value'], tipo=x.get('type', ''))
         for x in sorted(rec, key=lambda x: (x.get('importance') or 0, x['first_seen']), reverse=True)
         if x.get('buyer') and x.get('target') and x.get('value') and 'divulgad' not in x['value'].lower() and len(x['buyer']) < 34 and len(x['target']) < 40]

tl = []
for t in d['brief']['tldr']:
    m = re.match(r'^(.*)\s\(([^()]+)\)$', t)
    tl.append(dict(t=m.group(1), fonte=m.group(2)) if m else dict(t=t, fonte=''))

desde8 = [dict(t=re.sub(r'\s+-\s+Investing.*$', '', it.get('headline') or it['title']), fonte=fonte(it), hora=hhmm(it['published'])) for it in d['upcoming'][:6]]
n = len(d['items'])
D = dict(data=d['date'], dataLonga='Domingo, 29 de novembro de 2026', janela='de 28/11 às 08:00 a 29/11 às 08:00', atualizado=d['generated_at'][11:16],
         manchete=d['brief']['headline'], manchete_resumo=d['items'][0].get('summary', ''), manchete_porque=d['items'][0].get('importance_reason', ''),
         manchete_cat=items[0]['cat'], manchete_fonte=items[0]['fonte'], manchete_hora=items[0]['hora'], aviso=d['brief']['mood'],
         essencial=tl, desde8=desde8, desde8_total=len(d['upcoming']), noticias=items, mercados=mk, agenda=agenda, deals=deals[:6],
         contagem=dict(noticias=n, unicas=d['stats']['unique'], materias=d['stats']['raw'], fontes_ok=d['stats']['sources_ok'], fontes=d['stats']['sources_total'],
                       leads=47, ofertas=53, base=len(db), deals_semana=len(rec)),
         abas=[['Briefing', None], ['Notícias', n], ['Desde as 8h', 16], ['Agenda', 16], ['Deals do dia', len(d.get('deals') or [])], ['Leads', 47],
               ['Ofertas públicas', 53], ['Base de deals', len(db)], ['Companhias', None], ['Pessoas', None], ['Mundo', None]])
open('docs/opcoes/dados.js', 'w').write('// Dados reais da edição de 29/11/2026, copiados por docs/opcoes/dados.py para as maquetes.\nwindow.DADOS = ' + json.dumps(D, ensure_ascii=False, indent=1) + ';\n')
print(len(rec), 'deals na semana;', len(deals), 'com valor')
for x in deals[:6]: print(x)
for a in agenda: print(a)
