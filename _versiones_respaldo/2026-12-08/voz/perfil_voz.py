
"""Analiza una muestra de voz y saca un PERFIL: dB, ritmo de palabras y
armonicos (Hz). Se guarda con TOPE (no llena la capacidad).

Uso:
  python3 perfil_voz.py <audio.wav>          -> analiza y guarda el perfil
  python3 perfil_voz.py --ver                -> muestra los perfiles guardados
"""
import json
import os
import sys
import wave

PERFILES = "/workspace/voz/perfiles_voz.json"
RECETA_F = "/workspace/voz/receta_voz.json"
TOPE = 20          # maximo de perfiles guardados (FIFO: los viejos se van)

_VOCALES = "aeiou"


def contar_silabas(texto):
    """Cuenta SILABAS (aproximado, español): grupos de vocales = 1 silaba.

    Sirve para medir el ritmo del habla en silabas/seg (mejor que palabras/seg,
    que depende de cuan largas sean las palabras). No es perfecto (diptongos e
    hiatos), pero para imitar la cadencia alcanza.
    """
    import re as _re
    import unicodedata
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    total = 0
    for palabra in _re.split(r"[^a-z]+", t):
        if not palabra:
            continue
        n = 0
        prev_v = False
        for c in palabra:
            v = c in _VOCALES
            if v and not prev_v:
                n += 1
            prev_v = v
        total += max(1, n)
    return total


