#!/usr/bin/env python3
"""Pone tu ID de afiliado de Booking (aid) en index.html (el blog lo lee de ahí al reconstruirse).
Uso: python3 tools/set_booking_aid.py 1234567
"""
import re, sys, pathlib
if len(sys.argv) != 2 or not re.fullmatch(r"\d{4,10}", sys.argv[1]):
    sys.exit("Uso: python3 tools/set_booking_aid.py TU_AID  (solo números)")
aid = sys.argv[1]
root = pathlib.Path(__file__).resolve().parent.parent
for rel, pat in (("index.html", r"const BKAID='[^']*';"),):
    p = root / rel
    if not p.exists():
        continue
    t = p.read_text(encoding="utf-8")
    new = ("const BKAID='%s';" if rel.endswith("html") else "const BKAID = '%s';") % aid
    t2, n = re.subn(pat, new, t, count=1)
    print(rel, "OK" if n else "sin BKAID (nada que cambiar)")
    p.write_text(t2, encoding="utf-8")
