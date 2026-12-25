import json, sys, urllib.request
B = "http://127.0.0.1:12001"
fallos = []
def ok(n, c, d=None):
    print(("  OK   " if c else "  FALLA") + "  " + n + ("" if d is None else "  " + str(d)[:100]))
    if not c: fallos.append(n)
def get(p):
    return json.loads(urllib.request.urlopen(B + p, timeout=30).read().decode())

print("1) el server esta vivo")
s = get("/salud")
ok("/salud", s.get("ok") is True, s.get("voz"))

print("2) /cola_levyra trae lo que la pagina y la app necesitan")
d = get("/cola_levyra")
for k in ("cola", "enviada", "pedir_lista"):
    ok("tiene %s" % k, k in d)
ok("pedir_lista es booleano", isinstance(d.get("pedir_lista"), bool), d.get("pedir_lista"))

print("3) el cliente VIEJO no se lleva temas")
v = get("/pendiente")
ok("contesta vieja=true", v.get("vieja") is True, v)

print("4) el cliente NUEVO (v=2) recibe o se le dice que suena")
n = get("/pendiente?v=2")
ok("ok o sonando", ("ok" in n), n)

print("5) playlists guardadas (borrar/cargar)")
p = get("/playlists")
ok("/playlists devuelve lista", isinstance(p.get("playlists"), list), p)
r = json.loads(urllib.request.urlopen(
    urllib.request.Request(B + "/playlist/lista",
                           data=json.dumps({"accion": "borrar", "id": "noexiste"}).encode(),
                           headers={"Content-Type": "application/json"})).read().decode())
ok("borrar contesta ok", r.get("ok") is True, r)

print()
if fallos:
    print("FALLARON %d: %s" % (len(fallos), ", ".join(fallos)))
    sys.exit(1)
print("TODO OK")
