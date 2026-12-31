"""Cual es la conversacion del AGENTE y cuando hay que ROTARLA.

POR QUE EXISTE (fallo real del 28/11): la conversacion del agente crecio hasta
984.763 tokens de entrada sobre un limite de 1.048.576. Cada pedido empezaba a
devolver `LLMBadRequestError: context_length_exceeded` y Vera "fallaba en
contestar" aunque el cerebro (NVIDIA) y la key estuvieran perfectos.

La conversacion es solo un MENSAJERO: el agente recibe UN comando concreto por
pedido y su memoria real vive en el repo (MEMORY.md, diario, agenda). Por eso
rotarla no pierde nada util, y evita que el proyecto se caiga cada ~2 semanas.

OJO: el endpoint `/condense` NO sirve (409 "No condenser configured"): el
agent-server de este sandbox no tiene condensador. La unica salida es una
conversacion NUEVA en el MISMO sandbox.
"""

import json
import os
import time
import urllib.error
import urllib.request

# La conversacion original del agente (se usa si todavia no hay archivo).
CONV_DEF = os.environ.get(
    "AGENTE_GENERAL_CONV",
    os.environ.get("AGENTE_CONV", "8f2acca2ab424db1b2a1ba7ddb3a06dc"))

# Umbral: por debajo de esto sobra aire para varios turnos mas. El limite del
# modelo es 1M; se rota con margen para que ningun pedido llegue al borde.
TOPE_TOKENS = int(os.environ.get("AGENTE_TOPE_TOKENS", "600000"))
# Cuanto se cachea la verificacion (seg): no se consulta la API en cada pedido.
TTL_CHEQUEO = int(os.environ.get("AGENTE_TTL_CHEQUEO", "300"))
_ULT_CHEQUEO = 0.0
# 30/12: el historial ACUMULADO es lo que revienta el pedido
# (11M de prompt tokens -> 2,8M por turno -> 400).
TOPE_ACUM = int(os.environ.get("AGENTE_TOPE_ACUM", "2000000"))
_AVISOS_ROTAR = 0
_ULT_CONV = ""

API = "https://app.all-hands.dev/api/v1/app-conversations"
_API_TAREA = "https://app.all-hands.dev/api/v1/app-conversations/start-tasks/search"
_ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "memoria", "agente_conv.json")


def _env_voz_token():
    """La API key desde /workspace/.env.voz (el server no la hereda).

    Sin esto  devolvia (None, 0), el rotador decia no pude verificar y
    la conversacion crecia hasta 2,9M tokens -> 400 del proxy.
    """
    try:
        with open("/workspace/.env.voz", encoding="utf-8", errors="replace") as f:
            for linea in f:
                linea = linea.strip()
                if linea.startswith("export "):
                    linea = linea[7:].lstrip()
                if linea.startswith("OPENHANDS_API_KEY="):
                    return linea.split("=", 1)[1].strip().strip(chr(34)).strip(chr(39))
    except OSError:
        pass
    return ""


def _token():
    return (os.environ.get("OPENHANDS_API_KEY", "").strip()
            or _env_voz_token())


def _leer():
    try:
        with open(_ARCHIVO, encoding="utf-8") as f:
            d = json.load(f)
        return (d.get("id") or "").strip()
    except (OSError, ValueError):
        return ""


def _guardar(conv, extra=None):
    try:
        os.makedirs(os.path.dirname(_ARCHIVO), exist_ok=True)
        d = {"id": conv}
        d.update(extra or {})
        tmp = _ARCHIVO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _ARCHIVO)
    except OSError as exc:
        print("  [conv] no pude guardar: %r" % (exc,))


def actual():
    """El id de la conversacion que hay que usar AHORA."""
    return _leer() or CONV_DEF


def _meta(conv):
    """(sandbox_id, tokens_por_turno) de una app-conversation, o (None, 0)."""
    tok = _token()
    if not tok:
        return None, 0, 0
    try:
        r = urllib.request.Request("%s?ids=%s" % (API, conv),
                                   headers={"Authorization": "Bearer " + tok})
        with urllib.request.urlopen(r, timeout=25) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace") or "[]")
        c = (d[0] if isinstance(d, list) and d else None) or {}
        uso = (c.get("metrics") or {}).get("accumulated_token_usage") or {}
        return (c.get("sandbox_id"),
            int(uso.get("per_turn_token") or 0),
            int(uso.get("prompt_tokens") or 0))
    except Exception:  # noqa: BLE001
        return None, 0, 0


def _resolver_tarea(tarea, intentos=20):
    """El POST devuelve el id de una START-TASK, no el de la conversacion.

    TRAMPA MEDIDA (28/11): `POST /app-conversations` responde con un id que NO
    existe en `/app-conversations?ids=` (devuelve [null]) y contra el que el
    agent-server contesta "no existe". Ese id es el de la tarea de arranque; la
    conversacion real aparece en `start-tasks/search` como `app_conversation_id`
    recien cuando el aprovisionamiento termina.
    """
    tok = _token()
    if not (tok and tarea):
        return ""
    for _ in range(intentos):
        try:
            r = urllib.request.Request(
                "%s?limit=20" % _API_TAREA,
                headers={"Authorization": "Bearer " + tok})
            with urllib.request.urlopen(r, timeout=25) as resp:
                d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            for it in d.get("items") or []:
                if it.get("id") == tarea:
                    conv = (it.get("app_conversation_id") or "").strip()
                    if conv:
                        return conv
        except Exception:  # noqa: BLE001
            pass
        time.sleep(6)
    return ""


