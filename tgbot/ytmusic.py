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


def buscar(consulta):
    """Busca el tema. Music primero, youtube de respaldo. Devuelve dict o None."""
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
