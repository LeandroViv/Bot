"""ytmusic: el SERVIDOR solo BUSCA; el CELU reproduce con el <iframe>.

Por que este reparto (y no yt-dlp + VLC):
  - YouTube firma la URL de audio CON LA IP de quien la pide. Pedirla en el
    sandbox y sonar en el celu da 403 (probado con 5 clientes de yt-dlp).
  - El <iframe> de YouTube usa la IP DEL CELU -> no da 403 y suena ENTERO.
  - No hace falta Termux, ni VLC, ni RiPlay.

Aca solo se buscan METADATOS (titulo + id): `--flat-playlist` no baja audio,
asi que la IP del sandbox no importa.

Busca en YouTube MUSIC primero, youtube.com de respaldo. Filtra lo que no es
un tema: <45 s (shorts) y >1 h (directos/mixes).
"""
import os

import json

MIN_SEG = 45
MAX_SEG = 3600


def _ydl():
    import yt_dlp
    return yt_dlp.YoutubeDL({
        "quiet": True,
        "extract_flat": True,      # SOLO metadatos: no baja nada
        "no_warnings": True,
        "noplaylist": True,
    })


def _es_video_id(v):
    """Id de video = 11 chars. Los canales empiezan con 'UC' y tienen 24."""
    return bool(v) and len(v) == 11 and not v.startswith("UC")


def _limpiar(consulta):
    """Saca verbos y relleno del pedido: 'poneme X de Y' -> 'X de Y'."""
    t = (consulta or "").strip()
    for pre in ("poneme ", "poneme el ", "poneme la ", "pon ", "tocame ",
                "reproducime ", "quiero escuchar ", "poneme un ", "poneme una "):
        if t.lower().startswith(pre):
            t = t[len(pre):]
            break
    return t.strip() or consulta


def _buscar_en(fuente, consulta):
    """Devuelve (id, titulo, dur) del primer VIDEO valido, o None."""
    q = consulta.replace(" ", "+")
    url = fuente.format(q=q)
    try:
        with _ydl() as y:
            r = y.extract_info(url, download=False)
    except Exception:  # noqa: BLE001
        return None
    for e in (r.get("entries") or []):
        v = e.get("id")
        if not _es_video_id(v):
            continue
        dur = e.get("duration")
        if dur is not None:
            try:
                dur = float(dur)
            except (TypeError, ValueError):
                dur = None
            if dur and (dur < MIN_SEG or dur > MAX_SEG):
                continue
        return {"id": v, "titulo": e.get("title") or consulta,
                "dur": int(dur) if dur else None}
    return None


# ARCHIVO DE COOKIES de YouTube Music (opcional pero necesario para "solo
# canciones"): con la sesion de una cuenta, la busqueda SI devuelve el catalogo
# y los canales "<Artista> - Topic". Sin cookies, la busqueda publica devuelve
# solo videos subidos por usuarios.
_COOKIES = os.environ.get("YTMUSIC_COOKIES") or "/workspace/.ytmusic_cookies.txt"


def _ytm():
    """Cliente de YouTube Music, con sesion si hay cookies."""
    from ytmusicapi import YTMusic
    import logging as _lg
    _lg.disable(_lg.CRITICAL)
    if os.path.isfile(_COOKIES) and os.path.getsize(_COOKIES) > 40:
        try:
            return YTMusic(_COOKIES), True
        except Exception as _e:  # noqa: BLE001
            print("  [ytmusic] cookies invalidas: %r" % (_e,))
    return YTMusic(), False


def con_sesion():
    """TRUE si hay cookies cargadas (la busqueda devuelve el catalogo)."""
    return _ytm()[1]


