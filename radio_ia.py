#!/usr/bin/env python3
"""Genera musica sintetizada a partir de un prompt y la deja lista para la radio.

No usa modelos ni APIs: sintetiza con numpy (osciladores, ruido, filtros,
delays). Cada prompt elige un PRESET (lofi, ambient, techno, cumbia, funk) y una
semilla, asi el mismo prompt da siempre el mismo tema.

Uso:
    python3 radio_ia.py "cumbia electronica para el mate" -o /workspace/subwave/musica
    python3 radio_ia.py --lista            # imprime los presets
"""
import argparse, hashlib, math, os, random, subprocess, sys, tempfile
import numpy as np

SR = 44100

PRESETS = {
    "lofi":    dict(bpm=78,  escala="menor", progresion=[0, 5, 3, 7], drums="lofi",
                    pad="saw", brillo=0.35, vinilo=True, swing=0.12, bajo="sine", melodia=0.5),
    "ambient": dict(bpm=58,  escala="dorian", progresion=[0, 3, 5, 3], drums="none",
                    pad="triangle", brillo=0.5, vinilo=False, swing=0.0, bajo="sine", melodia=0.35),
    "techno":  dict(bpm=128, escala="menor", progresion=[0, 0, 3, 5], drums="four",
                    pad="saw", brillo=0.7, vinilo=False, swing=0.0, bajo="square", melodia=0.4),
    "cumbia":  dict(bpm=96,  escala="menor", progresion=[0, 5, 3, 7], drums="cumbia",
                    pad="triangle", brillo=0.45, vinilo=False, swing=0.08, bajo="sine", melodia=0.6),
    "funk":    dict(bpm=104, escala="dorian", progresion=[0, 3, 5, 3], drums="funk",
                    pad="square", brillo=0.55, vinilo=False, swing=0.18, bajo="square", melodia=0.55),
}

PALABRAS = [
    ("cumbia", "cumbia"), ("lofi", "lofi"), ("lo-fi", "lofi"), ("chill", "lofi"),
    ("estudiar", "lofi"), ("mate", "cumbia"), ("techno", "techno"), ("techo", "techno"),
    ("ambient", "ambient"), ("relax", "ambient"), ("dormir", "ambient"),
    ("funk", "funk"), ("groove", "funk"),
]

def semilla(prompt):
    return int(hashlib.sha256(prompt.encode()).hexdigest()[:8], 16)

def preset_de(prompt):
    p = prompt.lower()
    for k, v in PALABRAS:
        if k in p:
            return v
    return "lofi"

# ── síntesis ────────────────────────────────────────────────────────────────
def onda(freq, dur, tipo="sine", detune=0.0):
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    f = freq * (1.0 + detune)
    if tipo == "sine":
        x = np.sin(2 * np.pi * f * t)
    elif tipo == "triangle":
        x = 2 * np.abs(2 * ((f * t) % 1) - 1) - 1
    elif tipo == "square":
        x = np.sign(np.sin(2 * np.pi * f * t))
    else:  # saw
        x = 2 * ((f * t) % 1) - 1
    return x.astype(np.float32)

def adsr(n, a=0.01, d=0.1, s=0.7, r=0.2):
    a_n, d_n, r_n = int(a * SR), int(d * SR), int(r * SR)
    s_n = max(0, n - a_n - d_n - r_n)
    env = np.concatenate([
        np.linspace(0, 1, a_n, dtype=np.float32) if a_n else np.array([], np.float32),
        np.linspace(1, s, d_n, dtype=np.float32) if d_n else np.array([], np.float32),
        np.full(s_n, s, dtype=np.float32),
        np.linspace(s, 0, r_n, dtype=np.float32) if r_n else np.array([], np.float32),
    ])
    if len(env) < n:
        env = np.pad(env, (0, n - len(env)))
    return env[:n]

def suave(x, corte=0.25):
    """Pasa-bajos barato: promedio exponencial por convolucion corta."""
    k = max(2, int(SR * 0.0015 * (1.0 / max(0.02, corte))))
    k = min(k, 256)
    ker = np.exp(-np.arange(k) / (k / 3.0)).astype(np.float32)
    ker /= ker.sum()
    return np.convolve(x, ker, mode="same").astype(np.float32)

