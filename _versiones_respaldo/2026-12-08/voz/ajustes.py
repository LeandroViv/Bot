"""AJUSTES DE VOZ: parametros con "perillas" (ritmo, volumen, armonicos, envolventes).

Guarda los parametros en `voz/ajustes_voz.json` y los APLICA en la sintesis
(edge-tts y Piper). La GUI (`/perillas`) los edita con sliders y prueba en vivo.

Parametros:
  rate        % de velocidad (ritmo).           -50..50
  volumen     % de volumen.                      -50..50
  pitch_hz    Hz de tono (edge).                 -50..50
  timbre_pitch 1.0 = normal; <1 grave, >1 agudo. 0.5..1.6
  timbre_tono  brillo (+ agudo, - opaco).        -1..1
  timbre_aspereza  0..1 (raspa/ronca).
  ronco       1/0 (efecto voz ronca en Piper).
  bandas      ecualizador por Hz: [{"hz":120,"db":-6}, ...]
  entonacion  0..1 cuanto entona (preguntas/imperativos).
  prosodia    0..1 cuanto varia la energia por frase.
  env_silabas 0..1 intensidad de la ENVOLVENTE POR SILABA.
"""
import json
import os

RUTA = "/workspace/voz/ajustes_voz.json"
# PERILLAS NUEVAS (las que agregan los planteles): definiciones + valores.
# Formato: {"perillas": {clave: {"nombre","grupo","min","max","paso","def",
#                                 "doc","dsp"}}, ...}
RUTA_EXTRA = "/workspace/voz/perillas_extra.json"

_DEF = {
    "rate": 0, "volumen": 0, "pitch_hz": 0,
    "timbre_pitch": 1.0, "timbre_tono": 0.0, "timbre_aspereza": 0.0,
    "ronco": 0, "bandas": [],
    "entonacion": 1.0, "prosodia": 1.0, "env_silabas": 0.35,
    # nuevas perillas
    "vibrato": 0.0, "vibrato_hz": 5.0, "jitter": 0.0, "formantes": 0.0,
    "pausa_coma_ms": 0, "pausa_punto_ms": 0,
    "adsr_ataque_ms": 0, "adsr_decay_ms": 0, "adsr_sustain": 1.0,
    "adsr_release_ms": 0,
    "imitador": 0.0,          # 0..1 cuanto copia tu cadencia (perfil)
    # VISOR DE ONDA: envolvente espectral editable (fundamental + armonicos).
    # Lista de ganancias en dB, una por banda log-espaciada de 80Hz a 8000Hz.
    # Vacio = no cambia nada. El usuario lo mueve a mano en el grafico.
    "espectro": [],
    "espectro_on": 1,
    # OSCILOSCOPIO: envolvente de AMPLITUD en el tiempo (0..2, 1 = neutro).
    # Lista de puntos que el usuario mueve libremente en el grafico de la onda.
    "osc": [],
    "osc_on": 1,
    # PITCH POR TRAMO: factor de tono a lo largo del tiempo (0.5..2, 1 = neutro).
    "pitch_tramo": [],
    "pitch_tramo_on": 1,
    # ONDAS POR ARMONICO: una envolvente de amplitud por armonico (cada una lista
    # de muestras 0..2). La [0] es la fundamental. Vacio = no cambia nada.
    "arm_ondas": [],
    "arm_ondas_on": 1,
    # f0 (fundamental): "auto" la detecta del audio; "fija" usa `f0_hz`.
    "f0_modo": "auto",
    "f0_hz": 150,
    # DIBUJO DE ONDA (sintesis aditiva): una FORMA de onda por armonico (lista de
    # muestras -1..1 de UN ciclo). [0]=fundamental. Se SUMAN como osciladores a
    # f0, 2f0, 3f0... con la forma dibujada. Vacio = no cambia nada.
    "arm_dibujos": [],
    "arm_dibujos_on": 0,
    "arm_amp": [],
    # CROSSFADE entre tramos (ms): suaviza el cambio de timbre/pitch entre tramos.
    "xfade_ms": 40,
}

