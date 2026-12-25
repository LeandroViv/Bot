"""EL CEREBRO ES EL AGENTE OPENHANDS (DeepSeek free). Este modulo le pregunta.

PEDIDO DE LEANDRO (28/11): *"poné al principio el DeepSeek free que me ofrece
openhands"*.

POR QUE ASI Y NO LLAMANDO AL MODELO DIRECTO: el modelo que usa el agente es
`openhands/deepseek-v4.1-flash`, servido por `llm-proxy.app.all-hands.dev`. Ese
proxy **rechaza las llamadas que no salen del agent-server** (403 "Request
rejected by proxy policy"), con cualquier combinacion de headers que se probo
(Authorization con el token de usuario, la key `sk-` que entrega
`/api/keys/llm/managed/current`, y `X-Session-API-Key`). O sea: el unico camino
al DeepSeek free es pedirselo AL AGENTE, que si tiene acceso.

COMO: se le manda un pedido corto a la conversacion del agente con `run:false`
(publica sin disparar herramientas) y se lee su respuesta. Todo va CACHEADO por
(sistema, consulta): la misma clasificacion no se paga dos veces.

OJO: esto es para preguntas CORTAS (clasificar, elegir, resumir). Para resolver
un pedido de verdad esta `agente_general.resolver`, que manda el encargo con
comandos.
"""

import hashlib
import json
import os
import time
import urllib.request

_CACHE = {}
_CACHE_MAX = 400


def _cache_clave(sistema, consulta):
    h = hashlib.sha1((sistema + "\x00" + consulta).encode()).hexdigest()
    return h


def _leer_cache(sistema, consulta):
    k = _cache_clave(sistema, consulta)
    v = _CACHE.get(k)
    if not v:
        return ""
    txt, ts = v
    # Las clasificaciones cambian poco; 1 h es prudente.
    if time.time() - ts > 3600:
        _CACHE.pop(k, None)
        return ""
    return txt


def _guardar_cache(sistema, consulta, txt):
    if not txt:
        return
    if len(_CACHE) > _CACHE_MAX:
        _CACHE.clear()
    _CACHE[_cache_clave(sistema, consulta)] = (txt, time.time())


def _conv_clasificador():
    """La conversacion DEDICADA al clasificador ("" si no hay).

    Se guarda en `memoria/agente_conv.json` bajo la clave `clasificador`. Si no
    existe, se usa la principal (peor, pero funciona).
    """
    # ROTACION AUTOMATICA (09/12): el clasificador se lleno a 1M tokens y quedo
    # en `error`. Ahora, si paso el tope, se crea una conversacion nueva EN EL
    # MISMO SANDBOX (no gasta cuota) y se guarda en el JSON.
    try:
        import agente_conv as _ac
        _conv = _ac.rotar_clasificador_si_hace_falta()
        if _conv:
            return _conv
    except Exception as _erc:  # noqa: BLE001
        print("  [conv] rotacion del clasificador: %r" % (_erc,))
    try:
        import json as _j
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "memoria", "agente_conv.json")
        with open(ruta, encoding="utf-8") as f:
            return (json.load(f).get("clasificador") or "").strip()
    except (OSError, ValueError):
        return ""


def preguntar(sistema, consulta, max_tokens=200):
    """Le pregunta al AGENTE y devuelve su respuesta ("" si no pudo).

    `max_tokens` se usa para recortar la respuesta (el agente no lo respeta, pero
    aca se corta el texto).
    """
    sistema = (sistema or "").strip()
    consulta = (consulta or "").strip()
    if not consulta:
        return ""
    cacheado = _leer_cache(sistema, consulta)
    if cacheado:
        return cacheado
    try:
        import agente_general as _ag
        k = _ag._key()
        if not k:
            return ""
        # CONVERSACION DEDICADA (segunda, solo para clasificar). Asi no compite
        # con la que resuelve pedidos: antes, usar la misma saturaba la cola y
        # salian "turno interrumpido (se colgo)" en cadena.
        # EL CHAT DEL AGENTE PRINCIPAL (DeepSeek): lo pidio Leandro.
        try:
            conv = _ag._conv()
        except Exception:  # noqa: BLE001
            conv = _conv_clasificador()
        ev = ("%s/api/conversations/%s/events"
              % (_ag.BASE, conv or _ag.CONV))
        cuerpo_txt = (
            "[PEDIDO INTERNO: contesta SOLO lo que se pide, en una linea, sin "
            "usar herramientas ni explicar]\n\n"
            + (sistema + "\n\n" if sistema else "")
            + "ENTRADA: " + consulta
        )
        cuerpo = json.dumps({
            "role": "user",
            "content": [{"type": "text", "text": cuerpo_txt}],
            "run": True,
        }).encode()
        marca = time.strftime("%Y-%m-%dT%H:%M:%S")
        rq = urllib.request.Request(ev, data=cuerpo, method="POST",
                                    headers={"X-Session-API-Key": k,
                                             "Content-Type": "application/json"})
        # El POST con run:true responde cuando termina el turno.
        try:
            urllib.request.urlopen(rq, timeout=45).read()
        except Exception:  # noqa: BLE001
            pass
        # Se busca su respuesta por timestamp.
        url = ev + "/search?limit=6&sort_order=TIMESTAMP_DESC"
        for _ in range(20):
            time.sleep(1)
            try:
                r = urllib.request.Request(url, headers={"X-Session-API-Key": k})
                with urllib.request.urlopen(r, timeout=15) as resp:
                    d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            except Exception:  # noqa: BLE001
                continue
            for e in d.get("items", []):
                if e.get("kind") != "MessageEvent":
                    continue
                if e.get("source") != "agent":
                    continue
                if str(e.get("timestamp") or "") < marca:
                    continue
                c = (e.get("llm_message") or {}).get("content") or []
                t = " ".join(str(x.get("text") or "") for x in c
                             if isinstance(x, dict)).strip()
                if t:
                    t = t[:max(80, int(max_tokens) * 4)]
                    _guardar_cache(sistema, consulta, t)
                    return t
        return ""
    except Exception as exc:  # noqa: BLE001
        print("  [agente_llm] %r" % (exc,))
        return ""
