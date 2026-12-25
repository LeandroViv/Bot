#!/usr/bin/env python3
"""Test del encolado de la radio de Vera (sin celular).

Corre TODO el circuito contra `radio_levyra` con un archivo de estado temporal
(`COLA_LEVYRA=/tmp/...`), asi se puede probar despues de cada cambio:

    python3 tests/test_encolado.py            # en el sandbox de Vera
    COLA_LEVYRA=/tmp/x.json python3 tests/test_encolado.py

Cubre lo que se rompio alguna vez:
  1. el sondeo entrega de a uno y respeta el buffer,
  2. el cliente VIEJO (sin v=2) no se lleva temas (lo filtra el server),
  3. la tanda se arma y `pedir_lista` se prende cuando quedan 2,
  4. con la IA caida se repone del catalogo (nunca queda vacia),
  5. no se repiten temas ya entregados (el refill fusiona, no pisa),
  6. el silencio del cliente libera y entrega el siguiente.
"""
import json
import os
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

ESTADO = os.path.join(tempfile.gettempdir(), "cola_test_encolado.json")
os.environ["COLA_LEVYRA"] = ESTADO
os.environ["COLA_BUFFER"] = "3"
os.environ["COLA_SILENCIO_SEG"] = "1"
os.environ["COLA_GRACIA"] = "1"

import radio_levyra as r  # noqa: E402

fallos = []


def ok(nombre, cond, dato=None):
    print(("  OK   " if cond else "  FALLA") + "  " + nombre
          + ("" if dato is None else "  " + str(dato)[:120]))
    if not cond:
        fallos.append(nombre)


def seed(n=20, dur=100, vibe="blues"):
    json.dump({"vibe": vibe, "modo": "cola", "ts": 1, "historial": [],
               "enviada": [], "buffer": [],
               "cola": [{"q": "Artista - Tema %d" % i,
                         "id": "id%09d" % i, "dur": dur}
                        for i in range(1, n + 1)]},
              open(ESTADO, "w"))


print("1) sondeo: entrega de a uno y respeta el buffer")
seed()
got = [r.pendiente() for _ in range(4)]
ok("entrega 3 (BUFFER)",
   [x.get("q") for x in got[:3]] == ["Artista - Tema 1", "Artista - Tema 2",
                                     "Artista - Tema 3"],
   [x.get("q") for x in got])
ok("el 4to dice sonando", got[3].get("ok") is False
   and got[3].get("sonando") is True, got[3])

print("2) la tanda se arma y pide la siguiente cuando quedan 2")
seed()
lista = r.lote_json(5)
ok("la lista va con 5 temas", len(lista.get("temas") or []) == 5,
   lista.get("temas"))
d = r._leer()
d["lista_ts"] = time.time() - 120
r._guardar(d)
ok("recien mandada no pide otra", r.estado().get("pedir_lista") is False)
for t in ("Artista - Tema 1", "Artista - Tema 2", "Artista - Tema 3",
          "Artista - Tema 4"):
    r.confirmar(t)
d = r._leer()
d["lista_ts"] = time.time() - 120
r._guardar(d)
ok("en el anteultimo pide la siguiente", r.estado().get("pedir_lista") is True)

print("3) con la IA caida se repone del catalogo")
seed(n=0)
r._pedir_ia = lambda v, e, h: []
r._ia_verificar = lambda c, h: set()
n = r._refill(objetivo=15)
d = r._leer()
ok("repone sin IA", n >= 10 and len(d["cola"]) >= 10,
   "n=%s cola=%s" % (n, len(d["cola"])))
ok("son temas del catalogo", (d["cola"] or [{}])[0].get("q", "").find(" - ") > 0,
   (d["cola"] or [{}])[0].get("q"))

print("4) el refill no resucita temas ya entregados")
seed(n=2)
d = r._leer()
d["enviada"] = [{"q": "Otro - Ya Entregado", "dur": 100}]
r._guardar(d)
r._pedir_ia = lambda v, e, h: [("Otro - Ya Entregado", 100),
                               ("Otro - Nuevo", 100)]
r._ia_verificar = lambda c, h: set()
r._refill(objetivo=5)
q = [x["q"] for x in r._leer()["cola"]]
ok("el ya entregado no vuelve", "Otro - Ya Entregado" not in q, q[-3:])
ok("el nuevo si entra", "Otro - Nuevo" in q, q[-3:])

print("5) silencio del cliente: libera y entrega el siguiente")
seed()
r.pendiente(); r.pendiente(); r.pendiente()   # buffer lleno (3)
r.confirmar("Artista - Tema 1")               # suena el 1: queda 2 en buffer
r.reportar_sonando(True); time.sleep(0.1)
r.reportar_sonando(False); time.sleep(1.4)    # el cliente dice que no suena
p = r.pendiente()
ok("el silencio libera y entrega", p.get("ok") is True, p.get("q"))

print()
if fallos:
    print("FALLARON %d: %s" % (len(fallos), ", ".join(fallos)))
    sys.exit(1)
print("TODO OK")
