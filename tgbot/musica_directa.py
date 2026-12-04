"""Musica DIRECTA: busca el tema y devuelve una URL que SUENA SOLA (VLC).

Por que: en YouTube Music/Spotify, una busqueda solo te deja las palabras en el
buscador (hay que tocar play a mano). Para que SUENE AUTOMATICO hay que darle al
reproductor una URL DIRECTA de audio.

Como: `yt-dlp` busca el video y saca la URL directa del stream de audio (la del
CDN de Google). VLC la abre y reproduce de una.

LEGAL: yt-dlp obtiene la URL publica del stream; no redistribuye nada. Es lo
mismo que tocar play en YouTube. (Uso personal.)
"""
import json
import os
import re
import subprocess
import urllib.parse


def _es_video_id(v):
    """Un id de video de YouTube son 11 caracteres. Los CANALES empiezan con
    "UC" y tienen 24: si se toma uno, VLC abre el canal en vez del tema."""
    return bool(v) and len(v) == 11 and not v.startswith("UC")


def _buscar_id_music(consulta):
    """Busca en YOUTUBE MUSIC y devuelve el primer VIDEO (no canal)."""
    try:
        import yt_dlp
    except ImportError:
        return None
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True,
                               "no_warnings": True}) as y:
            r = y.extract_info(
                "https://music.youtube.com/search?q=" +
                consulta.replace(" ", "+"), download=False)
            for e in (r.get("entries") or []):
                v = e.get("id")
                if _es_video_id(v):
                    return v
    except Exception:  # noqa: BLE001
        return None
    return None


def _buscar_id(consulta):
    """El id del video mas relevante en YouTube (o None)."""
    try:
        import yt_dlp
    except ImportError:
        return None
    # YOUTUBE MUSIC PRIMERO (lo que pidio Leandro).
    _v = _buscar_id_music(consulta)
    if _v:
        return _v
    # Respaldo: busqueda normal de YouTube.
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True,
                               "default_search": "ytsearch1",
                               "no_warnings": True}) as y:
            r = y.extract_info("ytsearch1:" + consulta, download=False)
            if r and r.get("entries"):
                _v = r["entries"][0].get("id")
                if _es_video_id(_v):
                    return _v
    except Exception as exc:  # noqa: BLE001
        print(f"  [musica_directa] busqueda fallo: {exc!r}")
    return None


def url_directa(consulta):
    """Busca `consulta` y devuelve (url_audio_directa, titulo) o (None, None)."""
    vid = _buscar_id(consulta)
    if not vid:
        return None, None
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True,
                               "format": "bestaudio[ext=m4a]/bestaudio",
                               "skip_download": True}) as y:
            d = y.extract_info("https://www.youtube.com/watch?v=" + vid,
                               download=False)
        return d.get("url"), d.get("title")
    except Exception as exc:  # noqa: BLE001
        print(f"  [musica_directa] stream fallo: {exc!r}")
        return None, None


def comando_vlc(consulta):
    """El comando para que VLC reproduzca `consulta` de una. Devuelve dict|None."""
    url, titulo = url_directa(consulta)
    if not url:
        return None
    # VLC con la URL directa: reproduce solo, sin buscar.
    cmd = f'am start -a android.intent.action.VIEW -d "{url}" -t "audio/*"'
    return {"consulta": consulta, "titulo": titulo or consulta,
            "url": url, "comando": cmd, "servicio": "vlc-directo"}


def comando_app(consulta):
    """Abre el tema puntual en la app de YOUTUBE MUSIC.

    Por que YT Music y no YouTube: YT Music **reproduce en 2do plano** (YouTube
    comun pausa al cambiar de app, salvo Premium). El link `music.youtube.com/
    watch?v=<id>` abre la app en ESE tema. (Android no deja autoplay: hay que
    tocar play, es una restriccion del sistema.)
    """
    vid = _buscar_id(consulta)
    if not vid:
        return None
    url = f"https://music.youtube.com/watch?v={vid}"
    return {"consulta": consulta, "id": vid, "servicio": "youtube-music",
            "url": url,
            "comando": f'am start -a android.intent.action.VIEW -d "{url}"'}


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "los redondos ji ji ji"
    r = comando_vlc(q)
    print("titulo:", r["titulo"] if r else "(no)")
    print("url:", (r["url"][:80] + "...") if r else "(no)")
    print("comando:", r["comando"][:120] if r else "(no)")
