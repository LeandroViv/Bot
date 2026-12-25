
import json, math, urllib.parse, urllib.request, time
MIRROR = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
def post(q, timeout=90, intentos=3):
    for i in range(intentos):
        try:
            d = urllib.parse.urlencode({"data": q}).encode()
            r = urllib.request.Request(MIRROR, data=d,
                headers={"User-Agent": "vera-mapa/1.0",
                         "Content-Type": "application/x-www-form-urlencoded"})
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace") or "{}")
        except Exception as e:
            print("   reintento", i+1, repr(e)[:60])
            time.sleep(4)
    return None
def dist_m(a, b):
    dy = (a["lat"]-b["lat"]) * 111320
    dx = (a["lon"]-b["lon"]) * 111320 * math.cos(a["lat"]*0.0174533)
    return math.hypot(dx, dy)
o = {"lat": -34.6037, "lon": -58.3816}
d = {"lat": -34.5592, "lon": -58.4156}
r2 = post('[out:json][timeout:40];rel(id:3435704,3442214);out geom;')
for rel in (r2 or {}).get("elements") or []:
    m = rel.get("members") or []
    paradas = [x for x in m if x.get("type") == "node" and x.get("lat")
               and x.get("role") in ("stop", "stop_entry_only")]
    if not paradas: continue
    io = min(range(len(paradas)), key=lambda i: dist_m(o, paradas[i]))
    idd = min(range(len(paradas)), key=lambda i: dist_m(d, paradas[i]))
    nombre = ((rel.get("tags") or {}).get("name") or "")[:46]
    print("rel", rel["id"], nombre)
    print("   paradas:", len(paradas),
          "| sube:", round(dist_m(o, paradas[io])), "m (idx", io, ")",
          "| baja:", round(dist_m(d, paradas[idd])), "m (idx", idd, ")",
          "| sentido:", "OK" if io < idd else "INVERTIDO")
