"""AUTO-EVALUACION DEL HARNESS: detecta si las instrucciones ENCORSETAN.

IDEA (de Leandro): "que la ia evalue automaticamente el harness en cada
respuesta y se de cuenta si encorseta".

QUE ES "ENCORSETAR": que las instrucciones (el harness) le impidan resolver.
Sintomas MEDIDOS en conversaciones reales:
  - Deriva al usuario: "consulta en Google Maps", "revisa la web del hotel",
    "busca en Booking", "fijate en internet".
  - Se declara incapaz: "no tengo acceso a mapas", "no busco hoteles".
  - Pide al usuario lo que ella deberia hacer: "decime la direccion exacta".
  - Repite una plantilla en vez de contestar.
  - Contesta de memoria en vez de usar una herramienta.

COMO FUNCIONA: `evaluar(texto, respuesta, herramienta_esperada)` mira la
respuesta contra esos sintomas y devuelve un veredicto:
  {"encorseta": bool, "motivos": [...], "sugerencia": "..."}

Con eso, el que llama puede REINTENTAR con instrucciones relajadas
(`relajar_encargo`) en vez de entregar una respuesta que deriva.
"""
import re

# Frases que delatan que el harness la encorseto (derivar / declararse incapaz).
_DERIVA = (
    "consulta en google", "buscá en google", "busca en google",
    "fijate en internet", "fíjate en internet", "revisá la web",
    "revisa la web", "fijate en la web", "fíjate en la web",
    "busca en booking", "buscá en booking", "en tripadvisor",
    "te recomiendo buscar", "te recomiendo que busques",
    "lo mejor es que le pidas", "pedile la ruta", "usa google maps",
    "usá google maps", "consulta un mapa", "fijate en un mapa",
    "revisa una app", "revisá una app", "consulta una app",
    "consulta una aplicación", "revisar una app", "en una app como",
)
_INCAPAZ = (
    "no tengo acceso a mapas", "no tengo acceso a un mapa",
    "no tengo un mapa", "no busco hoteles", "no manejo precios",
    "no puedo buscar", "no tengo acceso a internet",
    "no tengo herramientas", "soy una persona atendiendo",
    "soy una asistente", "no puedo acceder",
    # 13/12: el agente contestaba "no puedo confirmar nombres de locales ni
    # rankings" y derivaba a una app en vez de usar el resultado del buscador.
    "no puedo confirmar", "no puedo verificar", "no puedo asegurar",
    "no tengo forma de confirmar",
)
# Pedirle al usuario lo que el sistema deberia resolver solo.
_PIDE_AL_USUARIO = (
    "decime la direccion", "decime la dirección", "necesito saber la direccion",
    "necesito la dirección", "pasame la direccion", "pasame la dirección",
    "decime a que zona", "decime qué zona", "decime que zona",
    "decime el nombre del hotel", "que hotel queres",
)


# ───────── AUTO-REVISION: el error se detecta ANTES de contestar ─────────
# Pedido de Leandro: "ahi la ia deberia haber autorevisado".
# El caso real: pidio "abrime el mapa" y Vera contesto "no veo Termux, abri
# Termux". El SISTEMA se equivoco de camino (lo mando a musica) y nadie lo
# noto. Estas reglas detectan esa INCOHERENCIA: la respuesta habla de algo que
# no tiene NADA que ver con el pedido.
_INCOHERENCIAS = (
    # (lo que pide el usuario, lo que NO deberia aparecer en la respuesta)
    (("mapa", "recorrido", "ruta", "como llegar", "como ir"),
     ("termux", "no veo termux", "abri termux")),
    (("hotel", "alojamiento", "donde dormir"),
     ("termux", "no veo termux")),
    (("horario", "a que hora", "hasta que hora"),
     ("termux", "no veo termux")),
    (("musica", "tema", "cancion", "canción", "poneme"),
     ("no tengo acceso a mapas",)),
)


def incoherente(texto, respuesta):
    """True si la respuesta habla de algo que no tiene que ver con el pedido.

    Es la revision MAS barata y la que mas fallos reales atrapa: el sistema
    tomo el camino equivocado y contesta de otro tema.
    """
    t = _norm(texto)
    r = _norm(respuesta)
    if not t or not r:
        return False, []
    motivos = []
    for pide, prohibido in _INCOHERENCIAS:
        if any(k in t for k in pide):
            for p in prohibido:
                if p in r:
                    motivos.append(f"pidio {pide[0]} y conteste de '{p}'")
                    break
    return bool(motivos), motivos


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "").lower())


