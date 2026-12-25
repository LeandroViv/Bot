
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
            time.sleep(4)
    return None
def dm(a, b):
    dy = (a["lat"]-b["lat"]) * 111320
    dx = (a["lon"]-b["lon"]) * 111320 * math.cos(a["lat"]*0.0174533)
    return math.hypot(dx, dy)

r = post('[out:json][timeout:40];rel(id:3442214);out geom;')
rel = (r or {}).get("elements", [{}])[0]
m = rel.get("members") or []
# 1) armar la polilinea SOLO con los ways (role ""), en orden
pts = []
for x in m:
    if x.get("type") != "way": continue
    g = x.get("geometry") or []
    if not g: continue
    for p in g:
        q = {"lat": p["lat"], "lon": p["lon"]}
        if not pts or dm(pts[-1], q) > 0.5:
            pts.append(q)
print("puntos de la polilinea:", len(pts))
# 2) paradas en orden
paradas = [x for x in m if x.get("type")=="node" and x.get("lat")
           and x.get("role") in ("stop","stop_entry_only")]
print("paradas:", len(paradas))
# 3) indice del punto de la polilinea mas cercano a cada parada
def idx_mas_cerca(p):
    return min(range(len(pts)), key=lambda i: dm(p, pts[i]))
io = idx_mas_cerca(paradas[9]); idd = idx_mas_cerca(paradas[30])
print("sube: parada 9 -> punto", io, "| baja: parada 30 -> punto", idd)
print("orden:", "OK" if io < idd else "INVERTIDO")
trozo = pts[io:idd+1]
print("puntos del recorrido:", len(trozo))
# 3) largo del recorrido
km = sum(dm(trozo[i], trozo[i+1]) for i in range(len(trozo)-1)) / 1000
print("largo:", round(km, 2), "km")
print("primero:", trozo[0], "\nultimo :", trozo[-1])
json.dump(trozo, open('/tmp/trozo.json','w'))
