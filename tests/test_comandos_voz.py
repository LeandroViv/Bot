#!/usr/bin/env python3
"""COMANDOS DE VOZ: se prueban SIN telefono y SIN modelo.

Leandro: *"testear comandos de voz y corregir donde el harness tira cualquiera
con IA"*. Un comando tiene que resolverlo el camino determinista (regex +
`_celu_cmd`), no el modelo: si se lo lleva el LLM, contesta "no tengo manos",
"dale, dame un segundo" o inventa un tema.

Uso:  python3 tests/test_comandos_voz.py
"""
import importlib.util
import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_spec = importlib.util.spec_from_file_location(
    "voz_servidor", os.path.join(RAIZ, "voz", "servidor.py"))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)

# La cola de musica NO se toca: el test la manda a un temporal.
sys.path.insert(0, os.path.join(RAIZ, "tgbot"))
import musica3  # noqa: E402
_TMP = tempfile.mkdtemp(prefix="vera_test_")
musica3.BASE = _TMP
musica3.COLA = os.path.join(_TMP, "musica_cola.jsonl")

fallos = []


def ok(nombre, cond, dato=None):
    print(("  OK   " if cond else "  FALLA") + "  " + nombre +
          ("" if dato is None else "  " + str(dato)[:110]))
    if not cond:
        fallos.append(nombre)


# ── el telefono NO existe aca: se graba lo que se le manda ──
CELU = []


def _celu_falso(cmd):
    CELU.append(cmd)
    return "ok"


V._celu_cmd = _celu_falso
V._silenciar_todo_seguro = lambda: (True, "stub")
V._llamar_ventana = lambda t: ""
V._llamar_pedido = lambda t: ""



def limpiar():
    del CELU[:]
    V._CONFIRMA.update({"cmd": "", "que": "", "ts": 0.0})


def celu(pedido):
    """(mensaje, comandos que se le mandaron al telefono)."""
    del CELU[:]
    msg = V._celu_pedido(pedido)
    return msg or "", list(CELU)


def directo(pedido):
    del CELU[:]
    return V._comando_directo(pedido, None) or ""


limpiar()
print("1) ACCIONES EN EL CELU: las resuelve el server, no el modelo")
for pedido, esperado in (
        ("abrí Ajustes", "abrir com.android.settings"),
        ("abrime levyra", "abrir com.luc4n3x.levyra"),
        ("abrí WhatsApp", "abrir com.whatsapp"),
        ("¿qué dice esta pantalla?", "pantalla"),
        ("tocá Batería", "tocar Batería"),
        ("escribí hola", "texto hola"),
        ("volvé", "volver"),
        ("andá al inicio", "home"),
        ("bajá", "deslizar"),
):
    msg, cmds = celu(pedido)
    ok("%-28s -> %s" % (pedido, esperado),
       bool(msg) and any(c.startswith(esperado) for c in cmds), cmds or msg)

limpiar()
print("2) CADENA de pasos: 'abrí Ajustes y activá el modo avión'")
msg, cmds = celu("abrí Ajustes y activá el modo avión")
ok("abre Ajustes y toca", any(c.startswith("abrir") for c in cmds)
   and any(c.startswith("tocar") for c in cmds), cmds)

limpiar()
print("3) CONFIRMACION antes de mandar/enviar")
msg, cmds = celu("tocá enviar")
ok("pregunta y NO toca", "si o no" in msg.lower() and not cmds, (msg, cmds))
msg, cmds = celu("dale")
ok("con 'dale' ejecuta", cmds == ["tocar enviar"], (msg, cmds))
msg, cmds = celu("tocá enviar")
msg, cmds = celu("no")
ok("con 'no' cancela", "no toco nada" in msg.lower() and not cmds, (msg, cmds))

limpiar()
print("4) LA CONFIRMACION NO SE COME LOS DEMAS COMANDOS (crash 02/01)")
celu("tocá enviar")
msg, cmds = celu("abrí Ajustes")
ok("con confirmacion pendiente, igual abre Ajustes",
   cmds == ["abrir com.android.settings"], (msg, cmds))
msg, cmds = celu("¿qué dice esta pantalla?")
ok("con confirmacion pendiente, igual lee la pantalla", cmds == ["pantalla"],
   (msg, cmds))
celu("tocá enviar")
d = directo("pará la música")
ok("'pará la música' no es un 'no' a la confirmacion",
   "no toco nada" not in d.lower(), d)

limpiar()
print("5) MAPA: el celu no se lo come")
for pedido in ("abrime el mapa de Madrid", "mostrame el mapa", "mostrame el mapa de Atocha"):
    msg, cmds = celu(pedido)
    ok("%-28s -> el camino del mapa lo toma" % pedido,
       not cmds and not msg, (msg, cmds))

limpiar()
print("6) SILENCIO / PAUSA / VOLUMEN: respuesta exacta, sin modelo")
for pedido, aguja in (("silencio", "silencio"), ("pausa", "pausa"),
                      ("volumen 60", "volumen al 60"),
                      ("subí el volumen", "volumen al 90"),
                      ("bajá el volumen", "volumen al 70"),
                      ("reiniciá el tema", "reiniciar")):
    d = directo(pedido)
    ok("%-16s -> %s" % (pedido, aguja), bool(d) and aguja in d.lower(), d)

print("6b) MUSICA vs PANTALLA: 'poné/tocá' con musica NO es un toque")
for pedido in ("poné la música", "tocá un blues", "tocá los Stones"):
    del CELU[:]
    V._comando_directo(pedido, None)
    ok("%-28s -> no toca la pantalla" % pedido, not CELU, CELU)

print("7) CHARLA: 'gracias' y '¿me escuchas?' NO son comandos (van a la IA)")
for pedido in ("gracias", "¿me escuchas?", "que lindo dia che"):
    ok("%-28s -> no es comando" % pedido, directo(pedido) == "")

print("8) EL CAMINO DE LA VOZ (stream) NO LE PASA COMANDOS AL AGENTE")
_agente_llamado = []


def _preparar_stream(agente_respuesta="RESPUESTA_DEL_AGENTE"):
    del _agente_llamado[:]
    V._verificar_hora = lambda t: None
    V._transporte_de_paso = lambda t, canal=None: ""
    V._navegar_de_paso = lambda t, canal=None: ""
    V._generar_por_voz = lambda t: ""
    V._pide_ver_mapa = lambda t: False
    V._amerita_agente = lambda t: True
    V._es_cortesia = lambda t: False

    def _agente(texto, **kw):
        _agente_llamado.append(texto)
        return agente_respuesta
    V._agente_general = _agente


def _stream(pedido):
    return " ".join(x for x in V.pensar_stream(pedido, None, None) if x)


_preparar_stream()
salida = _stream("abrí Ajustes")
ok("'abrí Ajustes' lo contesta el server", "Abri ajustes" in salida, salida)
ok("...y el agente no se entera", not _agente_llamado, _agente_llamado)

_preparar_stream()
salida = _stream("¿qué dice esta pantalla?")
ok("'¿qué dice la pantalla?' no va al agente", not _agente_llamado, salida)

_preparar_stream()
salida = _stream("gracias")
ok("'gracias' SI va al agente (es charla)", _agente_llamado == ["gracias"], salida)

print()
if fallos:
    print("FALLARON %d: %s" % (len(fallos), "; ".join(fallos)))
    sys.exit(1)
print("TODO OK")
