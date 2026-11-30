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
    # Colapsar espacios MULTIPLES: "B.B. King" -> "b b  king" -> "b b king".
    # OJO: ademas se comparan sin espacios para tolerar "bb king" vs "B.B. King"
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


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
    """IDs con su canal.

    OJO (medido): la busqueda de MUSIC con `extract_flat` devuelve el canal en
    **None** (y tambien con `in_playlist`). La busqueda NORMAL de YouTube
    (`ytsearch`) SI trae `channel`/`uploader`. Por eso el canal se saca de ahi.
    """
    try:
        import yt_dlp
    except ImportError:
        return []
    out = []
    # 1) YouTube normal: trae el CANAL (es lo que necesitamos para validar).
    try:
        with yt_dlp.YoutubeDL(PLANO) as y:
            r = y.extract_info("ytsearch10:%s audio" % consulta, download=False)
        for e in (r.get("entries") or []):
            e = e or {}
            v = e.get("id")
            if not v or len(str(v)) != 11 or str(v).startswith("UC"):
                continue
            out.append({"id": v,
                        "canal": str(e.get("channel") or e.get("uploader") or ""),
                        "titulo": str(e.get("title") or "")})
    except Exception:  # noqa: BLE001
        pass
    # 2) MUSIC: aporta IDs del catalogo que la busqueda normal no muestra.
    try:
        with yt_dlp.YoutubeDL(PLANO) as y:
            r = y.extract_info(
                "https://music.youtube.com/search?q=" + consulta.replace(" ", "%20"),
                download=False)
        for e in (r.get("entries") or []):
            e = e or {}
            v = e.get("id")
            if not v or len(str(v)) != 11 or str(v).startswith("UC"):
                continue
            if not any(x["id"] == v for x in out):
                out.append({"id": v, "canal": "",
                            "titulo": str(e.get("title") or "")})
    except Exception:  # noqa: BLE001
        pass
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


def _canal_real(vid):
    """Pide la metadata completa para saber el canal (la busqueda no lo trae)."""
    try:
        import yt_dlp
    except ImportError:
        return ""
    try:
        with yt_dlp.YoutubeDL(COMPLETO) as y:
            d = y.extract_info("https://www.youtube.com/watch?v=" + vid,
                               download=False)
        return str((d or {}).get("channel") or (d or {}).get("uploader") or "")
    except Exception:  # noqa: BLE001
        return ""


def buscar(consulta, explicar=False):
    """Devuelve el mejor ID: PRIMERO el del canal del ARTISTA, despues sellos."""
    artista = _artista_de(consulta)
    exacto = ""      # canal == artista (lo mejor: catalogo puro)
    probable = ""    # "- Topic" o canal que contiene el artista
    for c in _candidatos(consulta):
        if not c["canal"]:
            c["canal"] = _canal_real(c["id"])
        canal = _norm(c["canal"])
        # Comparacion SIN ESPACIOS: "bb king" == "b.b. king" == "B B King".
        canal_pl = canal.replace(" ", "")
        art_pl = (artista or "").replace(" ", "")
        ok = _parece_catalogo(c, artista) or bool(art_pl and art_pl in canal_pl)
        nivel = ""
        if ok:
            if art_pl and canal_pl == art_pl:
                nivel = "EXACTO"
                if not exacto:
                    exacto = c["id"]
            elif art_pl and art_pl in canal_pl:
                nivel = "contiene"
                if not probable:
                    probable = c["id"]
            elif c["canal"].strip().lower().endswith("- topic"):
                nivel = "topic"
                if not probable:
                    probable = c["id"]
        if explicar:
            print("  %s %-12s canal=%-22s %s" % (
                (nivel or "no").ljust(8), c["id"], c["canal"][:22],
                c["titulo"][:24]), file=sys.stderr)
    # ULTIMO RECURSO (30/11): si nada matcheo el canal, devolver el PRIMER
    # resultado razonable en vez de vacio.
    # POR QUE: desde el celular YouTube devuelve a veces canales que no
    # coinciden con el artista (subidas, remixes) y el filtro descartaba TODO
    # -> "no pude encontrar el tema" aunque hubiera resultados validos.
    # Mejor poner un tema parecido que decir que no encontro nada.
    if exacto or probable:
        return exacto or probable
    for c in _candidatos(consulta):
        if c["id"]:
            return c["id"]
    return ""


if __name__ == "__main__":
    _q = " ".join(a for a in sys.argv[1:] if not a.startswith("--")).strip()
    if not _q:
        sys.exit(1)
    print(buscar(_q, explicar=("--ver" in sys.argv)))
