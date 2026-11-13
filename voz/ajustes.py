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

_DEF = {
    "rate": 0, "volumen": 0, "pitch_hz": 0,
    "timbre_pitch": 1.0, "timbre_tono": 0.0, "timbre_aspereza": 0.0,
    "ronco": 0, "bandas": [],
    "entonacion": 1.0, "prosodia": 1.0, "env_silabas": 0.35,
}

# Rango de cada perilla (min, max, paso) para la GUI.
RANGOS = {
    "rate": (-50, 50, 1), "volumen": (-50, 50, 1), "pitch_hz": (-50, 50, 1),
    "timbre_pitch": (0.5, 1.6, 0.01), "timbre_tono": (-1.0, 1.0, 0.05),
    "timbre_aspereza": (0.0, 1.0, 0.05), "ronco": (0, 1, 1),
    "entonacion": (0.0, 2.0, 0.1), "prosodia": (0.0, 2.0, 0.1),
    "env_silabas": (0.0, 1.0, 0.05),
}


def leer():
    try:
        d = json.load(open(RUTA, encoding="utf-8"))
        if isinstance(d, dict):
            out = dict(_DEF)
            out.update(d)
            return out
    except (OSError, ValueError):
        pass
    return dict(_DEF)


def guardar(d):
    base = dict(_DEF)
    base.update({k: v for k, v in (d or {}).items() if k in _DEF})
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


def reiniciar():
    return guardar(dict(_DEF))
