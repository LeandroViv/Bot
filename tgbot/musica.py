"""Musica: que Vera abra Spotify / YouTube Music / Deezer / YouTube.

FORMA LEGAL (importante): NO bajamos musica ni scrapeamos nada. Solo generamos
DEEP LINKS / intents: la URL que hace que la APP abra una BUSQUEDA. Es lo mismo
que tocar el boton de buscar y escribir. 100% dentro de los terminos de cada
servicio (son las URLs oficiales de busqueda).

- Spotify:      https://open.spotify.com/search/<query>
- YouTube Music: https://music.youtube.com/search?q=<query>
- Deezer:       https://www.deezer.com/search/<query>
- YouTube:      https://www.youtube.com/results?search_query=<query>

En Android (Termux) se pueden abrir con:
  termux-open-url "<url>"        # abre en la app correspondiente
  am start -a android.intent.action.VIEW -d "<url>"
En compu/celu normal: es un link que se toca.
"""
import json
import os
import re
import time
import urllib.parse

# Palabras que disparan el pedido de musica.
_GATILLOS = (
    "poneme", "pon ", "poné", "reproducime", "reproduce", "tocame", "tocá",
    "quiero escuchar", "escuchar", "musica", "música", "cancion", "canción",
    "tema de", "playlist", "spotify", "youtube music", "deezer", "vlc",
)

# URL web (abre en compu) y ESQUEMA NATIVO (abre la app Y busca en Android).
# El problema que teniamos: la URL web de Spotify abre la app pero NO navega.
# El esquema nativo `spotify:search:<q>` si busca.
_SERVICIOS = {
    "spotify": "https://open.spotify.com/search/{q}",
    "youtube_music": "https://music.youtube.com/search?q={q}",
    "deezer": "https://www.deezer.com/search/{q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
}
# Esquemas nativos (Android): abren la app y buscan de una.
_NATIVO = {
    "spotify": "spotify:search:{q}",
    "youtube_music": "https://music.youtube.com/search?q={q}",
    "deezer": "deezer://www.deezer.com/search/{q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
}


def _limpiar_query(pedido):
    """Saca el verbo y deja lo que hay que buscar (el artista/tema)."""
    t = (pedido or "").strip()
    # Saco el disparador del principio.
    t = re.sub(r"^(che[, ]*)?", "", t, flags=re.I)
    t = re.sub(r"^(poneme|pon[eé]?|reproducime|reproduce|tocame|toc[aá]|"
               r"quiero escuchar|escuchar(me)?|quiero|busca(me)?)\s+", "", t, flags=re.I)
    # Saco "algo de", "musica de", "cancion de", "tema de", "la", "el"...
    t = re.sub(r"^(algo|musica|música|cancion|canción|tema|playlist|la|el|una?|un)\s+",
               "", t, flags=re.I)
    t = re.sub(r"^(de|del|que sea de|que sea)\s+", "", t, flags=re.I)
    # Saco el servicio si lo nombro (en cualquier lado: "con vlc", "en spotify").
    t = re.sub(r"\s*\b(en|por|de|del|con|usando)\s+(spotify|youtube music|youtube|deezer|vlc)\b\s*",
               " ", t, flags=re.I)
    t = re.sub(r"\b(spotify|youtube music|youtube|deezer|vlc)\b", "", t, flags=re.I)
    return t.strip(" .¿?")


# VERBOS que piden PONER musica: tienen que ir AL PRINCIPIO (imperativo/pedido),
# no en cualquier lado de la frase. Antes "escuchar"/"pon " matcheaban sueltos y
# una charla cualquiera ("quiero escuchar tu opinion") disparaba musica.
_VERBOS_PONER = (
    "poneme", "poné", "pone ", "pon ", "reproducime", "reproduce", "reproducí",
    "tocame", "tocá", "toca ", "ponme",
    "busca en youtube", "busca en spotify",
    "busca en yt",
)
# Palabras que son CLARAMENTE de musica (aunque no haya verbo). Estas si valen
# en cualquier lado porque no aparecen en una charla comun.
_PALABRAS_MUSICA = (
    "musica", "música", "cancion", "canción", "playlist", "spotify",
    "youtube music", "deezer", "reproductor", "album", "álbum",
)
# NEGACION: si dice que NO quiere musica, no es pedido.
_NEGACIONES = ("no te estoy pidiendo", "no quiero", "no pongas", "no me pongas",
               "no ponga", "no pongás", "para la musica", "pará la música",
               "callate la musica")


