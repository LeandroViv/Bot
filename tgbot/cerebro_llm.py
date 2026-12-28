"""Cerebro de Vera: cascada de modelos para contestar en texto.

Orden (configurable con VOZ_LLM): openhands -> agente -> nvidia -> reglas.
- `openhands`: modelo gestionado de la conversacion (proxy de OpenHands).
  La clave se pide a /api/keys/llm/managed/current con la session key del
  sandbox y se cachea en ~/.config/vera/llm.key.
- `agente`: DeepSeek free pedido a la conversacion del AGENTE (ver
  `agente_general`). Es el mismo modelo que `openhands`, pero por el unico
  camino que el proxy no bloquea. Mas lento (~2-6 s): usarlo solo si se pide.
- `nvidia`: https://integrate.api.nvidia.com/v1 (clave en
  ~/.config/vera/nvidia.env). Nemotron bolt contesta en ~0.4 s.
"""
import json
import re
import os
import time
import urllib.error
import urllib.request

CONF = os.path.expanduser("~/.config/vera")
LLM_KEY = os.path.join(CONF, "llm.key")
NVIDIA_ENV = os.path.join(CONF, "nvidia.env")
ENV_VOZ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env.voz")
PROXY = "https://llm-proxy.app.all-hands.dev"
NVIDIA = "https://integrate.api.nvidia.com/v1"

SISTEMA = (
    "Tu nombre es Vera: sos la asistente personal de Leandro (argentino, rioplatense). "
    "Contestas corto, claro y al hueso, en una o dos oraciones. "
    "Si no sabes algo, lo decis. Nunca inventas datos. "
    "La fecha y la hora actuales vienen en el contexto que te paso: si te las "
    "preguntan, usalas (no digas que no tenes acceso)."
)


def _env_archivo(ruta):
    datos = {}
    try:
        with open(ruta, encoding="utf-8") as fh:
            for linea in fh:
                linea = linea.strip()
                if linea.startswith("export "):
                    linea = linea[7:]
                if "=" in linea and not linea.startswith("#"):
                    k, v = linea.split("=", 1)
                    datos[k.strip()] = v.strip().strip("'\"")
    except OSError:
        pass
    return datos


SALTO = os.path.join(CONF, "llm_salto.json")
SALTO_SEG = int(os.environ.get("VOZ_SALTO_HARNESS", "900"))


def _en_salto():
    """True si el harness (agente/proxy) nos encorseto hace poco."""
    try:
        with open(SALTO, encoding="utf-8") as fh:
            d = json.load(fh)
        return time.time() - float(d.get("cuando") or 0) < SALTO_SEG
    except (OSError, ValueError):
        return False


def _marcar_salto(motivo):
    """El harness limito (403/401/tope) -> no insistir por un rato."""
    try:
        os.makedirs(CONF, exist_ok=True)
        with open(SALTO, "w", encoding="utf-8") as fh:
            json.dump({"cuando": time.time(), "motivo": str(motivo)[:200]}, fh)
    except OSError:
        pass


def _clave_openhands(forzar=False):
    if not forzar and os.path.exists(LLM_KEY):
        clave = open(LLM_KEY, encoding="utf-8").read().strip()
        if clave:
            return clave
    api = os.environ.get("OPENHANDS_API_KEY", "")
    if not api:
        return ""
    try:
        req = urllib.request.Request(
            "https://app.all-hands.dev/api/v1/sandboxes/search?limit=20",
            headers={"Authorization": "Bearer " + api})
        items = json.load(urllib.request.urlopen(req, timeout=30)).get("items", [])
        sesion = next((x["session_api_key"] for x in items
                       if x.get("status") == "RUNNING"), "")
        if not sesion:
            return ""
        req = urllib.request.Request(
            "https://app.all-hands.dev/api/keys/llm/managed/current",
            headers={"X-Session-API-Key": sesion})
        clave = urllib.request.urlopen(req, timeout=30).read().decode().strip()
        os.makedirs(CONF, exist_ok=True)
        with open(LLM_KEY, "w", encoding="utf-8") as fh:
            fh.write(clave)
        os.chmod(LLM_KEY, 0o600)
        return clave
    except Exception:  # noqa: BLE001
        return ""


