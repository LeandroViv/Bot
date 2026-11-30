"""musica3: la cola de TEMAS para mpv (la que el proyecto usa desde el 23/11).

Por que existe separada de musica.py: musica.py es de la epoca de YouTube Music
y VLC. La decision del 23/11 fue **mpv unicamente**. Esta cola:
  - arma el comando con `-p is.xyz.mpv -t audio/*` (el que REPRODUCE);
  - `encolar()` BORRA los pendientes anteriores (suena solo lo actual: antes
    quedaban items de mas y el celu reabria el mismo tema);
  - `marcar_hecho()` compara por CONSULTA (no por comando), porque el comando
    de los temas venia vacio -> `marcados: 0` -> el celu reabria en loop.

Se sirve en /musica (el script del celu lee de ahi).
"""
import json
import os
import time

import riplay


def _url_quote(t):
    import urllib.parse as _up
    return _up.quote((t or '').strip() or 'musica')

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memoria")
COLA = os.path.join(BASE, "musica_cola.jsonl")


def _leer():
    try:
        with open(COLA, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError):
        return []


def _escribir(items):
    os.makedirs(BASE, exist_ok=True)
    with open(COLA, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def encolar(consulta, url=None, video_id=None, titulo=None,
            servicio="simpmusic"):
    """Deja UN pedido. Borra los pendientes anteriores (suena solo lo actual)."""
    # CORREGIR LO MAL OIDO: "free is gone de bb cream" -> "thrill is gone de bb king"
    try:
        import corregir_temas as _ct
        _antes = consulta
        consulta = _ct.corregir_tema(consulta)
        if consulta != _antes:
            print("  [musica3] corregido: %r -> %r" % (_antes, consulta))
            # si cambio la consulta, el video_id viejo ya no sirve
            if not url:
                video_id = None
    except Exception:  # noqa: BLE001
        pass
    # NORMALIZAR el titulo: la IA devuelve "The Thrill Is Gone — B.B. King"
    # (guion largo em-dash). Ese caracter viaja a la busqueda del CELU y a la
    # comparacion de canal de ver_resolver. Se pasa a guion comun y se limpian
    # comillas raras. (Fallo real 29/11: el titulo quedaba con "—".)
    try:
        consulta = (consulta or "").replace("\u2014", "-").replace("\u2013", "-")
        consulta = consulta.replace("\u201c", "").replace("\u201d", "")
        consulta = consulta.replace("\u2018", "").replace("\u2019", "'")
        consulta = " ".join(consulta.split()).strip(" -")
    except Exception:  # noqa: BLE001
        pass
    if not url and video_id:
        url = "https://www.youtube.com/watch?v=%s" % video_id
    # Si no vino el id (o la consulta se corrigio), lo resuelvo ACA. El sandbox
    # solo BUSCA metadatos: la pista de audio la resuelve el CELU con su IP.
    if not url:
        try:
            import musica_directa as _md
            _v = _md._buscar_id(consulta)
            if _v:
                video_id = _v
                url = "https://www.youtube.com/watch?v=%s" % _v
        except Exception as _e:  # noqa: BLE001
            print("  [musica3] no pude resolver el id: %r" % (_e,))
    if not url:
        # ultimo recurso: busqueda (el celu igual lo abre)
        url = "https://www.youtube.com/results?search_query=" + \
              consulta.replace(" ", "+")
    item = {
        "t": time.time(),
        "consulta": consulta,
        "titulo": titulo or consulta,
        "servicio": servicio,
        "url": url,
        "video_id": video_id or "",
        # AUTOPLAY: `watch?v=<id>` es la UNICA forma que arranca sola. MainActivity
        # de RiMusic hace Environment.song(videoId) + forcePlay(). El intent de
        # BUSQUEDA (`/search?q=`) no matchea el manifest (no hay
        # pathPrefix="/search") y ademas nunca hace autoplay: abre la lista y
        # queda ahi. Si tenemos el id, lo usamos.
        # El ID definitivo lo re-resuelve el CELU con su IP (el del datacenter
        # suele ser un video de usuario y RiPlay lo abre con DURACION 0).
        "comando": (
            f'am start -a android.intent.action.VIEW '
            # SIMPMUSIC (30/11): `simpmusic://watch?v=ID` es lo que hace
            # `loadSharedMediaItem(videoId)` en App.kt -> reproduce al toque y
            # ADEMAS resuelve el audio con la IP del CELU (sin yt-dlp, sin mpv,
            # sin Termux). Leandro: *"simpmusic://watch?v= con ese"*.
            # El deep link de youtube.com tambien anda, pero puede caer en otra
            # app si hay varias instaladas; el esquema propio es inequivoco.
            f'-d "simpmusic://watch?v={video_id}" -p __APP__'
            if video_id else
            f'am start -a android.intent.action.VIEW '
            f'-d "https://music.youtube.com/search?q='
            f'{_url_quote(consulta)}" -p __APP__'
        ),
        "estado": "pendiente",
    }
    _escribir([item])          # BORRA lo anterior a proposito
    return item


def encolar_comando(comando, consulta="__cmd__", titulo=None):
    """Encola un comando CRUDO (reanudar, reiniciar). Reemplaza lo pendiente."""
    if not comando:
        return None
    item = {"t": time.time(), "consulta": consulta,
            "titulo": titulo or consulta, "servicio": "vlc",
            "url": "", "video_id": "", "comando": comando,
            "estado": "pendiente"}
    _escribir([item])
    return item


def encolar_parar(url_silencio):
    """Encola el silencio (cargar mudo.mp3 con el mismo intent de mpv)."""
    item = {"t": time.time(), "consulta": "__parar__", "titulo": "silencio",
            "servicio": "mpv", "url": url_silencio,
            "comando": ('am start -a android.intent.action.VIEW '
                        f'-d "{url_silencio}" -t "audio/*" '
                        '-n org.videolan.vlc/.StartActivity'),
            "estado": "pendiente"}
    _escribir([item])
    return item


def pendientes(limite=10):
    return [i for i in _leer() if i.get("estado") != "hecho"][:limite]


def marcar_hecho(comando=None, consulta=None, titulo=None):
    """Marca hecho por CONSULTA (el comando puede venir vacio en los temas)."""
    items = _leer()
    n = 0
    for it in items:
        if it.get("estado") == "hecho":
            continue
        if ((comando and it.get("comando") == comando)
                or (consulta and it.get("consulta") == consulta)
                or (titulo and it.get("titulo") == titulo)):
            it["estado"] = "hecho"
            n += 1
    _escribir(items)
    return n
