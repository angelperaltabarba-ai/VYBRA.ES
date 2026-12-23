#!/usr/bin/env python3
"""Genera el blog de Vybra y sus páginas de SEO (HTML estático real, no redirecciones).

  blog/posts/*.md      artículos (cabecera --- clave: valor --- + markdown sencillo)
  blog/data/events.json calendario de pruebas (tools/fetch_events.py lo refresca)

Salida: /blog/, /blog/<slug>/, /carreras/<provincia>/, sitemap.xml, robots.txt, rss.xml
Uso:   python3 tools/blog_build.py [--today AAAA-MM-DD]
"""
import html, json, os, re, sys, unicodedata, datetime, urllib.parse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SITE = 'https://vybra.eu'
TODAY = datetime.date.today().isoformat()
if '--today' in sys.argv:
    TODAY = sys.argv[sys.argv.index('--today') + 1]

E = lambda s: html.escape(str(s or ''), quote=True)
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def slugify(t):
    t = unicodedata.normalize('NFD', t or '')
    t = re.sub(r'[\u0300-\u036f]', '', t).lower()
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', t)).strip('-')[:70]


def fdate(d, dow=False):
    x = datetime.date.fromisoformat(d)
    s = f'{x.day} de {MESES[x.month - 1]}'
    return (DIAS[x.weekday()] + ' ' + s) if dow else s


def fdate_y(d):
    x = datetime.date.fromisoformat(d)
    return f'{x.day} de {MESES[x.month - 1]} de {x.year}'


# ---------- Booking (misma fuente de verdad que index.html: const BKAID) ----------
def bkaid():
    try:
        m = re.search(r"const BKAID='([^']*)';", open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read())
        return m.group(1) if m else ''
    except OSError:
        return ''


BKAID = bkaid()


def booking(place, day=None, label='blog'):
    q = 'https://www.booking.com/searchresults.es.html?ss=' + urllib.parse.quote(place)
    if day and day >= TODAY:
        x = datetime.date.fromisoformat(day)
        q += '&checkin=' + (x - datetime.timedelta(days=1)).isoformat() + '&checkout=' + day
    q += '&group_adults=1&no_rooms=1'
    if BKAID:
        q += '&aid=' + urllib.parse.quote(BKAID)
    return q + '&label=' + urllib.parse.quote('vybra-' + label)


# ---------- datos ----------
def load_events():
    p = os.path.join(ROOT, 'blog', 'data', 'events.json')
    try:
        rows = json.load(open(p, encoding='utf-8'))
    except OSError:
        return []
    return [r for r in rows if r.get('dt') and r['dt'] >= TODAY and not r.get('closed')]


EVENTS = load_events()
AND_PV = ['Almería', 'Cádiz', 'Córdoba', 'Granada', 'Huelva', 'Jaén', 'Málaga', 'Sevilla']


def dedupe(rows):
    seen, out = set(), []
    for r in rows:
        k = (r['dt'], slugify(r.get('loc') or '').replace('-el', '').replace('el-', ''), slugify(re.sub(r'\b(19|20)\d\d\b|\b[IVXL]+\b|\d+ª?', '', r['nm']))[:18])
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def events_table(rows, lbl='tabla'):
    if not rows:
        return '<p class="note">Ahora mismo no hay pruebas que cumplan este criterio en el calendario de Vybra.</p>'
    h = ['<div class="tw"><table class="evt"><thead><tr><th>Fecha</th><th>Prueba</th><th>Lugar</th><th>Enlaces</th></tr></thead><tbody>']
    for r in rows:
        st = {'abierta': 'Inscripción abierta', 'cerrada': 'Inscripción cerrada', 'agotada': 'Agotada'}.get(r.get('reg_state') or '', '')
        hora = (' · ' + r['hora']) if r.get('hora') else ''
        official = r.get('reg_url') or r.get('url') or ''
        links = [f'<a href="/?e={E(urllib.parse.quote(r["id"]))}">Ficha en Vybra</a>']
        if official.startswith('http'):
            links.append(f'<a href="{E(official)}" rel="noopener" target="_blank">Web de la prueba</a>')
        links.append(f'<a href="{E(booking((r.get("loc") or r.get("pv") or "") + ", España", r["dt"], lbl))}" rel="sponsored noopener" target="_blank">Dormir cerca</a>')
        h.append(f'<tr><td data-l="Fecha"><b>{E(fdate(r["dt"]))}</b><small>{E(DIAS[datetime.date.fromisoformat(r["dt"]).weekday()])}{E(hora)}{" · Fecha estimada" if r.get("fecha_est") else ""}</small></td>'
                 f'<td data-l="Prueba"><b>{E(r["nm"])}</b><small>{E(r.get("sp") or "")}{(" · " + E(st)) if st else ""}</small></td>'
                 f'<td data-l="Lugar">{E(r.get("loc") or "")}<small>{E(r.get("pv") or "")}</small></td>'
                 f'<td data-l="Enlaces" class="lk">{" ".join(links)}</td></tr>')
    h.append('</tbody></table></div>')
    return ''.join(h)


