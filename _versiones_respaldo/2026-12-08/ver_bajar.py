
"""Baja el audio de un video de YouTube usando la API de yt-dlp (no el CLI).

POR QUE EN PYTHON Y NO CON EL CLI: el CLI de yt-dlp, en Termux, se QUEDA
COLGADO resolviendo la firma ("Downloading web player API JSON" y ahi queda,
medido). La MISMA libreria en Python, con los mismos parametros que usa
`ver_audio_url.py` (que SI funciona y es el que alimenta a mpv), descarga bien.

Uso:  python3 ver_bajar.py <video_id> <carpeta_destino>
Imprime la RUTA del archivo bajado (o nada si fallo).
"""
import os
import sys


def bajar(vid, carpeta):
    if not vid or not carpeta:
        return ""
    try:
        import yt_dlp
    except ImportError:
        print("FALTA yt-dlp", file=sys.stderr)
        return ""

    os.makedirs(carpeta, exist_ok=True)
    plantilla = os.path.join(carpeta, "vera_%s.%%(ext)s" % vid)

    o = {
        "quiet": True,
        "no_warnings": True,
        # m4a PRIMERO (29/11): Android indexa el .webm como VIDEO, no como
        # musica (MediaStore deja IS_MUSIC=0), y Kreate solo lista lo que tiene
        # IS_MUSIC != 0 -> el tema quedaba invisible en la biblioteca. El m4a es
        # un contenedor de audio puro y se indexa como musica. El respaldo
        # `bestaudio/best` cubre los videos que no tienen pista m4a.
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": plantilla,
        "noplaylist": True,
        "nopart": True,
        "retries": 3,
        "socket_timeout": 20,
        # sin postproceso: para escuchar no hace falta remuxear (y ffmpeg en
        # Termux es otro punto de falla).
        "postprocessors": [],
        "progress_hooks": [],
        "logger": None,
    }
    try:
        with yt_dlp.YoutubeDL(o) as y:
            info = y.extract_info("https://www.youtube.com/watch?v=" + vid,
                                  download=True)
    except Exception as exc:  # noqa: BLE001
        print("ERROR: %s" % str(exc)[:200], file=sys.stderr)
        return ""

    # yt-dlp deja el archivo con la extension real: la busco.
    for ext in ("m4a", "webm", "opus", "mp4", "mka"):
        ruta = os.path.join(carpeta, "vera_%s.%s" % (vid, ext))
        if os.path.isfile(ruta) and os.path.getsize(ruta) > 0:
            return ruta
    # ultimo recurso: lo que diga la metadata
    if info:
        r = info.get("requested_downloads") or []
        if r and r[0].get("filepath") and os.path.isfile(r[0]["filepath"]):
            return r[0]["filepath"]
    return ""


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(1)
    print(bajar(sys.argv[1], sys.argv[2]))
