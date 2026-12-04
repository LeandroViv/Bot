"""Nucleo de la radio IA, importable desde el servidor de voz.

Genera con MusicGen (IA de Meta) en background y sirve los bloques en orden,
sin cortes. Se puede diseñar cambiando ESTACIONES: cada una es un prompt.

Medido en este sandbox: 0.13 s de audio por segundo de reloj. Por eso se
PRE-GENERA (no en vivo) y se guarda en disco: los bloques ya hechos se reusan.
"""
import io
import os
import queue
import threading
import time
import wave

import numpy as np

DIR_PISTAS = os.environ.get("DIR_PISTAS_IA", "/tmp/radio_ia_pistas")
os.makedirs(DIR_PISTAS, exist_ok=True)

ESTACIONES = {
    "lofi": {"nombre": "Lo-fi para estudiar",
             "prompt": "lofi hip hop instrumental, mellow piano, warm vinyl crackle, 80 bpm",
             "seg": 30},
    "ambient": {"nombre": "Ambient para respirar",
                "prompt": "ambient drone, soft pads, no drums, calm and spacious, 60 bpm",
                "seg": 30},
    "foco": {"nombre": "Foco profundo",
             "prompt": "minimal electronic, steady pulse, soft synth arpeggio, no vocals, 70 bpm",
             "seg": 30},
    "blues": {"nombre": "Blues de garage",
              "prompt": "slow blues guitar, warm tube amp, lazy shuffle drums, 70 bpm",
              "seg": 30},
    "chill": {"nombre": "Chill de tarde",
              "prompt": "chillout electronic, smooth bass, light percussion, sunny, 90 bpm",
              "seg": 30},
}

_lock = threading.Lock()
_colas = {}
_hilos = {}
_estado = {"estacion": os.environ.get("ESTACION_IA", "lofi"),
           "generando": None, "error": None, "generados": 0}
_modelo = None
_modelo_lock = threading.Lock()


def _cargar():
    global _modelo
    with _modelo_lock:
        if _modelo is None:
            import torch
            from transformers import AutoProcessor, MusicgenForConditionalGeneration
            torch.set_num_threads(int(os.environ.get("HILOS_IA", "4")))
            proc = AutoProcessor.from_pretrained("facebook/musicgen-small")
            mod = MusicgenForConditionalGeneration.from_pretrained(
                "facebook/musicgen-small", dtype=torch.float32)
            mod.eval()
            _modelo = (proc, mod)
        return _modelo


def _wav_a_mp3(wav_bytes):
    import av
    cont = av.open(io.BytesIO(wav_bytes))
    trozos, sr = [], None
    for fr in cont.decode(audio=0):
        sr = fr.sample_rate
        x = fr.to_ndarray()
        if x.ndim > 1:
            x = x.mean(axis=0)
        trozos.append(x)
    cont.close()
    a = np.concatenate(trozos).astype(np.float32)
    if np.abs(a).max() > 1.5:
        a /= 32768.0
    if sr != 44100:
        n = int(len(a) * 44100 / sr)
        a = a[(np.arange(n) * sr / 44100).astype(int)]
    buf = io.BytesIO()
    out = av.open(buf, mode="w", format="mp3")
    st = out.add_stream("libmp3lame", rate=44100)
    st.bit_rate = 128000
    st.layout = "mono"
    pcm = (np.clip(a, -1, 1) * 32767).astype(np.int16)
    fr = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
    fr.sample_rate = 44100
    for p in st.encode(fr):
        out.mux(p)
    for p in st.encode(None):
        out.mux(p)
    out.close()
    return buf.getvalue()


def generar(estacion):
    """Genera UN bloque de 30 s con IA y devuelve los bytes MP3."""
    import torch
    e = ESTACIONES[estacion]
    proc, mod = _cargar()
    sr = mod.config.audio_encoder.sampling_rate
    entradas = proc(text=[e["prompt"]], padding=True, return_tensors="pt")
    t0 = time.time()
    with torch.no_grad():
        audio = mod.generate(**entradas, max_new_tokens=e["seg"] * 50,
                             do_sample=True, temperature=0.9, guidance_scale=3.0)
    a = audio[0, 0].numpy()
    dt = time.time() - t0
    print("  [ia] %s: %.0f s reloj -> %.1f s audio"
          % (estacion, dt, len(a) / sr), flush=True)
    pcm = (np.clip(a, -1, 1) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return _wav_a_mp3(buf.getvalue())


def _disco(est, i):
    return os.path.join(DIR_PISTAS, "%s_%03d.mp3" % (est, i))


def _productor(est):
    i = 0
    while True:
        ruta = _disco(est, i)
        if os.path.exists(ruta) and os.path.getsize(ruta) > 50000:
            mp3 = open(ruta, "rb").read()
        else:
            _estado["generando"] = est
            try:
                mp3 = generar(est)
                open(ruta, "wb").write(mp3)
                _estado["generados"] += 1
                _estado["error"] = None
            except Exception as exc:  # noqa: BLE001
                _estado["error"] = str(exc)[:200]
                time.sleep(15)
                continue
            finally:
                _estado["generando"] = None
        q = _cola(est)
        try:
            q.put(mp3, timeout=900)
        except queue.Full:
            pass
        i += 1


def _cola(est):
    with _lock:
        if est not in _colas:
            _colas[est] = queue.Queue(maxsize=8)
        return _colas[est]


def _asegurar_productor(est):
    with _lock:
        h = _hilos.get(est)
        if h and h.is_alive():
            return
        t = threading.Thread(target=_productor, args=(est,), daemon=True,
                             name="ia-" + est)
        _hilos[est] = t
        t.start()


def estacion_actual():
    return _estado["estacion"]


def estado(est=None):
    est = est or _estado["estacion"]
    return {"estacion": est, "sonando": _estado["estacion"],
            "generando": _estado["generando"], "error": _estado["error"],
            "generados": _estado["generados"], "en_cola": _cola(est).qsize(),
            "bloques": len([f for f in os.listdir(DIR_PISTAS)
                            if f.startswith(est + "_")])}


def stream(est):
    """Genera los bytes MP3 en orden, sin cortar (para el stream HTTP)."""
    _asegurar_productor(est)
    with _lock:
        _estado["estacion"] = est
    q = _cola(est)
    # ANTES del primer bloque real NO se manda nada: un frame de silencio suelto
    # al principio hace que varios decodificadores tiren "Invalid data". El
    # primer bloque tarda ~4 min, asi que el reproductor espera.
    primero = None
    while primero is None:
        try:
            primero = q.get(timeout=30)
        except queue.Empty:
            if _estado.get("error"):
                return
    yield primero
    while True:
        try:
            yield q.get(timeout=20)
        except queue.Empty:
            # ya hay audio previo: el silencio es valido y no corta el stream
            yield b"\xff\xfb\x90\x64" + b"\x00" * 413
