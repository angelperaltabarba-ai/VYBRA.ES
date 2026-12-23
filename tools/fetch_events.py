#!/usr/bin/env python3
"""Descarga las pruebas próximas de Supabase a blog/data/events.json (clave pública de lectura, la misma que usa la web).
Uso: python3 tools/fetch_events.py"""
import json, os, urllib.request, datetime
SB = 'https://fgrcdgzqxxmlouicwfow.supabase.co'
KEY = 'sb_publishable_9WUA5u-ajXAr4MyBj3Qtng_oo4CisGm'
FIELDS = 'id,nm,sp,fed,pv,loc,dt,org,dist,hora,cierre,reg_state,reg_open,reg_url,url,ex,verified,verified_on,checked,region,country,closed,fecha_est,ds,fmt,pr,lat,lon,org_web'
today = datetime.date.today().isoformat()
q = f"{SB}/rest/v1/events?select={FIELDS}&dt=gte.{today}&order=dt.asc,id.asc&limit=1000"
rows = []
while True:  # Supabase devuelve como mucho 1.000 filas por respuesta
    r = urllib.request.Request(f"{q}&offset={len(rows)}", headers={'apikey': KEY, 'Authorization': 'Bearer ' + KEY})
    part = json.load(urllib.request.urlopen(r, timeout=60))
    rows += part
    if len(part) < 1000: break
rows = [x for x in rows if not x.get('closed')]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'blog', 'data', 'events.json')
json.dump(rows, open(out, 'w'), ensure_ascii=False, indent=0)
print(len(rows), 'pruebas guardadas')
