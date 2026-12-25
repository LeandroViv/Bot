
import json, collections, datetime as dt, urllib.request, sys

URL = "https://work-1-aswrhciktrzuaris.prod-runtime.all-hands.dev/api/eventos"
APLICAR = "--aplicar" in sys.argv

def get():
    return json.load(urllib.request.urlopen(URL, timeout=30))

def post(d):
    r = urllib.request.Request(URL, data=json.dumps(d).encode(),
        headers={"Content-Type":"application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r, timeout=30))

def delete(i):
    r = urllib.request.Request(URL, data=json.dumps({"id":i}).encode(),
        headers={"Content-Type":"application/json"}, method="DELETE")
    return json.load(urllib.request.urlopen(r, timeout=30))

d = get()
lec = sorted([e for e in d if e["titulo"].startswith("Leer:")],
             key=lambda x:(x["fecha"], x["hora"]))
B = (dt.date(2026,12,12), dt.date(2027,1,7))

# bloques de lectura por unidad, para saber que repasar
def unidad(t):
    for k,u in (("A-Grube","U1"),("Quijano","U1"),("Vega","U1"),("Verdesio","U1"),
                ("Blanton","U1"),("Crumley","U1"),("D'Altroy","U1"),("Earle","U1"),
                ("Godelier","U1"),("Sahlins","U1"),("Tantale","U1"),("Wolf","U1"),
                ("López Austin","U2"),("Rojas Rabiela","U2"),("Manzanilla","U2"),
                ("Martin","U2"),("Rovira","U2"),("Stuart","U2"),("Florescano","U2"),
                ("Castañeda","U2"),("Navarrete","U2"),("Alcántara","U2"),
                ("Brumfield","U2"),("García Chávez","U2"),("Lockhart","U2"),
                ("Matos","U2"),("Rounds","U2"),("Castillo","U2"),("De Rojas","U2"),
                ("Escalante","U2"),("Smith","U2"),("Berdan","U2"),("Bueno","U2"),
                ("Hassig","U2"),("Rojas (1988)","U2"),("Santamarina","U2"),
                ("Villegas","U2"),("Wiesheu","U2"),
                ("Dollfus","U3"),("Battcock","U3"),("Stanish","U3"),("Gil García","U3"),
                ("Rick","U3"),("Shady","U3"),("Viau","U3"),("Janusek","U3"),
                ("Kolata","U3"),("Van Buren","U3"),("Murra","U3"),("Rostworowski","U3"),
                ("Stern","U3"),("Arkush","U3"),("Nielsen","U3"),("Núñez","U3"),
                ("Platt","U3"),("Villanueva","U3"),("Fossa","U3"),("Martínez","U3"),
                ("Pease","U3"),("Julien","U3"),("Lane","U3"),("Gose","U3"),
                ("Pärssinen","U3"),("Urton","U3"),("Sternfeld","U3"),("Duviols","U3"),
                ("La Lone","U3"),("Alconini","U3"),("De Marrais","U3"),("Ramírez","U3"),
                ("Rivera","U3"),("Sanhueza","U3")):
        if k in t: return u
    return "?"

fin_u = {}
for e in lec:
    u = unidad(e["titulo"])
    fin_u[u] = max(fin_u.get(u, ""), e["fecha"])
print("fin de cada unidad:", fin_u)

# dias ocupados (lecturas + otros eventos)
ocupados = {e["fecha"] for e in d}
def libre(x):
    return (x.isoweekday() <= 6 and not (B[0] <= x <= B[1])
            and x.isoformat() not in ocupados)

TOPE = dt.date(2027,3,3)
def proximo_libre(desde):
    x = desde
    while x <= TOPE:
        if libre(x): return x
        x += dt.timedelta(days=1)
    return None

nuevos = []
# 1) repaso por unidad: 3 dias despues de terminar cada unidad
for u in ("U1","U2","U3"):
    if u not in fin_u: continue
    base = dt.date.fromisoformat(fin_u[u]) + dt.timedelta(days=3)
    dia = proximo_libre(base)
    if dia:
        ocupados.add(dia.isoformat())
        nuevos.append({"fecha":dia.isoformat(),"hora":"18:00","hasta":"19:30",
                       "titulo":f"Repaso {u}: fichas y cuadro sinóptico",
                       "nota":"repaso"})
# 2) repasos generales escalonados
for i, base in enumerate(("2027-01-12","2027-01-26","2027-02-09"), 1):
    dia = proximo_libre(dt.date.fromisoformat(base))
    if dia:
        ocupados.add(dia.isoformat())
        nuevos.append({"fecha":dia.isoformat(),"hora":"18:00","hasta":"19:30",
                       "titulo":f"Repaso general {i}: integración de las 3 unidades",
                       "nota":"repaso"})
# 3) simulacro de parcial
dia = proximo_libre(dt.date(2027,2,15))
if dia:
    ocupados.add(dia.isoformat())
    nuevos.append({"fecha":dia.isoformat(),"hora":"18:00","hasta":"20:00",
                   "titulo":"Simulacro de parcial (2 hs, a libro cerrado)",
                   "nota":"repaso"})
# 4) repaso final liviano
dia = proximo_libre(dt.date(2027,2,25))
if dia:
    ocupados.add(dia.isoformat())
    nuevos.append({"fecha":dia.isoformat(),"hora":"18:00","hasta":"19:30",
                   "titulo":"Repaso final: repaso activo y autoevaluación",
                   "nota":"repaso"})

print(f"\nrepasos a crear: {len(nuevos)}")
for n in nuevos: print("  ",n["fecha"],n["hora"],"-",n["hasta"],n["titulo"])

# duplicados no-lectura a borrar (mismo dia+titulo, dejo el primero)
otr = [e for e in d if not e["titulo"].startswith("Leer:")]
seen, borrar = set(), []
for e in sorted(otr, key=lambda x:(x["fecha"], x["hora"] or "", x.get("creado") or 0)):
    k = (e["fecha"], e["titulo"].lower().strip())
    if k in seen: borrar.append(e)
    else: seen.add(k)
print(f"\nduplicados a borrar: {len(borrar)}")
for e in borrar: print("  ",e["id"],e["fecha"],e["hora"],e["titulo"][:50])

if APLICAR:
    for e in borrar:
        delete(e["id"]); print("  borrado", e["id"])
    ok = 0
    for n in nuevos:
        try:
            post(n); ok += 1
        except Exception as ex:
            print("  ERROR", n["fecha"], ex)
    print(f"creados {ok}/{len(nuevos)}")
else:
    print("\n(simulacion)")
