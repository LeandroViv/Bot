
"""Genera los DOS tonos de Vera. Limite de Telegram: <= 5s y <= 300 KB.

1) ringtone.*  -> RING DE LLAMADA. Lo usa la Mini App cuando entra una llamada.
                  Suena a telefono: dos pulsos de 440+480 Hz.
2) tono.*      -> TONO DE MENSAJE. Para el mensaje comun de Telegram (aviso).
                  Mas suave y distinto, para no confundir con la llamada.

Uso:  python3 gen_ring.py
"""
import os
import numpy as np
import soundfile as sf

SR = 44100


def tono(dur, freqs, amp=0.85, sr=SR):
    """Un pulso: suma de senoidales con fundido corto (evita clicks)."""
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    s = sum(np.sin(2 * np.pi * f * t) for f in freqs) / len(freqs)
    n = int(sr * 0.012)
    env = np.ones_like(s)
    env[:n] = np.linspace(0, 1, n)
    env[-n:] = np.linspace(1, 0, n)
    return (s * amp * env).astype(np.float32)


def silencio(dur, sr=SR):
    return np.zeros(int(sr * dur), dtype=np.float32)


# --- 1) RING DE LLAMADA (4.5s): ring 1s | 1.25s | ring 1s | 1.25s ---
ring_llamada = np.concatenate([
    tono(1.0, [440, 480]),
    silencio(1.25),
    tono(1.0, [440, 480]),
    silencio(1.25),
])


# --- 2) TONO DE MENSAJE (3.2s): campanita suave, distinta del ring ---
def nota(f, dur, amp=0.6):
    """Nota con armonico y decaimiento: suena a campanita."""
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t)
    env = np.exp(-3.0 * t) * (1 - np.exp(-60.0 * t))
    return (s * amp * env).astype(np.float32)


tono_mensaje = np.concatenate([
    nota(1174.7, 0.45),   # D6
    silencio(0.06),
    nota(1760.0, 0.75),   # A6
    silencio(1.6),
])
tono_mensaje = (tono_mensaje / max(1e-9, np.abs(tono_mensaje).max()) * 0.75).astype(np.float32)


def guardar(nombre, datos):
    for fmt, ext, sub in (("OGG", "ogg", "VORBIS"), ("MP3", "mp3", None)):
        ruta = f"/workspace/voz/{nombre}.{ext}"
        if sub:
            sf.write(ruta, datos, SR, format=fmt, subtype=sub)
        else:
            sf.write(ruta, datos, SR, format=fmt)
        kb = os.path.getsize(ruta) / 1024
        marca = "OK" if kb <= 300 else "SE PASA!"
        print(f"  {nombre}.{ext}: {len(datos)/SR:.2f}s  {kb:.1f} KB  [{marca}]")


if __name__ == "__main__":
    print("Ring de LLAMADA (Mini App):")
    guardar("ringtone", ring_llamada)
    print("Tono de MENSAJE (Telegram):")
    guardar("tono", tono_mensaje)
    print("limite Telegram: <= 5s y <= 300 KB")
