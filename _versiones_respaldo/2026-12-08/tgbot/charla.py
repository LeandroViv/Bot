"""Puente al cerebro de Vera: el MISMO que usa la voz.

El bot de Telegram no tiene su propio cerebro: le pega al servidor de voz
(`/texto` y `/oido`). Asi los DOS bots (llamada y mensaje) y la Mini App usan
exactamente el mismo cerebro, las mismas habilidades y el MISMO diario.

Si el servidor de voz esta caido, cae a un cerebro minimo local para no dejar
al usuario sin respuesta.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

# URL del servidor de voz. Por defecto el puerto local (mismo sandbox).
VOZ_URL = os.environ.get("VOZ_URL", "http://127.0.0.1:12001").rstrip("/")
TIMEOUT = float(os.environ.get("VOZ_TIMEOUT", "90"))


def _post_json(ruta, payload, timeout=TIMEOUT):
    datos = json.dumps(payload).encode()
    req = urllib.request.Request(f"{VOZ_URL}{ruta}", data=datos, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def responder(texto, historial=None, canal="telegram"):
    """Le pide al cerebro compartido una respuesta. Devuelve str o None.

    `canal` queda registrado en el diario compartido (voz / telegram / llamada).
    """
    try:
        d = _post_json("/texto", {"texto": texto, "historial": historial or [],
                                  "canal": canal})
        return (d.get("respuesta") or "").strip() or None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"  [charla] el cerebro no respondio ({exc!r}); uso el local")
        return _respuesta_local(texto, historial, canal)


def transcribir(audio_bytes):
    """Manda audio (wav u ogg) a /oido y devuelve el texto transcrito."""
    req = urllib.request.Request(f"{VOZ_URL}/oido", data=audio_bytes, method="POST",
                                 headers={"Content-Type": "audio/wav"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        d = json.loads(r.read().decode("utf-8", "replace") or "{}")
    return (d.get("texto") or "").strip()


def saludar(motivo=None):
    """El saludo fresco (el mismo que usa la Mini App al atender)."""
    ruta = "/saludo" + (f"?motivo={urllib.parse.quote(motivo)}" if motivo else "")
    try:
        with urllib.request.urlopen(f"{VOZ_URL}{ruta}", timeout=30) as r:
            d = json.loads(r.read().decode("utf-8", "replace") or "{}")
        return d.get("saludo") or "Hola, ¿qué tal? Decime."
    except (urllib.error.URLError, OSError, ValueError):
        return "Hola, ¿qué tal? Decime."


def _respuesta_local(texto, historial=None, canal="telegram"):
    """Respaldo si el servidor de voz esta caido: cerebro minimo local.

    Usa el mismo `cerebro` (memoria + cascada NVIDIA/LLM7) para no quedar mudo.
    """
    try:
        import sys
        sys.path.insert(0, "/workspace/voz")
        import servidor as S  # importa funciones, no levanta el server (__main__)
        r = S.pensar(texto, historial)
        if r:
            try:
                import cerebro as C
                C.registrar_turno(texto, r, canal=canal)
            except Exception:  # noqa: BLE001
                pass
            return r
    except Exception as exc:  # noqa: BLE001
        print(f"  [charla] respaldo local fallo: {exc!r}")
    return None


import urllib.parse  # noqa: E402  (usado en saludar)