# Rango de cada perilla (min, max, paso) para la GUI.
RANGOS = {
    "rate": (-50, 50, 1), "volumen": (-50, 50, 1), "pitch_hz": (-50, 50, 1),
    "timbre_pitch": (0.5, 1.6, 0.01), "timbre_tono": (-1.0, 1.0, 0.05),
    "timbre_aspereza": (0.0, 1.0, 0.05), "ronco": (0, 1, 1),
    "entonacion": (0.0, 2.0, 0.1), "prosodia": (0.0, 2.0, 0.1),
    "env_silabas": (0.0, 1.0, 0.05),
    "vibrato": (0.0, 1.0, 0.05), "vibrato_hz": (2.0, 12.0, 0.5),
    "jitter": (0.0, 1.0, 0.05), "formantes": (-1.0, 1.0, 0.05),
    "pausa_coma_ms": (0, 400, 10), "pausa_punto_ms": (0, 800, 10),
    "adsr_ataque_ms": (0, 300, 5), "adsr_decay_ms": (0, 300, 5),
    "adsr_sustain": (0.0, 1.0, 0.05), "adsr_release_ms": (0, 400, 5),
    "imitador": (0.0, 1.0, 0.05),
}

# Etiquetas lindas para la GUI.
NOMBRES = {
    "rate": "Ritmo (%)", "volumen": "Volumen (%)", "pitch_hz": "Tono/pitch (Hz)",
    "timbre_pitch": "Timbre grave-agudo (x)", "timbre_tono": "Brillo",
    "timbre_aspereza": "Aspereza (ronca)", "ronco": "Voz ronca (Piper)",
    "entonacion": "Entonacion", "prosodia": "Prosodia (por frase)",
    "env_silabas": "Envolvente por silaba", "vibrato": "Vibrato (cantidad)",
    "vibrato_hz": "Vibrato (velocidad Hz)", "jitter": "Jitter (temblor)",
    "formantes": "Formantes (agudo-grave)", "pausa_coma_ms": "Pausa en coma (ms)",
    "pausa_punto_ms": "Pausa en punto (ms)", "adsr_ataque_ms": "ADSR ataque (ms)",
    "adsr_decay_ms": "ADSR decay (ms)", "adsr_sustain": "ADSR sustain",
    "adsr_release_ms": "ADSR release (ms)",
    "imitador": "Imitar MI cadencia (0-1)",
}

# Grupos para la GUI.
GRUPOS = {
    "Ritmo y volumen": ["rate", "volumen", "pausa_coma_ms", "pausa_punto_ms"],
    "Tono y timbre": ["pitch_hz", "timbre_pitch", "timbre_tono",
                      "timbre_aspereza", "ronco", "formantes"],
    "Expresividad": ["entonacion", "prosodia", "env_silabas", "vibrato",
                     "vibrato_hz", "jitter"],
    "Envolvente ADSR": ["adsr_ataque_ms", "adsr_decay_ms", "adsr_sustain",
                        "adsr_release_ms"],
    "Imitador (tu cadencia)": ["imitador"],
}