def es_pedido_de_musica(texto):
    """True si el texto es un PEDIDO REAL de musica.

    Regla aprendida (falso positivo de "mas rapido" y ahora de "el tema de la
    voz"): NO usar subcadenas sueltas como gatillos. Hace falta:
      - un VERBO de poner musica al PRINCIPIO, o
      - una PALABRA claramente musical (musica/cancion/spotify...).
    Y NO debe estar negado.
    """
    t = (texto or "").lower().strip()
    if not t:
        return False
    if any(n in t for n in _NEGACIONES):
        return False
    # Palabra claramente musical -> si (aunque no haya verbo).
    if any(w in t for w in _PALABRAS_MUSICA):
        return True
    # Verbo de "poner" -> solo si esta al PRINCIPIO (es un pedido, no un comentario).
    if any(t.startswith(v) for v in _VERBOS_PONER):
        return True
    # ABRIR algo: "abrime el mapa/la agenda/la app" NO es musica.
    # Solo cuenta si lo que sigue suena musical. Fallo real: "abrime el mapa
    # web" se lo llevaba la musica y contestaba "no veo Termux".
    import re as _re2
    m2 = _re2.match(r"^(abrime|abrí|abri|abreme|abríme)\s+(.+)$", t)
    if m2:
        resto2 = m2.group(2).strip()
        if _re2.match(r"^(el|la|los|las|un|una)\s+(mapa|agenda|app|"
                      r"pagina|página|web|calendario|chat|voz|pwa)\b", resto2):
            return False
        if any(w in resto2 for w in _PALABRAS_MUSICA):
            return True
        if _re2.match(r"^(un|una|el|la)\s+(tema|cancion|canción|disco|"
                      r"album|álbum)", resto2):
            return True
        # "abrime un blues", "abrime algo de jazz": genero musical.
        _gen = ("blues", "jazz", "rock", "pop", "reggae", "metal", "cumbia",
                "tango", "folklore", "clasica", "clásica", "electro", "rap",
                "hip hop", "salsa", "bachata", "cuarteto", "flamenco")
        if any(g in resto2 for g in _gen):
            return True
        return False

    # "quiero escuchar/oir X": solo si X suena musical (un tema, cancion, artista,
    # "algo de..."), NO "quiero escuchar tu opinion".
    import re as _re
    m = _re.match(r"^quiero (escuchar|oir|oír)\s+(.+)$", t)
    if m:
        resto = m.group(2)
        if _re.match(r"^(un|una|el|la|los|las|algo|temas?|canciones?|"
                     r"musica|música|playlist|discos?|albumes?|álbumes?)\b", resto):
            return True
        # "... de <artista>": si dice "de X", probablemente pide un tema.
        if resto.startswith("de "):
            return True
    return False


def links(consulta, servicio=None):
    """Devuelve los deep links (legales) para buscar `consulta`.

    Si `servicio` viene, devuelve solo ese. Si no, todos (para ofrecer opciones).
    """
    q = urllib.parse.quote(_limpiar_query(consulta) or consulta)
    if servicio and servicio in _SERVICIOS:
        return {servicio: _SERVICIOS[servicio].format(q=q)}
    return {s: u.format(q=q) for s, u in _SERVICIOS.items()}


def servicio_pedido(texto):
    """Que servicio pidio (spotify/deezer/vlc/youtube_music/youtube)."""
    t = (texto or "").lower()
    if "vlc" in t:
        return "vlc"
    if "deezer" in t:
        return "deezer"
    if "youtube music" in t:
        return "youtube_music"
    if "youtube" in t:
        return "youtube"
    if "spotify" in t:
        return "spotify"
    return None


def comando(consulta, servicio=None, vid=None):
    """El COMANDO que corre Termux en el celu. Devuelve (servicio, url, comando).

    LEGAL: solo ABRE la app con la busqueda (no descarga ni scrapea nada).
    """
    # VLC es el reproductor del proyecto (decision 23/11). Antes el
    # default era youtube_music: por eso "poneme X" abria YouTube.
    serv = servicio or "vlc"
    q = urllib.parse.quote(_limpiar_query(consulta) or consulta)
    if serv == "vlc":
        # VLC ABRE EL VIDEO (no YouTube Music). El bug: esta rama devolvia la
        # URL de music.youtube.com y el celu abria la app de YouTube. VLC
        # necesita un URI de video: si el sandbox ya resolvio el id, se usa
        # youtu.be/<id> (VLC lo abre directo). Si no, se le pasa la busqueda
        # y VLC igual abre la pagina (mejor que abrir otra app).
        url = f"https://www.youtube.com/watch?v={vid}" if vid else               f"https://www.youtube.com/results?search_query={q}"
        return ("vlc", url,
                f'am start -a android.intent.action.VIEW -d "{url}" '
                f'-n org.videolan.vlc/.StartActivity')
    nat = _NATIVO.get(serv, _SERVICIOS.get(serv, _SERVICIOS["youtube_music"])).format(q=q)
    return (serv, nat, f'am start -a android.intent.action.VIEW -d "{nat}"')