# ---------- markdown mínimo ----------
def inline(s):
    s = E(s)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![*\w])\*([^*\n]+)\*(?!\w)', r'<em>\1</em>', s)

    def lk(m):
        t, u = m.group(1), html.unescape(m.group(2))
        ext = u.startswith('http')
        rel = ' rel="sponsored noopener" target="_blank"' if 'booking.com' in u else (' rel="noopener" target="_blank"' if ext and 'vybra.eu' not in u else '')
        return f'<a href="{E(u)}"{rel}>{t}</a>'
    return re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', lk, s)


def kv(line):
    return {k: (v1 or v2 or v3) for k, v1, v2, v3 in re.findall(r'(\w+)=(?:"([^"]*)"|\'([^\']*)\'|(\S+))', line)}


def directive(line, lbl):
    name, _, rest = line[2:].partition(' ')
    a = kv(rest)
    if name == 'events':
        rows = [r for r in EVENTS if (r.get('country') or 'ES') == a.get('country', 'ES')]
        if a.get('pv'):
            pvs = [x.strip() for x in a['pv'].split(',')]
            rows = [r for r in rows if r.get('pv') in pvs]
        elif a.get('region'):
            rows = [r for r in rows if r.get('region') == a['region']]
        if a.get('match'):
            pat = re.compile(a['match'], re.I)
            rows = [r for r in rows if pat.search(r['nm'])]
        if a.get('from'):
            rows = [r for r in rows if r['dt'] >= a['from']]
        if a.get('to'):
            rows = [r for r in rows if r['dt'] <= a['to']]
        if a.get('sport'):
            rows = [r for r in rows if (r.get('sp') or '').lower() == a['sport'].lower()]
        ex = set((a.get('exclude') or '').split(','))
        rows = dedupe([r for r in rows if r['id'] not in ex])
        return events_table(rows[:int(a.get('limit', 40))], lbl)
    if name == 'dormir':
        place = a.get('loc', '')
        url = booking(place + ', España', a.get('date'), lbl)
        extra = f' la noche del {fdate(a["date"])}' if a.get('date') and a['date'] >= TODAY else ''
        return (f'<aside class="cta"><div><b>{E(a.get("label") or "¿Dónde dormir en " + place + "?")}</b>'
                f'<span>Alojamientos disponibles en {E(place)}{E(extra)}. Reserva en Booking.com.</span></div>'
                f'<a class="btn" href="{E(url)}" rel="sponsored noopener" target="_blank">Ver alojamientos</a></aside>')
    if name == 'cta':
        return (f'<aside class="cta"><div><b>{E(a.get("label") or "Calendario completo en Vybra")}</b>'
                f'<span>{E(a.get("text") or "Mapa, fichas y avisos de inscripción de todas las carreras.")}</span></div>'
                f'<a class="btn" href="{E(a.get("href") or "/")}">{E(a.get("button") or "Abrir Vybra")}</a></aside>')
    return ''


