"""Servidor de la charla por voz tipo telefonica: pagina + cerebro + voz Piper.

- El OIDO corre en el navegador (Web Speech API): es instantaneo, gratis y es lo
  que permite el BARGE-IN (si hablas encima, se corta el agente).
- La VOZ sale de aca, con Piper local (voz argentina). Mejor calidad que la del
  navegador y no cuesta nada.
- El CEREBRO es un modelo gratis de OpenRouter, con fallback entre modelos.

Endpoints:
  GET  /            -> la pagina
  POST /texto       -> {"texto":"..."} -> {"respuesta":"..."}
  POST /decir       -> {"texto":"..."} -> WAV (audio/wav)
  GET  /salud       -> {"ok":true, "cerebro":bool, "voz":bool}
"""

import io
import json
import os
import urllib.request
import uuid
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PUERTO = int(os.environ.get("PUERTO", "12001"))
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
VOZ_PATH = os.environ.get("VOZ_PATH", "/workspace/voz/voices/es_MX-ald-medium.onnx")

MODELOS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
]

PERSONALIDAD = (
    "Sos Vera, una asistente argentina que atiende por telefono. Hablas en "
    "rioplatense, directa y calida. Contestas CORTO: una o dos frases, como en "
    "una llamada real. Nada de listas, markdown ni emojis, porque se escucha en "
    "voz alta. Si no entendes algo, pedis que te lo repitan."
)

AQUI = os.path.dirname(os.path.abspath(__file__))
_voz = None


def cargar_voz():
    """Carga Piper una sola vez (tarda ~1.5s)."""
    global _voz
    if _voz is None and os.path.isfile(VOZ_PATH):
        from piper import PiperVoice
        _voz = PiperVoice.load(VOZ_PATH)
    return _voz


def sintetizar(texto):
    """Devuelve los bytes de un WAV con la voz Piper, o None."""
    v = cargar_voz()
    if not v:
        return None
    trozos = list(v.synthesize(texto))
    if not trozos:
        return None
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(trozos[0].sample_rate)
        for c in trozos:
            w.writeframes(c.audio_int16_bytes)
    return buf.getvalue()


OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODELO = os.environ.get("OLLAMA_MODELO", "llama3.2:3b")
LLM7_URL = "https://api.llm7.io/v1/chat/completions"
OVH_URL = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions"
OVH_KEY = os.environ.get("OVH_KEY", "").strip()


def transcribir_ovh(wav_bytes):
    """Oido por OVH (whisper-large-v3-turbo). Gratis. Recibe WAV, devuelve texto."""
    if not OVH_KEY:
        return None
    limite = "----ovh" + uuid.uuid4().hex
    partes = []
    for nombre, valor in (("model", "whisper-large-v3-turbo"),
                          ("language", "es"),
                          ("response_format", "json")):
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode())
    partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="audio.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode())
    partes.append(wav_bytes)
    partes.append(f'\r\n--{limite}--\r\n'.encode())
    cuerpo = b"".join(partes)
    req = urllib.request.Request(
        "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/audio/transcriptions",
        data=cuerpo, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={limite}",
                 "X-OVH-Api-Key": OVH_KEY})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        return (d.get("text") or "").strip() or None
    except Exception as exc:  # noqa: BLE001
        print(f"  [ovh-oido] fallo: {exc!r}")
        return None


def _mensajes(texto, historial):
    m = [{"role": "system", "content": PERSONALIDAD}]
    if historial:
        m.extend(historial[-8:])
    m.append({"role": "user", "content": texto})
    return m


