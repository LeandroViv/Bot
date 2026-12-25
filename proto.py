
import json, math, urllib.parse, urllib.request

MIRROR = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"

def post(q, timeout=60):
    d = urllib.parse.urlencode({"data": q}).encode()
    r = urllib.request.Request(MIRROR, data=d,
        headers={"User-Agent": "vera-mapa/1.0",
                 "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace") or "{}")

def dist_m(a, b):
    dy = (a["lat"]-b["lat"]) * 111320
    dx = (a["lon"]-b["lon"]) * 111320 * math.cos(a["lat"]*0.0174533)
    return math.hypot(dx, dy)

o = {"lat": -34.6037, "lon": -58.3816}   # Obelisco
d = {"lat": -34.5592, "lon": -58.4156}   # Aeroparque

# 1) relaciones de la linea 45 en CABA
q1 = '[out:json][timeout:30];rel[route=bus][ref=45](-34.75,-58.55,-34.45,-58.25);out ids;'
r1 = post(q1)
ids = [e["id"] for e in r1.get("elements") or []]
print("relaciones 45:", ids)

# 2) geometria de cada una
q2 = '[out:json][timeout:40];rel(id:%s);out geom;' % ",".join(str(i) for i in ids)
r2 = post(q2, timeout=90)
print("relaciones con geom:", len(r2.get("elements") or []))

for rel in r2.get("elements") or []:
    m = rel.get("members") or []
    paradas = [x for x in m if x.get("type") == "node" and x.get("lat")
               and x.get("role") in ("stop", "stop_entry_only")]
    if not paradas:
        continue
    # la parada de la linea mas cercana al origen / destino
    io = min(range(len(paradas)), key=lambda i: dist_m(o, paradas[i]))
    idd = min(range(len(paradas)), key=lambda i: dist_m(d, paradas[i]))
    print("rel", rel["id"], (rel.get("tags") or {}).get("name", "")[:44])
    print("   paradas:", len(paradas),
          "| sube idx", io, "a", round(dist_m(o, paradas[io])), "m",
          "| baja idx", idd, "a", round(dist_m(d, paradas[idd])), "m",
          "| sentido OK:", io < idd)
