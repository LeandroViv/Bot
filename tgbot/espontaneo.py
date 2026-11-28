"""PANELES ESPONTANEOS: goldfish + arbol + web, sin que el usuario los pida.

IDEA (de Leandro): "que lo de paneles goldfish con arbol con acceso web se
implemente sin que lo pida, en lo que amerite pensar".

COMO FUNCIONA:
  1. `amerita(texto)` decide si el pedido merece pensar (reusa el criterio de
     `arbol_pensamiento.amerita_arbol`, que ya distingue tramite de criterio).
  2. Si amerita, `lanzar(texto)` arranca el trabajo EN SEGUNDO PLANO: buscar en
     la web, armar el arbol con goldfish y guardar el resultado.
  3. `recoger()` devuelve el resultado cuando esta listo (o None). El servidor
     lo llama antes de contestar y, si ya esta, contesta con eso; si no, avisa
     "lo estoy pensando" y el resultado queda para el turno siguiente.

POR QUE EN SEGUNDO PLANO: medido, un arbol tarda ~14 s y un swarm mas. Si se
hace en el turno, Vera se queda muda (y ya sabemos que eso no le gusta).

POR QUE CON WEB: el arbol razona sobre lo que sabe; si el tema es actual
(precios, noticias, "que paso con X"), sin web inventa. `buscar_web` es gratis
(ddgs) y se le pasa el resultado a los goldfish como contexto.
"""
import os
import re
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))

_lock = threading.Lock()
_en_curso = {}      # clave -> {"t": inicio, "texto": ..., "res": None}
_listos = {}        # clave -> {"texto":..., "res":..., "t":...}
_ultimo_uso = {}    # clave -> ts (para no repetir el mismo tema enseguida)

# Si el mismo tema se repite antes de esto, no se vuelve a lanzar.
REPETIR_DESPUES = 600
# Cuanto espera `recoger` a que termine (el server no puede quedarse colgado).
ESPERA_MAX = 0.0    # 0 = no espera: solo recoge si ya esta


def _clave(texto):
    """Normaliza el pedido para reconocer el mismo tema."""
    t = (texto or "").lower()
    t = re.sub(r"[^a-z0-9ñáéíóúü ]+", " ", t)
    return " ".join(t.split())[:120]


# Marcas de que el usuario PIDE paneles explicitamente (a pedido).
_PIDE_PANEL = (
    "convoca paneles", "convocá paneles", "convoca un panel", "convocá un panel",
    "usa paneles", "usá paneles", "llama a los paneles", "llamá a los paneles",
    "que opinen los goldfish", "goldfish", "paneles goldfish",
    "arma un panel", "armá un panel", "panel de expertos",
    "consulta a los pichones", "arbol de pensamiento", "árbol de pensamiento",
    "pensa con el arbol", "pensá con el árbol", "usa el arbol",
)


def pide_panel(texto):
    """True si el usuario PIDIO explicitamente los paneles/arbol."""
    t = (texto or "").lower()
    return any(k in t for k in _PIDE_PANEL)


def _limpiar_pedido(texto):
    """Saca la frase que pide el panel y deja el TEMA real."""
    t = (texto or "").strip()
    bajo = t.lower()
    for k in sorted(_PIDE_PANEL, key=len, reverse=True):
        i = bajo.find(k)
        if i >= 0:
            t = (t[:i] + " " + t[i + len(k):]).strip(" ,.:;")
            bajo = t.lower()
    for pref in ("sobre ", "acerca de ", "de ", "para "):
        if bajo.startswith(pref):
            t = t[len(pref):]
            break
    return t.strip(" ,.:;") or texto