def evaluar(texto, respuesta, herramienta_esperada=None, uso_herramienta=None):
    """Evalua si la RESPUESTA muestra que el harness encorseto.

    :param texto: el pedido del usuario.
    :param respuesta: lo que contesto.
    :param herramienta_esperada: True si el pedido requeria usar una herramienta
        (mapas/web/universidad). None = no se chequea.
    :param uso_herramienta: True/False si efectivamente la uso (si se sabe).
    :return: dict con encorseta, motivos, sugerencia.
    """
    r = _norm(respuesta)
    t = _norm(texto)
    motivos = []

    if not r:
        return {"encorseta": True, "motivos": ["respuesta vacia"],
                "sugerencia": "reintentar con instrucciones mas simples"}

    for k in _DERIVA:
        if k in r:
            motivos.append(f"deriva al usuario: '{k}'")
            break
    for k in _INCAPAZ:
        if k in r:
            motivos.append(f"se declara incapaz: '{k}'")
            break
    for k in _PIDE_AL_USUARIO:
        if k in r:
            motivos.append(f"pide al usuario lo que deberia resolver: '{k}'")
            break

    # No uso la herramienta aunque la necesitaba.
    if herramienta_esperada and uso_herramienta is False:
        motivos.append("no uso la herramienta que el pedido requeria")

    # Respuesta que es solo una plantilla de disculpa (muy corta y sin datos).
    if len(r) < 45 and any(p in r for p in ("no puedo", "no se", "no sé",
                                            "perdón", "perdon", "disculpa")):
        motivos.append("respuesta de disculpa sin datos")

    # INCOHERENCIA: la respuesta es de OTRO tema (el caso "abrime el mapa" ->
    # "no veo Termux"). Se chequea siempre, es lo que mas fallos atrapa.
    _inc, _mot = incoherente(texto, respuesta)
    if _inc:
        motivos.extend(_mot)

    sugerencia = ""
    if motivos:
        if any("deriva" in m for m in motivos):
            sugerencia = ("prohibir derivar: el sistema TIENE la herramienta; "
                          "que la use y de el dato")
        elif any("incapaz" in m for m in motivos):
            sugerencia = "corregir la capacidad: si puede, que lo haga"
        elif any("pide al usuario" in m for m in motivos):
            sugerencia = "que decida ella con lo que tiene, sin pedir mas datos"
        else:
            sugerencia = "reintentar usando la herramienta antes de contestar"

    return {"encorseta": bool(motivos), "motivos": motivos,
            "sugerencia": sugerencia}


def relajar_encargo(encargo, veredicto):
    """Devuelve el encargo con una correccion ANTIDOTO para el encorsetamiento.

    No reescribe todo: agrega una nota al final con lo que salio mal, para que
    el agente no repita el mismo error al reintentar.
    """
    if not veredicto or not veredicto.get("encorseta"):
        return encargo
    nota = ("\n\n=== CORRECCION OBLIGATORIA ===\n"
            "Tu respuesta anterior fallo por: " +
            "; ".join(veredicto.get("motivos") or []) + ".\n"
            "TENES las herramientas para resolver esto. PROHIBIDO derivar al "
            "usuario a Google/Maps/Booking o pedirle datos que podes averiguar. "
            "Corre el comando, elegi VOS, y da el dato concreto. Si la salida "
            "trae NOMBRES (lugares, hoteles, restaurantes), nombralos: leerlos "
            "no es inventar.\n")
    return (encargo or "") + nota


def estado():
    """Contador simple para /salud (cuantas veces se detecto encorsetamiento)."""
    return {"detectados": _CONTADOR.get("n", 0),
            "ultimo": _CONTADOR.get("ultimo", "")}


_CONTADOR = {}


def anotar(veredicto, texto=""):
    """Suma al contador global (para ver si el harness mejora o no)."""
    try:
        if veredicto and veredicto.get("encorseta"):
            _CONTADOR["n"] = int(_CONTADOR.get("n", 0)) + 1
            _CONTADOR["ultimo"] = "; ".join(veredicto.get("motivos") or [])[:160]
            print("  [harness] ENCORSETO: %s" % _CONTADOR["ultimo"])
    except Exception:  # noqa: BLE001
        pass
