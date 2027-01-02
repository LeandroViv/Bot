#!/usr/bin/env python3
"""Musica generada por IA SIN PRESETS: la IA escribe la RECETA de cada tema."""
import argparse
import glob
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
import wave

import numpy as np

SR = 44100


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
    else:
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
    k = max(2, int(SR * 0.0015 * (1.0 / max(0.02, corte))))
    k = min(k, 256)
    ker = np.exp(-np.arange(k) / (k / 3.0)).astype(np.float32)
    ker /= ker.sum()
    return np.convolve(x, ker, mode="same").astype(np.float32)


def kick(dur=0.35, f0=120, f1=48):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 28)
    fase = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(fase) * np.exp(-t * 9)).astype(np.float32)


def snare(dur=0.22, semilla=7):
    n = int(dur * SR)
    t = np.arange(n) / SR
    ruido = np.random.RandomState(semilla).randn(n).astype(np.float32)
    ruido = ruido - suave(ruido, 0.6)
    return (ruido * np.exp(-t * 22) * 0.7).astype(np.float32)


def hat(dur=0.06, semilla=9):
    n = int(dur * SR)
    t = np.arange(n) / SR
    ruido = np.random.RandomState(semilla).randn(n).astype(np.float32)
    return ((ruido - suave(ruido, 0.8)) * np.exp(-t * 90) * 0.35).astype(np.float32)


def mezclar(dest, src, pos):
    i = int(pos * SR)
    if i < 0:
        return
    n = min(len(src), len(dest) - i)
    if n > 0:
        dest[i:i + n] += src[:n]


def eco(x, delay=0.32, veces=4, g=0.35):
    y = x.copy()
    d = int(delay * SR)
    for k in range(1, veces + 1):
        if k * d >= len(x):
            break
        y[k * d:] += (g ** k) * x[:-k * d]
    return y


def _f(rec, clave, defecto, minimo=None, maximo=None):
    try:
        v = float(rec.get(clave, defecto))
    except (TypeError, ValueError):
        v = defecto
    if minimo is not None:
        v = max(minimo, v)
    if maximo is not None:
        v = min(maximo, v)
    return v


def _grid(s, defecto):
    if not isinstance(s, str):
        return defecto
    s = s.strip().replace(" ", "")
    if len(s) < 16:
        s = (s + "................")[:16]
    return s[:16]