def _pedir(url, modelo, texto, historial, headers=None, timeout=25):
    """Un pedido a una API compatible con OpenAI. Devuelve el texto o None."""
    cuerpo = json.dumps({"model": modelo, "messages": _mensajes(texto, historial),
                         "max_tokens": 300, "stream": False}).encode()
    h = {"Content-Type": "application/json"}
    if headers:
        h.update(headers)
    try:
        req = urllib.request.Request(url, data=cuerpo, method="POST", headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        return (d["choices"][0]["message"].get("content") or "").strip() or None
    except Exception as exc:  # noqa: BLE001
        print(f"  [{modelo}] fallo: {exc!r}")
        return None


def pensar_ollama(texto, historial=None):
    """Cerebro local: SIN TOPES (corre en la CPU propia)."""
    cuerpo = json.dumps({"model": OLLAMA_MODELO, "messages": _mensajes(texto, historial),
                         "stream": False, "think": False}).encode()
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=cuerpo, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        return (d.get("message", {}).get("content") or "").strip() or None
    except Exception as exc:  # noqa: BLE001
        print(f"  [ollama] fallo: {exc!r}")
        return None


def pensar(texto, historial=None):
    """Cascada de cerebros gratis. El primero que responda gana.

    1. LLM7 'turbo'  -> anonimo, ~1.6s (con tope por minuto)
    2. OVH Llama 70B -> anonimo, ~1s   (2/min sin key)
    3. Ollama local  -> SIN TOPES, ~2-3s (siempre responde)
    4. OpenRouter    -> ultimo respaldo
    """
    r = _pedir(LLM7_URL, "turbo", texto, historial, timeout=20)
    if r: return r
    r = _pedir(OVH_URL, "Meta-Llama-3_3-70B-Instruct", texto, historial,
               headers=({"X-OVH-Api-Key": OVH_KEY} if OVH_KEY else None), timeout=20)
    if r: return r
    r = pensar_ollama(texto, historial)
    if r: return r
    if not OPENROUTER_KEY: return None
    for modelo in MODELOS:
        r = _pedir(f"{OPENROUTER_BASE}/chat/completions", modelo, texto, historial,
                   headers={"Authorization": f"Bearer {OPENROUTER_KEY}"}, timeout=60)
        if r: return r
    return None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _enviar(self, code, cuerpo, tipo="application/json; charset=utf-8"):
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(cuerpo)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()

    def do_GET(self):
        ruta = self.path.split("?")[0]
        if ruta in ("/", "/index.html"):
            try:
                with open(os.path.join(AQUI, "index.html"), "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, json.dumps({"error": "no encuentro la pagina"}))
        elif ruta.startswith("/cheq"):
            rel = ruta[len("/cheq"):].lstrip("/") or "index.html"
            try:
                with open(os.path.join(AQUI, "cheq", rel), "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre la pagina")
        elif ruta == "/salud":
            self._enviar(200, json.dumps({
                "ok": True,
                "cerebro": True, "ollama": OLLAMA_MODELO, "cascada": "llm7->ovh->ollama->openrouter",
                "voz": os.path.isfile(VOZ_PATH), "oido_ovh": bool(OVH_KEY),
            }))
        else:
            self._enviar(404, json.dumps({"error": "no existe"}))

    def _cuerpo_json(self):
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(largo).decode("utf-8", "replace") or "{}")
        except (ValueError, OSError):
            return {}

    def do_POST(self):
        ruta = self.path.split("?")[0]
        datos = self._cuerpo_json()
        texto = (datos.get("texto") or "").strip()
        if not texto:
            self._enviar(400, json.dumps({"error": "falta texto"}))
            return

        if ruta == "/oido":
            try:
                largo = int(self.headers.get("Content-Length") or 0)
                wav = self.rfile.read(largo)
            except (ValueError, OSError):
                wav = b""
            if len(wav) < 100:
                self._enviar(400, json.dumps({"error": "audio vacio"}))
                return
            texto = transcribir_ovh(wav)
            if texto is None:
                self._enviar(502, json.dumps({"error": "el oido no respondio"}))
                return
            self._enviar(200, json.dumps({"texto": texto}))
            return
        if ruta == "/texto":
            resp = pensar(texto, datos.get("historial"))
            if resp is None:
                self._enviar(502, json.dumps({"error": "el cerebro no respondio"}))
                return
            self._enviar(200, json.dumps({"respuesta": resp}))
        elif ruta == "/decir":
            try:
                wav = sintetizar(texto)
            except Exception as exc:  # noqa: BLE001
                print(f"voz fallo: {exc!r}")
                wav = None
            if not wav:
                self._enviar(502, json.dumps({"error": "la voz no respondio"}))
                return
            self._enviar(200, wav, "audio/wav")
        else:
            self._enviar(404, json.dumps({"error": "no existe"}))


if __name__ == "__main__":
    print(f"voz: http://0.0.0.0:{PUERTO}/  (cerebro={'si' if OPENROUTER_KEY else 'NO'}, "
          f"voz={'si' if os.path.isfile(VOZ_PATH) else 'NO'})")
    if os.path.isfile(VOZ_PATH):
        print("precalentando Piper…")
        cargar_voz()
        print("Piper listo")
    ThreadingHTTPServer(("0.0.0.0", PUERTO), Handler).serve_forever()