def amerita(texto):
    """True si el pedido merece pensar (no es tramite ni saludo)."""
    try:
        import arbol_pensamiento as _arb
        if not _arb.amerita_arbol(texto):
            return False
    except Exception:  # noqa: BLE001
        return False
    # No gastar en pedidos que son claramente de musica/agenda/tramite.
    t = (texto or "").lower()
    ruido = ("poneme", "silencio", "reanudar", "pausa", "volumen", "radio",
             "tema ", "cancion", "canción", "agendame", "anotame", "anótame",
             "que hora", "que día", "que dia")
    if any(k in t for k in ruido):
        return False
    return True


def _web(consulta):
    """Busca en internet. Devuelve texto listo para inyectar (o '')."""
    try:
        import cerebro as _cer
        return _cer.buscar_web(consulta) or ""
    except Exception:  # noqa: BLE001
        return ""


def _trabajar(texto, clave):
    """Hace el trabajo pesado: web + arbol. Corre en un hilo aparte."""
    try:
        ctx_web = _web(texto)
        pedido = texto
        if ctx_web:
            pedido = (texto + "\n\nDATOS ACTUALES DE LA WEB (usalos si "
                      "corresponden y citalos):\n" + ctx_web[:1200])
        import arbol_pensamiento as _arb
        res = _arb.pensar(pedido)
        # El arbol guarda su memoria solo; aca ademas dejamos el resultado listo.
        with _lock:
            _listos[clave] = {"texto": texto, "res": res, "t": time.time(),
                              "web": bool(ctx_web)}
    except Exception as exc:  # noqa: BLE001
        with _lock:
            _listos[clave] = {"texto": texto, "res": None, "t": time.time(),
                              "error": repr(exc)[:200]}
    finally:
        with _lock:
            _en_curso.pop(clave, None)


def lanzar(texto, forzar=False):
    """Arranca el pensamiento en segundo plano. False si no corresponde.

    `forzar=True` (o un pedido explicito de paneles) saltea el heuristico:
    si el usuario dice "convoca paneles sobre X", se hace aunque X sea corto.
    """
    explicito = pide_panel(texto)
    if explicito:
        texto = _limpiar_pedido(texto) or texto
    if not (forzar or explicito or amerita(texto)):
        return False
    clave = _clave(texto)
    if not clave:
        return False
    ahora = time.time()
    with _lock:
        if clave in _en_curso:
            return False
        if ahora - _ultimo_uso.get(clave, 0) < REPETIR_DESPUES:
            return False
        _en_curso[clave] = {"t": ahora, "texto": texto}
        _ultimo_uso[clave] = ahora
    hilo = threading.Thread(target=_trabajar, args=(texto, clave), daemon=True)
    hilo.start()
    return True


def en_curso(texto=None):
    """True si hay un pensamiento corriendo (del texto o de cualquiera)."""
    with _lock:
        if texto is None:
            return bool(_en_curso)
        return _clave(texto) in _en_curso


def recoger(texto=None, espera=ESPERA_MAX):
    """Devuelve el resultado listo (dict) o None. No bloquea por defecto."""
    clave = _clave(texto) if texto else None
    limite = time.time() + max(0.0, espera)
    while True:
        with _lock:
            if clave:
                r = _listos.pop(clave, None)
                if r:
                    return r
            else:
                for k, r in list(_listos.items()):
                    if r.get("res"):
                        return _listos.pop(k)
        if time.time() >= limite:
            return None
        time.sleep(0.25)


def render(res):
    """Texto corto para la voz (no el volcado entero del arbol)."""
    if not res or not res.get("res"):
        return ""
    try:
        import arbol_pensamiento as _arb
        txt = _arb.render(res["res"])
    except Exception:  # noqa: BLE001
        txt = str(res.get("res"))
    # La voz no puede leer 3000 caracteres: recorto al mejor tramo.
    txt = (txt or "").strip()
    if len(txt) > 900:
        txt = txt[:900].rsplit(".", 1)[0] + "."
    return txt


def estado():
    """Para /salud: que esta corriendo y que quedo listo."""
    with _lock:
        return {"en_curso": list(_en_curso.keys()),
                "listos": [k for k, v in _listos.items() if v.get("res")]}
