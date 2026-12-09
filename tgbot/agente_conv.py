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
_ULT_CONV = ""
_ULT_CHEQUEO_CLAS = 0.0
_ULT_CONV_CLAS = ""

API = "https://app.all-hands.dev/api/v1/app-conversations"
_API_TAREA = "https://app.all-hands.dev/api/v1/app-conversations/start-tasks/search"
_ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "memoria", "agente_conv.json")


def _token():
    return os.environ.get("OPENHANDS_API_KEY", "").strip()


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
        return None, 0
    try:
        r = urllib.request.Request("%s?ids=%s" % (API, conv),
                                   headers={"Authorization": "Bearer " + tok})
        with urllib.request.urlopen(r, timeout=25) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace") or "[]")
        c = (d[0] if isinstance(d, list) and d else None) or {}
        uso = (c.get("metrics") or {}).get("accumulated_token_usage") or {}
        return c.get("sandbox_id"), int(uso.get("per_turn_token") or 0)
    except Exception:  # noqa: BLE001
        return None, 0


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
        print("  [conv] creacion DESACTIVADA (evita sandboxes nuevos)")
        return ""
    tok = _token()
    if not (tok and sandbox_id):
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


def rotar_clasificador_si_hace_falta(forzar=False):
    """Rota la conversacion del CLASIFICADOR si se llena (09/12).

    POR QUE: el clasificador tiene su PROPIA conversacion (para no competir con
    la del agente) y se lleno a 1.002.135 tokens sobre 1.048.576 -> quedo en
    `error` y todas las clasificaciones empezaron a fallar.
    La rotacion normal (`rotar_si_hace_falta`) NO sirve aca porque esta
    bloqueada por el candado que evita crear SANDBOXES nuevos. Pero crear una
    CONVERSACION dentro de un sandbox que YA existe no gasta cuota: solo hay que
    pasar un `sandbox_id` valido, y OpenHands no crea nada.
    Devuelve el id del clasificador a usar.
    """
    import json as _j
    try:
        with open(_ARCHIVO, encoding="utf-8") as f:
            cfg = _j.load(f)
    except (OSError, ValueError):
        cfg = {}
    conv = (cfg.get("clasificador") or "").strip()
    if not conv:
        return ""
    global _ULT_CHEQUEO_CLAS, _ULT_CONV_CLAS
    ahora = time.time()
    if (not forzar and _ULT_CONV_CLAS == conv
            and ahora - _ULT_CHEQUEO_CLAS < TTL_CHEQUEO):
        return conv
    _meta_sb, tokens = _meta(conv)
    _ULT_CHEQUEO_CLAS, _ULT_CONV_CLAS = ahora, conv
    if not forzar and tokens and tokens < TOPE_TOKENS:
        return conv
    if not tokens and not forzar:
        # No se pudo leer el uso: no se toca (puede ser un hipo de red).
        return conv
    # El sandbox: el que usa la conversacion del AGENTE (vivo y verificado).
    sb, _ = _meta(actual())
    if not sb:
        print("  [conv] clasificador lleno pero no se el sandbox; no roto")
        return conv
    print("  [conv] clasificador %s con %d tokens: roto (mismo sandbox %s)"
          % (conv[:12], tokens, sb[:10]))
    nueva = _crear_en(sb)
    if not nueva:
        return conv
    cfg["clasificador_anterior"] = conv
    cfg["clasificador"] = nueva
    cfg["clasificador_rotado"] = time.strftime("%Y-%m-%d %H:%M")
    _guardar_cfg(cfg)
    _ULT_CHEQUEO_CLAS, _ULT_CONV_CLAS = time.time(), nueva
    print("  [conv] clasificador nuevo: %s" % nueva[:12])
    return nueva


def _guardar_cfg(cfg):
    try:
        tmp = _ARCHIVO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _ARCHIVO)
    except OSError as exc:
        print("  [conv] no pude guardar: %r" % (exc,))


def _crear_en(sandbox_id):
    """Crea una conversacion en un sandbox EXISTENTE (sin candado).

    Es distinto de `_crear`: ahi el riesgo es que OpenHands cree un SANDBOX si el
    id no existe. Aca se verifica PRIMERO que el sandbox este en la lista de
    vivos, asi que nunca se crea uno.
    """
    tok = _token()
    if not (tok and sandbox_id):
        return ""
    if not _sandbox_vivo(sandbox_id):
        print("  [conv] %s no esta vivo: no creo la conversacion" % sandbox_id[:10])
        return ""
    cuerpo = json.dumps({
        "sandbox_id": sandbox_id,
        "initial_message": {"role": "user", "content": [{"type": "text", "text":
                          "Clasificador de Vera: respondes pedidos internos en "
                          "una linea, sin herramientas."}]},
    }).encode()
    try:
        r = urllib.request.Request(API, data=cuerpo, method="POST",
                                   headers={"Authorization": "Bearer " + tok,
                                            "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=90) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        tarea = (d.get("id") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print("  [conv] no pude crear la conversacion: %r" % (exc,))
        return ""
    return _resolver_tarea(tarea) if tarea else ""


def _sandbox_vivo(sandbox_id):
    """True si el sandbox figura RUNNING en la API."""
    tok = _token()
    if not tok:
        return False
    try:
        r = urllib.request.Request(
            "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100",
            headers={"Authorization": "Bearer " + tok})
        with urllib.request.urlopen(r, timeout=25) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        return any(s.get("id") == sandbox_id and s.get("status") == "RUNNING"
                   for s in (d.get("items") or []))
    except Exception:  # noqa: BLE001
        return False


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

    sandbox, tokens = _meta(conv)
    _ULT_CHEQUEO, _ULT_CONV = ahora, conv
    if not sandbox:
        # OJO: aca NO se puede volver a CONV_DEF. Si `_meta` falla por red o
        # porque el sandbox no aparece, volver a la original significa volver a
        # la conversacion LLENA (el bug que esto vino a arreglar). Se sigue
        # usando la guardada: es la ultima que se verifico sana.
        print("  [conv] no pude verificar %s; la uso igual" % conv[:12])
        return conv
    if not forzar and tokens < TOPE_TOKENS:
        return conv
    print("  [conv] %s tiene %d tokens (tope %d): ROTO la conversacion"
          % (conv[:12], tokens, TOPE_TOKENS))
    nueva = _crear(sandbox)
    if not nueva:
        print("  [conv] no pude rotar; sigo con la vieja")
        return conv
    _guardar(nueva, {"anterior": conv, "tokens_previos": tokens})
    _ULT_CHEQUEO, _ULT_CONV = time.time(), nueva
    print("  [conv] nueva conversacion: %s" % nueva[:12])
    return nueva
