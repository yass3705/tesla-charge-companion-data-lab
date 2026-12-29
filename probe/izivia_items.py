"""Read-only: which public path of the IZIVIA map lists the charging stations of a place."""
import re, sys, time, urllib.request
A = {"User-Agent": "Mozilla/5.0 (compatible; open-data-reader/1.0)"}
def get(u):
    time.sleep(1)
    with urllib.request.urlopen(urllib.request.Request(u, headers=A), timeout=40) as r: return r.read().decode("utf-8", "replace")
B = "https://fronts-map.izivia.com/"
page = get(B); print("page", len(page)); todo = re.findall(r'(?:src|href)="([^"]+\.js)"', page); seen = set(); hits = set()
import urllib.parse
todo = [urllib.parse.urljoin(B, u) for u in todo]
while todo and len(seen) < 25:
    u = todo.pop(0)
    if u in seen or not u.startswith(B): continue
    seen.add(u); s = get(u); print(u, len(s))
    for m in re.finditer(r"charging-(?:locations|stations|connectors|points)|pricing-info|chargingStationNames|firstStationEmipId", s): hits.add(s[max(0, m.start() - 150):m.end() + 250])
    todo += [urllib.parse.urljoin(u, x) for x in re.findall(r'["\'](\.?/?[\w./-]+\.js)["\']', s) if "locale" not in x][:25]
for h in sorted(hits)[:70]: print("HIT", h.replace("\n", " "))
