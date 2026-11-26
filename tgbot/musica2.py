"""Cola SOLO de RADIOS para MacroDroid / VLC (no necesita Termux).

Las radios son URLs publicas de Icecast: se abren con VLC desde el celu sin
Termux. Esta cola es distinta de `musica.py` (temas puntuales, que si necesitan
Termux) a proposito: si se mezclan, Vera cree que Termux corre y promete temas
que nunca suenan.

Archivo: memoria/musica2_cola.jsonl  (una linea por pedido)
  {"t": epoch, "titulo": "...", "url": "...", "hecho": false}
"""
import json
import os
import time

COLA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "memoria", "musica2_cola.jsonl")

# Radios verificadas (Icecast publico: andan desde el sandbox Y el celu).
RADIOS = {
    # laut.fm/blues NO es blues (medido: sonaba Indie Rock/Pop). 181.FM si.
    "blues": "https://listen.181fm.com/181-blues_128k.mp3",
    "bluesfm": "https://strm112.1.fm/blues_mobile_mp3",
    "jazz": "https://icecast.radiofrance.fr/fipjazz-midfi.mp3",
    "clasica": "https://icecast.radiofrance.fr/francemusique-midfi.mp3",
    "rock": "https://icecast.radiofrance.fr/fiprock-midfi.mp3",
    "reggae": "https://icecast.radiofrance.fr/fipreggae-midfi.mp3",
    "pop": "https://icecast.radiofrance.fr/fippop-midfi.mp3",
    "electro": "https://icecast.radiofrance.fr/fipelectro-midfi.mp3",
    "hiphop": "https://icecast.radiofrance.fr/fiphiphop-midfi.mp3",
    "world": "https://icecast.radiofrance.fr/fipworld-midfi.mp3",
    "metal": "https://icecast.radiofrance.fr/fipmetal-midfi.mp3",
    "groove": "https://ice1.somafm.com/groovesalad-128-mp3",
    "lush": "https://ice1.somafm.com/lush-128-mp3",
    "indie": "https://ice1.somafm.com/indiepop-128-mp3",
    "soul": "https://ice1.somafm.com/7soul-128-mp3",
    "bossa": "https://ice1.somafm.com/bossa-128-mp3",
}


def _leer():
    try:
        with open(COLA, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError):
        return []


def _escribir(items):
    os.makedirs(os.path.dirname(COLA), exist_ok=True)
    with open(COLA, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def encolar(clave_o_url, titulo=None):
    """Encola una RADIO. Borra los pendientes anteriores (suena solo lo actual)."""
    url = RADIOS.get((clave_o_url or "").strip().lower(), clave_o_url)
    if not url:
        return False
    _escribir([{"t": time.time(), "titulo": titulo or clave_o_url, "url": url,
                "hecho": False}])
    return True


def pendientes(limite=10):
    return [i for i in _leer() if not i.get("hecho")][:limite]


def marcar_hecho(url_o_titulo):
    items = _leer()
    n = 0
    for it in items:
        if url_o_titulo in (it.get("url"), it.get("titulo")):
            it["hecho"] = True
            n += 1
    _escribir(items)
    return n