def md(body, lbl):
    out, para, lst, tbl = [], [], None, []

    def flush():
        nonlocal para, lst, tbl
        if para:
            out.append('<p>' + inline(' '.join(para)) + '</p>')
            para = []
        if lst:
            t = lst[0]
            out.append(f'<{t}>' + ''.join(f'<li>{inline(x)}</li>' for x in lst[1]) + f'</{t}>')
            lst = None
        if tbl:
            rows = [[c.strip() for c in r.strip().strip('|').split('|')] for r in tbl if not re.match(r'^\s*\|?[\s:|-]+\|?\s*$', r)]
            if rows:
                hd, rest = rows[0], rows[1:]
                out.append('<div class="tw"><table><thead><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in hd) + '</tr></thead><tbody>' +
                           ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in rest) + '</tbody></table></div>')
            tbl = []

    for ln in body.split('\n'):
        s = ln.rstrip()
        if not s.strip():
            flush(); continue
        if s.startswith('::'):
            flush(); out.append(directive(s, lbl)); continue
        m = re.match(r'^(#{2,4})\s+(.*)', s)
        if m:
            flush(); n = len(m.group(1)); t = m.group(2)
            out.append(f'<h{n} id="{slugify(t)}">{inline(t)}</h{n}>'); continue
        if s.startswith('|'):
            if para or lst: flush()
            tbl.append(s); continue
        m = re.match(r'^\s*(?:[-*]|(\d+)\.)\s+(.*)', s)
        if m:
            kind = 'ol' if m.group(1) else 'ul'
            if tbl or para: flush()
            if lst and lst[0] != kind: flush()
            if not lst: lst = (kind, [])
            lst[1].append(m.group(2)); continue
        if s.startswith('> '):
            flush(); out.append('<blockquote>' + inline(s[2:]) + '</blockquote>'); continue
        if s.strip() == '---':
            flush(); out.append('<hr>'); continue
        if tbl or lst: flush()
        para.append(s.strip())
    flush()
    return '\n'.join(out)


# ---------- plantilla ----------
CSS = """:root{--bg:#fff;--fg:#14141a;--mu:#5b5b66;--ln:#e6e6ea;--card:#f6f6f8;--ac:#E5121B;--acf:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#0b0b0d;--fg:#f2f2f5;--mu:#a0a0ab;--ln:#26262c;--card:#16161a;--ac:#ff4b52;--acf:#0b0b0d}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.65 'Cabinet Grotesk',-apple-system,system-ui,sans-serif;padding-left:max(18px,env(safe-area-inset-left,0px));padding-right:max(18px,env(safe-area-inset-right,0px))}
a{color:var(--ac);text-underline-offset:3px}
.hd{max-width:1040px;margin:0 auto;display:flex;align-items:center;justify-content:space-between;padding:18px 0;gap:12px;flex-wrap:wrap}
.lg{display:flex;align-items:center;gap:10px;color:var(--fg);text-decoration:none;font:900 24px 'Cabinet Grotesk',sans-serif;letter-spacing:-.02em}
.lg img{width:32px;height:32px;border-radius:8px}
.nv{display:flex;gap:18px;font-weight:600;font-size:15px}.nv a{color:var(--fg);text-decoration:none}.nv a:hover{color:var(--ac)}
main{max-width:740px;margin:0 auto;padding:8px 0 56px}main.wide{max-width:1040px}
h1{font:900 clamp(30px,5.5vw,46px)/1.08 'Cabinet Grotesk',sans-serif;letter-spacing:-.025em;margin:.3em 0 .35em;text-wrap:balance}
h2{font:800 clamp(22px,3.4vw,28px)/1.2 'Cabinet Grotesk',sans-serif;letter-spacing:-.015em;margin:1.9em 0 .5em;text-wrap:balance}
h3{font:700 19px/1.3 'Cabinet Grotesk',sans-serif;margin:1.5em 0 .3em}
p,li{max-width:68ch}.lead{font-size:19px;color:var(--mu)}
.meta{color:var(--mu);font-size:14px;display:flex;gap:6px 14px;flex-wrap:wrap;margin-bottom:14px}
.tag{display:inline-block;background:var(--ac);color:var(--acf);font:800 11px/1 'Cabinet Grotesk',sans-serif;letter-spacing:.06em;text-transform:uppercase;padding:6px 9px;border-radius:99px}
blockquote{margin:1.4em 0;padding:4px 0 4px 18px;border-left:3px solid var(--ac);color:var(--mu);font-style:italic}
hr{border:0;border-top:1px solid var(--ln);margin:2em 0}code{background:var(--card);padding:1px 6px;border-radius:6px;font-size:.9em}
.tw{overflow-x:auto;margin:1.2em 0;border:1px solid var(--ln);border-radius:14px}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{padding:11px 14px;text-align:left;vertical-align:top;border-bottom:1px solid var(--ln)}
th{font:700 12px 'Cabinet Grotesk',sans-serif;letter-spacing:.05em;text-transform:uppercase;color:var(--mu);background:var(--card)}tr:last-child td{border-bottom:0}
td small{display:block;color:var(--mu);font-size:13px;line-height:1.4;margin-top:2px}td.lk{white-space:nowrap}td.lk a{display:block;font-weight:600;font-size:14px;line-height:1.7}
.cta{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap;background:var(--card);border:1px solid var(--ln);border-radius:18px;padding:18px 20px;margin:1.8em 0}
.cta b{display:block;font:800 18px 'Cabinet Grotesk',sans-serif}.cta span{color:var(--mu);font-size:15px}
.btn{display:inline-block;background:var(--ac);color:var(--acf);font:800 15px 'Cabinet Grotesk',sans-serif;padding:12px 20px;border-radius:99px;text-decoration:none;min-height:44px;line-height:20px;transition:transform .16s cubic-bezier(.23,1,.32,1)}.btn:active{transform:scale(.97)}
.note{color:var(--mu);font-size:14px;border-top:1px solid var(--ln);padding-top:14px;margin-top:2.2em}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:16px;margin:24px 0}
.card{display:block;background:var(--card);border:1px solid var(--ln);border-radius:18px;padding:20px;color:var(--fg);text-decoration:none;transition:transform .16s cubic-bezier(.23,1,.32,1)}.card:active{transform:scale(.985)}
@media(hover:hover){.card:hover{border-color:var(--ac)}}
.card h2,.card h3{margin:.55em 0 .3em;font-size:20px}.card p{color:var(--mu);font-size:15px;margin:0}
.ft{max-width:1040px;margin:0 auto;border-top:1px solid var(--ln);padding:22px 0 40px;color:var(--mu);font-size:14px}.ft a{color:var(--mu)}
@media(max-width:640px){table.evt thead{display:none}table.evt,table.evt tbody,table.evt tr,table.evt td{display:block;width:100%}table.evt tr{padding:12px 4px;border-bottom:1px solid var(--ln)}table.evt td{border:0;padding:3px 12px}td.lk a{display:inline-block;margin-right:12px}td.lk{white-space:normal}}
"""


