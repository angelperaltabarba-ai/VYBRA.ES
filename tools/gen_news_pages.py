#!/usr/bin/env python3
"""Genera /n/<slug>/index.html por cada noticia (vista previa al compartir + redirección a /?n=ID).
Uso: python3 tools/gen_news_pages.py   (lee las noticias de Supabase)  o  ... news.json"""
import json, re, sys, os, unicodedata, html, urllib.request
SB='https://fgrcdgzqxxmlouicwfow.supabase.co'; KEY='sb_publishable_9WUA5u-ajXAr4MyBj3Qtng_oo4CisGm'
def slug(t):
    t=unicodedata.normalize('NFD',t or '');t=re.sub(r'[̀-ͯ]','',t).lower()
    t=re.sub(r'[^a-z0-9]+','-',t).strip('-')[:70];return re.sub(r'-+$','',t)
if len(sys.argv)>1: news=json.load(open(sys.argv[1]))
else:
    r=urllib.request.Request(SB+'/rest/v1/news?select=*&order=ts.desc',headers={'apikey':KEY,'Authorization':'Bearer '+KEY})
    news=json.load(urllib.request.urlopen(r,timeout=30))
root=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','n')
E=lambda x:html.escape(x or '',quote=True)
for n in news:
    sl=slug(n['t']);url=f'https://vybra.eu/n/{sl}/'
    img=n.get('img') or ''
    if img and not img.startswith('http'): img='https://vybra.eu/'+img.lstrip('/')
    desc=n.get('sub') or re.sub(r'\s+',' ',(n.get('x') or ''))[:200]
    pg=f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(n['t'])} · Vybra</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{url}">
<meta property="og:type" content="article"><meta property="og:site_name" content="Vybra"><meta property="og:locale" content="es_ES">
<meta property="og:title" content="{E(n['t'])}"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{url}">
{f'<meta property="og:image" content="{E(img)}"><meta name="twitter:image" content="{E(img)}">' if img else ''}
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{E(n['t'])}"><meta name="twitter:description" content="{E(desc)}">
<meta http-equiv="refresh" content="0;url=/?n={E(n['id'])}"><script>location.replace('/?n={E(n['id'])}')</script>
<style>body{{font:16px/1.5 -apple-system,Arial,sans-serif;background:#0b0b0d;color:#fff;display:grid;place-items:center;min-height:100vh;margin:0;padding:24px;text-align:center}}a{{color:#ff4b52}}</style></head>
<body><main><h1>{E(n['t'])}</h1><p>{E(desc)}</p><p><a href="/?n={E(n['id'])}">Leer la noticia en Vybra</a></p></main></body></html>'''
    d=os.path.join(root,sl);os.makedirs(d,exist_ok=True);open(os.path.join(d,'index.html'),'w').write(pg);print(url)
