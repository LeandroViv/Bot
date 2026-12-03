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
import os
import time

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
        cuerpo_txt = (
            "[PEDIDO INTERNO: contesta SOLO lo que se pide, en una linea, sin "
            "usar herramientas ni explicar]\n\n"
            + (sistema + "\n\n" if sistema else "")
            + "ENTRADA: " + consulta
        )
        # Va a la conversacion del CLASIFICADOR (respuestas de una linea).
        t = _ag.pedir(cuerpo_txt, espera=60, clasificador=True)
        if t:
            t = t[:max(80, int(max_tokens) * 4)]
            _guardar_cache(sistema, consulta, t)
        return t
    except Exception as exc:  # noqa: BLE001
        print("  [agente_llm] %r" % (exc,))
        return ""