def leer_extra():
    """PERILLAS NUEVAS (agregadas por los planteles). Devuelve el dict crudo:
    {"perillas": {clave: {nombre, grupo, min, max, paso, def, doc, dsp}}}."""
    try:
        with open(RUTA_EXTRA, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("perillas"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"perillas": {}}


def guardar_extra(d):
    """Guarda las perillas nuevas (merge con las que ya habia)."""
    base = leer_extra()
    nuevas = (d or {}).get("perillas") if isinstance(d, dict) else None
    if isinstance(nuevas, dict):
        base["perillas"].update(nuevas)
    try:
        os.makedirs(os.path.dirname(RUTA_EXTRA), exist_ok=True)
        tmp = RUTA_EXTRA + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(base, f, ensure_ascii=False, indent=1)
        os.replace(tmp, RUTA_EXTRA)
    except OSError:
        pass
    return base


def _sin_acentos(s):
    """Normaliza para comparar nombres de grupo (minusculas, sin acentos)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.strip().lower()


def _extra_meta():
    """Devuelve (defs, rangos, nombres, grupos) de las perillas NUEVAS, listos
    para mergear con los de fabrica. Una perilla nueva sin rango valido se ignora."""
    ext = leer_extra().get("perillas") or {}
    defs, rangos, nombres, grupos = {}, {}, {}, {}
    for k, p in ext.items():
        if not isinstance(p, dict):
            continue
        try:
            mn = float(p.get("min", 0.0)); mx = float(p.get("max", 1.0))
        except (TypeError, ValueError):
            continue
        if mx <= mn:
            mx = mn + 1.0
        try:
            st = float(p.get("paso", (mx - mn) / 100.0)) or (mx - mn) / 100.0
        except (TypeError, ValueError):
            st = (mx - mn) / 100.0
        try:
            dv = float(p.get("def", mn))
        except (TypeError, ValueError):
            dv = mn
        defs[k] = dv
        rangos[k] = (mn, mx, st)
        nombres[k] = p.get("nombre") or k
        g = (p.get("grupo") or "Nuevas (de los planteles)").strip()
        gn = _sin_acentos(g)
        # Unifico grupos equivalentes: mismo nombre sin acentos/mayusculas, o uno
        # es PREFIJO del otro ("UX" ~ "UX Conversacional", "Emocion" ~ "Emocional").
        canon = None
        for x in grupos:
            xn = _sin_acentos(x)
            if xn == gn or xn.startswith(gn) or gn.startswith(xn):
                canon = x
                break
        grupos.setdefault(canon or g, []).append(k)
    return defs, rangos, nombres, grupos


def _dsp(clave):
    """La funcion de audio (o el spec) de una perilla nueva, o None."""
    p = (leer_extra().get("perillas") or {}).get(clave)
    return (p or {}).get("dsp") if isinstance(p, dict) else None


def leer():
    try:
        with open(RUTA, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            out = dict(_DEF)
            out.update(_extra_meta()[0])     # defaults de las perillas nuevas
            out.update(d)
            return out
    except (OSError, ValueError):
        pass
    out = dict(_DEF)
    out.update(_extra_meta()[0])
    return out


def guardar(d):
    # Conservo TAMBIEN las perillas nuevas (si no, `guardar` las descartaba y la
    # GUI no podia guardarlas). El merge va contra _DEF + las extra.
    defs_extra = _extra_meta()[0]
    validas = set(_DEF) | set(defs_extra)
    base = dict(_DEF)
    base.update(defs_extra)
    base.update({k: v for k, v in (d or {}).items() if k in validas})
    try:
        os.makedirs(os.path.dirname(RUTA), exist_ok=True)
        tmp = RUTA + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(base, f, ensure_ascii=False, indent=1)
        os.replace(tmp, RUTA)
    except OSError:
        pass
    return base


def bandas_txt(d=None):
    """Las bandas como texto "hz:db,hz:db" (para TIMBRE_BANDAS)."""
    d = d or leer()
    bs = d.get("bandas") or []
    return ",".join(f"{int(b.get('hz',0))}:{b.get('db',0)}" for b in bs if b.get("hz"))


def meta():
    """RANGOS + NOMBRES + GRUPOS de fabrica + los de las perillas NUEVAS."""
    _defs, rangos, nombres, grupos = _extra_meta()
    r = dict(RANGOS); r.update(rangos)
    n = dict(NOMBRES); n.update(nombres)
    g = {k: list(v) for k, v in GRUPOS.items()}
    for k, claves in grupos.items():
        g.setdefault(k, []).extend(claves)
    return r, n, g


def nuevas():
    """Claves de las perillas NUEVAS (las que agregaron los planteles)."""
    return list((leer_extra().get("perillas") or {}).keys())


def reiniciar():
    return guardar(dict(_DEF))
