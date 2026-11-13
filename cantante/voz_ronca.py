"""Voz ronca de cantante: Piper + efectos (numpy puro, sin ffmpeg)."""
import io, os, sys, wave
import numpy as np
sys.path.insert(0, "/workspace/voz")
from piper import PiperVoice
VOZ = "/workspace/voz/voices/es_MX-ald-medium.onnx"


def leer_wav(datos):
    with wave.open(io.BytesIO(datos)) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return x.astype(np.float32) / 32768.0, sr


def a_wav(x, sr):
    x = np.clip(x, -1, 1)
    pcm = (x * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def cambio_pitch(x, factor):
    n = int(len(x) / factor)
    idx = np.linspace(0, len(x) - 1, n)
    return np.interp(idx, np.arange(len(x)), x).astype(np.float32)


def pasa_altos(x, a):
    y = np.copy(x); prev = 0.0
    for i in range(1, len(y)):
        prev = a * (prev + y[i] - y[i - 1]); y[i] = prev
    return y


def pasa_bajos(x, a):
    y = np.copy(x); prev = 0.0
    for i in range(len(y)):
        prev = prev + a * (y[i] - prev); y[i] = prev
    return y


def ronca(x, sr):
    x = cambio_pitch(x, 0.82)                  # mas grave
    x = np.tanh(x * 1.9) / np.tanh(1.9)        # aspereza
    x = 0.72 * x + 0.55 * pasa_bajos(x, 0.10)  # cuerpo
    ruido = pasa_altos(np.random.normal(0, 1, len(x)).astype(np.float32), 0.95)
    x = x + 0.045 * ruido                      # aire de garganta
    pico = np.max(np.abs(x)) or 1.0
    return (x / pico * 0.95).astype(np.float32)


def main():
    texto = sys.argv[1] if len(sys.argv) > 1 else (
        "Che, aca estoy. Soy un cantante de voz ronca, de esos que vivieron mucho. "
        "Te canto una milonga si queres, pero con esta garganta, despacio.")
    salida = sys.argv[2] if len(sys.argv) > 2 else "/workspace/cantante/ronca.wav"
    voz = PiperVoice.load(VOZ)
    trozos = list(voz.synthesize(texto))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(trozos[0].sample_rate)
        for c in trozos:
            w.writeframes(c.audio_int16_bytes)
    x, sr = leer_wav(buf.getvalue())
    x = np.interp(np.linspace(0, len(x)-1, int(len(x)*1.12)), np.arange(len(x)), x).astype(np.float32)
    y = ronca(x, sr)
    open(salida, "wb").write(a_wav(y, sr))
    print("generado:", salida, "=", round(len(y)/sr, 1), "s")


if __name__ == "__main__":
    main()