def render(rec):
    rnd = random.Random(int(hashlib.sha256(
        json.dumps(rec, sort_keys=True).encode()).hexdigest()[:8], 16))
    bpm = _f(rec, "bpm", 100, 40, 200)
    compases = int(_f(rec, "compases", 40, 12, 96))
    beat = 60.0 / bpm
    compas = 4 * beat
    dur = compases * compas + 3.0
    n = int(dur * SR)
    escala = rec.get("escala") or [0, 2, 3, 5, 7, 8, 10]
    try:
        escala = sorted({int(x) % 12 for x in escala})[:7]
    except (TypeError, ValueError):
        escala = [0, 2, 3, 5, 7, 8, 10]
    if not escala:
        escala = [0, 2, 3, 5, 7, 8, 10]
    raiz = _f(rec, "raiz_hz", 55.0, 30, 220)
    prog_raw = rec.get("progresion") or [0, 5, 3, 7]
    prog, acordes_prog = [], []
    for x in prog_raw:
        if isinstance(x, (list, tuple)) and x:
            try:
                acordes_prog.append([int(y) for y in x][:6])
                prog.append(int(x[0]) % 12)
            except (TypeError, ValueError):
                acordes_prog.append(None)
                prog.append(0)
        else:
            try:
                prog.append(int(x))
            except (TypeError, ValueError):
                prog.append(0)
            acordes_prog.append(None)
    if not prog:
        prog, acordes_prog = [0], [None]

    def nota(grado, octava=0):
        idx = grado % len(escala)
        oct2 = grado // len(escala)
        return raiz * (2 ** ((escala[idx] + 12 * (oct2 + octava)) / 12))

    pad_c = rec.get("pad") or {}
    bajo_c = rec.get("bajo") or {}
    mel_c = rec.get("melodia") or {}
    per_c = rec.get("percu") or {}
    efx = rec.get("efectos") or {}

    pad = np.zeros(n, np.float32)
    bajo = np.zeros(n, np.float32)
    perc = np.zeros(n, np.float32)
    mel = np.zeros(n, np.float32)

    # SECCIONES (01/01): Leandro: *"los temas que inventa, pueden tener
    # variedad interna?"*. Antes TODO el tema era el mismo loop de 4 acordes
    # con la misma bateria de punta a punta. Ahora hay intro / A / B / outro:
    # la armonia se mueve en B, la bateria entra por partes, hay fills y la
    # melodia frasea con silencios.
    _sec = []
    for c in range(compases):
        frac = c / max(1, compases - 1)
        if frac < 0.14:
            _sec.append(0)          # intro
        elif frac < 0.46:
            _sec.append(1)          # A
        elif frac < 0.80:
            _sec.append(2)          # B (sube)
        elif frac < 0.92:
            _sec.append(1)          # A de nuevo
        else:
            _sec.append(3)          # outro
    _vol_sec = {0: 0.75, 1: 0.92, 2: 1.0, 3: 0.8}
    _tras_sec = {0: 0, 1: 0, 2: 2, 3: 0}   # B: la armonia sube 2 grados

    acorde = pad_c.get("acorde") or [0, 2, 4]
    try:
        acorde = [int(x) for x in acorde][:6]
    except (TypeError, ValueError):
        acorde = [0, 2, 4]
    for c in range(compases):
        t0 = c * compas
        grado = prog[c % len(prog)] + _tras_sec[_sec[c]]
        _ac = acordes_prog[c % len(acordes_prog)] or acorde
        if _sec[c] == 2:
            _ac = [k + 2 for k in _ac]   # B: acorde abierto, otra tension
        for k in _ac:
            f = nota(grado + k, int(pad_c.get("octava", 1)))
            x = (onda(f, compas * 1.05, pad_c.get("tipo", "saw"), 0.003)
                 + onda(f, compas * 1.05, pad_c.get("tipo", "saw"), -0.003))
            x *= adsr(len(x), _f(pad_c, "ataque", 0.4),
                      _f(pad_c, "decaimiento", 0.6),
                      _f(pad_c, "sostener", 0.55),
                      _f(pad_c, "release", 0.9))
            x *= _f(pad_c, "vol", 0.10, 0, 0.3) * _vol_sec[_sec[c]]
            mezclar(pad, x, t0)

    patron = bajo_c.get("patron") or [0, 2]
    try:
        patron = [float(x) for x in patron][:8]
    except (TypeError, ValueError):
        patron = [0, 2]
    for c in range(compases):
        t0 = c * compas
        grado = prog[c % len(prog)] + _tras_sec[_sec[c]]
        _pat = patron
        if _sec[c] == 0:
            _pat = [patron[0]] if patron else [0]      # intro: una nota
        elif _sec[c] == 2:
            _pat = [x for par in patron for x in (par, par + 0.5)]
        for b in _pat:
            f = nota(grado, int(bajo_c.get("octava", -1)))
            largo = _f(bajo_c, "largo", 0.9, 0.1, 3.0)
            x = onda(f, beat * largo, bajo_c.get("tipo", "sine"))
            x *= adsr(len(x), 0.005, 0.2, 0.5, 0.3)
            x *= _f(bajo_c, "vol", 0.12, 0, 0.3)
            mezclar(bajo, x, t0 + b * beat)

    g_kick = _grid(per_c.get("kick"), "x---x---x---x---")
    g_snare = _grid(per_c.get("snare"), "----x-------x---")
    g_hat = _grid(per_c.get("hat"), "--x---x---x---x-")
    g_otro = _grid(per_c.get("otro"), "")
    swing = _f(per_c, "swing", 0.0, 0, 0.35)
    vol_p = _f(per_c, "vol", 0.9, 0, 1.5)
    paso16 = compas / 16.0
    for c in range(compases):
        t0 = c * compas
        _sc = _sec[c]
        # FILL: ultimo compas de cada seccion, redoble de tambor
        _fill = c + 1 < compases and _sec[c + 1] != _sc
        for s in range(16):
            ts = t0 + s * paso16 + (swing * paso16 if s % 2 else 0)
            # ENTRADA POR PARTES: intro solo hats, A sin "otro", B todo
            _hay_kick = _sc != 0
            _hay_snare = _sc in (1, 2)
            _hay_hat = True
            _hay_otro = _sc == 2
            if _hay_kick and g_kick[s] in "xX":
                mezclar(perc, kick(), ts)
            if _hay_snare and g_snare[s] in "xX":
                mezclar(perc, snare(semilla=7 + c), ts)
            if _hay_hat and g_hat[s] in "xX":
                mezclar(perc, hat(semilla=9 + s), ts)
            if _hay_otro and g_otro and g_otro[s] in "xX":
                mezclar(perc, hat(0.12, semilla=20 + s), ts)
            if _fill and s >= 12:
                mezclar(perc, snare(semilla=30 + s), ts, )

    dens = _f(mel_c, "densidad", 0.5, 0, 1)
    if dens > 0:
        paso = beat * _f(mel_c, "paso", 0.5, 0.125, 2.0)
        grados = 4 + rnd.randint(0, 2)
        t = compas * _f(mel_c, "entra", 2.0, 0, 8)
        while t < compases * compas - compas:
            _c_act = int(t // compas)
            # FRASEO: no toca en intro/outro y descansa 1 de cada 3 compases
            if _sec[min(_c_act, compases - 1)] in (0, 3) or (_c_act % 3 == 2):
                t += compas
                continue
            if rnd.random() < dens:
                salto = mel_c.get("salto") or [-2, -1, -1, 0, 1, 1, 2]
                try:
                    salto = [int(x) for x in salto]
                except (TypeError, ValueError):
                    salto = [-1, 1]
                grados = max(0, min(20, grados + rnd.choice(salto)))
                f = nota(grados, int(mel_c.get("octava", 1)))
                d = paso * rnd.choice([1, 1, 2, 2, 3])
                x = onda(f, d, mel_c.get("tipo", "triangle"))
                x *= adsr(int(d * SR), 0.01, 0.12, 0.35, 0.25)
                x *= _f(mel_c, "vol", 0.09, 0, 0.3)
                mezclar(mel, x, t)
            t += paso * rnd.choice([1, 1, 2])

    ancho = _f(efx, "ancho", 1.0, 0, 2)
    L = pad + bajo + vol_p * perc + mel
    R = pad * (0.98 / max(0.1, ancho)) + bajo + vol_p * perc + mel * 0.96
    vinilo = _f(efx, "vinilo", 0.0, 0, 1)
    if vinilo > 0:
        ruido = np.random.RandomState(3).randn(n).astype(np.float32) * 0.004 * vinilo
        L += suave(ruido, 0.9)
        R += suave(ruido, 0.9)
    brillo = _f(efx, "brillo", 0.4, 0.05, 1.5)
    L = suave(L, brillo)
    R = suave(R, brillo)
    if efx.get("eco", True):
        L = eco(L, _f(efx, "delay", 0.33, 0.05, 1.2),
                int(_f(efx, "veces", 3, 1, 8)), _f(efx, "feedback", 0.22, 0, 0.7))
        R = eco(R, _f(efx, "delay_r", 0.41, 0.05, 1.2),
                int(_f(efx, "veces", 3, 1, 8)), _f(efx, "feedback", 0.20, 0, 0.7))
    x = np.stack([L, R], axis=1)
    x = np.tanh(x * _f(efx, "ganancia", 1.6, 0.5, 4)) * 0.9
    pico = float(np.max(np.abs(x))) or 1.0
    return (x / pico * 0.89).astype(np.float32), bpm, len(x) / SR


def _ffmpeg():
    from shutil import which
    ruta = which("ffmpeg")
    if ruta:
        return ruta
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _titulo_limpio(t):
    t = (t or "tema sin nombre").strip().replace("/", "-").replace("\\", "-")
    t = " ".join(t.split())[:60]
    return t or "tema sin nombre"


def guardar(rec, destino):
    audio, bpm, seg = render(rec)
    os.makedirs(destino, exist_ok=True)
    titulo = _titulo_limpio(rec.get("titulo") or rec.get("prompt"))
    base = "IA " + titulo
    wav = os.path.join(tempfile.gettempdir(), "vibe.wav")
    pcm = (audio * 32767).astype(np.int16).tobytes()
    with wave.open(wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)
    ff = _ffmpeg()
    if not ff:
        import shutil
        out = os.path.join(destino, base + ".wav")
        shutil.copyfile(wav, out)
        print(f"OK {out}  ({seg:.0f}s, {bpm:.0f} bpm) [sin ffmpeg]", flush=True)
        return out
    mp3 = os.path.join(destino, base + ".mp3")
    if os.path.exists(mp3):
        i = 2
        while os.path.exists(os.path.join(destino, f"{base} ({i}).mp3")):
            i += 1
        mp3 = os.path.join(destino, f"{base} ({i}).mp3")
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", wav,
                    "-codec:a", "libmp3lame", "-b:a", "192k",
                    "-metadata", f"title={titulo}",
                    "-metadata", "artist=Vera IA",
                    "-metadata", "album=Generado por IA",
                    "-metadata", f"genre={_titulo_limpio(rec.get('genero') or 'IA')}",
                    mp3], check=True)
    print(f"OK {mp3}  ({seg:.0f}s, {bpm:.0f} bpm)", flush=True)
    return mp3


