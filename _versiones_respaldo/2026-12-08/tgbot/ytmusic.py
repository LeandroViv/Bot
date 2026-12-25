"""YOUTUBE MUSIC: buscar el catálogo y devolver el video a reproducir.

Reparto: el SERVIDOR solo BUSCA (metadatos: id, título, canal, duración). El
que reproduce es el CELU con mpv/yt-dlp, porque la URL de audio de YouTube va
firmada con la IP del que la pide (desde el sandbox da 403).

Por eso acá se devuelve el `video_id`: el celu arma
`https://music.youtube.com/watch?v=<id>` y yt-dlp resuelve con SU IP.
"""
import re

CACHE = {}
MAX_CACHE = 200


def _limpio(txt):
    return re.sub(r"\s+", " ", (txt or "")).strip()


def _extraer(consulta, n, musica=True):
    try:
        import yt_dlp
    except ImportError:
        return []
    base = ("https://music.youtube.com/search?q=%s" if musica
            else "https://www.youtube.com/results?search_query=%s")
    url = base % __import__("urllib.parse").parse.quote(consulta)
    opciones = {"quiet": True, "no_warnings": True, "extract_flat": True,
                "skip_download": True, "playlistend": n}
    try:
        with yt_dlp.YoutubeDL(opciones) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:  # noqa: BLE001
        return []
    salida = []
    for e in (info or {}).get("entries") or []:
        if not e or not e.get("id"):
            continue
        dur = e.get("duration")
        salida.append({"id": e["id"], "titulo": _limpio(e.get("title")),
                       "canal": _limpio(e.get("channel") or e.get("uploader")),
                       "dur": int(dur) if dur else None,
                       "url": "https://music.youtube.com/watch?v=" + e["id"]})
    return salida


def _deezer(consulta, n=5):
    """Deezer: previews de 30 s, sin clave y sin bloqueo por IP."""
    import json as _json
    import urllib.parse
    import urllib.request
    url = ("https://api.deezer.com/search?limit=%d&q=%s"
           % (n, urllib.parse.quote(consulta)))
    try:
        with urllib.request.urlopen(url, timeout=12) as resp:
            d = _json.load(resp)
    except Exception:  # noqa: BLE001
        return []
    salida = []
    for x in d.get("data") or []:
        if not x.get("preview"):
            continue
        salida.append({"id": "dz:" + str(x.get("id")),
                       "titulo": "%s - %s" % ((x.get("artist") or {}).get("name", ""),
                                              x.get("title", "")),
                       "canal": (x.get("artist") or {}).get("name", ""),
                       "dur": x.get("duration") or 30,
                       "url": x.get("preview"),
                       "preview": x.get("preview"),
                       "cover": (x.get("album") or {}).get("cover_medium") or "",
                       "fuente": "deezer"})
    return salida


def buscar(consulta, n=5):
    """Busca en YouTube Music y, si no hay, en YouTube. Devuelve lista."""
    consulta = _limpio(consulta)
    if not consulta:
        return []
    if consulta in CACHE:
        return CACHE[consulta]
    resultados = _extraer(consulta, n, musica=True)
    if not resultados:
        resultados = _extraer(consulta, n, musica=False)
    if not resultados:
        # YouTube bloquea la IP del servidor: Deezer funciona siempre.
        resultados = _deezer(consulta, n)
    if len(CACHE) > MAX_CACHE:
        CACHE.clear()
    CACHE[consulta] = resultados
    return resultados


def mejor(consulta, min_seg=45, max_seg=3600):
    """El primer VIDEO razonable (descarta canales, playlists y mixes).

    TRAMPA: la busqueda de music.youtube devuelve tambien canales y playlists.
    Los canales tienen id que empieza con "UC" y titulo vacio en modo flat.
    """
    palabras = [p for p in _limpio(consulta).lower().split() if len(p) > 2]
    candidatos = []
    for r in buscar(consulta):
        vid = r.get("id") or ""
        if vid.startswith("dz:"):
            return r          # preview de Deezer: vale igual para la web
        if not vid or vid.startswith("UC") or vid.startswith("PL"):
            continue
        if not (r.get("titulo") or "").strip():
            continue
        dur = r.get("dur")
        if dur and (dur < min_seg or dur > max_seg):
            continue
        # Preferencia: que el titulo tenga alguna palabra del pedido.
        puntos = sum(1 for p in palabras if p in (r.get("titulo") or "").lower())
        candidatos.append((puntos, r))
    if not candidatos:
        return None
    candidatos.sort(key=lambda x: -x[0])
    return candidatos[0][1]


def decir(consulta):
    """Texto corto para la voz: 'Te pongo X de Y'."""
    r = mejor(consulta)
    if not r:
        return ""
    if r.get("canal"):
        return "Te pongo %s, de %s." % (r["titulo"], r["canal"])
    return "Te pongo %s." % r["titulo"]


if __name__ == "__main__":
    import sys
    consulta = " ".join(sys.argv[1:]) or "divididos alas"
    for r in buscar(consulta, 3):
        print(r)
