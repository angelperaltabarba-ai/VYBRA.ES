#!/usr/bin/env python3
"""Genera el blog de Vybra y sus páginas de SEO (HTML estático real, no redirecciones).

  blog/posts/*.md      artículos (cabecera --- clave: valor --- + markdown sencillo)
  blog/data/events.json calendario de pruebas (tools/fetch_events.py lo refresca)

Salida: /blog/, /blog/<slug>/, /carreras/ (índice, provincias, comunidades, deportes y una página por prueba
con información suficiente), sitemap.xml, robots.txt, rss.xml
blog/data/pages.json guarda la dirección de cada prueba y la fecha real de cambio de cada página.
Uso:   python3 tools/blog_build.py [--today AAAA-MM-DD]
"""
import hashlib, html, json, math, os, re, shutil, sys, unicodedata, datetime, urllib.parse
from zoneinfo import ZoneInfo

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
S22 = (re.search(r"const S22AID='([^']*)';", open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()) or [0, ''])[1]
AFF = bool(BKAID or S22 or re.search(r"const BKRED='[^']+';", open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()))
AFFTXT = 'Los enlaces a Booking.com son de afiliado: si reservas, Vybra puede recibir una comisión sin coste extra para ti.' if AFF else 'Vybra no vende viajes: los precios y la reserva están en Booking.com.'


def booking(place, day=None, label='blog'):
    if S22:  # misma cuenta de Stay22 que index.html
        q = 'https://www.stay22.com/allez/booking?aid=' + S22 + '&campaign=' + urllib.parse.quote(label) + '&address=' + urllib.parse.quote(place)
        if day and day >= TODAY:
            x = datetime.date.fromisoformat(day)
            q += '&checkin=' + (x - datetime.timedelta(days=1)).isoformat() + '&checkout=' + day
        return q + '&adults=1&lang=es&currency=EUR'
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
    rows = [r for r in rows if r.get('dt') and r['dt'] >= TODAY and not r.get('closed')]
    for r in rows:
        r['nm'] = nice(r['nm'])
        r['loc'] = re.sub(r'^(.+?) \((El|La|Los|Las|L.|Els|Les|O|A|Os|As)\)$', r'\2 \1', r.get('loc') or '')
    return rows


KEEP = {'BTT', 'MTB', 'XC', 'XCO', 'XCM', 'KV', 'CXM', 'UCI', 'GP', 'CX', 'RACC', 'CNC', 'HYROX', 'DEKA', 'UD', 'CD', 'CP', 'CEE', 'AMPA', 'ONG', 'ELA', 'RFEA', 'RFEC', 'KB', 'FEDME', 'ATHX', 'BMX', 'OCR'}
LOWER = {'de', 'del', 'la', 'las', 'el', 'los', 'y', 'e', 'en', 'a', 'al', 'por', 'para', 'con', 'contra', 'i', 'les', 'els', 'dels', 'do', 'da'}


def nice(t):
    """Nombres escritos en mayúsculas, legibles. No cambia ninguna palabra."""
    t = re.sub(r'\s+', ' ', html.unescape(html.unescape(t or ''))).strip()
    ls = [c for c in t if c.isalpha()]
    if not ls or sum(c.isupper() for c in ls) / len(ls) < .7:
        return t

    def w(m):
        x = m.group(0)
        if x.upper() in KEEP or re.fullmatch(r'[IVXL]+', x) or re.fullmatch(r'\d+K', x):
            return x
        low = x.lower()
        return low if low in LOWER and m.start() and t[m.start() - 1] != '“' else low[:1].upper() + low[1:]
    return re.sub(r"[^\W_]+", w, t)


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


PATHS = {}  # id de la prueba -> dirección de su página (se rellena en plan_races)


