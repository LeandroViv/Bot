
"""Tareas y recordatorios que el bot guarda cuando se lo piden.

- "llamame en 5 min"        -> tarea con hora (la dispara recordatorios.py).
- "anotame que tengo que X" -> tarea sin hora (queda pendiente).
- "recordame X"             -> tarea sin hora.

Archivo: /workspace/tgbot/memoria/tareas.json
"""
import json
import os
import time

BASE = "/workspace/tgbot/memoria"
ARCHIVO = os.path.join(BASE, "tareas.json")


def _leer():
    try:
        return json.load(open(ARCHIVO, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _escribir(l):
    os.makedirs(BASE, exist_ok=True)
    with open(ARCHIVO, "w", encoding="utf-8") as f:
        json.dump(l, f, ensure_ascii=False, indent=1)


def agregar(texto, cuando=None):
    """Guarda una tarea. Si `cuando` es epoch, tiene hora; si no, es pendiente."""
    l = _leer()
    t = {"id": str(int(time.time() * 1000)), "texto": texto.strip(),
         "cuando": float(cuando) if cuando else None, "hecho": False,
         "creado": time.time()}
    l.append(t)
    _escribir(l)
    return t


def pendientes():
    return [t for t in _leer() if not t.get("hecho")]


def marcar_hecho(id_tarea):
    l = _leer()
    for t in l:
        if t["id"] == id_tarea:
            t["hecho"] = True
    _escribir(l)


if __name__ == "__main__":
    import sys
    if "--ver" in sys.argv:
        print(json.dumps(pendientes(), ensure_ascii=False, indent=2))
    else:
        print("uso: tareas.py --ver")
