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


def buscar_android(consulta):
    """Busca con el cliente ANDROID_MUSIC (el mismo que usa la app y Levyra).

    A diferencia de la busqueda web, cada resultado trae `subtitle` con la
    ETIQUETA que ve el usuario:
        "Canción • Artista"  -> track del catalogo
        "Vídeo • Canal"      -> video subido por un usuario
        "Artista • ..." / "Lista de reproducción • ..." / "Pódcast • ..."
    Devuelve [{id, titulo, etiqueta, canal, es_cancion}].
    """
    import json as _json
    import re as _re
    import urllib.request as _ur
    cuerpo = {"context": {"client": {
        "clientName": "ANDROID_MUSIC", "clientVersion": "7.27.52",
        "androidSdkVersion": 34, "hl": "es", "gl": "AR",
        "osName": "Android", "osVersion": "14"}}, "query": consulta}
    req = _ur.Request(
        "https://music.youtube.com/youtubei/v1/search?prettyPrint=false",
        data=_json.dumps(cuerpo).encode(),
        headers={"Content-Type": "application/json",
                 "User-Agent": "com.google.android.apps.youtube.music/7.27.52 "
                               "(Linux; U; Android 14)"})
    try:
        with _ur.urlopen(req, timeout=40) as r:
            d = _json.load(r)
    except Exception as e:  # noqa: BLE001
        print("  [ytmusic android] %r" % (e,))
        return []

    salida, vistos = [], set()

    def _walk(o):
        if isinstance(o, dict):
            # Dos formatos: top result (headerData) y lista (musicListItemData)
            h = o.get("headerData") or o.get("musicListItemData")
            if isinstance(h, dict) and h.get("title"):
                txt = _json.dumps(o, ensure_ascii=False)
                # json.dumps mete ESPACIO despues de los dos puntos.
                v = _re.findall(r'"videoId":\s*"([A-Za-z0-9_-]{11})"', txt)
                vid = v[0] if v else ""
                if vid and vid not in vistos:
                    vistos.add(vid)
                    sub = h.get("subtitle") or ""
                    partes = [x.strip() for x in sub.split("•")]
                    etq = partes[0] if partes else ""
                    salida.append({
                        "id": vid, "titulo": h.get("title") or "",
                        "etiqueta": etq,
                        "canal": partes[1] if len(partes) > 1 else "",
                        "es_cancion": etq.lower().startswith("canci")})
            for v in o.values():
                _walk(v)
        elif isinstance(o, list):
            for v in o:
                _walk(v)

    _walk(d)
    return salida


def buscar_cancion(consulta, maximo=10, tope_seg=45):
    """Busca y se queda SOLO con lo que el cliente marca como "Canción".

    Es lo que pidio Leandro: "que tire, vaya testeando que tenga marca de
    artista y ahi recien autoplay".

    La marca sale del MISMO cliente que usa la app (ANDROID_MUSIC): cada
    resultado trae `subtitle` = "Canción • Artista" o "Vídeo • Canal".
    Se prueba la consulta tal cual y con variantes, y se devuelve la primera
    que tenga etiqueta "Canción". Si no hay ninguna, None (no se abre un video).
    """
    c = _limpiar(consulta)
    probadas = set()
    for _q in (c, c + " cancion", c + " song", c + " audio"):
        if _q in probadas:
            continue
        probadas.add(_q)
        for _r in buscar_android(_q)[:maximo]:
            if _r.get("es_cancion"):
                return {"id": _r["id"], "titulo": _r["titulo"],
                        "dur": None, "consulta": c, "es_cancion": True,
                        "canal": _r.get("canal") or "", "etiqueta": "Canción"}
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
