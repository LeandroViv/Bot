"""PRESENCIA DEL CELU: avisa si el telefono esta disponible para una llamada.

POR QUE: Telegram (Bot API) NO dice si el usuario esta "en linea" ni si el celu
esta encendido. Lo que SI se puede: que el CELU avise que esta vivo. El script
de Termux (vera_musica.py) ya consulta al servidor cada pocos segundos; ahi
mismo manda el LATIDO. Si el celu se apaga (o te lo olvidas, como en el Uber),
el latido se corta y Vera lo sabe ANTES de llamarte.

Archivo: memoria/presencia.json  {"t": <epoch del ultimo latido>, "nota": "..."}
"""
import json
import os
import time

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "memoria")
ARCHIVO = os.path.join(BASE, "presencia.json")
FRESCO_SEG = int(os.environ.get("PRESENCIA_FRESCO_SEG", "180"))  # 3 min = "esta"


def latir(nota=""):
    """El CELU avisa que esta vivo. Guarda el momento."""
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(ARCHIVO, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "nota": (nota or "")[:80]}, f,
                      ensure_ascii=False)
        return True
    except OSError:
        return False


def ultimo():
    """(epoch, nota) del ultimo latido, o (0, "")."""
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            d = json.load(f)
        return float(d.get("t") or 0), str(d.get("nota") or "")
    except (OSError, ValueError):
        return 0.0, ""


def esta(fresco_seg=None):
    """True si el celu latio hace menos de `fresco_seg` (esta disponible).

    OJO: si NUNCA latio, devuelve True (no bloqueo el sistema por las dudas).
    """
    t, _ = ultimo()
    if not t:
        return True
    return (time.time() - t) <= (fresco_seg or FRESCO_SEG)


def edad_seg():
    """Hace cuantos segundos que no late (None si nunca latio)."""
    t, _ = ultimo()
    if not t:
        return None
    return int(time.time() - t)


def estado():
    """Resumen legible, para mostrar/decidir."""
    t, nota = ultimo()
    if not t:
        return {"esta": True, "nunca": True, "edad_seg": None, "nota": ""}
    edad = int(time.time() - t)
    return {"esta": edad <= FRESCO_SEG, "nunca": False, "edad_seg": edad,
            "nota": nota, "fresco_seg": FRESCO_SEG}


if __name__ == "__main__":
    import sys
    if "--latir" in sys.argv:
        print("late:", latir("manual"))
    else:
        print(estado())