def _leer():
    try:
        return json.load(open(PERFILES, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _guardar(perfil):
    l = _leer()
    l.append(perfil)
    # TOPE: si me pase, saco los mas viejos (FIFO).
    if len(l) > TOPE:
        l = l[-TOPE:]
    os.makedirs(os.path.dirname(PERFILES), exist_ok=True)
    # Escritura ATOMICA: si el proceso muere a mitad (reciclado), el archivo
    # queda intacto en vez de truncado. Antes era open(...,"w") sin close(),
    # y un corte dejaba el JSON a medias -> perfil_promedio() devolvia None
    # y NUNCA se aplicaba el ritmo/volumen.
    tmp = PERFILES + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(l, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, PERFILES)
    return len(l)


def _decodificar(archivo):
    """Devuelve (mono float32, sample_rate) de un wav O de un webm/opus.

    OJO: la pagina manda el audio CRUDO (webm/opus) a /oido, no un wav. Antes
    se guardaba como .wav y `wave.open` fallaba -> NUNCA se guardaba el perfil
    (por eso la cadencia no se aplicaba). Aca lo decodifico con PyAV.
    """
    import numpy as np
    # 1) Intento wav puro (rapido, sin dependencias).
    try:
        w = wave.open(archivo)
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
        return a, sr
    except Exception:  # noqa: BLE001
        pass
    # 2) webm/opus u otro: decodifico con PyAV.
    import av
    cont = av.open(archivo)
    frames, sr = [], None
    for fr in cont.decode(audio=0):
        sr = fr.sample_rate
        arr = fr.to_ndarray()
        if arr.ndim > 1:
            arr = arr.mean(axis=0)
        frames.append(arr.astype(np.float32))
    cont.close()
    if not frames or not sr:
        raise ValueError("no pude decodificar el audio")
    a = np.concatenate(frames)
    if np.abs(a).max() > 1.5:      # venia en int16
        a = a / 32768.0
    return a, sr


def _silabas_del_texto(texto):
    """Divide el texto en SILABAS (aproximado, mejorado para español).

    Maneja digrafos (qu, gu) y diptongos basicos: "quiero" -> ['quie','ro'].
    """
    import re as _re
    import unicodedata
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    out = []
    for palabra in _re.split(r"[^a-z]+", t):
        if not palabra:
            continue
        # 1) saco la 'u' muda de qu/gue-gui (pero NO en 'gua'/'guo').
        p = _re.sub(r"q(u)([ei])", r"q\2", palabra)
        p = _re.sub(r"g(u)([ei])", r"g\2", p)
        # 2) agrupo nucleos vocalicos (vocal + vocales siguientes = 1 silaba).
        sil = ""
        prev_v = False
        for c in p:
            v = c in _VOCALES
            if v and prev_v:
                # diptongo (2 vocales juntas) -> sigue la misma silaba.
                sil += c
                continue
            if not v and prev_v:
                # venia vocal y empieza consonante: cierro la silaba ANTES de la
                # consonante (la consonante arranca la proxima), salvo 2 consonantes.
                sil += c
                prev_v = False
                continue
            sil += c
            prev_v = v
        # 3) corto: cada vez que aparece una vocal tras consonante+consonante.
        partes = _re.split(r"(?<=[a-z][aeiou])(?=[a-z]{1,2}[aeiou])", sil)
        for x in partes:
            if x:
                out.append(x)
    return out


def _perfil_palabras(a, sr, texto):
    """ENERGIA y RITMO por PALABRA: mide cada palabra (db y duracion).

    Sirve para abstraer reglas por PALABRA ("digo 'che' mas fuerte y rapido",
    "las palabras largas las digo mas bajo"). Reparte el audio entre palabras.
    """
    import numpy as _np
    import re as _re
    pals = [p for p in _re.split(r"\s+", (texto or "").strip()) if p]
    pals = [_re.sub(r"[^\wáéíóúñ]", "", p).lower() for p in pals]
    pals = [p for p in pals if p]
    if len(pals) < 3 or len(a) < sr // 4:
        return []
    n = len(pals)
    largo = len(a) // n
    if largo < 8:
        return []
    escala = 32768.0 if _np.abs(a).max() > 1.5 else 1.0
    out = []
    for k, pal in enumerate(pals):
        ini = k * largo
        fin = ini + largo if k < n - 1 else len(a)
        trozo = a[ini:fin] / escala
        rms = float(_np.sqrt((trozo ** 2).mean()) + 1e-9)
        db = 20 * _np.log10(rms)
        out.append({"palabra": pal, "db": round(db, 1),
                    "dur_ms": round((fin - ini) / sr * 1000, 1),
                    "sils": contar_silabas(pal)})
    return out


def _intencion_del_texto(texto):
    """Clasifica la INTENCION del texto (rapido, sin modelo)."""
    t = (texto or "").strip().lower()
    if "?" in t or any(k in t for k in ("que ", "como ", "cuando", "donde", "por que",
                                        "cual")):
        return "pregunta"
    if any(k in t for k in ("che", "hola", "buenas", "que tal")):
        return "saludo"
    if t.endswith("!") or any(k in t for k in ("dale", "vamos", "apurate", "ya")):
        return "exclamacion"
    return "afirmacion"


def _perfil_silabas(a, sr, texto):
    """ENERGIA por silaba: cuanto dura y cuanta energia tiene CADA silaba.

    Sirve para que los goldfish ABSTRAIGAN reglas ("la silaba 're' es mas
    rapida", "las palabras largas bajan el volumen"). Reparte el audio entre las
    silabas del texto y mide rms por silaba.
    """
    import numpy as _np
    sils = _silabas_del_texto(texto)
    if len(sils) < 3 or len(a) < sr // 4:
        return []
    n = len(sils)
    largo = len(a) // n
    if largo < 8:
        return []
    escala = 32768.0 if _np.abs(a).max() > 1.5 else 1.0
    out = []
    for k, sil in enumerate(sils):
        ini = k * largo
        fin = ini + largo if k < n - 1 else len(a)
        trozo = a[ini:fin] / escala
        rms = float(_np.sqrt((trozo ** 2).mean()) + 1e-9)
        db = 20 * _np.log10(rms)
        out.append({"silaba": sil, "db": round(db, 1),
                    "dur_ms": round((fin - ini) / sr * 1000, 1)})
    return out


def analizar(archivo, texto=None):
    """Saca el perfil de la voz: dB, ritmo (palabras/silabas por seg), armonicos
    y ENERGIA POR SILABA (para abstraer reglas de formacion)."""
    import numpy as np
    a, sr = _decodificar(archivo)
    if sr != 16000 and sr > 0:
        # Normalizo a 16k (mas rapido y estable para el FFT).
        n = int(len(a) * 16000 / sr)
        a = a[(np.arange(n) * sr / 16000).astype(int)]
        sr = 16000
    dur = len(a) / sr
    # 1) VOLUMEN en dB. Normalizo la escala: int16 (wav) -> /32768; float (webm) ya esta.
    escala = 32768.0 if np.abs(a).max() > 1.5 else 1.0
    rms = np.sqrt((a ** 2).mean()) / escala
    db = 20 * np.log10(rms + 1e-9)
    # 2) RITMO en SILABAS/seg (mejor que palabras/seg: no depende del largo).
    silabas = contar_silabas(texto)
    ritmo_sil = round(silabas / dur, 2) if dur > 0 else 0
    # RITMO en palabras/seg (compat, por si algo lo usa).
    palabras = len((texto or "").split())
    ritmo = round(palabras / dur, 2) if dur > 0 else 0
    # 3) ARMONICOS: las 8 frecuencias mas fuertes (picos del espectro)
    esp = np.abs(np.fft.rfft(a))
    fr = np.fft.rfftfreq(len(a), 1.0 / sr)
    # picos: frecuencias donde hay mas energia
    idx = np.argsort(esp)[::-1][:60]
    picos = sorted(set(int(fr[i]) for i in idx if 60 < fr[i] < 8000))[:8]
    # 4) ENERGIA POR SILABA (para abstraer reglas de formacion).
    sil_perfil = _perfil_silabas(a, sr, texto)
    # 5) ENERGIA Y RITMO POR PALABRA + INTENCION (para reglas por palabra/intencion).
    pal_perfil = _perfil_palabras(a, sr, texto)
    intencion = _intencion_del_texto(texto)
    return {"archivo": os.path.basename(archivo), "dur": round(float(dur), 2),
            "db": round(float(db), 1), "ritmo_palabras_seg": float(ritmo),
            "ritmo_silabas_seg": float(ritmo_sil), "silabas": int(silabas),
            "armonicos_hz": [int(x) for x in picos],
            "silabas_perfil": sil_perfil,
            "palabras_perfil": pal_perfil,
            "intencion": intencion}


if __name__ == "__main__":
    if "--ver" in sys.argv:
        print(json.dumps(_leer(), ensure_ascii=False, indent=1))
    elif len(sys.argv) > 1:
        p = analizar(sys.argv[1])
        n = _guardar(p)
        print(json.dumps(p, ensure_ascii=False, indent=1))
        print(f"(guardado, {n}/{TOPE} perfiles)")
    else:
        print("uso: perfil_voz.py <audio.wav> | --ver")