def receta_random(rnd=None):
    rnd = rnd or random.Random()
    escalas = [
        [0, 2, 3, 5, 7, 8, 10], [0, 2, 4, 5, 7, 9, 11],
        [0, 2, 3, 5, 7, 9, 10], [0, 1, 4, 5, 7, 8, 11],
        [0, 2, 5, 7, 10], [0, 3, 5, 7, 10], [0, 2, 3, 6, 7, 9, 10],
    ]
    tipos = ["sine", "triangle", "saw", "square"]

    def grid(p):
        return "".join("x" if rnd.random() < p else "-" for _ in range(16))

    return {
        "titulo": "improvisacion %d" % rnd.randint(1000, 9999),
        "bpm": rnd.randint(60, 150),
        "compases": rnd.choice([24, 32, 40, 48]),
        "escala": rnd.choice(escalas),
        "raiz_hz": rnd.choice([49.0, 55.0, 58.27, 61.74, 65.41, 73.42]),
        "progresion": [rnd.randint(0, 6) for _ in range(rnd.choice([2, 3, 4]))],
        "pad": {"tipo": rnd.choice(tipos), "octava": rnd.choice([0, 1, 1, 2]),
                "acorde": rnd.choice([[0, 2, 4], [0, 3, 4], [0, 2, 4, 6], [0, 4]]),
                "vol": round(rnd.uniform(0.05, 0.14), 3),
                "ataque": round(rnd.uniform(0.05, 1.2), 2),
                "brillo": round(rnd.uniform(0.2, 0.8), 2)},
        "bajo": {"tipo": rnd.choice(tipos), "octava": rnd.choice([-2, -1]),
                 "patron": rnd.choice([[0], [0, 2], [0, 1, 2, 3], [0, 2.5]]),
                 "vol": round(rnd.uniform(0.08, 0.16), 3)},
        "melodia": {"densidad": round(rnd.uniform(0.2, 0.8), 2),
                    "tipo": rnd.choice(tipos), "octava": rnd.choice([1, 1, 2]),
                    "paso": rnd.choice([0.25, 0.5, 0.5, 1.0]),
                    "vol": round(rnd.uniform(0.05, 0.12), 3)},
        "percu": {"kick": grid(rnd.uniform(0.1, 0.35)),
                  "snare": grid(rnd.uniform(0.05, 0.25)),
                  "hat": grid(rnd.uniform(0.1, 0.5)),
                  "otro": grid(rnd.uniform(0, 0.12)),
                  "swing": round(rnd.uniform(0, 0.25), 2),
                  "vol": round(rnd.uniform(0.5, 1.1), 2)},
        "efectos": {"vinilo": round(rnd.uniform(0, 0.6), 2),
                    "delay": round(rnd.uniform(0.15, 0.6), 2),
                    "delay_r": round(rnd.uniform(0.15, 0.6), 2),
                    "feedback": round(rnd.uniform(0.1, 0.4), 2),
                    "brillo": round(rnd.uniform(0.2, 0.8), 2),
                    "ancho": round(rnd.uniform(0.6, 1.4), 2),
                    "eco": True},
    }


