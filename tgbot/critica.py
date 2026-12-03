"""DIALOGO CON EL USUARIO: los Goldfish te critican y VOS les contestas.

En vez de criticarte una vez y listo, se abre una SESION: el panel te critica,
vos respondes (te defendes o aceptas), y los Goldfish te contestan A VOS (2da
persona). Cuando decis "cerrar" (o pasan varios turnos), el panel saca el
CONSENSO y te lo transmite el bot o la agenda.

La sesion es por CLAVE (canal+chat) y vive en un JSON, asi sobrevive a recargas
y no se mezcla entre canales. Se usa el MISMO `egm` que las ideas y el codigo.
"""
import json
import os
import time

BASE = "/workspace/tgbot/memoria"
SES = os.path.join(BASE, "critica_sesion.json")
TTL = 45 * 60          # una sesion sin uso se vence a los 45 min
MAX_TURNOS = 6         # despues de esto, ofrezco cerrar con consenso

# Frases que ABREN una sesion de critica MUTUA (dialogo con el usuario).
# OJO: distintas del "criticame [idea]" de UNA sola vez (ese ya existe aparte).
_GATILLOS = (
    "critiquemos", "critiquémonos", "critiquemonos", "nos critiquemos",
    "nos critique", "vamos a criticarnos", "debatamos", "debatamos mi",
    "quiero que me critiques", "quiero que me critiquen", "quiero debatir",
    "abri critica", "abrí crítica", "abri una critica", "abrí una crítica",
    "dialogo de critica", "diálogo de crítica", "critiquemos mi",
    "/critica", "/crítica", "arranquemos la critica", "arranquemos la crítica",
)
# Frases que CIERRAN la sesion y piden el consenso.
_CERRAR = ("cerrar", "cerra", "cerrá", "listo", "basta", "consenso", "el consenso",
           "cerremos", "terminemos", "ya esta", "ya está", "ok cerra", "dale cerra",
           "/cerrar")


def _leer():
    try:
        with open(SES, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _escribir(d):
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(SES, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass


def parece_critica(texto):
    """True si el usuario quiere ABRIR una critica mutua (dialogo con los Goldfish)."""
    t = (texto or "").strip().lower()
    if len(t) < 4:
        return False
    return any(g in t for g in _GATILLOS)


def quiere_cerrar(texto):
    """True si el usuario pide CERRAR (y ver el consenso)."""
    t = (texto or "").strip().lower().strip(".!¡? ")
    if not t:
        return False
    return any(t == c or t.startswith(c + " ") or t.endswith(" " + c) or c in t
               for c in _CERRAR)


def _limpiar_idea(texto):
    """Saca los gatillos del texto, para quedarme con la idea/plan."""
    idea = (texto or "").strip()
    for g in sorted(_GATILLOS, key=len, reverse=True):
        idea = idea.lower().replace(g, "")
    return idea.strip(" ,.:;-").strip()


def activa(clave):
    """True si hay una sesion de critica viva para esa clave (canal+chat)."""
    d = _leer()
    s = d.get(clave)
    if not s:
        return False
    if time.time() - float(s.get("t", 0)) > TTL:
        d.pop(clave, None)
        _escribir(d)
        return False
    return True


def _guardar(clave, s):
    s["t"] = time.time()
    d = _leer()
    d[clave] = s
    _escribir(d)


def empezar(clave, texto):
    """Abre la sesion: el panel te critica la idea/plan. Devuelve la sesion."""
    import egm
    idea = _limpiar_idea(texto) or texto
    if len(idea) < 12:
        return {"error": "contame la idea o el plan (2-3 lineas) y lo criticamos"}
    panel = egm._generar_goldfish(
        "una IDEA o PLAN del usuario (criticarla, hablarle de vos)", idea)
    dlg = egm.dialogar(idea, panel, que="idea")
    s = {"idea": idea, "panel": panel, "intervenciones": dlg["intervenciones"],
         "criticas": dlg["criticas"], "turnos": 0}
    _guardar(clave, s)
    return s


def responder(clave, mensaje):
    """El usuario contesta: los Goldfish le RESPONDEN A EL (2da persona).

    Devuelve {"nuevas":[...], "turnos":n, "panel":[...]} o None si no hay sesion.
    """
    import egm
    d = _leer()
    s = d.get(clave)
    if not s:
        return None
    extra = ("El usuario te RESPONDIO esto: \"" + mensaje.strip()[:600] + "\". "
             "Contestale A EL, en 2da persona (vos/te). Si el usuario tiene razon, "
             "CONCEDE y decilo; si no, defende tu critica con un motivo concreto. "
             "No repitas tu critica original: reacciona a lo que dijo.")
    dlg = egm.dialogar(s["idea"], s["panel"], que="idea", max_rondas=2, extra=extra)
    nuevas = [i for i in dlg["intervenciones"] if i["tipo"] == "critica"]
    s["intervenciones"] = s.get("intervenciones", []) + nuevas
    s["criticas"] = dlg["criticas"]
    s["turnos"] = s.get("turnos", 0) + 1
    _guardar(clave, s)
    return {"nuevas": nuevas, "turnos": s["turnos"], "panel": s["panel"]}


def consenso(clave):
    """El CONSENSO del panel (sin cerrar la sesion)."""
    import egm
    s = _leer().get(clave)
    if not s:
        return None
    return egm.consensuar(s["idea"], {"criticas": s.get("criticas", [])}, que="idea")


def cerrar(clave):
    """Cierra la sesion y devuelve el CONSENSO final."""
    d = _leer()
    s = d.pop(clave, None)
    _escribir(d)
    if not s:
        return None
    import egm
    return egm.consensuar(s["idea"], {"criticas": s.get("criticas", [])}, que="idea")


# --- Render para los canales (devuelven TEXTO listo para mandar) ---------------
def _nombres(panel):
    return [n for n, _ in (panel or [])]


def abrir(clave, texto, canal="texto"):
    """Abre la sesion y devuelve {"texto":..., "panel":..., "turnos":0} o {"error":...}."""
    import egm
    s = empezar(clave, texto)
    if s.get("error"):
        return s
    txt = egm.render_dialogo({"panel": _nombres(s["panel"]),
                              "intervenciones": s["intervenciones"]},
                             canal, max_chars=(1100 if canal == "voz" else None))
    return {"texto": txt, "panel": _nombres(s["panel"]), "turnos": 0}


def responder_txt(clave, mensaje, canal="texto"):
    """El usuario contesto: devuelve el texto de la respuesta del panel (o None)."""
    import egm
    r = responder(clave, mensaje)
    if r is None:
        return None
    txt = egm.render_dialogo({"panel": _nombres(r["panel"]),
                              "intervenciones": r["nuevas"]},
                             canal, max_chars=(1100 if canal == "voz" else None))
    return {"texto": txt, "turnos": r["turnos"],
            "cerrar": r["turnos"] >= MAX_TURNOS}


def cerrar_txt(clave, canal="texto"):
    """Cierra y devuelve el CONSENSO como texto (o None si no habia sesion)."""
    import egm
    c = cerrar(clave)
    if c is None:
        return None
    return {"consenso": c, "texto": egm.render_consenso(c, canal)}

