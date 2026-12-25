#!/usr/bin/env python3
"""Builds index.html from src/index.html, the word lists in palabras/*.json and the QR library.

Merges the categories, drops duplicate words (ignoring case and accents) and hints that
give the word away, and prints a report. Run: python3 build.py
"""
import glob
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).parent
ORDER = ["comida", "animales", "casa", "lugares", "oficios", "deportes", "personajes", "mexico",
         "fiestas", "ropa", "naturaleza", "transporte", "musica", "tecnologia", "juguetes",
         "escuela", "cuerpo", "paises"]


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ ]+", " ", s).strip()


def clean(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def gives_away(word, hint):
    w, h = norm(word), norm(hint)
    if not h or w == h:
        return True
    # Any word of 4+ letters from the secret word (or its first 5 letters) showing up in the hint
    for part in w.split():
        if len(part) >= 4 and (part in h or (len(part) >= 6 and part[:5] in h)):
            return True
    return False


cats = {}
for f in sorted(glob.glob(str(ROOT / "palabras" / "*.json"))):
    for cid, c in json.load(open(f, encoding="utf-8")).items():
        cats.setdefault(cid, {"id": cid, "nombre": c["nombre"], "emoji": c["emoji"], "palabras": []})
        cats[cid]["palabras"] += c["palabras"]

seen, dropped = {}, []
out = []
for cid in ORDER + sorted(set(cats) - set(ORDER)):
    if cid not in cats:
        continue
    c = cats[cid]
    words = []
    for pair in c["palabras"]:
        if not isinstance(pair, list) or len(pair) != 2:
            dropped.append((cid, repr(pair), "malformed"))
            continue
        w, h = clean(pair[0]), clean(pair[1])
        key = norm(w)
        if not w or not h:
            dropped.append((cid, w, "empty"))
        elif key in seen:
            dropped.append((cid, w, f"duplicate of {seen[key]}"))
        elif gives_away(w, h):
            dropped.append((cid, f"{w} / {h}", "hint gives it away"))
        else:
            seen[key] = cid
            words.append([w[0].upper() + w[1:], h[0].upper() + h[1:]])
    out.append({"id": cid, "nombre": c["nombre"], "emoji": c["emoji"], "palabras": words})

data = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
build = hashlib.sha1(data.encode()).hexdigest()[:8]
total = sum(len(c["palabras"]) for c in out)

html = (ROOT / "src" / "index.html").read_text(encoding="utf-8")
qr = (ROOT / "vendor" / "qrcode.js").read_text(encoding="utf-8")
html = html.replace("/*QRCODE*/", qr).replace("/*WORDS*/", data).replace("/*BUILD*/", build)
(ROOT / "index.html").write_text(html, encoding="utf-8")

(ROOT / "sw.js").write_text(f"""// Written by build.py. Network first, cache as fallback, so the game also works offline.
const C = 'impostor-{build}';
const FILES = ['./', './index.html', './manifest.webmanifest', './icon.svg', './icon-192.png'];
self.addEventListener('install', e => {{ self.skipWaiting(); e.waitUntil(caches.open(C).then(c => c.addAll(FILES))); }});
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {{
  if (e.request.method !== 'GET' || !e.request.url.startsWith(self.location.origin)) return;
  e.respondWith(fetch(e.request).then(r => {{ const copy = r.clone(); caches.open(C).then(c => c.put(e.request, copy)); return r; }})
    .catch(() => caches.match(e.request, {{ignoreSearch: true}}).then(r => r || caches.match('./'))));
}});
""", encoding="utf-8")

(ROOT / "manifest.webmanifest").write_text(json.dumps({
    "name": "Impostor", "short_name": "Impostor", "lang": "es-MX",
    "description": "El juego del impostor para jugar en familia",
    "start_url": "./", "scope": "./", "display": "standalone",
    "background_color": "#160f2e", "theme_color": "#160f2e",
    "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "icon.svg", "sizes": "any", "type": "image/svg+xml"}],
}, ensure_ascii=False, indent=2), encoding="utf-8")

for c in out:
    print(f"{c['emoji']} {c['nombre']}: {len(c['palabras'])}")
print(f"TOTAL {total} words, {len(out)} categories, build {build}, {len(html) // 1024} KB")
if dropped:
    print(f"\nDropped {len(dropped)}:")
    for d in dropped:
        print("  ", *d)
