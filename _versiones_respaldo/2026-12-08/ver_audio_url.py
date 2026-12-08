
"""Devuelve la URL DIRECTA del audio de un video de YouTube.

POR QUE ESTA EN EL CELU: la URL de googlevideo queda FIRMADA para la IP que la
pidio. Resuelta desde el sandbox da 403 al bajarla (medido). Resuelta en el
telefono, ese mismo telefono la reproduce sin problema.

Uso:  python3 ver_audio_url.py <video_id>
"""
import sys


def url_audio(vid):
    if not vid:
        return ""
    try:
        import yt_dlp
    except ImportError:
        return ""
    o = {"quiet": True, "no_warnings": True, "skip_download": True,
         "format": "bestaudio[ext=m4a]/bestaudio"}
    try:
        with yt_dlp.YoutubeDL(o) as y:
            d = y.extract_info("https://www.youtube.com/watch?v=" + vid,
                               download=False)
        return (d or {}).get("url") or ""
    except Exception:  # noqa: BLE001
        return ""


if __name__ == "__main__":
    print(url_audio(sys.argv[1] if len(sys.argv) > 1 else ""))
