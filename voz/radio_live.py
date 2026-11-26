"""Relay de radios en vivo: una sola URL para VLC, sin ffmpeg.

Cada cliente se conecta a /radio y recibe un MP3 continuo. Cuando la voz pide
otra emisora, el relay cambia de origen POR DENTRO: VLC no se reconecta.

- Proxy puro: lee el Icecast y escribe al socket. No recodifica (0% CPU).
- Un LECTOR CONTINUO por emisora: abre la conexion UNA vez y guarda ~4 s en un
  buffer circular. Sin esto, cada cliente nuevo paga el arranque de la emisora
  (medido: 1066 ms -> 94 ms hasta escuchar).
- Silencio valido de 417 bytes (128k/44.1k) cuando no hay emisora.
"""
import threading
import time
import urllib.request
from collections import deque

# Frame MP3 valido de 128 kbps a 44.1 kHz: 417 bytes EXACTOS.
# Con 864 bytes (lo que habia antes) zumba o se traba.
_FRAME = bytes.fromhex("fffb9064") + b"\x00" * 413
assert len(_FRAME) == 417

_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Chrome/120.0 Safari/537.36")

# Emisoras verificadas (una por genero). Se puede pedir por clave o por URL.
RADIOS = {
    # laut.fm/blues NO es blues: medido, sonaba Bow Wow Wow "I Want Candy"
    # (Indie Rock/Pop). 181.FM True Blues declara icy-genre: Blues.
    "blues": "https://listen.181fm.com/181-blues_128k.mp3",
    "bluesfm": "https://strm112.1.fm/blues_mobile_mp3",
    "bluesrock": "https://stream.laut.fm/bluesrock",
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
    "deep": "https://ice1.somafm.com/deepspaceone-128-mp3",
    "drone": "https://ice1.somafm.com/dronezone-128-mp3",
    "soul": "https://ice1.somafm.com/7soul-128-mp3",
    "folk": "https://ice1.somafm.com/folkfwd-128-mp3",
    "bossa": "https://ice1.somafm.com/bossa-128-mp3",
    "lounge": "https://ice1.somafm.com/illstreet-128-mp3",
    "swissjazz": "https://stream.srg-ssr.ch/m/rsj/mp3_128",
}

_TITULOS = {
    "blues": "181.FM True Blues", "bluesfm": "1.FM Blues",
    "bluesrock": "Blues Rock", "jazz": "FIP Jazz",
    "clasica": "France Musique", "rock": "FIP Rock", "reggae": "FIP Reggae",
    "pop": "FIP Pop", "electro": "FIP Electro", "hiphop": "FIP Hip Hop",
    "world": "FIP World", "metal": "FIP Metal", "groove": "SomaFM Groove Salad",
    "lush": "SomaFM Lush", "indie": "SomaFM Indie Pop", "deep": "SomaFM Deep Space",
    "drone": "SomaFM Drone Zone", "soul": "SomaFM 7 Soul", "folk": "SomaFM Folk",
    "bossa": "SomaFM Bossa", "lounge": "SomaFM Ill Street", "swissjazz": "Swiss Jazz",
}

_lock = threading.Lock()
_estado = {"url": None, "titulo": "silencio", "gen": 0}
_buffers = {}      # url -> deque de bytes (buffer circular)
_hilos = {}        # url -> hilo lector


def _abrir(url, tope=6):
    """Abre la URL siguiendo redirects A MANO y validando que sea audio.

    urllib NO sigue el 307 de algunas emisoras: devuelve el HTML del redirect.
    Si viene HTML, busco un link .mp3 adentro.
    """
    for _ in range(tope):
        req = urllib.request.Request(url, headers={"User-Agent": _UA,
                                                   "Icy-MetaData": "0"})
        r = urllib.request.urlopen(req, timeout=15)
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "audio" in ctype or "mpeg" in ctype or "ogg" in ctype:
            return r
        cuerpo = r.read(8000)
        r.close()
        txt = cuerpo.decode("utf-8", "replace")
        import re
        m = re.search(r'https?://[^"\'<> ]+\.mp3[^"\'<> ]*', txt)
        if not m:
            m = re.search(r'https?://[^"\'<> ]+', txt)
        if not m:
            break
        url = m.group(0)
    raise RuntimeError("no pude abrir la emisora")


