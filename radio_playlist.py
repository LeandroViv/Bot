"""LA PLAYLIST DE LA RADIO, elegida por vibecoding y generada sola.

PEDIDO DE LEANDRO (15/12): *"en lugar de elegir tema de musica, que pueda elegir
por vibecoding la playlist que se va a auto generar radio"*.

Antes: el cuadro de la pagina generaba UN tema (`/generar_tema`) y listo.
Ahora: el texto define una VIBRA y de ahi sale una PLAYLIST (N temas distintos
entre si, de la misma vibra) que se genera en SEGUNDO PLANO, de a un tema por
vez, sin colgar el pedido HTTP. Con `auto` la radio se sigue llenando sola con
esa vibra y se poda lo viejo para no llenar el disco.

El estado vive en /workspace/subwave/playlist_vibe.json: sobrevive al reinicio
del server y lo puede leer cualquier proceso.
"""

import glob
import json
import os
import threading
import time

DESTINO = os.environ.get("PLAYLIST_DESTINO", "/workspace/subwave/musica")
ARCHIVO = os.environ.get("PLAYLIST_ESTADO",
                         "/workspace/subwave/playlist_vibe.json")
# Cuantos "IA *" se guardan: la radio es un flujo, no un archivo historico.
# 30 y no 16: la radio puede tener un tema de estos en la cola o sonando y
# `podar()` borra los mas viejos; con margen no se corta lo que esta al aire.
TOPE = int(os.environ.get("PLAYLIST_TOPE", "30"))
# Cada cuanto se agrega un tema mas cuando esta en modo auto.
AUTO_CADA = int(os.environ.get("PLAYLIST_AUTO_CADA", "30"))

_LOCK = threading.Lock()
_HILO = None
_PARAR = False
_EST = {"vibe": "", "n": 0, "auto": False, "hechos": [], "generando": False,
        "error": "", "iniciada": "", "ultimo": ""}


def _leer():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _cargar():
    """El estado del archivo, para que un reinicio no borre la playlist."""
    d = _leer()
    for k in _EST:
        if k in d:
            _EST[k] = d[k]
    _EST["generando"] = False


def _guardar():
    try:
        os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)
        tmp = ARCHIVO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_EST, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ARCHIVO)
    except OSError as exc:
        print("  [playlist] no pude guardar: %r" % (exc,), flush=True)


def _cuenta():
    try:
        return len(glob.glob(os.path.join(DESTINO, "IA *")))
    except OSError:
        return 0


def estado():
    with _LOCK:
        e = dict(_EST)
    e["archivos"] = _cuenta()
    return e


def arrancar(vibe, n=8, auto=False, pedido=None):
    """Arranca (o reinicia) la playlist de esa vibra. Devuelve al toque.

    `pedido`: el pedido CRUDO en lenguaje natural ("algo mas movido, blues
    con guitarra"). Se guarda y se le pasa al generador para que lo traduzca
    a parametros (01/01).
    """
    global _HILO, _PARAR
    vibe = (vibe or "").strip()
    if not vibe:
        return {"ok": False, "error": "falta la vibra"}
    try:
        n = max(1, min(24, int(n or 8)))
    except (TypeError, ValueError):
        n = 8
    with _LOCK:
        _EST.update({"vibe": vibe, "n": n, "auto": bool(auto),
                     "pedido": (pedido or vibe)[:300], "hechos": [],
                     "generando": True, "error": "",
                     "iniciada": time.strftime("%Y-%m-%d %H:%M"), "ultimo": ""})
        _guardar()
    _PARAR = False
    if _HILO is None or not _HILO.is_alive():
        _HILO = threading.Thread(target=_trabajo, name="playlist", daemon=True)
        _HILO.start()
    return {"ok": True, "vibe": vibe, "n": n, "auto": bool(auto)}


def parar():
    global _PARAR
    _PARAR = True
    with _LOCK:
        _EST["auto"] = False
        _guardar()
    return {"ok": True}


def _anotar(titulo):
    with _LOCK:
        _EST["hechos"].append(titulo or "tema")
        if len(_EST["hechos"]) > 60:
            del _EST["hechos"][:-60]
        _EST["ultimo"] = time.strftime("%H:%M:%S")
        _guardar()


def _recetas(vibe, n, base=None, tanda=0):
    """Las recetas de una tanda.

    La PRIMERA tanda se la pide al modelo (un solo pedido para toda la
    playlist). Las siguientes son VARIACIONES locales de esas mismas recetas:
    la radio sigue con la misma vibra sin gastar un pedido al agente por tema
    (que era lento y le ensuciaba la conversacion).
    """
    import radio_vibe as rv
    if base:
        return [rv.variar(base[i % len(base)], 100 * tanda + i + 1)
                for i in range(n)]
    recs = []
    try:
        _ped = ((_EST or {}).get("pedido") or vibe)
        recs = rv.playlist_ia(vibe, n, pedido=_ped) or []
    except Exception as exc:  # noqa: BLE001
        with _LOCK:
            _EST["error"] = "recetas: %r" % (exc,)
    semilla = recs[0] if recs else None
    k = len(recs)
    while len(recs) < n:
        k += 1
        recs.append(rv.variar(semilla or rv.receta_random(), k))
    return recs


