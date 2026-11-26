"""Devuelve el ID del tema que pide el usuario, buscando en MUSIC (catalogo).

POR QUE EN EL CELU: YouTube devuelve resultados distintos segun la IP. Desde el
datacenter la busqueda vuelve SOLO videos de usuarios, y RiPlay los abre con
DURACION 0 (no los puede resolver: no son del catalogo). Con la IP del celu
aparece el catalogo y el tema suena.

Uso:  python3 ver_resolver.py "thriller michael jackson"
"""
import sys


def buscar(q):
    try:
        import yt_dlp
    except ImportError:
        return ""
    o = {"quiet": True, "no_warnings": True, "extract_flat": True,
         "skip_download": True}
    ids = []
    for url in ("https://music.youtube.com/search?q=" + q.replace(" ", "%20"),
                "ytsearch6:%s audio" % q):
        try:
            with yt_dlp.YoutubeDL(o) as y:
                r = y.extract_info(url, download=False)
            for e in (r.get("entries") or []):
                v = e.get("id") if e else None
                if v and len(str(v)) == 11 and v not in ids:
                    ids.append(v)
        except Exception:  # noqa: BLE001
            continue
        if len(ids) >= 3:
            break
    return ids[0] if ids else ""


if __name__ == "__main__":
    print(buscar(" ".join(sys.argv[1:]) if len(sys.argv) > 1 else ""))
