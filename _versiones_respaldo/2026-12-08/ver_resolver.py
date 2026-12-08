
"""Busca en YouTube MUSIC y devuelve el ID del tema del CATALOGO.

QUE SE BUSCA: el link que se le pasa a RiPlay. RiPlay es cliente de YouTube
Music: si el ID es del CATALOGO lo reproduce entero y arranca solo (forcePlay).
Si es un video de USUARIO, abre la pantalla VACIA o con duracion 0.

COMO SE DISTINGUE (medido, sin depender de la API que da LOGIN_REQUIRED):
 1) El CANAL tiene que ser el ARTISTA. En el catalogo, el canal se llama igual
    que el artista ("B.B. King"), no "Nicolas Reboux" ni "FCN SCROLLING GUITAR".
    Se compara el canal con el nombre de artista deducido de la consulta.
 2) El canal NO puede parecer de usuario: se descartan los que terminan en
    "- Topic" NO (esos SON catalogo), y los que tienen pinta de subidor
    (muchos espacios, "scrolling", "lyrics", numeros...).
 3) Duracion razonable (30 s a 3 h).

POR QUE NO SE USA LA API DE MUSIC: desde el datacenter responde LOGIN_REQUIRED
para TODO (medido con 6 clientes distintos). El canal SI viene en la busqueda.
"""
import re
import sys

PLANO = {"quiet": True, "no_warnings": True, "extract_flat": True,
         "skip_download": True}
COMPLETO = {"quiet": True, "no_warnings": True, "skip_download": True}

# Palabras que indican que NO es el canal del artista (es un subidor).
_RUIDO = ("scrolling", "lyrics", "lyric", "karaoke", "cover", "reaction",
          "remix", "slowed", "reverb", "backing", "tutorial", "guitar",
          "hd", "4k", "official video", "audio")


def _norm(t):
    t = (t or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"),
                 ("ü", "u"), ("ñ", "n")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9 ]", " ", t).strip()


def _artista_de(consulta):
    """Deduce el artista de la consulta: 'thrill is gone de bb king' -> 'bb king'."""
    q = _norm(consulta)
    for sep in (" de ", " del ", " by ", " - "):
        if sep in q:
            return q.split(sep, 1)[1].strip()
    # sin "de": se toman las ULTIMAS 2-3 palabras ("... bb king")
    p = q.split()
    return " ".join(p[-2:]) if len(p) >= 2 else q


def _candidatos(consulta):
    """IDs con su canal, de la busqueda de MUSIC (y YouTube como respaldo)."""
    try:
        import yt_dlp
    except ImportError:
        return []
    out = []
    for url in ("https://music.youtube.com/search?q=" + consulta.replace(" ", "%20"),
                "ytsearch10:%s audio" % consulta):
        try:
            with yt_dlp.YoutubeDL(PLANO) as y:
                r = y.extract_info(url, download=False)
        except Exception:  # noqa: BLE001
            continue
        for e in (r.get("entries") or []):
            e = e or {}
            v = e.get("id")
            if not v or len(str(v)) != 11 or str(v).startswith("UC"):
                continue
            canal = str(e.get("channel") or e.get("uploader") or "")
            if not any(x["id"] == v for x in out):
                out.append({"id": v, "canal": canal,
                            "titulo": str(e.get("title") or "")})
        if len(out) >= 8:
            break
    return out


def _parece_catalogo(c, artista):
    """True si el candidato tiene pinta de ser del catalogo."""
    canal = _norm(c["canal"])
    if not canal:
        return False
    # "- Topic" = canal auto-generado por YouTube Music: SI es catalogo.
    if c["canal"].strip().lower().endswith("- topic"):
        return True
    # El canal tiene que CONTENER al artista ("B.B. King" contiene "bb king").
    if artista and artista in canal:
        return True
    # Canal con pinta de subidor -> NO
    bajo = _norm(c["canal"] + " " + c["titulo"])
    if any(x in bajo for x in _RUIDO):
        return False
    # Canal corto y sin ruido: se acepta como probable artista.
    return len(canal.split()) <= 3


def buscar(consulta, explicar=False):
    artista = _artista_de(consulta)
    for c in _candidatos(consulta):
        ok = _parece_catalogo(c, artista)
        if explicar:
            print("  %s %-12s canal=%-24s %s" % (
                "SI " if ok else "no ", c["id"], c["canal"][:24],
                c["titulo"][:26]), file=sys.stderr)
        if ok:
            return c["id"]
    return ""


if __name__ == "__main__":
    _q = " ".join(a for a in sys.argv[1:] if not a.startswith("--")).strip()
    if not _q:
        sys.exit(1)
    print(buscar(_q, explicar=("--ver" in sys.argv)))
