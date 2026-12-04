"""El AGENTE que resuelve la agenda — usado por los TRES canales.

Los tres caminos (voz/APK, bot de Telegram y la web de la agenda) terminan acá:
se le manda el pedido al agente con los comandos EXACTOS y el agente lee la
agenda en el momento, decide y escribe.

POR QUE LOS COMANDOS EXACTOS: con instrucciones generales ("corre los comandos
que necesites") el agente contesta "no tengo permitido correr comandos" y no lo
intenta. Con el curl concreto, EJECUTA. (Verificado en vivo.)
"""

import json
import os
import time
import urllib.error
import urllib.request

CONV = os.environ.get("AGENTE_CONV", "8f2acca2ab424db1b2a1ba7ddb3a06dc")
# OJO: la base estaba clavada a un runtime VIEJO (ydnaywowcupervft) que ya no
# existe -> el agente daba 404 y la agenda "no respondia". Se arma con el
# runtime real del sandbox.
_RID = os.environ.get("RUNTIME_ID", "").strip()
_RID_DEF = "cggskukbpfpfmajs"
BASE = os.environ.get(
    "AGENTE_BASE",
    ("https://%s.prod-runtime.all-hands.dev" % (_RID or _RID_DEF)))
AGENTE_EV = f"{BASE}/api/conversations/{CONV}/events"


def _ev():
    """El endpoint de eventos de la conversacion ACTIVA.

    Se resuelve en cada pedido (no al importar): la conversacion rota sola
    cuando se acerca al limite de contexto del modelo. Ver `agente_conv.py`.
    """
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tgbot"))
        import agente_conv as _ac
        return "%s/api/conversations/%s/events" % (
            BASE, _ac.rotar_si_hace_falta())
    except Exception as _e:  # noqa: BLE001
        print("  [conv] %r" % (_e,))
        return AGENTE_EV
AGENDA_PUB = os.environ.get(
    "AGENDA_PUB",
    ("https://work-1-%s.prod-runtime.all-hands.dev" % _RID) if _RID
    else "https://work-1-cggskukbpfpfmajs.prod-runtime.all-hands.dev")


def _key():
    """La session key del agent-server que atiende (va en agente.key, 600)."""
    for ruta in ("/workspace/agenda/agente.key",
                 os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "agente.key")):
        try:
            k = open(ruta, encoding="utf-8").read().strip()
            if k:
                return k
        except OSError:
            continue
    return os.environ.get("AGENTE_KEY", "").strip()