def _es_cancion(video_id):
    """TRUE si el video es una CANCION del catalogo de YouTube Music.

    COMO SE DISTINGUE (medido con dos casos reales):
      video   -> canal "Mundo Blues"        (usuario que subio un video)
      cancion -> canal "B.B. King - Topic"  (track oficial del catalogo)

    YouTube Music marca los tracks del catalogo con un canal "<Artista> - Topic".
    Es la unica marca confiable: `videoType` devuelve UGC para los DOS, y el
    filtro `filter="songs"` de la API viene vacio (bloqueo del cliente web).
    """
    if not video_id:
        return False
    try:
        _y, _ = _ytm()
        _pl = _y.get_watch_playlist(video_id, limit=1)
        _t = (_pl.get("tracks") or [{}])[0]
        for _a in (_t.get("artists") or []):
            if " - Topic" in (_a.get("name") or ""):
                return True
    except Exception:  # noqa: BLE001
        pass
    return False


def buscar_cancion(consulta, maximo=10, tope_seg=45):
    """Busca y TESTEA cada candidato hasta encontrar uno con MARCA DE ARTISTA.

    Es lo que pidio Leandro: "que tire, vaya testeando que tenga marca de
    artista y ahi recien autoplay".

    Que es "marca de artista": el canal del track es "<Artista> - Topic".
    YouTube Music lo usa SOLO para tracks del catalogo:
        video   -> canal "Mundo Blues"
        cancion -> canal "B.B. King - Topic"

    OJO (medido): la busqueda publica de YouTube Music devuelve CASI SOLO
    videos; el catalogo no aparece. Por eso se prueban varias busquedas y se
    mira cada resultado con get_watch_playlist. Si ninguna trae la marca, se
    devuelve None y el llamador avisa (no se abre un video a ciegas).
    """
    c = _limpiar(consulta)
    vistas = set()
    probados = 0
    # Varias formas del mismo pedido: la marca aparece en alguna.
    for _q in (c, c + " topic", c + " cancion", c + " song"):
        for _e in _candidatos(_q):
            _v = _e.get("id")
            # OJO: `_es_video_id` descarta los canales (UC...), playlists (PL..)
            # y mixes. ANTES se contaban en el tope, asi que 10 canales se
            # comian el limite y no se probaba ningun video de verdad.
            if not _v or _v in vistas or not _es_video_id(_v):
                continue
            vistas.add(_v)
            probados += 1
            if probados > maximo:
                break
            if not _es_cancion(_v):
                continue
            _dur = _e.get("duration")
            try:
                _dur = float(_dur) if _dur else None
            except (TypeError, ValueError):
                _dur = None
            return {"id": _v, "titulo": _e.get("title") or c,
                    "dur": int(_dur) if _dur else None, "consulta": c,
                    "es_cancion": True, "canal": _canal(_v)}
    return None


def _candidatos(consulta):
    """Resultados crudos de YouTube Music para una busqueda (o [])."""
    q = consulta.replace(" ", "+")
    try:
        with _ydl() as y:
            r = y.extract_info("https://music.youtube.com/search?q=" + q,
                               download=False)
        return r.get("entries") or []
    except Exception:  # noqa: BLE001
        return []


def _canal(video_id):
    """El canal del track (para el log y para mostrar de donde salio)."""
    try:
        _y, _ = _ytm()
        _pl = _y.get_watch_playlist(video_id, limit=1)
        _t = (_pl.get("tracks") or [{}])[0]
        return ", ".join(a.get("name") or "" for a in (_t.get("artists") or []))
    except Exception:  # noqa: BLE001
        return ""


def buscar(consulta, solo_canciones=False):
    """Busca el tema. Music primero, youtube de respaldo. Devuelve dict o None."""
    if solo_canciones:
        r = buscar_cancion(consulta)
        if r:
            return r
        return None
    c = _limpiar(consulta)
    r = _buscar_en("https://music.youtube.com/search?q={q}", c)
    if not r:
        r = _buscar_en("https://www.youtube.com/results?search_query={q}", c)
    if r:
        r["consulta"] = c
    return r


def url_watch(video_id):
    return "https://music.youtube.com/watch?v=%s" % video_id


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "thrill is gone bb king"
    r = buscar(q)
    print(json.dumps(r, ensure_ascii=False, indent=2))