def _trabajo():
    global _PARAR
    import radio_vibe as rv
    with _LOCK:
        vibe, n = _EST["vibe"], int(_EST["n"] or 8)
    base = None
    tanda = 0
    while not _PARAR:
        tanda += 1
        with _LOCK:
            _EST["generando"] = True
            _guardar()
        recs = _recetas(vibe, n, base, tanda)
        if base is None and recs:
            base = list(recs)      # la vibra queda fijada por la 1ra tanda
        for rec in recs:
            if _PARAR:
                break
            try:
                rv.guardar(rec, DESTINO)
                _anotar(rec.get("titulo"))
            except Exception as exc:  # noqa: BLE001
                print("  [playlist] render fallo: %r" % (exc,), flush=True)
                with _LOCK:
                    _EST["error"] = "render: %r" % (exc,)
        try:
            rv.rescan()
            rv.podar(DESTINO, TOPE)
        except Exception as exc:  # noqa: BLE001
            print("  [playlist] rescan/podar: %r" % (exc,), flush=True)
        with _LOCK:
            _EST["generando"] = False
            _EST["tandas"] = tanda
            _guardar()
        # MODO AUTO: otra tanda con la misma vibra (sin volver a preguntarle al
        # modelo). Se corta con /playlist_parar.
        with _LOCK:
            auto = bool(_EST["auto"])
        if not auto:
            break
        for _ in range(AUTO_CADA):
            if _PARAR:
                break
            time.sleep(1)


_cargar()
# Si el server se reinicia con el modo auto prendido, la radio se retoma sola.
if _EST.get("auto") and _EST.get("vibe"):
    _HILO = threading.Thread(target=_trabajo, name="playlist", daemon=True)
    _HILO.start()


# ------------------------------------------------------- PLAYLISTS GUARDADAS
# La pagina del reproductor (voz/reproductor.html) lista y borra las listas
# importadas. Faltaba el lado del server: "Borrar la lista" contestaba
# "falta texto" porque la ruta no existia.
ARCH_LISTAS = os.environ.get("PLAYLISTS", "/workspace/subwave/playlists.json")


def _leer_listas():
    try:
        with open(ARCH_LISTAS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _guardar_listas(ls):
    os.makedirs(os.path.dirname(ARCH_LISTAS), exist_ok=True)
    tmp = ARCH_LISTAS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ls, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ARCH_LISTAS)


def listar_playlists():
    return {"playlists": [
        {"id": x.get("id"), "nombre": x.get("nombre") or "lista",
         "n": len(x.get("temas") or []), "creado": x.get("creado") or ""}
        for x in _leer_listas() if isinstance(x, dict)]}


def lista_accion(datos):
    """accion: borrar | agregar | reemplazar | guardar (la usa el reproductor)."""
    datos = datos or {}
    accion = str(datos.get("accion") or "").strip().lower()
    ls = _leer_listas()
    if accion == "borrar":
        pid = str(datos.get("id") or "")
        antes = len(ls)
        ls = [x for x in ls if str(x.get("id")) != pid]
        _guardar_listas(ls)
        return {"ok": True, "borradas": antes - len(ls)}
    if accion in ("agregar", "reemplazar"):
        pid = str(datos.get("id") or "")
        una = next((x for x in ls if str(x.get("id")) == pid), None)
        if not una:
            return {"ok": False, "error": "no existe"}
        temas = [{"q": str(t.get("q") or t.get("titulo") or ""),
                  "dur": int(t.get("dur") or 210),
                  **({"id": str(t["id"])} if t.get("id") else {})}
                 for t in (una.get("temas") or []) if t.get("q") or t.get("titulo")]
        try:
            import sys as _s
            _s.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import radio_levyra as _rl
            d = _rl._leer()
            cola = _rl._cola_actual(d) if accion == "agregar" else []
            ya = {_rl._norm_tema(x.get("q") or "") for x in cola}
            for t in temas:
                if _rl._norm_tema(t["q"]) in ya:
                    continue
                cola.append(t)
                ya.add(_rl._norm_tema(t["q"]))
            _rl._guardar_cola(d.get("vibe") or "", cola,
                              _rl._hist_limpio(d))
            _rl._bump_ts()
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)[:150]}
        return {"ok": True, "n": len(temas)}
    return {"ok": False, "error": "accion desconocida"}