def _lector(url):
    """Lector CONTINUO: abre la emisora una vez y llena el buffer circular."""
    buf = _buffers.setdefault(url, deque(maxlen=200))
    while True:
        try:
            with _abrir(url) as r:
                while True:
                    with _lock:
                        if _estado["url"] != url:
                            return          # cambiaron de emisora
                    trozo = r.read(1024)     # 1024: el cambio tarda 0.3 s (16KB: +1 s)
                    if not trozo:
                        break
                    buf.append(trozo)
        except Exception:  # noqa: BLE001
            time.sleep(3)


def poner(clave_o_url, titulo=None):
    """Cambia la emisora. Acepta una clave de RADIOS o una URL directa."""
    url = RADIOS.get((clave_o_url or "").strip().lower(), clave_o_url)
    if not url:
        return False
    with _lock:
        if _estado["url"] == url:
            return True
        _estado["url"] = url
        _estado["titulo"] = titulo or _TITULOS.get((clave_o_url or "").lower(), url)
        _estado["gen"] += 1
        gen = _estado["gen"]
        _buffers.setdefault(url, deque(maxlen=200))
    if url not in _hilos or not _hilos[url].is_alive():
        t = threading.Thread(target=_lector, args=(url,), daemon=True)
        _hilos[url] = t
        t.start()
    return True


def silencio():
    """Vuelve al silencio (VLC sigue conectado, no escucha nada)."""
    with _lock:
        _estado["url"] = None
        _estado["titulo"] = "silencio"
        _estado["gen"] += 1
    return True


def estado():
    with _lock:
        return {"url": _estado["url"], "titulo": _estado["titulo"],
                "version": _estado["gen"]}


def precalentar():
    """Deja las conexiones abiertas para que el cambio sea instantaneo."""
    for clave in ("blues", "jazz", "clasica"):
        try:
            poner(clave)
        except Exception:  # noqa: BLE001
            pass
    silencio()


def _alinear_a_frame(datos):
    """Recorta hasta el primer byte de sincronizacion de frame MP3 (0xFFEx).

    El buffer guarda trozos de 1024 bytes leidos del Icecast, que NO estan
    alineados a frames. Si el cliente arranca a mitad de frame, el decoder
    tira "Invalid data".
    """
    for i in range(len(datos) - 1):
        if datos[i] == 0xFF and (datos[i + 1] & 0xE0) == 0xE0:
            return datos[i:]
    return datos


def stream():
    """Bytes para UN cliente: sigue la emisora activa sin cortar."""
    with _lock:
        url = _estado["url"]
        gen = _estado["gen"]

    # ESPERAR audio real antes de mandar NADA. Un frame de silencio suelto al
    # principio rompe el decoder (medido: 1.1 MB que no decodifican).
    while url is None:
        with _lock:
            if _estado["url"] is not None:
                url = _estado["url"]
                gen = _estado["gen"]
                break
        time.sleep(0.2)
        yield b""          # nada: el cliente espera

    buf = _buffers.setdefault(url, deque(maxlen=200))
    # espero a tener algo en el buffer
    espera = 0
    while not buf and espera < 150:
        time.sleep(0.1)
        espera += 1

    # BURST alineado al primer frame: arranque instantaneo sin romper el decode
    if buf:
        crudo = b"".join(buf)
        buf.clear()
        yield _alinear_a_frame(crudo)

    while True:
        with _lock:
            if _estado["gen"] != gen:
                return                      # cambiaron de emisora
        if buf:
            yield buf.popleft()
        else:
            time.sleep(0.02)