def kick(dur=0.35, f0=120, f1=48):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 28)
    fase = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(fase) * np.exp(-t * 9)).astype(np.float32)

def snare(dur=0.22):
    n = int(dur * SR); t = np.arange(n) / SR
    ruido = np.random.RandomState(7).randn(n).astype(np.float32)
    ruido = ruido - suave(ruido, 0.6)          # ruido "brillante"
    return (ruido * np.exp(-t * 22) * 0.7).astype(np.float32)

def hat(dur=0.06):
    n = int(dur * SR); t = np.arange(n) / SR
    ruido = np.random.RandomState(9).randn(n).astype(np.float32)
    return ((ruido - suave(ruido, 0.8)) * np.exp(-t * 90) * 0.35).astype(np.float32)

def mezclar(dest, src, pos):
    i = int(pos * SR)
    if i < 0: return
    n = min(len(src), len(dest) - i)
    if n > 0: dest[i:i + n] += src[:n]

def eco(x, delay=0.32, veces=4, g=0.35):
    y = x.copy(); d = int(delay * SR)
    for k in range(1, veces + 1):
        if k * d >= len(x): break
        y[k * d:] += (g ** k) * x[:-k * d]
    return y

# ── render ─────────────────────────────────────────────────────────────────
def render(prompt, compases=48):
    pre = PRESETS[preset_de(prompt)]
    rnd = random.Random(semilla(prompt))
    bpm = pre["bpm"] + rnd.randint(-4, 4)
    beat = 60.0 / bpm
    compas = 4 * beat
    dur = compases * compas + 3.0
    n = int(dur * SR)
    pad = np.zeros(n, np.float32); bajo = np.zeros(n, np.float32)
    perc = np.zeros(n, np.float32); mel = np.zeros(n, np.float32)

    escala = [0, 2, 3, 5, 7, 8, 10] if pre["escala"] == "menor" else [0, 2, 3, 5, 7, 9, 10]
    raiz = 55.0 * (2 ** (rnd.choice([0, 2, 3, 5, 7, 8, 10]) / 12))   # A1 aprox

    def nota(grado, octava=0):
        return raiz * (2 ** ((escala[grado % 7] + 12 * (grado // 7) + 12 * octava) / 12))

    # PAD: acorde por compás
    for c in range(compases):
        t0 = c * compas
        grado = pre["progresion"][c % len(pre["progresion"])]
        for k in (0, 2, 4):
            f = nota(grado + k, 1)
            x = onda(f, compas * 1.05, pre["pad"], 0.003) + onda(f, compas * 1.05, pre["pad"], -0.003)
            x *= adsr(len(x), 0.4, 0.6, 0.55, 0.9) * 0.10
            mezclar(pad, x, t0)
        if c % 4 == 0:
            f = nota(grado, -1)
            x = onda(f, compas * 2.0, pre["bajo"]) * adsr(int(compas * 2 * SR), 0.02, 0.4, 0.5, 0.8) * 0.16
            mezclar(bajo, x, t0)

    # BAJO: patrón por preset
    for c in range(compases):
        t0 = c * compas
        grado = pre["progresion"][c % len(pre["progresion"])]
        pat = [0, 2, 3] if pre["bajo"] == "square" else [0, 2]
        for b in pat:
            f = nota(grado, -1)
            x = onda(f, beat * 0.9, pre["bajo"]) * adsr(int(beat * 0.9 * SR), 0.005, 0.2, 0.5, 0.3) * 0.12
            mezclar(bajo, x, t0 + b * beat)

    # PERCUSIÓN
    est = pre["drums"]
    for c in range(compases):
        t0 = c * compas
        for b in range(4):
            tb = t0 + b * beat + (pre["swing"] * beat if b % 2 else 0)
            if est == "four" and b % 1 == 0:
                mezclar(perc, kick(), tb)
            if est == "lofi" and b in (0, 2):
                mezclar(perc, kick(), tb)
            if est in ("lofi", "funk", "cumbia") and b in (1, 3):
                mezclar(perc, snare(), tb)
            if est == "cumbia" and b == 2:
                mezclar(perc, snare(), tb)
            if est in ("four", "funk", "lofi"):
                mezclar(perc, hat(), tb + beat / 2)
            if est == "cumbia":
                mezclar(perc, hat(), tb + beat / 2)
                mezclar(perc, hat(), tb + beat * 0.75)
            if est == "funk" and b == 3:
                mezclar(perc, kick(), tb + beat / 2)

    # MELODÍA: caminata por la escala
    if pre["melodia"] > 0:
        paso = beat / 2
        grados = 4 + rnd.randint(0, 2)
        t = compas * 2
        while t < compases * compas - compas:
            if rnd.random() < pre["melodia"]:
                grados = max(0, min(13, grados + rnd.choice([-2, -1, -1, 0, 1, 1, 2])))
                f = nota(grados, 1)
                d = paso * rnd.choice([1, 1, 2, 2, 3])
                x = onda(f, d, "triangle") * adsr(int(d * SR), 0.01, 0.12, 0.35, 0.25) * 0.09
                mezclar(mel, x, t)
            t += paso * rnd.choice([1, 1, 2])

    # MEZCLA
    L = pad + bajo + 0.9 * perc + mel
    R = pad * 0.98 + bajo + 0.9 * perc + mel * 0.96
    if pre["vinilo"]:
        ruido = np.random.RandomState(3).randn(n).astype(np.float32) * 0.004
        L += suave(ruido, 0.9); R += suave(ruido, 0.9)
    L = suave(L, pre["brillo"]); R = suave(R, pre["brillo"])
    L = eco(L, 0.33, 3, 0.22); R = eco(R, 0.41, 3, 0.20)
    x = np.stack([L, R], axis=1)
    x = np.tanh(x * 1.6) * 0.9
    pico = float(np.max(np.abs(x))) or 1.0
    return (x / pico * 0.89).astype(np.float32), bpm

def _ffmpeg():
    """ffmpeg del PATH o el binario que trae imageio-ffmpeg (si esta instalado)."""
    from shutil import which
    ruta = which("ffmpeg")
    if ruta:
        return ruta
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def guardar(prompt, destino):
    audio, bpm = render(prompt)
    preset = preset_de(prompt)
    base = "IA " + prompt.strip()[:60].replace("/", "-")
    wav = os.path.join(tempfile.gettempdir(), "ia.wav")
    # WAV a mano (sin scipy/soundfile)
    pcm = (audio * 32767).astype(np.int16).tobytes()
    import wave
    with wave.open(wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
    mp3 = os.path.join(destino, base + ".mp3")
    ff = _ffmpeg()
    if not ff:
        # sin ffmpeg: se guarda WAV (Navidrome y SUB/WAVE lo aceptan igual)
        import shutil
        destino_wav = os.path.join(destino, base + ".wav")
        shutil.copyfile(wav, destino_wav)
        print(f"OK {destino_wav}  ({len(audio)/SR:.0f}s, {bpm} bpm, {preset}) [sin ffmpeg]")
        return destino_wav
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", wav,
                    "-codec:a", "libmp3lame", "-b:a", "192k",
                    "-metadata", f"title={prompt.strip()[:80]}",
                    "-metadata", "artist=Vera IA", "-metadata", "album=Generado por IA",
                    "-metadata", f"genre={preset.capitalize()}", mp3], check=True)
    seg = len(audio) / SR
    print(f"OK {mp3}  ({seg:.0f}s, {bpm} bpm, {preset})")
    return mp3

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", default="")
    ap.add_argument("-o", "--out", default="/workspace/subwave/musica")
    ap.add_argument("--lista", action="store_true")
    a = ap.parse_args()
    if a.lista:
        for k, v in PRESETS.items():
            print(f"{k}: {v['bpm']} bpm, {v['escala']}, drums={v['drums']}")
        return
    if not a.prompt:
        ap.error("falta el prompt")
    os.makedirs(a.out, exist_ok=True)
    guardar(a.prompt, a.out)

if __name__ == "__main__":
    main()
