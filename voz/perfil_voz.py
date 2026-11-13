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


def analizar(archivo, texto=None):
    """Saca el perfil de la voz: dB (volumen), ritmo (palabras/seg) y armonicos.

    Acepta wav o webm/opus (lo que manda el navegador).
    """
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
    return {"archivo": os.path.basename(archivo), "dur": round(float(dur), 2),
            "db": round(float(db), 1), "ritmo_palabras_seg": float(ritmo),
            "ritmo_silabas_seg": float(ritmo_sil), "silabas": int(silabas),
            "armonicos_hz": [int(x) for x in picos]}


def perfil_promedio():
    """Promedio de los perfiles guardados: como habla el usuario (sin timbre).

    Devuelve dict con db, ritmo y armonicos promedio, o None si no hay datos.
    """
    l = _leer()
    if not l:
        return None
    import statistics as st
    dbs = [p["db"] for p in l if "db" in p]
    rits = [p["ritmo_palabras_seg"] for p in l if p.get("ritmo_palabras_seg")]
    rits_sil = [p["ritmo_silabas_seg"] for p in l if p.get("ritmo_silabas_seg")]
    # armonicos: los mas repetidos entre todos los perfiles
    todos = []
    for p in l:
        todos += p.get("armonicos_hz", [])
    # agrupo por bandas de 100Hz y saco las mas frecuentes
    bandas = {}
    for f in todos:
        b = int(f // 100) * 100
        bandas[b] = bandas.get(b, 0) + 1
    top = [b for b, _ in sorted(bandas.items(), key=lambda x: -x[1])[:6]]
    return {
        "db": round(st.mean(dbs), 1) if dbs else 0,
        "ritmo_palabras_seg": round(st.mean(rits), 2) if rits else 0,
        "ritmo_silabas_seg": round(st.mean(rits_sil), 2) if rits_sil else 0,
        "ritmo_silabas_std": round(st.pstdev(rits_sil), 2) if len(rits_sil) > 1 else 0,
        "armonicos_hz": sorted(top),
        "n": len(l),
    }


def fraseo_para(intencion):
    """Devuelve un AJUSTE DE FRASEO segun la INTENCION del pedido.

    No es timbre: es COMO se dice (pausas, alargue final, subida de tono).
    Se combina con la cadencia del usuario. Devuelve un dict con:
      rate_extra (%) : cuanto mas rapido/lento
      pausa_final_ms : alargar la ultima silaba
      subir_final    : bool (subir el tono al final, para preguntas)
      enfasis        : bool (acentuar la ultima palabra, para imperativos)
    """
    t = (intencion or "").lower()
    if "?" in t or any(k in t for k in ("pregunt", "consulta", "duda", "opin",
                                        "que ", "como ", "cual", "donde")):
        return {"rate_extra": -3, "pausa_final_ms": 0, "subir_final": True,
                "enfasis": False}
    if any(k in t for k in ("anda", "decime", "escucha", "mira", "dale", "hace",
                            "veni", "fijate", "proba", "llama", "manda", "avisa",
                            "imperat", "orden")):
        return {"rate_extra": 2, "pausa_final_ms": 120, "subir_final": False,
                "enfasis": True}
    if any(k in t for k in ("triste", "bajon", "mal", "preocup", "serio", "grave",
                            "lament", "perdon", "disculp")):
        return {"rate_extra": -6, "pausa_final_ms": 180, "subir_final": False,
                "enfasis": False}
    if any(k in t for k in ("alegre", "buena", "genial", "festej", "jaja", "copado",
                            "buenisimo", "excelente")):
        return {"rate_extra": 5, "pausa_final_ms": 40, "subir_final": False,
                "enfasis": False}
    return {"rate_extra": 0, "pausa_final_ms": 0, "subir_final": False,
            "enfasis": False}


if __name__ == "__main__":
    if "--promedio" in sys.argv:
        print(json.dumps(perfil_promedio(), ensure_ascii=False, indent=1))
    elif "--ver" in sys.argv:
        print(json.dumps(_leer(), ensure_ascii=False, indent=1))
    elif len(sys.argv) > 1:
        p = analizar(sys.argv[1])
        n = _guardar(p)
        print(json.dumps(p, ensure_ascii=False, indent=1))
        print(f"(guardado, {n}/{TOPE} perfiles)")
    else:
        print("uso: perfil_voz.py <audio.wav> | --ver")