def events_table(rows, lbl='tabla'):
    if not rows:
        return '<p class="note">Ahora mismo no hay pruebas que cumplan este criterio en el calendario de Vybra.</p>'
    h = ['<div class="tw"><table class="evt"><thead><tr><th>Fecha</th><th>Prueba</th><th>Lugar</th><th>Enlaces</th></tr></thead><tbody>']
    for r in rows:
        st = {'abierta': 'Inscripción abierta', 'cerrada': 'Inscripción cerrada', 'agotada': 'Agotada'}.get(r.get('reg_state') or '', '')
        hora = (' · ' + r['hora']) if r.get('hora') else ''
        official = r.get('reg_url') or r.get('url') or ''
        own = PATHS.get(r['id'])
        links = [f'<a href="{own}" data-ev="{E(r["id"])}">Ver la prueba</a>' if own else f'<a href="/#c={E(urllib.parse.quote(r["id"]))}" data-ev="{E(r["id"])}">Ver la prueba</a>']
        if official.startswith('http'):
            links.append(f'<a href="{E(official)}" rel="noopener" target="_blank">Web de la prueba</a>')
        links.append(f'<a href="{E(booking((r.get("loc") or r.get("pv") or "") + (", Portugal" if r.get("country") == "PT" else ", Andorra" if r.get("country") == "AD" else ", España"), r["dt"], lbl))}" rel="sponsored noopener" target="_blank">Dormir cerca</a>')
        h.append(f'<tr><td data-l="Fecha"><b>{E(fdate(r["dt"]))}</b><small>{E(DIAS[datetime.date.fromisoformat(r["dt"]).weekday()])}{E(hora)}{" · Fecha estimada" if r.get("fecha_est") else ""}</small></td>'
                 f'<td data-l="Prueba"><b>{E(r["nm"])}</b><small>{(E(r["dist"]) + " · ") if r.get("dist") else ""}{E(r.get("sp") or "")}{(" · " + E(st)) if st else ""}</small></td>'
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
        rel = ' rel="sponsored noopener" target="_blank"' if 'booking.com' in u or 'stay22.com' in u else (' rel="noopener" target="_blank"' if ext and 'vybra.eu' not in u else '')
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
        # booking() entra la víspera de «date»: el texto dice esa misma noche
        noche = (datetime.date.fromisoformat(a['date']) - datetime.timedelta(days=1)).isoformat() if a.get('date') else ''
        extra = f' la noche del {fdate(noche)}' if noche and a['date'] >= TODAY else ''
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
.lg img{display:block;width:78px;height:30px}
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
.fx{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:1px;background:var(--ln);border:1px solid var(--ln);border-radius:18px;overflow:hidden;margin:22px 0}.fx>div{background:var(--bg);padding:16px 18px}.fx dt{color:var(--mu);font-size:14px}.fx dd{margin:2px 0 0;font:700 18px/1.3 'Cabinet Grotesk',sans-serif;overflow-wrap:anywhere}.fx dd small{display:block;font:400 14px/1.4 'Cabinet Grotesk',sans-serif;color:var(--mu)}
.ac{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0}.btn.gh{background:none;color:var(--fg);box-shadow:inset 0 0 0 1px var(--ln)}
.lks{display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:14px 0;list-style:none}.lks a{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 16px;border:1px solid var(--ln);border-radius:99px;color:var(--fg);text-decoration:none;font-weight:600;font-size:15px}.lks a:hover{border-color:var(--ac)}.lks small{color:var(--mu)}
@media(max-width:640px){table.evt thead{display:none}table.evt,table.evt tbody,table.evt tr,table.evt td{display:block;width:100%}table.evt tr{padding:12px 4px;border-bottom:1px solid var(--ln)}table.evt td{border:0;padding:3px 12px}td.lk a{display:inline-block;margin-right:12px}td.lk{white-space:normal}}
"""


CSSV = hashlib.sha1(CSS.encode()).hexdigest()[:8]


def page(title, desc, path, body, kind='website', ld=None, robots=None, img=None, wide=False, published=None, modified=None):
    url = SITE + path
    img = img or SITE + '/img/og.png'
    ldj = ''.join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (ld or []))
    og_time = (f'<meta property="article:published_time" content="{published}">' if published else '') + (f'<meta property="article:modified_time" content="{modified}">' if modified else '')
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{E(title)}</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{url}">
{f'<meta name="robots" content="{robots}">' if robots else ''}<meta name="theme-color" content="#E5121B">
<meta property="og:type" content="{kind}"><meta property="og:site_name" content="Vybra"><meta property="og:locale" content="es_ES"><meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{E(img)}">{og_time}
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{E(title)}"><meta name="twitter:description" content="{E(desc)}"><meta name="twitter:image" content="{E(img)}">
<link rel="icon" href="/img/logo/favicon.svg?v=2" type="image/svg+xml"><link rel="icon" href="/img/logo/icono-192.png" sizes="192x192" type="image/png"><link rel="apple-touch-icon" href="/img/logo/icono-180.png"><link rel="alternate" type="application/rss+xml" title="Blog de Vybra" href="/rss.xml">
<script src="/stay22.js" defer></script><link rel="preconnect" href="https://cdn.fontshare.com" crossorigin><link rel="stylesheet" href="https://api.fontshare.com/v2/css?f[]=cabinet-grotesk@400,500,700,800,900&display=swap">
<link rel="stylesheet" href="/carreras/seo.css?v={CSSV}">{ldj}</head><body>
<header class="hd"><a class="lg" href="/" aria-label="Vybra, inicio"><picture><source media="(prefers-color-scheme:dark)" srcset="/img/logo/vybra-logo-dark.svg"><img src="/img/logo/vybra-logo.svg" alt="Vybra" width="78" height="30"></picture></a><nav class="nv" aria-label="Principal"><a href="/carreras/">Carreras</a><a href="/carreras/andalucia/">Andalucía</a><a href="/blog/">Blog</a></nav></header>
<main{' class="wide"' if wide else ''}>{body}</main>
<footer class="ft"><p><strong>Vybra</strong> · Conecta con el deporte. Calendario de carreras de España, Portugal y Andorra. <a href="/">Abrir Vybra</a> · <a href="/blog/">Blog</a> · <a href="/rss.xml">RSS</a></p>
<p>{AFFTXT}</p></footer></body></html>'''


def _h(fn):
    try:
        return hashlib.sha1(open(os.path.join(ROOT, 'blog', fn), 'rb').read()).hexdigest()[:8]
    except OSError:
        return '0'


NAVI = [('inicio', 'Inicio', '<path d="M3 11.5 12 4l9 7.5"/><path d="M5 10v10h5v-6h4v6h5V10"/>'),
        ('mapa', 'Pruebas', '<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.800 12 21 12 21Z"/><circle cx="12" cy="9.500" r="2.500"/>'),
        ('mes', 'Calendario', '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M8 3v4M16 3v4"/>'),
        ('coach', 'Coach', '<path d="M5 21V4M5 4h12l-2.5 4L17 12H5"/>'),
        ('noticias', 'Noticias', '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 9h8M8 13h8M8 17h5"/>')]


def reader_page(title, desc, path, body, ld=None, img=None, published=None, modified=None, kind='article'):
    """Misma cabecera, menú y lector que vybra.eu: quien llega desde un buscador no nota que es otra página."""
    h = page(title, desc, path, '@@', kind, ld, img=(SITE + img) if img else None, published=published, modified=modified)
    head = h[:h.index('<link rel="stylesheet" href="/carreras/seo.css')]
    ldj = h[h.index('<script type="application/ld+json">'):h.index('</head>')] if '<script type="application/ld+json">' in h else ''
    nav = ''.join(f'<a href="{"/" if k == "inicio" else "/?t=" + k}"{" class=on aria-current=page" if k == "noticias" else ""}>{t}</a>' for k, t, _ in NAVI if k != 'inicio')
    bar = ''.join(f'<a href="{"/" if k == "inicio" else "/?t=" + k}"{" class=on" if k == "noticias" else ""}><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{p}</svg><span>{t}</span></a>' for k, t, p in NAVI)
    return head + f'''<script>(function(){{try{{var t=localStorage.getItem('vtheme');if(!t)t=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';document.documentElement.dataset.theme=t}}catch(e){{document.documentElement.dataset.theme='light'}}}})()</script>
<link rel="stylesheet" href="/blog/sa.css?v={_h('sa.css')}"><link rel="stylesheet" href="/blog/art.css?v={_h('art.css')}"><script src="/blog/art.js?v={_h('art.js')}" defer></script>{ldj}</head><body class="sa">
<header class="sah"><a class="sal" href="/" aria-label="Vybra, inicio"><img class="l" src="/img/logo/vybra-logo.svg" alt="Vybra" width="78" height="30"><img class="d" src="/img/logo/vybra-logo-dark.svg" alt="Vybra" width="78" height="30"></a><nav aria-label="Principal">{nav}</nav><a class="sab" href="/?t=acc">Entrar</a></header>
{body}
<footer class="saf"><p><b>Vybra</b> · Conecta con el deporte.</p><p>{AFFTXT}</p><p><a href="/?t=noticias">Noticias</a> · <a href="/carreras/">Todas las carreras</a> · <a href="/rss.xml">RSS</a></p></footer>
<nav class="san" aria-label="Secciones">{bar}</nav></body></html>'''


# portadas propias de las guías (sellos en /img/guias/), nunca las fotos de las carreras.
# Un artículo nuevo puede traer la suya con «img: nombre»; si no, se elige por tema y sin repetir la última.
TEMA = [('san-silvestre', 'san-silvestre'), ('silvestre', 'san-silvestre'), ('navidad', 'navidad'), ('diciembre', 'navidad'), ('malaga', 'malaga'), ('sevilla', 'sevilla'), ('trail', 'trail'), ('montana', 'trail'),
        ('dormir', 'dormir'), ('alojamiento', 'dormir'), ('viaj', 'dormir'), ('10k', 'primera-10k'), ('princip', 'primera-10k'), ('zapatilla', 'primera-10k'), ('enero', 'enero'), ('andalucia', 'enero')]
POOL = ['primera-10k', 'enero', 'sevilla', 'dormir', 'trail', 'malaga']


def set_images(posts):
    used = {}
    for n, p in enumerate(posts[::-1]):
        k = p.get('img', '')
        if not k:
            t = slugify(p['title'] + ' ' + p['slug'])
            cand = [x for w, x in TEMA if w in t] + POOL
            k = min(cand, key=lambda x: used.get(x, -1))
        used[k] = n
        p['im'] = f'/img/guias/{k}.jpg'
        p['ims'] = f'/img/guias/{k}-m.jpg'


def typ(p):
    return 'Agenda' if p.get('category') in ('Calendario', 'Agenda') else 'Guía'


def mins(h):
    return max(1, round(len(re.sub(r'<[^>]+>', ' ', h).split()) / 220))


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


def corto(t):
    """Título para Google (máx. 60) cuando el del artículo es más largo: la parte de antes de los dos puntos si ya se entiende sola."""
    a = t.split(': ')[0]
    return a if 25 <= len(a) <= 60 else t


def build_posts():
    posts = []
    pdir = os.path.join(ROOT, 'blog', 'posts')
    for fn in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        if fn.endswith('.md') and not fn.startswith('_'):
            p = parse_post(fn)
            if p['date'] <= TODAY:  # los programados a futuro no salen hasta su día
                posts.append(p)
    posts.sort(key=lambda p: p['date'], reverse=True)
    set_images(posts)
    for p in posts:
        path = f'/blog/{p["slug"]}/'
        mod = p.get('updated') or p['date']
        body = md(p['body'], 'blog-' + p['slug'][:30])
        ver = p.get('verified') or mod
        note = ('<p class="note">Artículo redactado con ayuda de inteligencia artificial por el equipo de Vybra y contrastado con el calendario de Vybra y las webs oficiales de las pruebas. '
                f'Datos comprobados el {E(fdate_y(ver))}. Las fechas y horarios pueden cambiar: confirma siempre en la web del organizador antes de inscribirte o viajar. {AFFTXT}</p>')
        toc = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body)
        toch = ('<details class="art-toc"><summary>En este artículo</summary><ol>' + ''.join(f'<li><a href="#{a}">{re.sub("<[^>]+>", "", b)}</a></li>' for a, b in toc) + '</ol></details>') if len(toc) > 1 else ''
        rel = ([q for q in posts if q is not p and typ(q) == typ(p)] + [q for q in posts if typ(q) != typ(p)])[:3]
        art = (f'<main><a class="arbk" href="/?t=noticias">Noticias</a><article class="art"><div class="arp"></div><header class="arh"><div class="arhx"><p class="ark">{typ(p)}</p><h1>{E(p["title"])}</h1><p class="arl">{E(p["description"])}</p>'
               f'<div class="arb"><span><b>Equipo de Vybra</b><time datetime="{p["date"]}">{E(fdate_y(p["date"]))}</time> · {mins(body)} min de lectura</span></div></div>'
               f'<img class="ari" src="{p["im"]}" alt="{E(p.get("alt", ""))}" width="1500" height="1000"></header>'
               f'<div class="arw"><aside class="arn"><div class="arns">{toch}<div class="ars"><button type="button" data-share="{SITE}{path}" data-how="share">Compartir</button><button type="button" data-share="{SITE}{path}">Copiar enlace</button></div></div></aside><div class="arx">{body}{note}</div></div>'
               f'<section class="arm"><h2>Sigue leyendo</h2><div class="arr">' + ''.join(f'<a href="/blog/{q["slug"]}/"><img src="{q["ims"]}" alt="" loading="lazy" width="96" height="72"><span><em>{typ(q)}</em><b>{E(q["title"])}</b></span></a>' for q in rel) + '</div></section></article></main>')
        ld = [{'@context': 'https://schema.org', '@type': 'Article', 'headline': p['title'], 'description': p['description'], 'datePublished': p['date'], 'dateModified': mod,
               'inLanguage': 'es', 'mainEntityOfPage': SITE + path, 'author': {'@type': 'Organization', 'name': 'Vybra', 'url': SITE},
               'publisher': {'@type': 'Organization', 'name': 'Vybra', 'url': SITE, 'logo': {'@type': 'ImageObject', 'url': SITE + '/img/logo/icono-512.png'}}},
              {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
                  {'@type': 'ListItem', 'position': 1, 'name': 'Vybra', 'item': SITE + '/'}, {'@type': 'ListItem', 'position': 2, 'name': 'Noticias', 'item': SITE + '/blog/'},
                  {'@type': 'ListItem', 'position': 3, 'name': p['title'], 'item': SITE + path}]}]
        if p.get('faq'):  # «faq: si» en la cabecera: los títulos ### en forma de pregunta se marcan como preguntas frecuentes
            qa = re.findall(r'^### (¿.+?\?)\n+(.+?)$', p['body'], re.M)
            plain = lambda s: re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s).replace('**', '')
            ld.append({'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': plain(x)}} for q, x in qa]})
        write(path, reader_page(fit(p['title'] + ' · Vybra', p['title'], p.get('seo') or corto(p['title'])), p['description'], path, art, ld, img=p['im'], published=p['date'], modified=mod))
    cards = ''.join(f'<a href="/blog/{p["slug"]}/"><img src="{p["ims"]}" alt="" loading="lazy" width="96" height="72"><span><em>{typ(p)} · {E(fdate(p["date"]))}</em><b>{E(p["title"])}</b></span></a>' for p in posts)
    idx = ('<main><article class="art"><header class="sax"><h1>Guías y agenda</h1><p class="arl">Calendarios de carreras, inscripciones, dónde dormir y consejos para tu próxima prueba. Con datos del calendario de Vybra.</p></header>'
           f'<section class="arm"><div class="arr">{cards}</div></section></article></main>')
    write('/blog/', reader_page('Guías y agenda de carreras · Vybra', 'Calendarios de carreras, guías de inscripción, dónde dormir y consejos para tu próxima prueba. Con datos reales del calendario de Vybra.', '/blog/', idx, kind='website',
                                ld=[{'@context': 'https://schema.org', '@type': 'Blog', 'name': 'Guías y agenda de Vybra', 'url': SITE + '/blog/', 'inLanguage': 'es'}]))
    return posts


# ---------- páginas de carreras ----------
PJ = os.path.join(ROOT, 'blog', 'data', 'pages.json')
try:
    PAGES = json.load(open(PJ, encoding='utf-8'))
except (OSError, ValueError):
    PAGES = {}
KID = re.compile(r'menores|escolar|infantil|juegos municipales|alfakids|\bcadete|juvenil|benjam|alev[ií]n|sub-?1\d', re.I)
IMG = {'Atletismo': 'atletismo-1', 'Trail': 'trail-1', 'BTT': 'btt-1', 'Ciclismo': 'ciclismo-1', 'Triatlón': 'triatlon-1', 'CrossFit': 'crossfit-1', 'Hybrid Race': 'hybridrace-1', 'Marcha': 'marcha-1', 'Natación': 'natacion-1'}


def known(v):
    return bool(v) and v != 'Por confirmar'


def richness(r):
    """Cuántos datos propios tiene la prueba. Con menos de 3 no se crea página: sería casi vacía."""
    return sum([bool(re.search(r'\d', r.get('dist') or '')) or r.get('dist') in ('Sprint', 'Olímpico'), bool(r.get('reg_url')), bool(r.get('hora')),
                bool(r.get('cierre') or r.get('reg_open')), r.get('reg_state') in ('abierta', 'cerrada', 'agotada'), known(r.get('org')), len(r.get('ds') or '') > 70])


def plan_races():
    """Decide qué pruebas tienen página. La dirección de una prueba no cambia nunca aunque cambie su nombre."""
    old = {v['id']: k for k, v in PAGES.items() if v.get('id')}
    used = set(PAGES)
    out, grp = [], {}
    for r in sorted(dedupe(EVENTS), key=lambda r: (r['id'] not in old, -richness(r))):
        # la misma prueba partida en una ficha por distancia: una sola página, y las demás se enlazan desde ella
        g = (r['dt'], slugify(r.get('loc')), urllib.parse.urlsplit(r.get('reg_url') or r.get('org_web') or r['id']).netloc or r['id'])
        if g in grp and r['id'] not in old and not re.search(r'sportmaniacs|atletismosalmantino|rockthesport|orycron|dorsal', g[2]):
            continue
        keep = r['id'] in old
        if not r.get('loc') or r.get('fecha_est') or KID.search(r['nm']) or (richness(r) < 3 and not keep):
            continue
        path = old.get(r['id'])
        if not path:
            y = r['dt'][:4]
            sl = slugify(re.sub(r'\b20\d\d\b', '', r['nm']))[:60].strip('-') + '-' + y
            path = f'/carreras/{slugify(r["pv"])}/{sl}/'
            n = 2
            while path in used:
                path = f'/carreras/{slugify(r["pv"])}/{sl}-{n}/'; n += 1
        used.add(path)
        grp[g] = path
        PATHS[r['id']] = path
        out.append((path, r))
    return out


def km(a, b):
    try:
        la, lo, lb, lp = (math.radians(float(x)) for x in (a['lat'], a['lon'], b['lat'], b['lon']))
    except (KeyError, TypeError, ValueError):
        return None
    return 12742 * math.asin(math.sqrt(math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2))


def crumbs(*it):
    return {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + u} for i, (n, u) in enumerate(it)]}


def save(path, content, meta=None, index=True):
    """Escribe solo si cambia, y guarda la fecha real del último cambio para el sitemap."""
    h = hashlib.sha1(content.replace(CSSV, '').encode()).hexdigest()[:12]
    o = PAGES.get(path) or {}
    d = o['d'] if o.get('h') == h else TODAY
    PAGES[path] = dict(meta or {}, h=h, d=d, i=index)
    write(path, content)


def ev_ld(r, path=None):
    tz = 'Atlantic/Canary' if r.get('pv') in ('Las Palmas', 'Santa Cruz de Tenerife') else 'Europe/Lisbon' if r.get('country') == 'PT' else 'Europe/Madrid'
    start = r['dt']
    if re.fullmatch(r'\d\d:\d\d', r.get('hora') or ''):
        start = datetime.datetime.fromisoformat(f'{r["dt"]}T{r["hora"]}').replace(tzinfo=ZoneInfo(tz)).isoformat()
    x = {'@type': 'SportsEvent', 'name': r['nm'], 'startDate': start, 'eventStatus': 'https://schema.org/EventScheduled',
         'eventAttendanceMode': 'https://schema.org/OfflineEventAttendanceMode',
         'location': {'@type': 'Place', 'name': r.get('loc') or r.get('pv'), 'address': {'@type': 'PostalAddress', 'addressLocality': r.get('loc') or '', 'addressRegion': r.get('pv') or '', 'addressCountry': r.get('country') or 'ES'}}}
    if r.get('sp') and r['sp'] != 'Otros':
        x['sport'] = r['sp']
    if known(r.get('org')):
        x['organizer'] = {'@type': 'Organization', 'name': r['org']}
        if (r.get('org_web') or '').startswith('http'):
            x['organizer']['url'] = r['org_web']
    if path:
        x['url'] = SITE + path
    return x


def fit(*opts, n=60):
    return next((o for o in opts if len(o) <= n), opts[-1])


def antes(r):
    """Lo que conviene saber de esta prueba, solo con datos del calendario: qué falta, plazo y qué más hay en la zona."""
    out, sp = [], r['sp'].lower() if r['sp'] not in ('BTT', 'CrossFit', 'Hybrid Race') else r['sp']
    falta = [n for n, v in (('la hora de salida', r.get('hora')), ('la distancia', r.get('dist')), ('quién la organiza', known(r.get('org'))), ('el precio', r.get('pr'))) if not v]
    if falta:
        out.append(f'Aún no tenemos {", ".join(falta[:-1]) + " ni " + falta[-1] if len(falta) > 1 else falta[0]}. Míralo en la web de la prueba antes de apuntarte.')
    d = datetime.date.fromisoformat
    if r.get('cierre') and r['cierre'] <= r['dt']:
        n = (d(r['dt']) - d(r['cierre'])).days
        out.append(f'La inscripción cierra el {fdate(r["cierre"])}, ' + ('el mismo día de la prueba.' if n == 0 else 'el día antes de la prueba.' if n == 1 else f'{n} días antes de la prueba.'))
    elif r.get('reg_state') == 'abierta':
        out.append('No nos consta la fecha de cierre de la inscripción, así que no la dejes para el final.')
    same = [q for q in EVENTS if q['id'] != r['id'] and q['id'] in PATHS and q['sp'] == r['sp'] and q['dt'] != r['dt'] and km(r, q) is not None and slugify(q['nm']) != slugify(r['nm'])]
    pick = sorted((q for q in same if km(r, q) <= 150 and abs((d(q["dt"]) - d(r["dt"])).days) <= 45), key=lambda q: (abs((d(q['dt']) - d(r['dt'])).days), km(r, q)))[:1]
    for q in pick:
        k, dd = round(km(r, q)), (d(q['dt']) - d(r['dt'])).days
        cu = f'{abs(dd)} día{"s" if abs(dd) > 1 else ""} {"después" if dd > 0 else "antes"}'
        out.append(f'Si esta fecha no te viene bien, la prueba de {sp} más próxima en el calendario por la zona es <a href="{PATHS[q["id"]]}">{E(q["nm"])}</a>, {cu}, en {E(q["loc"][:1].upper() + q["loc"][1:])}' + (f', a unos {k} km en línea recta.' if k else '.'))
    pv = [q for q in EVENTS if q['pv'] == r['pv'] and q['id'] != r['id']]
    if pv:
        m = sum(q['sp'] == r['sp'] for q in pv)
        out.append(f'En {E(r["pv"])} hay {len(pv)} prueba{"s" if len(pv) > 1 else ""} más en el calendario' + (f', {m} de {sp}.' if m and r['sp'] != 'Otros' else '.'))
    return '<h2>Antes de apuntarte</h2><ul>' + ''.join(f'<li>{x}</li>' for x in out) + '</ul>' if out else ''


def build_race(path, r):
    y, pv, loc = r['dt'][:4], r['pv'], r['loc']
    nm, pvs = r['nm'], '/carreras/' + slugify(pv) + '/'
    if pvs not in PAGES:
        pvs = '/carreras/'
    full = nm if y in nm else f'{nm} {y}'
    st = r.get('reg_state')
    off = r.get('reg_url') or r.get('url') or r.get('org_web') or ''
    fx = [('Fecha', E(fdate_y(r['dt'])) + f'<small>{E(DIAS[datetime.date.fromisoformat(r["dt"]).weekday()].capitalize())}</small>')]
    if r.get('hora'):
        fx.append(('Hora de salida', E(r['hora'])))
    fx.append(('Lugar', E(loc) + (f'<small>{E(pv)}</small>' if pv != loc else '')))
    if r.get('dist'):
        fx.append(('Distancias' if '·' in r['dist'] else 'Distancia' if re.search(r'\d', r['dist']) else 'Modalidad', E(r['dist'])))
    fx.append(('Deporte', E(r['sp']) + (f'<small>{E(r["fmt"])}</small>' if r.get('fmt') and r['fmt'] != r['sp'] else '')))
    if st in ('abierta', 'cerrada', 'agotada') or r.get('cierre') or r.get('reg_open'):
        a = {'abierta': 'Abierta', 'cerrada': 'Cerrada', 'agotada': 'Agotada'}.get(st) or ('Abre el ' + fdate(r['reg_open']) if r.get('reg_open') and r['reg_open'] > TODAY else 'Cierra el ' + fdate(r['cierre']) if r.get('cierre') and r['cierre'] >= TODAY else 'Consulta la web oficial')
        ex = ' · '.join(x for x in ((('Abrió' if r['reg_open'] <= TODAY else 'Abre') + f' el {fdate(r["reg_open"])}') if r.get('reg_open') and not a.startswith('Abre ') else '', f'Cierra el {fdate(r["cierre"])}' if r.get('cierre') and not a.startswith('Cierra') else '') if x)
        fx.append(('Inscripción', E(a) + (f'<small>{E(ex)}</small>' if ex else '')))
    if known(r.get('org')):
        fx.append(('Organiza', E(r['org'])))
    if r.get('pr'):
        fx.append(('Precio', E(str(r['pr']).replace('.0', '').replace('.', ',')) + ' €'))
    bits = [f'{E(nm)} se celebra el {E(fdate(r["dt"], True))} de {y} en {E(loc)}' + (f' ({E(pv)})' if pv != loc else '') + (f', con salida a las {E(r["hora"])}' if r.get('hora') else '') + '.']
    if r.get('dist') and re.search(r'\d', r['dist']):
        bits.append(('Hay que elegir entre ' + E(r['dist'].replace(' · ', ', ')) if '·' in r['dist'] else 'El recorrido es de ' + E(r['dist'][:1].lower() + r['dist'][1:]) if r['dist'].startswith('Entre') is False else 'El recorrido tiene entre ' + E(r['dist'][6:])) + '.')
    if st == 'abierta':
        bits.append('La inscripción está abierta' + (f' hasta el {E(fdate(r["cierre"]))}' if r.get('cierre') and r['cierre'] >= TODAY else '') + '.')
    elif st == 'agotada':
        bits.append('Las plazas están agotadas.')
    elif st == 'cerrada':
        bits.append('La inscripción está cerrada.')
    ds = (r.get('ds') or '').strip()
    near = []
    for q in EVENTS:
        twin = q['dt'] == r['dt'] and q.get('loc') == r['loc']
        if q['id'] == r['id'] or (q['id'] not in PATHS and not twin) or abs((datetime.date.fromisoformat(q['dt']) - datetime.date.fromisoformat(r['dt'])).days) > 60:
            continue
        d = km(r, q)
        if d is not None and d <= 80:
            near.append((d, q))
    near = [q for d, q in sorted(near, key=lambda x: (x[1]['sp'] != r['sp'], x[0]))[:6]]
    near.sort(key=lambda q: q['dt'])
    sps = SPORTS.get(r['sp'])
    body = (f'<nav class="meta" aria-label="Ruta"><a href="/carreras/">Carreras</a> › {f'<a href="{pvs}">{E(pv)}</a> › ' if pvs != '/carreras/' else ''}<span>{E(nm)}</span></nav>'
            f'<h1>{E(full)}</h1><p class="lead">{" ".join(bits)}</p>'
            f'<div class="ac">' + (f'<a class="btn" href="{E(off)}" rel="noopener" target="_blank">{"Ir a la inscripción" if r.get("reg_url") else "Ver la web de la prueba"}</a>' if off.startswith('http') else '') +
            f'<a class="btn gh" href="/#c={E(urllib.parse.quote(r["id"]))}">Abrir en Vybra</a></div>'
            f'<dl class="fx">{"".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in fx)}</dl>'
            + (f'<h2>Sobre la prueba</h2>' + ''.join(f'<p>{E(x)}</p>' for x in re.split(r'\n+', ds) if x.strip()) if len(ds) > 70 else '') +
            antes(r) +
            f'<h2>Cómo llegar y dónde dormir</h2><p>La prueba es en {E(loc)}. Si vienes de lejos, busca alojamiento para la noche del {E(fdate((datetime.date.fromisoformat(r["dt"]) - datetime.timedelta(days=1)).isoformat()))}. En Vybra también puedes ver quién comparte coche.</p>'
            f'<ul class="lks"><li><a href="https://www.google.com/maps/dir/?api=1&amp;destination={E(urllib.parse.quote(loc + ", " + pv))}" rel="noopener" target="_blank">Ruta en Google Maps</a></li><li><a href="{E(booking(loc + ", " + ("Portugal" if r.get("country") == "PT" else "Andorra" if r.get("country") == "AD" else "España"), r["dt"], "pag-" + r["id"][:24]))}" rel="sponsored noopener" target="_blank">Alojamientos en {E(loc)}</a></li></ul>'
            + (f'<h2>Otras carreras cerca de {E(loc)}</h2>{events_table(near, "cerca")}' if near else '') +
            f'<ul class="lks"><li><a href="{pvs}">Carreras en {E(pv) if pvs != "/carreras/" else "España"}</a></li>' + (f'<li><a href="/carreras/{sps[0]}/">{E(sps[1])} en España</a></li>' if sps else '') + '</ul>'
            '<p class="note">La fecha, el horario y las plazas los fija la organización: confírmalos en su web antes de inscribirte. ¿Hay algo mal? <a href="/#p=organizadores">Avísanos y lo corregimos</a>.</p>')
    has = ['fecha'] + (['distancias'] if re.search(r'\d', r.get('dist') or '') else []) + (['inscripción'] if r.get('reg_url') or st else ['lugar'])
    suf = ', '.join(has[:-1]) + (' e ' if has[-1].startswith('i') else ' y ') + has[-1]
    title = fit(f'{full}: {suf} · Vybra', f'{full}: {suf}', f'{full} · Vybra', full, full[:58].rsplit(' ', 1)[0] + '…')
    desc = f'{fdate(r["dt"]).capitalize()} de {y} en {loc}' + (f' ({pv})' if pv != loc else '') + '.' + (f' {r["dist"]}.' if r.get('dist') else '') + (' Inscripción abierta.' if st == 'abierta' else '')
    for more in (' Consulta la hora, el recorrido y cómo inscribirte.' if r.get('hora') else ' Datos de la prueba y enlace a la inscripción.' if r.get('reg_url') else ' Datos de la prueba y enlace a su web.', ' Cómo llegar, dónde dormir y otras carreras cerca.'):
        if len(desc + more) <= 155:
            desc += more
    img = IMG.get(r['sp'])
    img = f'{SITE}/img/dep/{img}.jpg' if img and os.path.isfile(os.path.join(ROOT, 'img', 'dep', img + '.jpg')) else None
    ld = [dict({'@context': 'https://schema.org'}, **ev_ld(r, path), description=desc), crumbs(*([('Carreras', '/carreras/')] + ([(pv, pvs)] if pvs != '/carreras/' else []) + [(nm, path)]))]
    save(path, page(title, desc, path, body, ld=ld, img=img), {'id': r['id'], 'nm': nm, 'dt': r['dt'], 'pv': pv, 'loc': loc})


def retire(live):
    """Pruebas ya celebradas o retiradas: la dirección sigue respondiendo un tiempo, fuera de Google, y después se borra."""
    lim = (datetime.date.fromisoformat(TODAY) - datetime.timedelta(days=120)).isoformat()
    for path, v in list(PAGES.items()):
        if not v.get('id') or path in live:
            continue
        if v['dt'] < lim or (v.get('x') or TODAY) < lim:
            shutil.rmtree(os.path.join(ROOT, path.strip('/')), ignore_errors=True)
            del PAGES[path]
            continue
        past = v['dt'] < TODAY
        pvs = '/carreras/' + slugify(v['pv']) + '/'
        t = f'{v["nm"]}: edición celebrada' if past else f'{v["nm"]}: ya no está en el calendario'
        body = (f'<h1>{E(v["nm"])}</h1><p class="lead">' + (f'Esta edición se celebró el {E(fdate_y(v["dt"]))} en {E(v["loc"])}. Cuando haya fecha para la próxima, la publicaremos en el calendario.' if past else 'Hemos retirado esta prueba del calendario. Consulta la web de la organización.') +
                f'</p><div class="ac"><a class="btn" href="{pvs if pvs in live else "/carreras/"}">Próximas carreras en {E(v["pv"]) if pvs in live else "España"}</a></div>')
        save(path, page(t, t + '.', path, body, robots='noindex,follow'), {k: v[k] for k in ('id', 'nm', 'dt', 'pv', 'loc')} | {'x': v.get('x') or TODAY}, index=False)


SPORTS = {'Atletismo': ('atletismo', 'Carreras populares y atletismo'), 'Trail': ('trail', 'Trail y carreras de montaña'), 'BTT': ('btt', 'Pruebas de BTT'),
          'Ciclismo': ('ciclismo', 'Marchas y pruebas de ciclismo'), 'Triatlón': ('triatlon', 'Triatlones y duatlones'), 'Hybrid Race': ('hybrid-race', 'HYROX, DEKA y carreras híbridas'), 'CrossFit': ('crossfit', 'Competiciones de CrossFit')}


def by_month(rows, lbl, cap):
    h, n, cur = [], 0, None
    for r in rows:
        if n >= cap:
            break
        m = r['dt'][:7]
        if m != cur:
            cur = m
            left = cap - n
            g = [x for x in rows if x['dt'][:7] == m][:left]
            h.append(f'<h2 id="{MESES[int(m[5:]) - 1]}-{m[:4]}">{MESES[int(m[5:]) - 1].capitalize()} de {m[:4]}</h2>' + events_table(g, lbl))
            n += len(g)
    if len(rows) > n:
        h.append(f'<p>Hay {len(rows) - n} pruebas más en estas fechas y las siguientes. <a href="/">Míralas en el mapa de Vybra</a>.</p>')
    return ''.join(h)


def chips(L):
    return '<ul class="lks">' + ''.join(f'<li><a href="{u}">{E(n)} <small>{c}</small></a></li>' for n, u, c in L) + '</ul>'


def build_places():
    """Provincias, comunidades y deportes con al menos 5 pruebas (3 en Andalucía, que ya existían)."""
    rows = dedupe(EVENTS)
    es = [r for r in rows if (r.get('country') or 'ES') == 'ES']
    G = {}
    for r in es:
        G.setdefault(('pv', r['pv']), []).append(r)
        if r.get('region'):
            G.setdefault(('region', r['region']), []).append(r)
        if r['sp'] in SPORTS:
            G.setdefault(('sp', r['sp']), []).append(r)
    ok = {}
    for (k, n), L in G.items():
        if k == 'region' and ('pv', n) in G:
            continue  # comunidades de una sola provincia: una única página
        if len(L) >= (3 if n in AND_PV + ['Andalucía'] else 5):
            ok[(k, n)] = '/carreras/' + (SPORTS[n][0] if k == 'sp' else slugify(n)) + '/'
    reg = {r['pv']: r.get('region') for r in es}
    made = set()

    def lst(k, f=lambda n: True):
        return sorted(((SPORTS[n][1] if k == 'sp' else n, u, len(G[(k, n)])) for (kk, n), u in ok.items() if kk == k and f(n)), key=lambda x: slugify(x[0]))
    yr = lambda L: max({r['dt'][:4] for r in L}, key=lambda y: sum(r['dt'][:4] == y for r in L))  # el año con más pruebas
    for (k, n), path in ok.items():
        L = G[(k, n)]
        nx = L[0]
        ab = sum(r.get('reg_state') == 'abierta' for r in L)
        cnt = {}
        for r in L:
            cnt[r['sp']] = cnt.get(r['sp'], 0) + 1
        top = sorted(cnt.items(), key=lambda x: -x[1])
        lead = f'{len(L)} pruebas por delante' + (f', {ab} con la inscripción abierta' if ab else '') + f'. La próxima es <strong>{E(nx["nm"])}</strong>, el {E(fdate(nx["dt"]))} en {E(nx.get("loc") or nx["pv"])}.'
        if k == 'sp':
            h1 = f'{SPORTS[n][1]} en España {yr(L)}'
            pc = {}
            for r in L:
                pc[r['pv']] = pc.get(r['pv'], 0) + 1
            tp = sorted(pc.items(), key=lambda x: -x[1])[:3]
            lead += f' Donde más hay: {E(", ".join(f"{a} ({b})" for a, b in tp))}.'
            links = f'<h2>Por provincia</h2>{chips([x for x in lst("pv") if x[0] in pc])}'
            title = fit(f'{SPORTS[n][1]} en España {yr(L)}: calendario · Vybra', f'{SPORTS[n][1]} en España {yr(L)} · Vybra', f'{SPORTS[n][1]} {yr(L)}')
        else:
            h1 = f'Carreras en {n} {yr(L)}'
            lead += ' Por deporte: ' + E(', '.join(f'{b} de {a.lower() if a not in ("BTT", "CrossFit", "Hybrid Race") else a}' for a, b in top if a != 'Otros')) + '.'
            sib = lst('pv', lambda x: reg.get(x) == (n if k == 'region' else reg.get(n)) and x != n)
            up = ('region', reg.get(n))
            links = (f'<h2>{"Provincias de " + E(n) if k == "region" else "Cerca de " + E(n)}</h2>{chips(([(up[1], ok[up], len(G[up]))] if k == "pv" and up in ok else []) + sib)}' if sib or (k == 'pv' and up in ok) else '')
            links += f'<h2>Por deporte</h2>{chips([x for x in lst("sp") if any(SPORTS[a][1] == x[0] for a in cnt if a in SPORTS)])}'
            title = fit(f'Carreras en {n} {yr(L)}: calendario y fechas · Vybra', f'Carreras en {n} {yr(L)}: calendario', f'Carreras en {n} {yr(L)}')
        desc = f'{len(L)} pruebas con fecha, lugar y enlace oficial' + (f', {ab} con inscripción abierta' if ab else '') + f'. Próxima: {nx["nm"]} ({fdate(nx["dt"])}).'
        if len(desc) > 155:
            desc = f'{len(L)} pruebas con fecha, lugar, distancias y enlace oficial' + (f', {ab} con inscripción abierta.' if ab else '. Calendario actualizado cada día.')
        body = (f'<nav class="meta" aria-label="Ruta"><a href="/carreras/">Carreras</a> › <span>{E(SPORTS[n][1] if k == "sp" else n)}</span></nav><h1>{E(h1)}</h1><p class="lead">{lead}</p>'
                f'{by_month(L, "carreras-" + path.split("/")[2], 80)}{links}'
                '<aside class="cta"><div><b>Que no se te pase el cierre</b><span>Guarda tus carreras en Vybra y mira cuánto queda para inscribirte.</span></div><a class="btn" href="/">Abrir Vybra</a></aside>'
                f'<p class="note">Las fechas, los horarios y las plazas los fija cada organización: confírmalos en su web. {AFFTXT}</p>')
        ld = [{'@context': 'https://schema.org', '@type': 'ItemList', 'name': h1, 'numberOfItems': len(L), 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'name': r['nm'], 'url': SITE + PATHS[r['id']]} for i, r in enumerate([x for x in L if x['id'] in PATHS][:50])]},
            crumbs(('Carreras', '/carreras/'), (SPORTS[n][1] if k == 'sp' else n, path))]
        if not ld[0]['itemListElement']:
            ld = ld[1:]
        save(path, page(title, desc, path, body, ld=ld, wide=True))
        made.add(path)
    nr = lst('region')
    # pruebas con página cuya provincia o país no tiene listado propio: sin esto casi nadie llega a ellas
    resto = [r for r in rows if r['id'] in PATHS and (('pv', r['pv']) not in ok or (r.get('country') or 'ES') != 'ES')]
    body = (f'<h1>Carreras en España {yr(es)}</h1><p class="lead">{len(es)} carreras y pruebas deportivas con fecha y lugar. Elige tu provincia o tu deporte, o <a href="/">búscalas en el mapa</a>.</p>'
            f'<h2>Por deporte</h2>{chips(lst("sp"))}<h2>Por comunidad</h2>{chips(nr)}<h2>Por provincia</h2>{chips(lst("pv"))}<h2>Las próximas</h2>{events_table([r for r in es if r["id"] in PATHS][:20], "carreras")}'
            + (f'<h2>También en otras provincias, Portugal y Andorra</h2>{events_table(resto[:40], "carreras")}' if resto else ''))
    save('/carreras/', page(f'Carreras en España {yr(es)}: por provincia y deporte · Vybra', f'{len(es)} carreras populares, trail, ciclismo, BTT y triatlón en España, ordenadas por provincia y deporte, con fecha y enlace oficial.', '/carreras/', body,
                             ld=[crumbs(('Vybra', '/'), ('Carreras', '/carreras/'))], wide=True))
    made.add('/carreras/')
    return made


# ---------- resumen para asistentes de IA (llms.txt); el artículo está en blog/posts ----------
SOBRE = 'Vybra es un calendario online de carreras y pruebas deportivas de España, Portugal y Andorra: carreras populares, trail, BTT, ciclismo, triatlón, HYROX y CrossFit, con mapa, fechas de inscripción y enlace a la web oficial.'


def planes():
    """Precios leídos de index.html, para que esta página nunca se quede atrás."""
    t = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    eur = lambda n: f'{float(n):.2f}'.replace('.', ',') + ' €'
    out = {}
    for k in ('plus', 'podio', 'amigos'):
        m = re.search(r"\{k:'" + k + r"',n:'([^']+)',price:([\d.]+),(?:[^{}]*?)yr:([\d.]+)", t)
        out[k] = (m[1], eur(m[2]), eur(m[3]))
    return out


def faq_vybra():
    p = planes()
    n = sum(r.get('country', 'ES') == 'ES' for r in EVENTS)
    return [
        ('¿Qué es Vybra?', SOBRE),
        ('¿Cuánto cuesta usar Vybra?', f'Buscar carreras y ver sus fechas es gratis. Hay planes de pago opcionales: {p["plus"][0]}, {p["plus"][1]} al mes; {p["podio"][0]}, {p["podio"][1]} al mes; y {p["amigos"][0]}, {p["amigos"][1]} al mes para dos personas.'),
        ('¿Me puedo inscribir en una carrera desde Vybra?', 'Vybra te lleva a la web oficial de cada prueba, y allí te inscribes. No cobra comisión por la inscripción.'),
        ('¿Qué carreras aparecen?', f'Ahora mismo hay {n} pruebas próximas en España, ordenadas por provincia, deporte y fecha. También hay pruebas de Portugal y Andorra.'),
        ('¿Cómo sé si la inscripción está abierta?', 'Cada prueba indica si la inscripción está abierta, cuándo cierra o si se han agotado las plazas, cuando la organización lo publica. El calendario se revisa cada día.'),
        ('¿Cómo aviso de un error o añado una carrera?', 'Escribe a vybraes@gmail.com con el nombre de la prueba y su web oficial.'),
    ]


def build_llms(posts):
    secc = [('/blog/que-es-vybra/', 'Qué es Vybra, precios y equipo'), ('/carreras/', 'Todas las carreras por provincia y deporte')]
    secc += [('/carreras/' + SPORTS[k][0] + '/', SPORTS[k][1]) for k in SPORTS if '/carreras/' + SPORTS[k][0] + '/' in PAGES]
    secc += [(p, 'Carreras en ' + n) for n, p in ((n, '/carreras/' + slugify(n) + '/') for n in ['Andalucía'] + AND_PV) if p in PAGES]
    txt = f'# Vybra\n\n> {SOBRE}\n\n- Web: {SITE}/\n- Email: vybraes@gmail.com\n- Instagram: https://www.instagram.com/vybra_es/\n- Premio: ganadora de la XII Gala LabProCom, Universidad de Sevilla, diciembre de 2026\n- El calendario se actualiza cada día. Las fechas las fija cada organización.\n\n## Preguntas frecuentes\n\n'
    txt += ''.join(f'### {a}\n{b}\n\n' for a, b in faq_vybra())
    txt += '## Secciones\n\n' + ''.join(f'- [{n}]({SITE}{u})\n' for u, n in secc) + '\n## Guías recientes\n\n' + ''.join(f'- [{p["title"]}]({SITE}/blog/{p["slug"]}/): {p["description"]}\n' for p in posts[:15])
    open(os.path.join(ROOT, 'llms.txt'), 'w', encoding='utf-8').write(txt)


def build_feeds(posts, places):
    urls = [('/', TODAY, 'daily'), ('/blog/', posts[0]['date'] if posts else TODAY, 'daily')]
    urls += [(f'/blog/{p["slug"]}/', p.get('updated') or p['date'], 'monthly') for p in posts]
    urls += [(p, v['d'], 'weekly' if v.get('id') else 'daily') for p, v in sorted(PAGES.items()) if v.get('i')]
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(
        f'<url><loc>{SITE}{u}</loc><lastmod>{d}</lastmod><changefreq>{c}</changefreq></url>\n' for u, d, c in urls) + '</urlset>\n'
    open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(sm)
    open(os.path.join(ROOT, 'robots.txt'), 'w', encoding='utf-8').write(
        'User-agent: *\nAllow: /\nDisallow: /preview/\n\nSitemap: https://vybra.eu/sitemap.xml\n')
    items = ''.join(
        f'<item><title>{E(p["title"])}</title><link>{SITE}/blog/{p["slug"]}/</link><guid>{SITE}/blog/{p["slug"]}/</guid>'
        f'<pubDate>{datetime.datetime.fromisoformat(p["date"]).strftime("%a, %d %b %Y 08:00:00 +0000")}</pubDate><category>{typ(p)}</category><enclosure url="{SITE}{p["im"]}" type="image/jpeg" length="0"/><description>{E(p["description"])}</description></item>' for p in posts[:30])
    open(os.path.join(ROOT, 'rss.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Blog de Vybra</title><link>https://vybra.eu/blog/</link>'
        '<description>Calendarios de carreras, guías y consejos de Vybra.</description><language>es</language>' + items + '</channel></rss>\n')


if __name__ == '__main__':
    write('/carreras/seo.css', CSS)
    races = plan_races()
    posts = build_posts()
    live = build_places()
    # las provincias sin página propia enlazan al índice general
    for path, r in races:
        build_race(path, r)
    retire(live | {p for p, _ in races})
    for path in [p for p, v in PAGES.items() if not v.get('id') and p not in live]:  # provincia o deporte que se queda sin pruebas
        shutil.rmtree(os.path.join(ROOT, path.strip('/'), ''), ignore_errors=True) if not any(q.startswith(path) and q != path for q in PAGES) else None
        f = os.path.join(ROOT, path.strip('/'), 'index.html')
        if os.path.isfile(f):
            os.remove(f)
        del PAGES[path]
    json.dump(dict(sorted(PAGES.items())), open(PJ, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    json.dump(PATHS, open(os.path.join(ROOT, 'carreras', 'paginas.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    build_feeds(posts, None)
    try:
        build_llms(posts)
    except Exception as e:  # nunca debe parar la reconstrucción diaria
        print('llms.txt no se ha actualizado:', e)
    print(f'{len(posts)} artículos · {len(live)} listados · {len(races)} páginas de prueba · {len(EVENTS)} pruebas en el calendario · fecha {TODAY}')
