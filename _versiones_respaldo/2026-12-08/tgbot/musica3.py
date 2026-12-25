"""musica3: la cola de TEMAS para mpv (la que el proyecto usa desde el 23/11).

Por que existe separada de musica.py: musica.py es de la epoca de YouTube Music
y VLC. La decision del 23/11 fue **mpv unicamente**. Esta cola:
  - arma el comando con `-p is.xyz.mpv -t audio/*` (el que REPRODUCE);
  - `encolar()` BORRA los pendientes anteriores (suena solo lo actual: antes
    quedaban items de mas y el celu reabria el mismo tema);
  - `marcar_hecho()` compara por CONSULTA (no por comando), porque el comando
    de los temas venia vacio -> `marcados: 0` -> el celu reabria en loop.

Se sirve en /musica (el script del celu lee de ahi).
"""
import json
import os
import time

import mpv_cmd

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memoria")
COLA = os.path.join(BASE, "musica_cola.jsonl")


def _leer():
    try:
        with open(COLA, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError):
        return []


def _escribir(items):
    os.makedirs(BASE, exist_ok=True)
    with open(COLA, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def encolar(consulta, url=None, video_id=None, titulo=None, servicio="mpv"):
    """Deja UN pedido. Borra los pendientes anteriores (suena solo lo actual)."""
    if not url and video_id:
        url = "https://www.youtube.com/watch?v=%s" % video_id
    if not url:
        return None
    item = {
        "t": time.time(),
        "consulta": consulta,
        "titulo": titulo or consulta,
        "servicio": servicio,
        "url": url,
        "video_id": video_id or "",
        "comando": mpv_cmd.comando_mpv(url),
        "estado": "pendiente",
    }
    _escribir([item])          # BORRA lo anterior a proposito
    return item


def encolar_parar(url_silencio):
    """Encola el silencio (cargar mudo.mp3 con el mismo intent de mpv)."""
    item = {"t": time.time(), "consulta": "__parar__", "titulo": "silencio",
            "servicio": "mpv", "url": url_silencio,
            "comando": mpv_cmd.comando_parar(url_silencio),
            "estado": "pendiente"}
    _escribir([item])
    return item


def pendientes(limite=10):
    return [i for i in _leer() if i.get("estado") != "hecho"][:limite]


def marcar_hecho(comando=None, consulta=None, titulo=None):
    """Marca hecho por CONSULTA (el comando puede venir vacio en los temas)."""
    items = _leer()
    n = 0
    for it in items:
        if it.get("estado") == "hecho":
            continue
        if ((comando and it.get("comando") == comando)
                or (consulta and it.get("consulta") == consulta)
                or (titulo and it.get("titulo") == titulo)):
            it["estado"] = "hecho"
            n += 1
    _escribir(items)
    return n
