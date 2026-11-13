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
    return {"archivo": os.path.basename(archivo), "dur": round(float(dur), 2),
            "db": round(float(db), 1), "ritmo_palabras_seg": float(ritmo),
            "ritmo_silabas_seg": float(ritmo_sil), "silabas": int(silabas),
            "armonicos_hz": [int(x) for x in picos],
            "silabas_perfil": sil_perfil}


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


def reglas_silabas():
    """ABSTRACCION de los goldfish: reglas de formacion POR SILABA de MI voz.

    Junta la energia/duracion por silaba de TODOS los perfiles y saca reglas
    NO uniformes (las silabas VARIAN entre si):
      - que silabas digo MAS RAPIDO / MAS LENTO,
      - que silabas MAS FUERTES / MAS DEBILES,
      - si las palabras largas bajan el volumen, etc.
    Devuelve una lista de reglas (texto) y un diccionario de ajustes por silaba.
    """
    l = _leer()
    datos = [p for p in l if p.get("silabas_perfil")]
    if len(datos) < 2:
        return {"reglas": [], "por_silaba": {}}
    # acumulo por silaba: db y dur
    from collections import defaultdict
    acc = defaultdict(lambda: {"db": [], "dur": []})
    for p in datos:
        for s in p["silabas_perfil"]:
            k = s.get("silaba", "")[:6]
            if not k:
                continue
            acc[k]["db"].append(s.get("db", 0))
            acc[k]["dur"].append(s.get("dur_ms", 0))
    # promedios globales para comparar.
    import statistics as st
    todos_db = [d for v in acc.values() for d in v["db"]]
    todos_dur = [d for v in acc.values() for d in v["dur"]]
    db_med = st.mean(todos_db) if todos_db else 0
    dur_med = st.mean(todos_dur) if todos_dur else 1
    por_silaba = {}
    for k, v in acc.items():
        if len(v["db"]) < 2:
            continue
        d = st.mean(v["db"]); du = st.mean(v["dur"]) or 1
        por_silaba[k] = {"db": round(d - db_med, 1),
                         "rapidez": round(dur_med / du, 2)}
    reglas = []
    if por_silaba:
        # MAS RAPIDAS (dur menor -> rapidez>1) y MAS LENTAS.
        rapidas = sorted(por_silaba.items(), key=lambda x: -x[1]["rapidez"])[:3]
        lentas = sorted(por_silaba.items(), key=lambda x: x[1]["rapidez"])[:2]
        fuertes = sorted(por_silaba.items(), key=lambda x: -x[1]["db"])[:3]
        debiles = sorted(por_silaba.items(), key=lambda x: x[1]["db"])[:2]
        if rapidas:
            reglas.append("Digo mas RAPIDO las silabas: "
                          + ", ".join(f"'{k}'" for k, _ in rapidas))
        if lentas:
            reglas.append("Digo mas LENTO (las estiro): "
                          + ", ".join(f"'{k}'" for k, _ in lentas))
        if fuertes:
            reglas.append("Subo el VOLUMEN en: "
                          + ", ".join(f"'{k}'" for k, _ in fuertes))
        if debiles:
            reglas.append("Bajo el VOLUMEN en: "
                          + ", ".join(f"'{k}'" for k, _ in debiles))
        reglas.append("El volumen y el ritmo VARIAN silaba a silaba (no es uniforme).")
    return {"reglas": reglas, "por_silaba": por_silaba}


def receta_voz():
    """EL GOLDFISH ABSTRAE LIBREMENTE la receta de imitar TU voz (sin hardcodear).

    En vez de formulas fijas, le doy al modelo los DATOS de tu voz (perfil
    promedio + energia/duracion por silaba + tus textos) y le pido que saque:
      - reglas GENERALES de formacion (no uniformes),
      - y una "receta": valores de las perillas que imitan tu forma de hablar.
    Guarda la receta en `receta_voz.json` (la usan el agente y la voz).
    Devuelve {"reglas":[...], "receta":{...}}.
    """
    import json as _json
    l = _leer()
    if not l:
        return {"reglas": [], "receta": {}}
    perfil = perfil_promedio() or {}
    sil = reglas_silabas()
    # textos de muestra (los que hay guardados en los perfiles).
    textos = [p.get("archivo", "") for p in l][-6:]
    datos = {"perfil": perfil, "por_silaba": sil.get("por_silaba", {}),
             "reglas_duras": sil.get("reglas", []), "n_muestras": len(l)}
    r = _llm_voz(
        "Sos un FONETISTA. Te doy DATOS de como habla una persona (volumen en dB, "
        "ritmo en silabas/seg, y la energia/duracion de CADA silaba). NO uses "
        "formulas fijas: ABSTRAE vos las reglas de formacion de su voz (como varIA "
        "el volumen y el ritmo entre silabas, que silabas estira, donde sube el "
        "tono). Despues propone una RECETA para imitarla con estas perillas:\n"
        "rate(-50..50 %), volumen(-50..50 %), env_silabas(0..1), vibrato(0..1), "
        "vibrato_hz(2..12), jitter(0..1), pausa_coma_ms(0..400), "
        "pausa_punto_ms(0..800), entonacion(0..2), prosodia(0..2).\n"
        "Responde SOLO JSON: {\"reglas\":[\"...\"],\"receta\":{\"rate\":..,...}}",
        _json.dumps(datos, ensure_ascii=False), max_tokens=600)
    out = {"reglas": [], "receta": {}}
    try:
        import re as _re
        m = _re.search(r"\{.*\}", r or "", _re.S)
        if m:
            d = _json.loads(m.group(0))
            out["reglas"] = [str(x).strip()[:200] for x in (d.get("reglas") or [])][:6]
            rec = d.get("receta") or {}
            # limpio la receta a las perillas conocidas.
            try:
                import ajustes as _aj
                out["receta"] = {k: v for k, v in rec.items() if k in _aj._DEF}
            except Exception:  # noqa: BLE001
                out["receta"] = rec
    except Exception:  # noqa: BLE001
        pass
    if out["reglas"] or out["receta"]:
        try:
            with open(RECETA_F, "w", encoding="utf-8") as f:
                _json.dump(out, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
    return out


def receta_guardada():
    """La receta de imitacion ya abstraida (o {} si no hay)."""
    try:
        return json.load(open(RECETA_F, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _llm_voz(sistema, user, max_tokens=500):
    """LLM para abstraer (usa el mismo wrapper de egm)."""
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import egm as _eg
        return _eg._llm(sistema, user, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001
        return None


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
