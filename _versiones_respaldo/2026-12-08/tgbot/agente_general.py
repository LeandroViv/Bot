"""El AGENTE de Vera: la conversacion de OpenHands que ejecuta los comandos.

POR QUE EL AGENTE Y NO EL MODELO DIRECTO: `openhands/deepseek-v4.1-flash` lo
sirve `llm-proxy.app.all-hands.dev`, que rechaza la clave gestionada para uso
directo (403 "not available for this API key"). El unico camino al DeepSeek
free es pedirselo a una conversacion del agent-server, que si tiene acceso.

Este modulo expone lo minimo que necesitan los demas:
  _key()      -> session_api_key del sandbox (cambia en cada reciclado)
  _ev()       -> URL de eventos de la conversacion del agente
  pedir()     -> manda un texto y devuelve la respuesta del agente
  resolver()  -> igual que pedir, para encargos con comandos

La conversacion vive en `agente_conv`: si se acerca al tope de contexto, se
rota sola a una nueva dentro del MISMO sandbox.
"""
import json
import os
import time
import urllib.error
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYFILE = os.path.join(RAIZ, "agenda", "agente.key")
API = "https://app.all-hands.dev/api/v1"
_MARCA = "%Y-%m-%dT%H:%M:%S"


def _token_api():
    return os.environ.get("OPENHANDS_API_KEY", "").strip()


def _clave(forzar=False):
    """session_api_key del sandbox, fresca (se guarda en agenda/agente.key).

    `forzar=True` ignora la cache: la key CAMBIA en cada reciclado del sandbox
    y la vieja da 401 (eso dejaba el cerebro mudo).
    """
    if not forzar:
        try:
            with open(KEYFILE, encoding="utf-8") as fh:
                k = fh.read().strip()
            if k:
                return k
        except OSError:
            pass
    tok = _token_api()
    if not tok:
        return ""
    try:
        r = urllib.request.Request("%s/sandboxes/search?limit=20" % API,
                                   headers={"Authorization": "Bearer " + tok})
        with urllib.request.urlopen(r, timeout=30) as resp:
            items = json.loads(resp.read().decode("utf-8", "replace")).get("items", [])
        vivo = next((x for x in items if x.get("status") == "RUNNING"), None)
        if not vivo:
            return ""
        clave = (vivo.get("session_api_key") or "").strip()
        if clave:
            os.makedirs(os.path.dirname(KEYFILE), exist_ok=True)
            with open(KEYFILE, "w", encoding="utf-8") as fh:
                fh.write(clave)
            os.chmod(KEYFILE, 0o600)
        return clave
    except Exception:  # noqa: BLE001
        return ""


_key = _clave  # alias historico: agente_llm llama _ag._key()


def _base():
    """URL del agent-server (port 60000 del sandbox)."""
    fijo = os.environ.get("AGENT_SERVER_URL", "").strip()
    if fijo:
        return fijo.rstrip("/")
    tok = _token_api()
    if not tok:
        return ""
    try:
        r = urllib.request.Request("%s/sandboxes/search?limit=20" % API,
                                   headers={"Authorization": "Bearer " + tok})
        with urllib.request.urlopen(r, timeout=30) as resp:
            items = json.loads(resp.read().decode("utf-8", "replace")).get("items", [])
        vivo = next((x for x in items if x.get("status") == "RUNNING"), None)
        for u in (vivo or {}).get("exposed_urls") or []:
            if u.get("name") == "AGENT_SERVER":
                return u["url"].rstrip("/")
    except Exception:  # noqa: BLE001
        pass
    return ""


def _conv(clasificador=False):
    """La conversacion a usar (rota sola si se lleno)."""
    try:
        import agente_conv
        if clasificador:
            return agente_conv.clasificador()
        return agente_conv.rotar_si_hace_falta()
    except Exception:  # noqa: BLE001
        return ""


def _ev(clasificador=False, conv=""):
    """URL de eventos de la conversacion."""
    base = _base()
    conv = conv or _conv(clasificador)
    if not (base and conv):
        return ""
    return "%s/api/conversations/%s/events" % (base, conv)


def _texto(evento):
    c = (evento.get("llm_message") or {}).get("content") or []
    return " ".join(str(x.get("text") or "") for x in c
                    if isinstance(x, dict)).strip()


def pedir(texto, espera=60, clasificador=False, conv=""):
    """Manda `texto` al agente y devuelve lo que contesta ("" si no pudo)."""
    texto = (texto or "").strip()
    if not texto:
        return ""
    clave = _clave()
    ev = _ev(clasificador, conv)
    if not (clave and ev):
        return ""
    marca = time.strftime(_MARCA)
    cuerpo = json.dumps({"role": "user",
                         "content": [{"type": "text", "text": texto}],
                         "run": True}).encode()
    def _mandar(k):
        return urllib.request.urlopen(urllib.request.Request(
            ev, data=cuerpo, method="POST",
            headers={"X-Session-API-Key": k,
                     "Content-Type": "application/json"}), timeout=espera).read()

    try:
        _mandar(clave)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            # la session key roto: se pide de nuevo y se reintenta una vez
            clave = _clave(forzar=True)
            try:
                _mandar(clave)
            except Exception as exc2:  # noqa: BLE001
                print("  [agente] POST fallo: %r" % (exc2,))
        else:
            print("  [agente] POST fallo: %r" % (exc,))
    except Exception as exc:  # noqa: BLE001
        print("  [agente] POST fallo: %r" % (exc,))
    url = ev + "/search?limit=8&sort_order=TIMESTAMP_DESC"
    limite = time.time() + espera
    while time.time() < limite:
        time.sleep(1)
        try:
            r = urllib.request.Request(url, headers={"X-Session-API-Key": clave})
            with urllib.request.urlopen(r, timeout=15) as resp:
                items = json.loads(resp.read().decode("utf-8", "replace")).get("items", [])
        except Exception:  # noqa: BLE001
            continue
        for e in items:
            if e.get("kind") != "MessageEvent" or e.get("source") != "agent":
                continue
            if str(e.get("timestamp") or "") < marca:
                continue
            t = _texto(e)
            if t:
                return t
    return ""


def resolver(encargo, espera=180):
    """Encargo con comandos: el agente ejecuta y contesta con el resultado."""
    return pedir(encargo, espera=espera)


def clasificar(consulta, sistema="", espera=60):
    """Pregunta corta al clasificador (DeepSeek free, conversacion aparte)."""
    cuerpo = ("[PEDIDO INTERNO: contesta SOLO lo que se pide, en una linea, "
              "sin usar herramientas ni explicar]\n\n"
              + (sistema.strip() + "\n\n" if sistema else "")
              + "ENTRADA: " + consulta.strip())
    return pedir(cuerpo, espera=espera, clasificador=True)
