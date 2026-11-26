"""Devuelve el ID de un tema que YouTube REALMENTE puede reproducir.

POR QUE EN EL CELU: YouTube devuelve resultados distintos segun la IP.

POR QUE VALIDA: el buscador devuelve videos BORRADOS ("Video unavailable").
Con esos, mpv falla y yt-dlp se CUELGA intentando descargar. Hay que comprobar
que el video exista ANTES de usarlo.

La validacion es BARATA: se pide solo la metadata (`extract_flat` + player), sin
descargar nada. Devuelve en ~1 s por candidato.
"""
import sys

PLANO = {"quiet": True, "no_warnings": True, "extract_flat": True,
         "skip_download": True}
META = {"quiet": True, "no_warnings": True, "skip_download": True}


def _ids_de_busqueda(q):
    """IDs de 11 caracteres, Music primero y despues YouTube comun."""
    try:
        import yt_dlp
    except ImportError:
        return []
    ids = []
    for url in ("https://music.youtube.com/search?q=" + q.replace(" ", "%20"),
                "ytsearch8:%s audio" % q):
        try:
            with yt_dlp.YoutubeDL(PLANO) as y:
                r = y.extract_info(url, download=False)
        except Exception:  # noqa: BLE001
            continue
        for e in (r.get("entries") or []):
            v = (e or {}).get("id")
            if not v or len(str(v)) != 11 or str(v).startswith("UC"):
                continue
            if v not in ids:
                ids.append(v)
        if len(ids) >= 6:
            break
    return ids[:6]


def _existe(vid):
    """True si el video existe y tiene audio. NO descarga nada."""
    try:
        import yt_dlp
    except ImportError:
        return False, 0, "sin yt-dlp"
    try:
        with yt_dlp.YoutubeDL(META) as y:
            d = y.extract_info("https://www.youtube.com/watch?v=" + vid,
                               download=False)
    except Exception as exc:  # noqa: BLE001
        return False, 0, str(exc)[:80].replace("\n", " ")
    if not d:
        return False, 0, "sin datos"
    dur = int(d.get("duration") or 0)
    if dur < 30 or dur > 3 * 3600:
        return False, dur, "duracion %ss" % dur
    if not d.get("url") and not (d.get("formats") or []):
        return False, dur, "sin stream"
    return True, dur, ""


def buscar(q, explicar=False):
    for vid in _ids_de_busqueda(q):
        ok, dur, motivo = _existe(vid)
        if explicar:
            print("  %s %-12s %s" % ("OK " if ok else "NO ", vid,
                                     (str(dur) + "s") if ok else motivo),
                  file=sys.stderr)
        if ok:
            return vid
    return ""


if __name__ == "__main__":
    consulta = " ".join(sys.argv[1:]).strip()
    if not consulta:
        sys.exit(1)
    print(buscar(consulta, explicar=("--ver" in sys.argv)))