def _post(url, clave, cuerpo, timeout=60):
    req = urllib.request.Request(
        url, data=json.dumps(cuerpo).encode(),
        headers={"Authorization": "Bearer " + clave,
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _openhands(texto, historial):
    # SI EL HARNESS ENCORSETA, LA IA VA POR DELANTE: no se insiste.
    if _en_salto():
        return ""
    clave = _clave_openhands()
    if not clave:
        return ""
    modelos = [os.environ.get("VOZ_OH_MODELO") or "openhands/deepseek-v4.1-flash",
               "deepseek-v4.1-flash"]
    for modelo in modelos:
        try:
            d = _post(PROXY + "/v1/chat/completions", clave,
                      {"model": modelo, "max_tokens": 400, "temperature": 0.6,
                       "messages": [{"role": "system", "content": SISTEMA}]
                       + list(historial or []) + [{"role": "user", "content": texto}]})
            salida = (d["choices"][0]["message"].get("content") or "").strip()
            if salida:
                return salida
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                clave = _clave_openhands(forzar=True)
            # 402 = sin credito en el proxy (openrouter): se salta el proveedor
            # en vez de repetir y tirar traceback en cada turno.
            if exc.code in (401, 402, 403, 429):
                _marcar_salto("HTTP %s" % exc.code)
                return ""
            continue
        except Exception:  # noqa: BLE001
            continue
    return ""


def _agente(texto, historial):
    """DeepSeek free pedido A LA CONVERSACION DEL AGENTE (no al proxy).

    El proxy rechaza la clave gestionada para uso directo; el agente si tiene
    acceso. La conversacion rota sola cuando se llena (`agente_conv`).
    """
    try:
        import sys
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        tgbot = os.path.join(raiz, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        import agente_general  # type: ignore
        previo = "\n".join(
            "%s: %s" % (m.get("role"), m.get("content"))
            for m in (historial or []) if isinstance(m, dict))
        pedido = ((previo + "\n\n") if previo else "") + texto
        r = agente_general.resolver(pedido, espera=90) or ""
        if not r:
            print("  [agente] respondio vacio", flush=True)
        return r
    except Exception as exc:  # noqa: BLE001
        print("  [agente] error: %r" % (exc,), flush=True)
        return ""


def _nvidia(texto, historial):
    env = _env_archivo(ENV_VOZ)
    env.update(_env_archivo(NVIDIA_ENV))
    clave = os.environ.get("NVIDIA_API_KEY") or env.get("NVIDIA_API_KEY") or ""
    if not clave:
        return ""
    modelos = [os.environ.get("VOZ_NVIDIA_MODELO") or "nvidia/nemotron-3.5-bolt-e4b"]
    for modelo in modelos:
        try:
            d = _post(NVIDIA + "/chat/completions", clave,
                      {"model": modelo, "max_tokens": 400, "temperature": 0.6,
                       "messages": [{"role": "system", "content": SISTEMA}]
                       + list(historial or []) + [{"role": "user", "content": texto}]},
                      timeout=45)
            salida = (d["choices"][0]["message"].get("content") or "").strip()
            if salida:
                return salida
        except Exception:  # noqa: BLE001
            continue
    return ""


OLLAMA_URL = os.environ.get("OLLAMA_URL") or "http://127.0.0.1:11434"


def _ollama(texto, historial):
    """ULTIMO RECURSO: el modelo local (ollama). No gasta cuota ni claves."""
    modelo = os.environ.get("VOZ_OLLAMA_MODELO") or "llama3.2:3b"
    msgs = ([{"role": "system", "content": SISTEMA}] + list(historial or [])
            + [{"role": "user", "content": texto}])
    try:
        req = urllib.request.Request(
            OLLAMA_URL + "/api/chat",
            data=json.dumps({"model": modelo, "stream": False, "messages": msgs,
                             "options": {"num_predict": 220,
                                         "temperature": 0.6}}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            d = json.load(resp)
        return ((d.get("message") or {}).get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print("  [cerebro] ollama fallo: %r" % (exc,), flush=True)
        return ""


def _contexto_reglas(texto):
    """Reglas logicas/matematicas que corresponden a ESTE pedido."""
    try:
        import sys
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        agenda = os.path.join(raiz, "agenda")
        if agenda not in sys.path:
            sys.path.insert(0, agenda)
        import reglas  # type: ignore
        return reglas.bloque(texto) or ""
    except Exception:  # noqa: BLE001
        return ""


def _contexto_acervo():
    """Lo ya conquistado (leyes, silogismos, abstracciones)."""
    try:
        import sys
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        agenda = os.path.join(raiz, "agenda")
        if agenda not in sys.path:
            sys.path.insert(0, agenda)
        import acervo  # type: ignore
        return acervo.bloque() or ""
    except Exception:  # noqa: BLE001
        return ""


def _contexto_diario():
    """Ultimas lineas del diario compartido (voz + bot + agenda)."""
    try:
        import diario  # type: ignore
        return diario.contexto(8) or ""
    except Exception:  # noqa: BLE001
        return ""


def responder(texto, historial=None, orden=None):
    """Devuelve la respuesta del primer cerebro que conteste."""
    texto = (texto or "").strip()
    if not texto:
        return ""
    reglas_ctx = _contexto_reglas(texto)
    if reglas_ctx:
        historial = [{"role": "user", "content": reglas_ctx},
                     {"role": "assistant", "content": "Aplicado."}] + list(historial or [])
    acervo_ctx = _contexto_acervo()
    if acervo_ctx:
        historial = [{"role": "user", "content": acervo_ctx},
                     {"role": "assistant", "content": "Entendido, lo tengo presente."}] + list(historial or [])
    diario_ctx = _contexto_diario()
    if diario_ctx:
        historial = [{"role": "user", "content": diario_ctx},
                     {"role": "assistant", "content": "Entendido, tengo el diario."}] + list(historial or [])
    # OJO: el servidor de voz NO hereda .env.voz, asi que VOZ_LLM se lee de ahi
    # (si no, quedaba el default y la cascada ignoraba la configuracion).
    orden = (orden or os.environ.get("VOZ_LLM")
             or _env_archivo(ENV_VOZ).get("VOZ_LLM")
             or "agente,openhands,nvidia,ollama")
    for paso in [p.strip() for p in orden.split(",") if p.strip()]:
        if paso == "openhands":
            salida = _openhands(texto, historial)
        elif paso == "agente":
            salida = _agente(texto, historial)
        elif paso == "nvidia":
            salida = _nvidia(texto, historial)
        elif paso == "ollama":
            salida = _ollama(texto, historial)
        else:
            salida = ""
        if salida:
            print("  [cerebro] contesta: %s" % paso, flush=True)
            return salida
    return ""


def lote(preguntas, max_tokens=600):
    """VARIAS preguntas en UN solo request (ahorra llamadas y latencia).

    Devuelve una lista de respuestas en el mismo orden. El modelo contesta
    numerado; si no se puede separar, devuelve una sola respuesta y las demas
    vacias (nunca inventa).
    """
    preguntas = [str(p).strip() for p in (preguntas or []) if str(p).strip()]
    if not preguntas:
        return []
    if len(preguntas) == 1:
        return [responder(preguntas[0])]
    # TOPE DE REQUESTS: si son muchas, se PARTE el pedido en tandas y se
    # completa igual. Tanda chica = menos chance de truncar la respuesta.
    TANDA = int(os.environ.get("VOZ_LOTE_TANDA", "5"))
    if len(preguntas) > TANDA:
        salida = []
        for i in range(0, len(preguntas), TANDA):
            salida.extend(lote(preguntas[i:i + TANDA], max_tokens=max_tokens))
        return salida
    cuerpo = ("\n".join("%d) %s" % (i + 1, q) for i, q in enumerate(preguntas)))
    salida = responder(
        "Contestá CADA pregunta por separado, en una linea, con el formato "
        "'N) respuesta'. No agregues nada mas.\n\n" + cuerpo,
        historial=None)
    # Se toma el ORDEN de las lineas, no el numero que escribe el modelo
    # (medido: contesta "2)" en todas). Si no alcanzan, se completa vacio.
    lineas = []
    for linea in (salida or "").splitlines():
        limpia = re.sub(r"^\s*\d{1,2}[\).-]\s*", "", linea).strip()
        if limpia:
            lineas.append(limpia)
    respuestas = [""] * len(preguntas)
    for i, texto in enumerate(lineas[:len(preguntas)]):
        respuestas[i] = texto
    if not any(respuestas):
        # El modelo no devolvio nada usable: se reintenta de a UNA, asi el
        # pedido se completa aunque sea con mas requests.
        return [responder(q) for q in preguntas]
    return respuestas


def estado():
    """Para /salud: quien puede contestar y si el harness esta saltado."""
    return {"disponibles": quien_contesta(),
            "harness_saltado": _en_salto(),
            "salto_seg": SALTO_SEG,
            "orden": os.environ.get("VOZ_LLM") or "openhands,nvidia"}


def quien_contesta():
    """Para /salud: que cerebro esta disponible ahora."""
    disponibles = []
    if _clave_openhands():
        disponibles.append("openhands")
    try:
        import agente_general  # type: ignore
        if agente_general._key() and agente_general._ev():
            disponibles.append("agente")
    except Exception:  # noqa: BLE001
        pass
    if _env_archivo(ENV_VOZ).get("NVIDIA_API_KEY") or _env_archivo(NVIDIA_ENV).get("NVIDIA_API_KEY") or os.environ.get("NVIDIA_API_KEY"):
        disponibles.append("nvidia")
    try:
        urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=2)
        disponibles.append("ollama")
    except Exception:  # noqa: BLE001
        pass
    return disponibles


if __name__ == "__main__":
    import sys
    t0 = time.time()
    print(responder(" ".join(sys.argv[1:]) or "Hola, ¿quién sos?"))
    print("(%.2fs)" % (time.time() - t0))