def normalizar(rec):
    """Completa lo que la IA no mando con una receta aleatoria (misma semilla).

    Los modelos chicos suelen devolver solo titulo/bpm/escala. Rellenar el resto
    con valores aleatorios mantiene la variedad y evita que todos los temas
    suenen iguales por usar los defaults del motor.
    """
    semilla = hashlib.sha256(
        json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()
    base = receta_random(random.Random(int(semilla[:8], 16)))
    out = dict(base)
    for k, v in rec.items():
        if v is not None and v != "":
            out[k] = v
    for sec in ("pad", "bajo", "melodia", "percu", "efectos"):
        d = dict(base.get(sec) or {})
        if isinstance(rec.get(sec), dict):
            d.update({k: v for k, v in rec[sec].items() if v is not None})
        out[sec] = d
    return out


def receta_ia(prompt=None):
    try:
        sys.path.insert(0, "/workspace/project/46f8fa06c9da45968718351458471c11/tgbot")
        import egm
        sis = (
            "Sos compositor de musica electronica. Inventa un tema NUEVO, "
            "distinto de todo lo anterior (no repitas bpm, modo ni grillas). "
            "Contesta SOLO un JSON valido, sin explicaciones, con este esquema:\n"
            '{"titulo":"...","genero":"...","bpm":100,"compases":40,'
            '"escala":[0,2,3,5,7,8,10],"raiz_hz":55.0,"progresion":[0,5,3,7],'
            '"pad":{"tipo":"saw","octava":1,"acorde":[0,2,4],"vol":0.1,'
            '"ataque":0.4,"brillo":0.4},'
            '"bajo":{"tipo":"square","octava":-1,"patron":[0,2],"vol":0.12},'
            '"melodia":{"densidad":0.5,"tipo":"triangle","octava":1,'
            '"paso":0.5,"vol":0.09},'
            '"percu":{"kick":"x---x---x---x---","snare":"----x-------x---",'
            '"hat":"--x---x---x---x-","otro":"----------------","swing":0.0,'
            '"vol":0.9},'
            '"efectos":{"vinilo":0.2,"delay":0.33,"delay_r":0.41,'
            '"feedback":0.22,"brillo":0.4,"ancho":1.0,"eco":true}}\n'
            "Reglas: bpm 50-160; compases 24-48; escala 5-7 semitonos (0-11); "
            "progresion: lista de NUMEROS (grados), NO acordes; kick/snare/hat/"
            "otro son grillas de 16 pasos con 'x' o '-'; tipos de onda: sine, "
            "triangle, saw, square. TODOS los campos del esquema son "
            "obligatorios. "
            "Se creativo: modos raros, polirritmias, grids irregulares, "
            "silencios. El titulo va en minusculas, rioplatense. "
            # TRADUCCION DEL PEDIDO (01/01): Leandro: *"pedidos en lenguaje
            # natural ... en la fase de generacion"*. El pedido del oyente NO
            # es decorativo: se traduce a parametros concretos.
            "TRADUCCION DEL PEDIDO: si pide MAS MOVIDO / FIESTA / ARRIBA -> "
            "bpm alto (120-150), hats densos, kick cuatro por compas, "
            "snare en 2 y 4. Si pide TRANQUILO / RELAX / PARA DORMIR -> bpm "
            "bajo (60-85), pad con ataque largo, percuacion minima. Si pide "
            "TRISTE / MELANCOLICO -> escala menor, melodia lenta y espaciada. "
            "Si nombra un INSTRUMENTO o genero (guitarra, piano, blues, cumbia, "
            "jazz, electronica) -> elegi ondas y patrones que lo evoquen y "
            "ponelo en el genero. El pedido MANDA sobre la creatividad."
        )
        pedido = (
            ("PEDIDO DEL OYENTE: %s\n" % prompt.strip()) if prompt else ""
        ) + "Inventa el proximo tema de la radio. Semilla: %d" % random.randint(1, 10**9)
        r = egm._llm(sis, pedido, max_tokens=700, _reintentos=2) or ""
        i, j = r.find("{"), r.rfind("}")
        if i < 0 or j <= i:
            return None
        rec = json.loads(r[i:j + 1])
        if not isinstance(rec, dict):
            return None
        rec = normalizar(rec)
        if prompt and not rec.get("titulo"):
            rec["titulo"] = prompt.strip()[:60]
        return rec
    except Exception as exc:  # noqa: BLE001
        print("  [receta-ia] %r" % (exc,), flush=True)
        return None


# ── PLAYLIST POR VIBECODING (15/12) ─────────────────────────────────────────
# Leandro: *"en lugar de elegir tema de musica, que pueda elegir por vibecoding
# la playlist que se va a auto generar radio"*. El prompt define una VIBRA y de
# ahi sale una lista de temas. Se pide en UN solo viaje al modelo (uno por tema
# eran 6 viajes de 10-24 s) y con un esquema CORTO: lo que falta lo completa
# `normalizar()`, que ya existe para eso.
_ESQUEMA_PLAYLIST = (
    '{"titulo":"...","genero":"...","bpm":100,"escala":[0,2,3,5,7,8,10],'
    '"progresion":[0,5,3,7],"pad":{"tipo":"saw","octava":1},'
    '"bajo":{"tipo":"square","octava":-1},'
    '"melodia":{"tipo":"triangle","densidad":0.5},'
    '"percu":{"kick":"x---x---x---x---","snare":"----x-------x---",'
    '"hat":"--x---x---x---x-"},"efectos":{"vinilo":0.2,"delay":0.33}}'
)


def _objetos_json(txt):
    """Los objetos {...} de un texto, aunque el modelo meta prosa alrededor."""
    out, prof, ini, en_str, esc = [], 0, None, False, False
    for i, ch in enumerate(txt or ""):
        if en_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                en_str = False
            continue
        if ch == '"':
            en_str = True
        elif ch == "{":
            if prof == 0:
                ini = i
            prof += 1
        elif ch == "}":
            if prof:
                prof -= 1
                if prof == 0 and ini is not None:
                    try:
                        out.append(json.loads(txt[ini:i + 1]))
                    except ValueError:
                        pass
    return out


def variar(rec, i=1):
    """Una VARIACION de `rec`: misma vibra, otro tema (bpm, escala, grilla).

    Se usa para completar la playlist cuando el modelo devuelve menos temas de
    los pedidos, sin que suenen todos iguales.
    """
    out = json.loads(json.dumps(rec))
    rnd = random.Random(int(hashlib.sha256(
        (json.dumps(rec, sort_keys=True, default=str) + str(i)).encode()
    ).hexdigest()[:8], 16))
    out["titulo"] = "%s %d" % ((rec.get("titulo") or "tema")[:50], i)
    try:
        out["bpm"] = max(50.0, min(160.0, float(rec.get("bpm") or 100)
                                   + rnd.choice([-8, -4, 4, 8])))
    except (TypeError, ValueError):
        out["bpm"] = 100
    esc = [int(x) for x in (rec.get("escala") or [0, 2, 3, 5, 7, 8, 10])]
    corr = rnd.choice([1, 2, 3, 5])
    out["escala"] = sorted({(x + corr) % 12 for x in esc})
    prog = list(rec.get("progresion") or [0, 5, 3, 7])
    if len(prog) > 1:
        k = rnd.randrange(len(prog))
        out["progresion"] = prog[k:] + prog[:k]
    percu = dict(rec.get("percu") or {})
    for clave in ("kick", "snare", "hat"):
        g = str(percu.get(clave) or "")
        if len(g) == 16:
            d = rnd.randrange(16)
            percu[clave] = g[d:] + g[:d]
    out["percu"] = percu
    return out


def playlist_ia(vibe, n=6, pedido=None):
    """La IA arma la PLAYLIST: N recetas DISTINTAS, todas de la misma vibra.

    `pedido`: el pedido CRUDO del oyente en lenguaje natural. Se le pasa
    al modelo para que traduzca ("mas movido", "con guitarra") a
    parametros, no solo la vibra corta.

    Devuelve lo que pudo (lista vacia si el modelo no contesto nada usable); el
    que llama completa con `variar()`.
    """
    vibe = (vibe or "").strip()
    n = max(1, min(24, int(n or 6)))
    if not vibe:
        return []
    try:
        sys.path.insert(0, "/workspace/project/46f8fa06c9da45968718351458471c11/tgbot")
        import egm
        sis = (
            "Sos el programador musical de una radio. Te doy una VIBRA y armas "
            "una PLAYLIST de %d temas DISTINTOS entre si pero de la MISMA vibra "
            "(tienen que sonar como un mismo programa, no como %d radios).\n"
            "Contesta SOLO un JSON: una LISTA de %d objetos con este esquema:\n"
            "%s\n"
            "Reglas: bpm 50-160; escala 5-7 semitonos (0-11); progresion: lista "
            "de NUMEROS (grados), NO acordes; kick/snare/hat son grillas de 16 "
            "pasos con 'x' o '-'; tipos de onda: sine, triangle, saw, square. "
            "Titulos en minusculas, rioplatenses y distintos entre si."
            % (n, n, n, _ESQUEMA_PLAYLIST)
        )
        _extra = ""
        if pedido and pedido.strip():
            _extra = ("\nPEDIDO LITERAL DEL OYENTE: %s\nTraduci el pedido a "
                      "parametros concretos (bpm, grillas, ondas, densidad, "
                      "escala): el pedido MANDA." % pedido.strip()[:300])
        r = egm._llm(sis, "VIBRA: %s\nArmá la playlist de %d temas.%s"
                     % (vibe, n, _extra),
                     max_tokens=min(4000, 220 * n), _reintentos=1) or ""
        out = []
        for o in _objetos_json(r):
            if not isinstance(o, dict):
                continue
            if not o.get("bpm") and not o.get("escala"):
                continue            # no parece una receta
            out.append(normalizar(o))
            if len(out) >= n:
                break
        print("  [playlist-ia] %d recetas de %d pedidas" % (len(out), n), flush=True)
        return out
    except Exception as exc:  # noqa: BLE001
        print("  [playlist-ia] %r" % (exc,), flush=True)
        return []


def podar(destino, tope):
    fs = sorted(glob.glob(os.path.join(destino, "IA *")), key=os.path.getmtime)
    for f in (fs[:-tope] if len(fs) > tope else []):
        try:
            os.remove(f)
            print("  [podar] %s" % os.path.basename(f), flush=True)
        except OSError:
            pass


def rescan():
    try:
        import urllib.request
        import base64
        env = "/workspace/subwave/.env"
        pw = ""
        for ln in open(env, encoding="utf-8", errors="replace"):
            if ln.startswith("ADMIN_PASS="):
                pw = ln.split("=", 1)[1].strip()
                break
        if not pw:
            return False
        auth = base64.b64encode(("leandro:" + pw).encode()).decode()
        req = urllib.request.Request(
            "http://127.0.0.1:12000/api/settings/music-source/rescan",
            data=b"{}", method="POST",
            headers={"Authorization": "Basic " + auth,
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status == 200
    except Exception as exc:  # noqa: BLE001
        print("  [rescan] %r" % (exc,), flush=True)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--receta")
    ap.add_argument("-o", "--out", default="/workspace/subwave/musica")
    a = ap.parse_args()
    if a.receta:
        rec = json.load(open(a.receta, encoding="utf-8"))
    elif a.auto:
        rec = receta_ia() or receta_random()
    else:
        ap.error("falta --auto o --receta")
    print(json.dumps(rec, ensure_ascii=False)[:400], flush=True)
    guardar(rec, a.out)


if __name__ == "__main__":
    main()