def page(title, desc, path, body, kind='website', ld=None, robots=None, img=None, wide=False, published=None, modified=None):
    url = SITE + path
    img = img or SITE + '/img/logo/vybra-wordmark.svg'
    ldj = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (ld or []))
    og_time = (f'<meta property="article:published_time" content="{published}">' if published else '') + (f'<meta property="article:modified_time" content="{modified}">' if modified else '')
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{E(title)}</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{url}">
{f'<meta name="robots" content="{robots}">' if robots else ''}<meta name="theme-color" content="#E5121B">
<meta property="og:type" content="{kind}"><meta property="og:site_name" content="Vybra"><meta property="og:locale" content="es_ES"><meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{E(img)}">{og_time}
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{E(title)}"><meta name="twitter:description" content="{E(desc)}"><meta name="twitter:image" content="{E(img)}">
<link rel="icon" href="/img/logo/favicon.svg" type="image/svg+xml"><link rel="alternate" type="application/rss+xml" title="Blog de Vybra" href="/rss.xml">
<link rel="preconnect" href="https://cdn.fontshare.com" crossorigin><link rel="stylesheet" href="https://api.fontshare.com/v2/css?f[]=cabinet-grotesk@400,500,700,800,900&display=swap">
<style>{CSS}</style>{ldj}</head><body>
<header class="hd"><a class="lg" href="/"><img src="/img/logo/favicon.svg" alt="" width="32" height="32">Vybra</a><nav class="nv" aria-label="Principal"><a href="/">Calendario</a><a href="/carreras/andalucia/">Andalucía</a><a href="/blog/">Blog</a></nav></header>
<main{' class="wide"' if wide else ''}>{body}</main>
<footer class="ft"><p><strong>Vybra</strong> · Conecta con el deporte. Calendario de carreras de España, Portugal y Andorra. <a href="/">Abrir Vybra</a> · <a href="/blog/">Blog</a> · <a href="/rss.xml">RSS</a></p>
<p>Enlaces de alojamiento: Booking.com, con enlace de afiliado. Si reservas, Vybra puede recibir una comisión sin coste extra para ti.</p></footer></body></html>'''


def write(path, content):
    full = os.path.join(ROOT, path.strip('/'), 'index.html') if path.endswith('/') else os.path.join(ROOT, path.strip('/'))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'w', encoding='utf-8').write(content)


# ---------- artículos ----------
def parse_post(fn):
    raw = open(os.path.join(ROOT, 'blog', 'posts', fn), encoding='utf-8').read()
    m = re.match(r'^---\n(.*?)\n---\n(.*)$', raw, re.S)
    if not m:
        raise SystemExit(f'{fn}: falta la cabecera ---')
    meta = {k.strip(): v.strip().strip('"') for k, v in (l.split(':', 1) for l in m.group(1).split('\n') if ':' in l)}
    for k in ('title', 'description', 'date'):
        if not meta.get(k):
            raise SystemExit(f'{fn}: falta {k}')
    meta['slug'] = meta.get('slug') or re.sub(r'^\d{4}-\d{2}-\d{2}-', '', fn[:-3])
    meta['body'] = m.group(2).strip()
    return meta


def build_posts():
    posts = []
    pdir = os.path.join(ROOT, 'blog', 'posts')
    for fn in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        if fn.endswith('.md') and not fn.startswith('_'):
            p = parse_post(fn)
            if p['date'] <= TODAY:  # los programados a futuro no salen hasta su día
                posts.append(p)
    posts.sort(key=lambda p: p['date'], reverse=True)
    for p in posts:
        path = f'/blog/{p["slug"]}/'
        mod = p.get('updated') or p['date']
        body = md(p['body'], 'blog-' + p['slug'][:30])
        ver = p.get('verified') or mod
        art = (f'<nav class="meta" aria-label="Ruta"><a href="/blog/">Blog</a> › <span>{E(p.get("category", "Guías"))}</span></nav>'
               f'<span class="tag">{E(p.get("category", "Guías"))}</span><h1>{E(p["title"])}</h1>'
               f'<p class="lead">{E(p["description"])}</p>'
               f'<div class="meta"><span>{E(fdate_y(p["date"]))}</span><span>·</span><span>Datos del calendario de Vybra comprobados el {E(fdate_y(ver))}</span></div>'
               f'{body}'
               f'<p class="note">Artículo redactado con ayuda de inteligencia artificial por el equipo de Vybra y contrastado con el calendario de Vybra y las webs oficiales de las pruebas. Las fechas y horarios pueden cambiar: confirma siempre en la web del organizador antes de inscribirte o viajar. Los enlaces a Booking.com son de afiliado.</p>')
        ld = [{'@context': 'https://schema.org', '@type': 'Article', 'headline': p['title'], 'description': p['description'], 'datePublished': p['date'], 'dateModified': mod,
               'inLanguage': 'es', 'mainEntityOfPage': SITE + path, 'author': {'@type': 'Organization', 'name': 'Vybra', 'url': SITE},
               'publisher': {'@type': 'Organization', 'name': 'Vybra', 'url': SITE, 'logo': {'@type': 'ImageObject', 'url': SITE + '/img/logo/favicon.svg'}}},
              {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
                  {'@type': 'ListItem', 'position': 1, 'name': 'Vybra', 'item': SITE + '/'}, {'@type': 'ListItem', 'position': 2, 'name': 'Blog', 'item': SITE + '/blog/'},
                  {'@type': 'ListItem', 'position': 3, 'name': p['title'], 'item': SITE + path}]}]
        write(path, page(p['title'] + ' · Vybra', p['description'], path, art, 'article', ld, published=p['date'], modified=mod))
    cards = ''.join(f'<a class="card" href="/blog/{p["slug"]}/"><span class="tag">{E(p.get("category", "Guías"))}</span><h2>{E(p["title"])}</h2><p>{E(p["description"])}</p></a>' for p in posts)
    idx = ('<h1>Blog de Vybra</h1><p class="lead">Guías, calendarios y consejos para correr, pedalear y competir. Con datos del calendario de Vybra.</p>'
           f'<div class="grid">{cards}</div>')
    write('/blog/', page('Blog de carreras y deporte popular · Vybra', 'Calendarios de carreras, guías de inscripción, dónde dormir y consejos para tu próxima prueba. Con datos reales del calendario de Vybra.', '/blog/', idx, wide=True,
                         ld=[{'@context': 'https://schema.org', '@type': 'Blog', 'name': 'Blog de Vybra', 'url': SITE + '/blog/', 'inLanguage': 'es'}]))
    return posts


# ---------- páginas de carreras por provincia ----------
def build_places():
    made = []
    groups = {'andalucia': ('Andalucía', [r for r in EVENTS if r.get('region') == 'Andalucía'])}
    for pv in AND_PV:
        groups[slugify(pv)] = (pv, [r for r in EVENTS if r.get('pv') == pv])
    for slug, (name, rows) in groups.items():
        rows = dedupe(rows)
        if not rows:
            continue
        month = rows[0]['dt'][:7]
        nxt = rows[0]
        n_open = sum(1 for r in rows if r.get('reg_state') == 'abierta')
        shown = rows[:60]
        intro = (f'<p class="lead">Calendario de carreras y pruebas deportivas en {E(name)} con datos de Vybra a fecha de {E(fdate_y(TODAY))}: '
                 f'{len(rows)} {"prueba" if len(rows) == 1 else "pruebas"} por delante'
                 f'{f", {n_open} con la inscripción abierta" if n_open else ""}. La próxima es <strong>{E(nxt["nm"])}</strong> ({E(fdate(nxt["dt"]))}, {E(nxt.get("loc") or name)}).</p>')
        body = (f'<nav class="meta" aria-label="Ruta"><a href="/">Vybra</a> › <a href="/carreras/andalucia/">Carreras</a> › <span>{E(name)}</span></nav>'
                f'<h1>Carreras en {E(name)}</h1>{intro}{events_table(shown, "carreras-" + slug)}'
                f'<aside class="cta"><div><b>Avisos de inscripción y mapa</b><span>Filtra por deporte y distancia, guarda pruebas y recibe avisos de Vybra.</span></div><a class="btn" href="/">Abrir el calendario</a></aside>'
                f'<h2>Otras provincias</h2><p>{" · ".join(f"<a href=\"/carreras/{slugify(x)}/\">{E(x)}</a>" for x in ["Andalucía"] + AND_PV if slugify(x) != slug and slugify(x) in groups and dedupe(groups[slugify(x)][1]))}</p>'
                f'<p class="note">Datos de Vybra a {E(fdate_y(TODAY))}. Las fechas, horarios y plazos los fija cada organizador: confirma en su web oficial. Los enlaces a Booking.com son de afiliado.</p>')
        title = f'Carreras en {name}: calendario de pruebas {datetime.date.fromisoformat(TODAY).year}'
        desc = f'{len(rows)} carreras y pruebas deportivas en {name} con fecha, lugar y enlace a la inscripción. Próxima: {nxt["nm"]} ({fdate(nxt["dt"])}).'
        ld = [{'@context': 'https://schema.org', '@type': 'ItemList', 'name': f'Carreras en {name}', 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'item': {'@type': 'SportsEvent', 'name': r['nm'], 'startDate': r['dt'],
                                                                'location': {'@type': 'Place', 'name': r.get('loc') or name, 'address': {'@type': 'PostalAddress', 'addressRegion': r.get('pv') or name, 'addressCountry': 'ES'}}}} for i, r in enumerate(shown[:30])]}]
        path = f'/carreras/{slug}/'
        write(path, page(title + ' · Vybra', desc, path, body, ld=ld, wide=True, robots=None if len(rows) >= 3 else 'noindex,follow'))
        made.append((path, len(rows) >= 3))
    return made


def build_feeds(posts, places):
    urls = [('/', TODAY, 'daily'), ('/blog/', posts[0]['date'] if posts else TODAY, 'daily')]
    urls += [(f'/blog/{p["slug"]}/', p.get('updated') or p['date'], 'monthly') for p in posts]
    urls += [(p, TODAY, 'daily') for p, idx in places if idx]
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(
        f'<url><loc>{SITE}{u}</loc><lastmod>{d}</lastmod><changefreq>{c}</changefreq></url>\n' for u, d, c in urls) + '</urlset>\n'
    open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(sm)
    open(os.path.join(ROOT, 'robots.txt'), 'w', encoding='utf-8').write(
        'User-agent: *\nAllow: /\nDisallow: /preview/\n\nSitemap: https://vybra.eu/sitemap.xml\n')
    items = ''.join(
        f'<item><title>{E(p["title"])}</title><link>{SITE}/blog/{p["slug"]}/</link><guid>{SITE}/blog/{p["slug"]}/</guid>'
        f'<pubDate>{datetime.datetime.fromisoformat(p["date"]).strftime("%a, %d %b %Y 08:00:00 +0000")}</pubDate><description>{E(p["description"])}</description></item>' for p in posts[:30])
    open(os.path.join(ROOT, 'rss.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Blog de Vybra</title><link>https://vybra.eu/blog/</link>'
        '<description>Calendarios de carreras, guías y consejos de Vybra.</description><language>es</language>' + items + '</channel></rss>\n')


if __name__ == '__main__':
    posts = build_posts()
    places = build_places()
    build_feeds(posts, places)
    print(f'{len(posts)} artículos · {len(places)} páginas de carreras · {len(EVENTS)} pruebas en el calendario · fecha {TODAY}')