def _esperar_libre(k, tope=80, url=None):
    """Espera a que el agente no este corriendo otro turno.

    Si esta ocupado, el mensaje se ENCOLA y el turno arranca SIN herramientas
    -> contesta "no puedo correr comandos". Mejor esperar.
    """
    url = (url or _ev()).rsplit("/events", 1)[0]
    for _ in range(tope // 2):
        try:
            r = urllib.request.Request(url, headers={"X-Session-API-Key": k})
            with urllib.request.urlopen(r, timeout=15) as resp:
                d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            if str(d.get("execution_status") or "") not in (
                    "running", "working", "starting"):
                return
        except Exception:  # noqa: BLE001
            return
        time.sleep(2)


def mandar(texto, espera=200):
    """Manda el pedido al agente y devuelve SU respuesta ("" si no hubo)."""
    k = _key()
    if not k:
        return ""
    # La conversacion se resuelve UNA vez por pedido (y rota si esta llena).
    _evt = _ev()
    _esperar_libre(k, url=_evt)
    import datetime as _dt
    marca = _dt.datetime.utcnow().isoformat()
    cuerpo = json.dumps({"role": "user",
                         "content": [{"type": "text", "text": texto}],
                         "run": True}).encode()
    req = urllib.request.Request(_evt, data=cuerpo, method="POST",
                                 headers={"X-Session-API-Key": k,
                                          "Content-Type": "application/json"})
    # El POST con run=true NO responde hasta terminar el turno: hilo aparte.
    import threading as _th

    def _postear():
        try:
            urllib.request.urlopen(req, timeout=espera + 60).read()
        except Exception:  # noqa: BLE001
            pass

    try:
        _th.Thread(target=_postear, daemon=True).start()
    except Exception:  # noqa: BLE001
        return ""

    url = _evt + "/search?limit=6&sort_order=TIMESTAMP_DESC"
    fin = time.time() + espera
    while time.time() < fin:
        time.sleep(1.5)
        try:
            r = urllib.request.Request(url, headers={"X-Session-API-Key": k})
            with urllib.request.urlopen(r, timeout=20) as resp:
                d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            for e in d.get("items", []):
                if e.get("source") != "agent":
                    continue
                # SOLO lo POSTERIOR al envio (si no, devuelve la respuesta
                # vieja del historial y contesta cualquier cosa).
                if str(e.get("timestamp") or "") < marca:
                    continue
                if e.get("kind") == "MessageEvent":
                    c = (e.get("llm_message") or {}).get("content") or []
                    t = " ".join(str(x.get("text") or "") for x in c
                                 if isinstance(x, dict)).strip()
                    if t:
                        return t
        except Exception:  # noqa: BLE001
            continue
    return ""


def _encargo(mensaje, canal=None, corto=False):
    """El texto que se le manda al agente: comandos EXACTOS + el pedido."""
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        hoy = _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    except Exception:  # noqa: BLE001
        hoy = (_dt.datetime.utcnow() - _dt.timedelta(hours=3)).date()
    estilo = ("Contesta en 1-2 frases CORTAS: esto se dice por voz y no se puede "
              "releer." if corto else
              "Contesta en 2-3 frases, rioplatense, diciendo que hiciste.")
    return (
        f"Corre estos comandos y usa la salida para resolver el pedido. "
        f"Hoy es {hoy.isoformat()}.\n\n"
        f"1) TUS EVENTOS:\ncurl -s {AGENDA_PUB}/api/eventos\n\n"
        f"2) TEXTOS OBLIGATORIOS CON SUS PAGINAS:\n"
        f"curl -s {AGENDA_PUB}/api/lecturas\n\n"
        f"PLAN DE LECTURA (borra las lecturas viejas y reparte TODOS los textos "
        f"segun sus paginas en UNA sola llamada; vos elegis los parametros del "
        f"JSON):\n"
        f"curl -s -X POST {AGENDA_PUB}/api/plan_lectura -H "
        f"'Content-Type: application/json' -d "
        f"'{{\"desde\":\"AAAA-MM-DD\",\"hasta\":\"AAAA-MM-DD\","
        f"\"hora\":\"18:00\",\"dias_semana\":[1,2,3,4,5,6],"
        f"\"no_disponible\":[{{\"desde\":\"AAAA-MM-DD\","
        f"\"hasta\":\"AAAA-MM-DD\"}}],\"minutos_por_pagina\":2.5}}'\n\n"
        f"Para AGENDAR UNA COSA SUELTA:\n"
        f"curl -s -X POST {AGENDA_PUB}/api/eventos -H "
        f"'Content-Type: application/json' -d "
        f"'{{\"fecha\":\"AAAA-MM-DD\",\"hora\":\"HH:MM\","
        f"\"titulo\":\"...\",\"hasta\":\"HH:MM\"}}'\n"
        f"Para BORRAR (por id):\n"
        f"curl -s -X DELETE {AGENDA_PUB}/api/eventos -H "
        f"'Content-Type: application/json' -d '{{\"id\":\"...\"}}'\n\n"
        f"REGLAS:\n"
        f"- Si pide REPARTIR/ORGANIZAR las lecturas, USA /api/plan_lectura "
        f"(NO borres uno por uno: se cuelga).\n"
        f"- Traduce lo que dijo el usuario a los parametros del JSON. Si dice "
        f"'del 12 del 12 al 7 del 1 no estoy', eso es no_disponible.\n"
        f"- Si falta un dato IMPRESCINDIBLE (la fecha final del plan), PREGUNTA, "
        f"no inventes.\n"
        f"- {estilo}\n"
        f"- {('Canal: ' + canal + '.') if canal else ''}\n\n"
        f"PEDIDO: {mensaje}")


def resolver(mensaje, canal=None, corto=False, espera=200):
    """Resuelve un pedido de agenda con el agente. "" si no pudo."""
    if os.environ.get("AGENDA_AGENTE", "1") != "1":
        return ""
    return mandar(_encargo(mensaje, canal, corto), espera=espera)
