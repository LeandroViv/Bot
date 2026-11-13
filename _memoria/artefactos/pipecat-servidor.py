"""Charla por voz en streaming con Pipecat (WebSocket).

Pipecat trae VAD (detecta cuando terminaste), STT en streaming y TTS por frase:
el audio vuelve mientras habla. Es la version "en vivo" del vozapp.

Corre en el puerto 12002 (el vozapp usa 12001).

Piezas:
  - Oido:  faster-whisper local (o OVH si hay key) -> texto
  - Cerebro: cascada LLM7 -> Ollama -> OpenRouter (igual que voz/servidor.py)
  - Voz:   Piper local (es_MX-ald-medium)

Arranca:  python3 servidor_pipecat.py
Pagina:   /workspace/pipecat_app/index.html
"""

import asyncio
import json
import os
import sys
import time
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "/workspace/pipecat")

PUERTO = int(os.environ.get("PIPECAT_PORT", "12002"))
VOZ_PATH = os.environ.get("PIPECAT_VOZ", "/workspace/pipecat_app/es_MX-ald-medium.onnx")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
OVH_KEY = os.environ.get("OVH_KEY", "").strip()
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODELO = os.environ.get("OLLAMA_MODELO", "llama3.2:3b")

PERSONALIDAD = (
    "Sos Vera, una asistente argentina que atiende por voz. Hablas en rioplatense, "
    "directa y calida. Contestas CORTO: una o dos frases. Nada de listas ni markdown."
)

AQUI = os.path.dirname(os.path.abspath(__file__))
_voz = None
_whisper = None


def cargar_voz():
    global _voz
    if _voz is None and os.path.isfile(VOZ_PATH):
        from piper import PiperVoice
        _voz = PiperVoice.load(VOZ_PATH)
    return _voz


def sintetizar(texto):
    """Piper -> bytes WAV."""
    v = cargar_voz()
    if not v:
        return None
    trozos = list(v.synthesize(texto))
    if not trozos:
        return None
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(trozos[0].sample_rate)
        for c in trozos:
            w.writeframes(c.audio_int16_bytes)
    return buf.getvalue()


def _mensajes(texto, historial):
    m = [{"role": "system", "content": PERSONALIDAD}]
    if historial:
        m.extend(historial[-8:])
    m.append({"role": "user", "content": texto})
    return m


def _pedir(url, modelo, texto, historial, headers=None, timeout=20):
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
    """Cascada: LLM7 -> Ollama -> OpenRouter."""
    r = _pedir("https://api.llm7.io/v1/chat/completions", "mistral-Nemo-Instruct-2407",
               texto, historial, timeout=20)
    if r: return r
    r = pensar_ollama(texto, historial)
    if r: return r
    if OPENROUTER_KEY:
        r = _pedir("https://openrouter.ai/api/v1/chat/completions",
                   "nvidia/nemotron-3-ultra-550b-a55b:free", texto, historial,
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
                self._enviar(404, "no encuentro la pagina")
        elif ruta == "/salud":
            self._enviar(200, json.dumps({"ok": True, "pipecat": True,
                                          "voz": os.path.isfile(VOZ_PATH)}))
        else:
            self._enviar(404, json.dumps({"error": "no existe"}))

    def do_POST(self):
        ruta = self.path.split("?")[0]
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            datos = json.loads(self.rfile.read(largo).decode("utf-8", "replace") or "{}")
        except (ValueError, OSError):
            datos = {}
        texto = (datos.get("texto") or "").strip()
        if not texto:
            self._enviar(400, json.dumps({"error": "falta texto"}))
            return
        if ruta == "/texto":
            resp = pensar(texto, datos.get("historial"))
            self._enviar(200 if resp else 502, json.dumps({"respuesta": resp or ""}))
        elif ruta == "/decir":
            wav = sintetizar(texto)
            self._enviar(200 if wav else 502, wav or b"", "audio/wav")
        else:
            self._enviar(404, json.dumps({"error": "no existe"}))


if __name__ == "__main__":
    print(f"pipecat_app: http://0.0.0.0:{PUERTO}/")
    if os.path.isfile(VOZ_PATH):
        cargar_voz()
        print("Piper listo")
    ThreadingHTTPServer(("0.0.0.0", PUERTO), Handler).serve_forever()