def pedido(texto):
    """Procesa un pedido de musica. Devuelve dict, o None si no es de musica.

    Por defecto busca el VIDEO puntual y lo abre en la app de YouTube con
    `vnd.youtube:<id>` -> SUENA AUTOMATICO (autoplay). Una busqueda sola no
    suena: deja las palabras en el buscador.
    """
    if not es_pedido_de_musica(texto):
        return None
    consulta = _limpiar_query(texto)
    # CORREGIR LOS NOMBRES MAL OIDOS: Whisper transcribe "free is gone de bb
    # cream" cuando era "thrill is gone de bb king". Sin esto busca cualquier cosa.
    try:
        import corregir_temas as _ct
        _antes = consulta
        consulta = _ct.corregir_tema(consulta)
        if consulta != _antes:
            print(f"  [musica] corregido: {_antes!r} -> {consulta!r}")
    except Exception:  # noqa: BLE001
        pass
    if not consulta or len(consulta) < 2:
        consulta = "musica"
    # VLC PRIMERO: comando_vlc() saca la URL de audio directa y VLC la
    # reproduce de una (autoplay, sin buscar). Antes se iba por comando_app(),
    # que abre YouTube Music con una busqueda: el tema no sonaba solo.
    _serv_pedido = servicio_pedido(texto)
    if not _serv_pedido or _serv_pedido == "vlc":
        try:
            import musica_directa as _md
            d = _md.comando_vlc(consulta)
            if d and d.get("url"):
                return {"consulta": consulta, "servicio": "vlc",
                        "url": d["url"], "comando": d["comando"],
                        "titulo": d.get("titulo"),
                        "links": links(consulta)}
        except Exception as _exc:  # noqa: BLE001
            print("  [vlc directo] %r" % (_exc,))
    # Respaldo: la app de YouTube Music (el tema puntual, hay que tocar play).
    if not _serv_pedido:
        try:
            import musica_directa as _md2
            d = _md2.comando_app(consulta)
            if d:
                return {"consulta": consulta, "servicio": "youtube-app",
                        "url": d["url"], "comando": d["comando"],
                        "links": links(consulta)}
        except Exception:  # noqa: BLE001
            pass
    # VLC es el reproductor del proyecto. Esta linea es la que DECIDE el
    # servicio (la de comando() no se usa si aca viene uno explicito).
    serv = servicio_pedido(texto) or "vlc"
    serv, url, cmd = comando(consulta, serv)
    return {"consulta": consulta, "servicio": serv, "url": url,
            "comando": cmd, "links": links(consulta)}


def linea_para_termux(texto):
    """El texto que el bot manda por Telegram para que Termux lo ejecute.

    Formato: 'TERMUX: <comando>' (el script del celu detecta esa linea).
    """
    p = pedido(texto)
    if not p:
        return None
    return f"TERMUX: {p['comando']}"


# ---------------- COLA (el bot escribe, el celu lee) ----------------
# Por que una cola: el script del celu NO puede usar getUpdates del bot (Telegram
# deja UN solo poller por token, y el bot ya lo usa). Entonces el bot deja el
# pedido aca y el celu lo saca por HTTP.
COLA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "memoria", "musica_cola.jsonl")


def encolar(texto):
    """Deja el pedido de musica en la cola. Devuelve el item o None."""
    p = pedido(texto)
    if not p:
        return None
    # Guardo tambien el ID del video (busca el SANDBOX, rapido). Asi el celu NO
    # busca con ytsearch (que se cuelga en Android) -> solo saca la URL del ID.
    vid = ""
    try:
        import musica_directa as _md
        vid = _md._buscar_id(p["consulta"]) or ""
    except Exception:  # noqa: BLE001
        pass
    # RE-ARMAR el comando CON el id: asi VLC abre el video puntual (y suena
    # solo) en vez de una pagina de busqueda. Sin esto, VLC abre el navegador.
    if vid:
        try:
            _s, _u, _c = comando(p["consulta"], p["servicio"], vid=vid)
            p["comando"], p["servicio"] = _c, _s
        except Exception:  # noqa: BLE001
            pass
    item = {"t": time.time(), "consulta": p["consulta"],
            "servicio": p["servicio"], "comando": p["comando"],
            "video_id": vid, "estado": "pendiente"}
    try:
        os.makedirs(os.path.dirname(COLA), exist_ok=True)
        with open(COLA, "a", encoding="utf-8") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    except OSError:
        return None
    return item


def pendientes(limite=10):
    """Los pedidos sin ejecutar (los saca el celu)."""
    try:
        out = []
        for ln in open(COLA, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                try:
                    d = json.loads(ln)
                    if d.get("estado") == "pendiente":
                        out.append(d)
                except ValueError:
                    pass
        return out[:limite]
    except OSError:
        return []


def marcar_hecho(comando):
    """Marca un pedido como ejecutado (para no repetirlo)."""
    try:
        lineas = open(COLA, encoding="utf-8").read().splitlines()
    except OSError:
        return 0
    n = 0
    out = []
    for ln in lineas:
        if not ln.strip():
            continue
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if d.get("comando") == comando and d.get("estado") == "pendiente":
            d["estado"] = "hecho"
            n += 1
        out.append(json.dumps(d, ensure_ascii=False))
    try:
        with open(COLA, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + ("\n" if out else ""))
    except OSError:
        pass
    return n


if __name__ == "__main__":
    import sys
    t = " ".join(sys.argv[1:]) or "che poneme algo de los redondos"
    p = pedido(t)
    if not p:
        print("no es un pedido de musica")
    else:
        print("consulta:", p["consulta"])
        print("servicio:", p["servicio"])
        print("comando :", p["comando"])
        print("para el bot:", linea_para_termux(t))
        for s, u in p["links"].items():
            print(f"  {s}: {u}")
