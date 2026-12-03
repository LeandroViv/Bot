"""DICCIONARIO RIOPLATENSE para el OIDO (STT) y para normalizar texto.

Por que: el oido (Whisper) entiende castellano neutro, y con el "che", el voseo
("vos tenes"), los imperativos ("decime", "fijate") y los lunfardismos se
equivoca. Esto le da:
  - `PROMPT`: un texto de estilo que Whisper usa como `initial_prompt` (lo sesga
    al castellano rioplatense).
  - `HOTWORDS`: la lista de palabras clave (voseo, imperativos, lunfardo) para
    `hotwords` (Whisper las favorece al transcribir).
  - `normalizar(texto)`: corrige errores tipicos del oido (acentos que omite).

NO es solo voz: sirve para entender mejor lo que dice el usuario en cualquier canal.
"""

# Palabras y giros rioplatenses que el oido debe reconocer.
VOSEO = (
    "che", "vos", "tenes", "tenés", "podes", "podés", "queres", "querés",
    "sabes", "sabés", "andas", "venis", "venís", "sos", "decis", "decís",
    "haces", "hacés", "vas", "estas", "estás", "mira", "mira vos",
)
IMPERATIVOS = (
    "decime", "deci", "decí", "contame", "escuchame", "fijate", "fijáte",
    "acordate", "acordáte", "andate", "andá", "anda", "veni", "vení",
    "ven", "dale", "proba", "probá", "llamame", "llamáme", "mandame", "mandáme",
    "pasame", "pasáme", "avisame", "avisáme", "espera", "esperá", "bajate",
    "subi", "subí", "mira", "miralo", "miralá", "hacelo", "hacé", "hace",
)
LUNFARDO = (
    "lunfardo", "bondi", "colectivo", "laburo", "laburar", "quilombo", "mina",
    "pibe", "piba", "pibes", "boludo", "boluda", "boludez", "guita", "plata",
    "mango", "mangos", "birra", "fernet", "mate", "choripan", "choripán",
    "asado", "facturas", "medialunas", "empanadas", "milanesa", "cafe",
    "café", "pizza", "gaseosa", "kiosco", "quiosco", "subte", "trucho",
    "trucha", "chamuyo", "chamuyar", "bardear", "copado", "copada", "zarpado",
    "zarpada", "posta", "flashear", "flash", "colgado", "colgada",
    "morfi", "telo",
)
GENTE = (
    "Leandro", "Vera", "coloquio", "facultad", "parcial", "final", "apuntes",
    "materia", "profesor", "profesora", "trabajo", "oficina", "jefe", "jefa",
    "recital", "domingo", "finde", "fin de semana", "cumpleaños",
)

# Texto de estilo para el `initial_prompt` (lo sesga al rioplatense).
PROMPT = (
    "Conversación en castellano rioplatense de Buenos Aires, Argentina. "
    "El usuario dice cosas como: 'che, ¿qué onda?', 'vos tenés razón', "
    "'decime una cosa', 'fijate si podés', 'dale, vení', '¿querés un mate?', "
    "'el laburo', 'una birra en el bondi'. Usa voseo (vos tenés, vos podés, "
    "vos querés) y el 'che' todo el tiempo. Imperativos rioplatenses: decime, "
    "contame, fijate, acordate, andá, vení, dale, probá, llamame. "
    "Temas: agenda, recordatorios, coloquio, estudio, trabajo, música, mate."
)

# Lista de palabras clave para `hotwords` (Whisper las favorece). Tope ~200.
HOTWORDS = ", ".join(sorted(set(VOSEO + IMPERATIVOS + LUNFARDO + GENTE)))


def prompt():
    """El initial_prompt para el STT."""
    return PROMPT


def hotwords():
    """La lista de palabras clave para el STT."""
    return HOTWORDS


# Correcciones de acentos que Whisper suele omitir (sin acento -> con acento).
_ACENTOS = {
    "tenes": "tenés", "podes": "podés", "queres": "querés", "sabes": "sabés",
    "venis": "venís", "decis": "decís", "haces": "hacés", "estas": "estás",
    "andas": "andás", "deci": "decí", "anda": "andá",
    "veni": "vení", "proba": "probá", "llamame": "llamáme", "mandame": "mandáme",
    "pasame": "pasáme", "avisame": "avisáme", "espera": "esperá",
    "subi": "subí",
}


def normalizar(texto):
    """Corrige acentos tipicos que el oido omite. NO cambia el sentido.

    Solo toca palabras sueltas (por espacio), asi no rompe nombres ni numeros.
    """
    if not texto:
        return texto
    import re as _re
    partes = _re.split(r"(\s+)", texto)
    out = []
    for p in partes:
        clave = p.strip(".,;:!?¡¿()").lower()
        if clave in _ACENTOS:
            i = p.find(clave)
            out.append(p[:i] + _ACENTOS[clave] + p[i + len(clave):])
        else:
            out.append(p)
    return "".join(out)