def _sandbox_existe(sandbox_id, tok):
    """True si el sandbox existe. Ante la duda (error de red) devuelve False:
    es preferible NO crear la conversacion a arriesgar un sandbox nuevo."""
    try:
        url = ("https://app.all-hands.dev/api/v1/sandboxes?id=" + sandbox_id)
        r = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
        with urllib.request.urlopen(r, timeout=20) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        if isinstance(d, dict):
            return bool(d.get("id") or d.get("sandbox_id"))
        return bool(d)
    except Exception:  # noqa: BLE001
        return False


def _crear(sandbox_id):
    """Crea una conversacion NUEVA en el MISMO sandbox. "" si no pudo.

    CANDADO (08/12): esta funcion es la UNICA que hace `POST /app-conversations`
    y, si el `sandbox_id` no existe, OpenHands CREA UN SANDBOX NUEVO. Como
    `arrancar.sh` corre cada 5 min por el /ping, se convirtio en una fabrica de
    sandboxes que agotaba la cuota de 20/dia.
    Ahora NO se crea nada salvo que se pida EXPLICITAMENTE con
    VERA_PERMITIR_SANDBOX_NUEVO=1. Por defecto, no hace nada.
    """
    if os.environ.get("VERA_PERMITIR_SANDBOX_NUEVO", "0") != "1":
        # SOLO se bloquea si el sandbox NO esta identificado. Con un
        # `sandbox_id` real, `POST /app-conversations` abre la conversacion en
        # ESE sandbox (que es lo que queremos al rotar por contexto lleno);
        # el peligro era crear sandboxes NUEVOS cuando el id venia vacio.
        if not (sandbox_id or "").strip():
            print("  [conv] creacion DESACTIVADA (sin sandbox_id: evita "
                  "sandboxes nuevos)")
            return ""
    tok = _token()
    if not (tok and sandbox_id):
        return ""
    # GUARDA EXTRA: si el sandbox no existe, `POST /app-conversations` crearia
    # uno NUEVO (la fabrica que agoto la cuota). Se verifica ANTES.
    if not _sandbox_existe(sandbox_id, tok):
        print("  [conv] el sandbox %s no existe; no creo nada" % sandbox_id[:12])
        return ""
    cuerpo = json.dumps({
        "sandbox_id": sandbox_id,
        "initial_message": {
            "role": "user",
            "content": [{"type": "text", "text":
                         "Agente de Vera: resolvé pedidos ejecutando los "
                         "comandos que te paso."}],
        },
    }).encode()
    try:
        r = urllib.request.Request(API, data=cuerpo, method="POST",
                                   headers={"Authorization": "Bearer " + tok,
                                            "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=90) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        tarea = (d.get("id") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print("  [conv] no pude crear la nueva: %r" % (exc,))
        return ""
    if not tarea:
        return ""
    print("  [conv] tarea %s creada; espero la conversacion..." % tarea[:12])
    return _resolver_tarea(tarea)


def rotar_si_hace_falta(forzar=False):
    """Rota la conversacion si se acerca al limite de contexto.

    Devuelve el id que hay que usar (el nuevo si roto, el actual si no).
    Es IDEMPOTENTE: si ya hay una conversacion nueva y sana, no crea otra.
    """
    conv = actual()
    # Se consulta la API como mucho una vez cada TTL: esto corre en CADA pedido
    # y no puede sumarle medio segundo a todos los turnos.
    global _ULT_CHEQUEO, _ULT_CONV
    ahora = time.time()
    if (not forzar and _ULT_CONV == conv
            and ahora - _ULT_CHEQUEO < TTL_CHEQUEO):
        return conv

    sandbox, tokens, acum = _meta(conv)
    _ULT_CHEQUEO, _ULT_CONV = ahora, conv
    if not sandbox:
        # OJO: aca NO se puede volver a CONV_DEF. Si `_meta` falla por red o
        # porque el sandbox no aparece, volver a la original significa volver a
        # la conversacion LLENA (el bug que esto vino a arreglar). Se sigue
        # usando la guardada: es la ultima que se verifico sana.
        print("  [conv] no pude verificar %s; la uso igual" % conv[:12])
        return conv
    if not forzar and tokens < TOPE_TOKENS and acum < TOPE_ACUM:
        return conv
    print("  [conv] %s tiene %d por turno / %d acumulados (topes %d/%d):"
               " ROTO la conversacion"
          % (conv[:12], tokens, acum, TOPE_TOKENS, TOPE_ACUM))
    nueva = _crear(sandbox)
    if not nueva:
        # El candado de `_crear` (VERA_PERMITIR_SANDBOX_NUEVO) esta apagado a
        # proposito, asi que esto NO es un fallo de red: es lo esperado y
        # ensuciaba el log en cada pedido. Se avisa cada 20 veces y se aclara
        # que la rotacion esta desactivada, no "rota".
        global _AVISOS_ROTAR
        _AVISOS_ROTAR += 1
        if _AVISOS_ROTAR % 20 == 1:
            print("  [conv] rotacion desactivada (candado de sandbox): sigo con "
                  "la vieja (%d avisos)" % _AVISOS_ROTAR)
        return conv
    _guardar(nueva, {"anterior": conv, "tokens_previos": tokens})
    _ULT_CHEQUEO, _ULT_CONV = time.time(), nueva
    print("  [conv] nueva conversacion: %s" % nueva[:12])
    return nueva
