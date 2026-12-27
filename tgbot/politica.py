"""REPUBLICA DE VERA: constitucion, partidos y leyes que gobiernan el flujo.

La idea: el sistema (MiroFish, goldfish, universidad, arbol, verificacion)
no se configura a mano: tiene una CONSTITUCION con articulos, un PARLAMENTO
(partidos con ideologia y bancas), un EJECUTIVO (presidente o rey) y un
JUDICIAL que revisa constitucionalidad. Las leyes sancionadas traen un
"efecto" que cambia como funciona el flujo (verificar, dos equipos, web de
expertos, rondas, autocritica, Popper...).

Sistemas disponibles: republica_parlamentaria, republica_presidencialista,
monarquia_constitucional, monarquia_absoluta, consejo_goldfish.

Archivos: memoria/politica/constitucion.json, proyectos.jsonl, historia.jsonl
"""
import json
import os
import random
import re
import time
import unicodedata
import uuid

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(RAIZ, "tgbot", "memoria", "politica")
CONSTITUCION = os.path.join(BASE, "constitucion.json")
PROYECTOS = os.path.join(BASE, "proyectos.jsonl")
HISTORIA = os.path.join(BASE, "historia.jsonl")
MD = os.path.join(BASE, "constitucion.md")
MD_RAIZ = os.path.join(RAIZ, "_versiones_respaldo", "harness-20261227",
                       "CONSTITUCION.md")
RELATO = os.path.join(BASE, "relato.md")
RELATO_RAIZ = os.path.join(RAIZ, "_versiones_respaldo", "harness-20261227",
                           "RELATO.md")

# Cada articulo/efecto se REFIERE AL CODIGO REAL que lo implementa (no ficcion).
IMPLEMENTACION = {
    "verificar": ("tgbot/metodo_verificar.py", "investigar"),
    "web": ("tgbot/universidad.py", "_material"),
    "autocritica": ("tgbot/egm.py", "revisar"),
    "popper": ("tgbot/popper.py", "refutar"),
    "dos_equipos": ("tgbot/convocar.py", "_mejora_cruzada"),
    "acervo": ("tgbot/acervo_compartido.py", "guardar"),
    "rondas": ("tgbot/mirofish/simulacion.py", "config"),
    "profundo": ("tgbot/universidad.py", "estudiar"),
    "sistema": ("tgbot/politica.py", "cambiar_sistema"),
}

SISTEMAS = {
    "republica_parlamentaria": {
        "titulo": "Republica parlamentaria", "poder": "parlamento",
        "jefe": "Primer Ministro", "mayoria": 0.5, "reforma": 0.66,
        "veto": False, "voz_rey": False,
    },
    "republica_presidencialista": {
        "titulo": "Republica presidencialista", "poder": "parlamento",
        "jefe": "Presidente", "mayoria": 0.5, "reforma": 0.66,
        "veto": True, "voz_rey": True,
    },
    "monarquia_constitucional": {
        "titulo": "Monarquia constitucional", "poder": "parlamento",
        "jefe": "Rey", "mayoria": 0.5, "reforma": 0.66,
        "veto": True, "voz_rey": True,
    },
    "monarquia_absoluta": {
        "titulo": "Monarquia absoluta", "poder": "rey",
        "jefe": "Rey", "mayoria": 0.5, "reforma": 0.9,
        "veto": True, "voz_rey": True,
    },
    "consejo_goldfish": {
        "titulo": "Consejo de Goldfish", "poder": "consejo",
        "jefe": "Rector", "mayoria": 0.6, "reforma": 0.75,
        "veto": False, "voz_rey": False,
    },
}

PARTIDOS = [
    {"id": "orden", "nombre": "Partido del Orden", "bancas": 28,
     "ideologia": {"orden": 0.9, "cambio": 0.2, "tecnica": 0.5,
                   "libertad": 0.3, "igualdad": 0.4}},
    {"id": "progreso", "nombre": "Frente del Progreso", "bancas": 24,
     "ideologia": {"orden": 0.4, "cambio": 0.9, "tecnica": 0.5,
                   "libertad": 0.6, "igualdad": 0.8}},
    {"id": "tecnica", "nombre": "Alianza Tecnica", "bancas": 20,
     "ideologia": {"orden": 0.6, "cambio": 0.5, "tecnica": 0.95,
                   "libertad": 0.5, "igualdad": 0.5}},
    {"id": "libertad", "nombre": "Movimiento Libertario", "bancas": 16,
     "ideologia": {"orden": 0.3, "cambio": 0.6, "tecnica": 0.4,
                   "libertad": 0.95, "igualdad": 0.2}},
    {"id": "comun", "nombre": "Bloque Comun", "bancas": 12,
     "ideologia": {"orden": 0.5, "cambio": 0.7, "tecnica": 0.4,
                   "libertad": 0.5, "igualdad": 0.95}},
]

ARTICULOS_INICIALES = [
    {"id": "art-1", "rango": "fundamental", "reformable": False,
     "titulo": "Verificacion", "texto":
     "Toda decision tecnica se verifica con una herramienta formal cuando el "
     "tema lo permite (Sympy, Z3 o simulacion exacta).", "efecto": {"verificar": True}},
    {"id": "art-2", "rango": "fundamental", "reformable": False,
     "titulo": "Fuentes", "texto":
     "Se confia en fuentes de expertos y se descartan las genericas.",
     "efecto": {"web": "expertos"}},
    {"id": "art-3", "rango": "fundamental", "reformable": True,
     "titulo": "Autocritica", "texto":
     "Toda respuesta pasa por goldfish con ojos frescos antes de entregarse.",
     "efecto": {"autocritica": True}},
    {"id": "art-4", "rango": "fundamental", "reformable": True,
     "titulo": "Popper", "texto":
     "Las conjeturas se someten a refutacion; si un ejemplo las rompe, se "
     "reformulan (no se defienden).", "efecto": {"popper": True}},
    {"id": "art-5", "rango": "fundamental", "reformable": True,
     "titulo": "Dos equipos", "texto":
     "Dos equipos distintos se critican y mejoran entre si antes de decidir.",
     "efecto": {"dos_equipos": True}},
    {"id": "art-6", "rango": "fundamental", "reformable": False,
     "titulo": "Acervo", "texto":
     "El acervo compartido es la memoria comun: no se borra ni se ignora.",
     "efecto": {"acervo": True}},
    {"id": "art-7", "rango": "fundamental", "reformable": True,
     "titulo": "Reforma", "texto":
     "El sistema politico puede cambiarse por reforma constitucional con la "
     "mayoria agravada que fija esta constitucion.", "efecto": {}},
]


def _plano(texto):
    t = unicodedata.normalize("NFKD", texto or "")
    t = t.encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def _leer_json(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return defecto


def _escribir_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    os.replace(ruta + ".tmp", ruta)


def _anotar(ruta, fila):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")


def _texto_md(datos):
    sistema = SISTEMAS.get(datos.get("sistema"), {})
    lineas = ["# Constitucion de Vera", "",
              "Sistema: **%s**" % sistema.get("titulo", datos.get("sistema")),
              "Jefe de Estado: **%s**" % (datos.get("jefe") or sistema.get("jefe")),
              "Sancionada: %s" % datos.get("sancionada", ""), ""]
    articulos = datos.get("articulos", [])
    lineas += ["## Articulos fundamentales", ""]
    for art in articulos:
        if art.get("rango") != "fundamental":
            continue
        efecto = ", ".join("%s=%s" % kv for kv in (art.get("efecto") or {}).items())
        lineas.append("- **%s · %s** — %s%s%s" % (
            art.get("id"), art.get("titulo"), art.get("texto"),
            (" (efecto: %s)" % efecto) if efecto else "",
            "" if art.get("reformable") else " [NO REFORMABLE]"))
    leyes = [a for a in articulos if a.get("rango") == "ley"]
    lineas += ["", "## Leyes sancionadas", ""]
    if not leyes:
        lineas.append("(todavia no hay leyes)")
    for ley in leyes:
        efecto = ", ".join("%s=%s" % kv for kv in (ley.get("efecto") or {}).items())
        lineas.append("- **%s** (%s) — %s%s" % (
            ley.get("titulo"), ley.get("sancionada", ""),
            (ley.get("texto") or "")[:300],
            ("  \n  efecto: %s" % efecto) if efecto else ""))
    lineas += ["", "## Poderes", "",
               "- Ejecutivo: %s" % (datos.get("jefe") or sistema.get("jefe")),
               "- Legislativo: parlamento (%d bancas)" % sum(
                   p["bancas"] for p in datos.get("partidos", [])),
               "- Judicial: control de constitucionalidad (Sympy/Z3 y reglas)", ""]
    if datos.get("ultima_eleccion"):
        lineas += ["", "## Elecciones", "",
                   "- ultima eleccion: %s" % datos.get("ultima_eleccion")]
        for referendo in datos.get("referendos", [])[-3:]:
            lineas.append("- referendo «%s»: %s%% a favor / %s%% en contra" % (
                referendo.get("tema"), referendo.get("a_favor"),
                referendo.get("en_contra")))
    alianzas = [a for a in datos.get("alianzas", []) if a.get("vigente", True)]
    if alianzas:
        lineas += ["", "## Alianzas", ""]
        for alianza in alianzas:
            lineas.append("- %s (%s) entre %s para %s (fuerza %s)" % (
                alianza["tipo"], alianza["id"],
                " y ".join(alianza["partidos"]), alianza["objetivo"],
                alianza["fuerza"]))
    if datos.get("rebeldes"):
        lineas += ["", "## Grupos rebeldes", ""]
        for rebelde in datos["rebeldes"]:
            lineas.append("- %s (fuerza %s, cohesion %s, %s)%s: %s" % (
                rebelde["nombre"], rebelde["fuerza"],
                rebelde.get("cohesion"), rebelde["estado"],
                (" [escision de %s]" % rebelde["madre"])
                if rebelde.get("madre") else "",
                rebelde.get("agravio", "")))
    if datos.get("guerra"):
        guerra = datos["guerra"]
        lineas += ["", "## Guerra civil", "",
                   "- estado: %s" % guerra.get("estado"),
                   "- gobierno: %s | rebeldes: %s | rondas: %s" % (
                       guerra.get("gobierno"), guerra.get("rebeldes"),
                       guerra.get("rondas"))]
    lineas += ["", "## Rondas politicas", "",
               "- rondas jugadas: %s" % datos.get("rondas", 0),
               "- ultima: %s" % (datos.get("ultima_ronda") or "nunca"), ""]
    lineas += ["", "## Partidos y bancas", ""]
    for partido in datos.get("partidos", []):
        lineas.append("- %s: %d bancas" % (partido["nombre"], partido["bancas"]))
    lineas += ["", "## Flujo vigente (lo que manda la constitucion)", ""]
    for clave, valor in flujo().items():
        lineas.append("- %s: %s" % (clave, valor))
    lineas += ["", "## Implementacion en el codigo (no es ficcion)", ""]
    for clave, info in auditar().items():
        lineas.append("- %s -> `%s` :: `%s()` %s" % (
            clave, info["modulo"], info["funcion"],
            "OK" if info["ok"] else "FALTA"))
    if datos.get("historial"):
        lineas += ["", "## Historial", ""]
        for hito in datos["historial"][-20:]:
            lineas.append("- %s: %s" % (hito.get("cuando"), hito))
    return "\n".join(lineas) + "\n"


def _texto_relato(datos):
    """La historia politica contada como cronica (no una lista de datos)."""
    sistema = SISTEMAS.get(datos.get("sistema"), {})
    partidos = {p["nombre"]: p["bancas"] for p in datos.get("partidos", [])}
    lineas = ["# Relato de la Republica de Vera", "",
              "## Prologo", "",
              "Todo empezo con una constitucion de %d articulos y un parlamento "
              "de %d bancas. El sistema era %s y el poder ejecutivo estaba en "
              "manos de %s. La regla era simple: las decisiones se verifican, "
              "las fuentes son de expertos y el acervo no se toca." % (
                  len(datos.get("articulos", [])), sum(partidos.values()) or 0,
                  sistema.get("titulo", datos.get("sistema")),
                  datos.get("jefe") or sistema.get("jefe")), ""]
    leyes = [a for a in datos.get("articulos", []) if a.get("rango") == "ley"]
    if leyes:
        lineas += ["## Las leyes que fueron quedando", ""]
        for ley in leyes:
            lineas.append("La ley «%s» (%s) dejo su marca: %s" % (
                ley.get("titulo"), ley.get("sancionada", ""),
                (ley.get("texto") or "")[:220]))
        lineas.append("")
    rondas = [h for h in datos.get("historial", []) if h.get("tipo") == "ronda"]
    if rondas:
        lineas += ["## Las rondas", ""]
        for hito in rondas:
            n = hito.get("n")
            tema = hito.get("tema", "un tema sin nombre")
            tension = hito.get("tension")
            tension = "sin registrar" if tension is None else tension
            lineas.append("En la ronda %s, con una tension de %s, el parlamento "
                          "se reunio para tratar «%s»." % (n, tension, tema))
            bancas = hito.get("bancas") or {}
            antes = hito.get("bancas_antes") or {}
            if bancas:
                cambios = []
                for nombre, valor in bancas.items():
                    previo = antes.get(nombre)
                    if previo is not None and previo != valor:
                        cambios.append("%s paso de %s a %s" % (nombre, previo, valor))
                if cambios:
                    lineas.append("Las elecciones movieron el tablero: " +
                                  "; ".join(cambios) + ".")
            if hito.get("sancionada"):
                lineas.append("El proyecto prospero y se convirtio en ley.")
            else:
                lineas.append("El proyecto no prospero; la discusion quedo abierta.")
            lineas.append("")
    opiniones = [h for h in datos.get("historial", [])
                 if h.get("tipo") == "cambio_de_opinion"]
    if opiniones:
        lineas += ["## Cambios de opinion", ""]
        for hito in opiniones[-8:]:
            lineas.append("%s cambio de opinion sobre %s: paso de %s a %s." % (
                hito.get("partido"), hito.get("eje"), hito.get("de"),
                hito.get("a")))
        lineas.append("")
    elecciones_h = [h for h in datos.get("historial", [])
                    if h.get("tipo") == "elecciones"]
    if elecciones_h:
        lineas += ["## Elecciones", ""]
        for hito in elecciones_h[-5:]:
            lineas.append("Se celebraron elecciones para %s con un humor popular "
                          "de %s." % (hito.get("cargo"), hito.get("humor")))
        lineas.append("")
    alianzas_h = [h for h in datos.get("historial", [])
                  if h.get("tipo") == "alianza"]
    if alianzas_h:
        lineas += ["## Alianzas", ""]
        for hito in alianzas_h:
            lineas.append("Se sello una alianza %s entre %s para %s." % (
                hito.get("tipo_alianza"), " y ".join(hito.get("partidos", [])),
                hito.get("objetivo")))
        lineas.append("")
    alianzas_reb = [h for h in datos.get("historial", [])
                    if h.get("tipo") == "alianza_rebelde"]
    if alianzas_reb:
        lineas += ["## Alianzas rebeldes", ""]
        for hito in alianzas_reb:
            lineas.append("El grupo %s se alio con %s." % (
                hito.get("grupo"), hito.get("partido")))
        lineas.append("")
    rebeliones = [h for h in datos.get("historial", [])
                  if h.get("tipo") == "rebelion"]
    if rebeliones:
        lineas += ["## La calle", ""]
        for hito in rebeliones:
            lineas.append("Con la tension alta, nacio %s. Su agravio: %s." % (
                hito.get("nombre"), hito.get("agravio", "no ser escuchados")))
        lineas.append("")
    escisiones = [h for h in datos.get("historial", [])
                  if h.get("tipo") == "escision"]
    if escisiones:
        lineas += ["## Las divisiones", ""]
        for hito in escisiones:
            lineas.append("El grupo %s se partio: de sus filas se desprendio %s." % (
                hito.get("de"), hito.get("nuevo")))
        lineas.append("")
    guerra = datos.get("guerra")
    if guerra:
        lineas += ["## La guerra civil", "",
                   "La tension desbordo y comenzo la guerra civil. El gobierno "
                   "entro con fuerza %s y los rebeldes con %s." % (
                       guerra.get("gobierno"), guerra.get("rebeldes"))]
        if guerra.get("estado") != "en curso":
            lineas.append("Despues de %s rondas de enfrentamientos, el desenlace "
                          "fue: %s." % (guerra.get("rondas"), guerra.get("estado")))
        lineas.append("")
    reformas = [h for h in datos.get("historial", [])
                if h.get("tipo") in ("reforma", "decreto", "nuevo_regimen")]
    if reformas:
        lineas += ["## Los cambios de regimen", ""]
        for hito in reformas:
            if hito.get("tipo") == "decreto":
                lineas.append("Por decreto, el poder paso de %s a %s." % (
                    hito.get("de"), hito.get("a")))
            elif hito.get("tipo") == "reforma":
                lineas.append("Una reforma cambio el sistema de %s a %s." % (
                    hito.get("de"), hito.get("a")))
            else:
                lineas.append("Tras la guerra, el regimen paso a %s." %
                              hito.get("sistema"))
        lineas.append("")
    lineas += ["## Epilogo", "",
               "Hoy el sistema es %s, con %d leyes, %d rondas jugadas y una "
               "tension de %s. La constitucion sigue mandando: verificar=%s, "
               "dos equipos=%s, fuentes=%s." % (
                   sistema.get("titulo", datos.get("sistema")), len(leyes),
                   datos.get("rondas", 0), datos.get("tension"),
                   flujo().get("verificar"), flujo().get("dos_equipos"),
                   flujo().get("web"))]
    return "\n".join(lineas) + "\n"


def _escribir_relato(datos):
    texto = _texto_relato(datos)
    for ruta in (RELATO, RELATO_RAIZ):
        try:
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "w", encoding="utf-8") as fh:
                fh.write(texto)
        except OSError:
            pass
    return texto


def texto_relato():
    return _escribir_relato(constitucion())


def _escribir_md(datos):
    _escribir_relato(datos)
    texto = _texto_md(datos)
    for ruta in (MD, MD_RAIZ):
        try:
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "w", encoding="utf-8") as fh:
                fh.write(texto)
        except OSError:
            pass
    return texto


def texto_md():
    return _escribir_md(constitucion())


def reiniciar(sistema="republica_parlamentaria", partidos=None):
    """Vuelve a la constitucion inicial (para pruebas o cambio de era)."""
    datos = {
        "sistema": sistema,
        "sancionada": time.strftime("%Y-%m-%d"),
        "articulos": [dict(a) for a in ARTICULOS_INICIALES],
        "partidos": [dict(p) for p in (partidos or PARTIDOS)],
        "jefe": None,
        "historial": [],
    }
    _escribir_json(CONSTITUCION, datos)
    _escribir_md(datos)
    return datos


def _sin_duplicados(datos):
    vistos, articulos = set(), []
    for articulo in datos.get("articulos", []):
        if articulo.get("rango") == "ley":
            clave = _plano(articulo.get("titulo", ""))
            if clave in vistos:
                continue
            vistos.add(clave)
        articulos.append(articulo)
    datos["articulos"] = articulos
    return datos


def constitucion():
    datos = _leer_json(CONSTITUCION, None)
    if not datos:
        datos = reiniciar()
    return _sin_duplicados(datos)


def auditar():
    """Verifica que cada ley/articulo apunte a codigo que EXISTE de verdad."""
    resultado = {}
    for clave, (rel, funcion) in IMPLEMENTACION.items():
        ruta = os.path.join(RAIZ, rel)
        existe = os.path.isfile(ruta)
        tiene = False
        if existe:
            try:
                with open(ruta, encoding="utf-8") as fh:
                    tiene = bool(re.search(r"^def %s\b" % re.escape(funcion),
                                           fh.read(), re.M))
            except OSError:
                tiene = False
        resultado[clave] = {"modulo": rel, "funcion": funcion,
                            "ok": bool(existe and tiene)}
    return resultado


def flujo():
    """Configuracion EFECTIVA del flujo segun las leyes sancionadas."""
    base = {"verificar": True, "web": "expertos", "autocritica": True,
            "popper": True, "dos_equipos": True, "acervo": True,
            "rondas": 2, "profundo": False, "sistema": "republica_parlamentaria"}
    datos = constitucion()
    base["sistema"] = datos.get("sistema")
    for articulo in datos.get("articulos", []):
        for clave, valor in (articulo.get("efecto") or {}).items():
            base[clave] = valor
    return base


def estado():
    datos = constitucion()
    return {
        "sistema": datos.get("sistema"),
        "titulo": SISTEMAS.get(datos.get("sistema"), {}).get("titulo"),
        "jefe": datos.get("jefe") or SISTEMAS.get(datos.get("sistema"), {}).get("jefe"),
        "articulos": len(datos.get("articulos", [])),
        "fundamentales": sum(1 for a in datos.get("articulos", [])
                             if a.get("rango") == "fundamental"),
        "leyes": sum(1 for a in datos.get("articulos", [])
                     if a.get("rango") == "ley"),
        "partidos": [{"nombre": p["nombre"], "bancas": p["bancas"]}
                     for p in datos.get("partidos", [])],
        "bancas_totales": sum(p["bancas"] for p in datos.get("partidos", [])),
        "rondas": datos.get("rondas", 0),
        "ultima_ronda": datos.get("ultima_ronda"),
        "tension": datos.get("tension"),
        "rebeldes": datos.get("rebeldes", []),
        "guerra": datos.get("guerra"),
        "alianzas": [a for a in datos.get("alianzas", [])
                     if a.get("vigente", True)],
        "flujo": flujo(),
        "auditoria": auditar(),
        "archivo": MD_RAIZ,
        "md": MD,
        "relato": RELATO_RAIZ,
    }


# ------------------------- proyectos y votacion ----------------------------
def _ejes(texto):
    """Ejes ideologicos del proyecto (sin LLM): heuristicas de palabras."""
    t = _plano(texto)
    ejes = {"orden": 0.5, "cambio": 0.5, "tecnica": 0.5, "libertad": 0.5,
            "igualdad": 0.5}
    if any(k in t for k in ("verificar", "verificacion", "prueba", "formal",
                            "sympy", "z3", "exacto", "auditar")):
        ejes["tecnica"] = 0.9
        ejes["orden"] = 0.75
    if any(k in t for k in ("obligatorio", "prohibir", "control", "regla",
                            "constitucion", "ley")):
        ejes["orden"] = max(ejes["orden"], 0.8)
    if any(k in t for k in ("cambiar", "reforma", "nuevo", "experimentar",
                            "innovar")):
        ejes["cambio"] = 0.85
    if any(k in t for k in ("libre", "libertad", "menos estado", "desregular",
                            "opcional")):
        ejes["libertad"] = 0.9
        ejes["orden"] = 0.25
    if any(k in t for k in ("igualdad", "todos", "publico", "redistribuir",
                            "gratis", "comun")):
        ejes["igualdad"] = 0.9
    return ejes


def _efecto(texto):
    """Que cambia en el flujo si la ley sale (sin LLM)."""
    t = _plano(texto)
    efecto = {}
    if any(k in t for k in ("no verificar", "sin verificar", "confiar en el modelo")):
        efecto["verificar"] = False
    if any(k in t for k in ("verificar siempre", "verificacion obligatoria")):
        efecto["verificar"] = True
    if any(k in t for k in ("dos equipos", "equipos distintos", "mejora cruzada")):
        efecto["dos_equipos"] = True
    if any(k in t for k in ("un solo equipo", "sin panel")):
        efecto["dos_equipos"] = False
    if any(k in t for k in ("web generica", "wikipedia", "cualquier fuente")):
        efecto["web"] = "abierta"
    if any(k in t for k in ("fuentes expertas", "expertos", "paper", "estudio")):
        efecto["web"] = "expertos"
    if "autocritica" in t or "autocrítica" in t:
        efecto["autocritica"] = "sin" not in t
    if "popper" in t:
        efecto["popper"] = "sin popper" not in t
    if any(k in t for k in ("profundo", "a fondo", "exhaustivo")):
        efecto["profundo"] = True
    m = re.search(r"(\d+)\s*(rondas|ronda)", t)
    if m:
        efecto["rondas"] = max(1, min(10, int(m.group(1))))
    return efecto


def _proponer_sin_llm(tema, texto, autor="gobierno"):
    texto = (texto or tema or "").strip()
    titulo = " ".join(texto.split())[:90]
    return {
        "id": "ley-" + time.strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:4],
        "titulo": titulo, "texto": texto, "autor": autor,
        "articulos": [{"titulo": "Articulo 1", "texto": texto[:500]}],
        "ejes": _ejes(texto), "efecto": _efecto(texto),
        "estado": "propuesto", "cuando": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def proponer(tema, texto="", autor="gobierno"):
    """Redacta un proyecto de ley (LLM si hay; si no, heuristicas)."""
    texto = (texto or tema or "").strip()
    if not texto:
        return {"error": "falta el tema"}
    proyecto = _proponer_sin_llm(tema, texto, autor)
    try:
        import mirofish
        dato = mirofish.llm.objeto(
            "Sos la secretaria legislativa. Redactá un proyecto de ley breve "
            "sobre el pedido, en 1 o 2 articulos, y decime que efecto tiene "
            "sobre el funcionamiento del sistema (verificar, dos_equipos, web, "
            "autocritica, popper, rondas, profundo). "
            'Devolve JSON: {"titulo":"...","articulos":[{"titulo":"...",'
            '"texto":"..."}],"efecto":{}}',
            "PEDIDO: " + texto, 800, {})
        if isinstance(dato, dict) and dato.get("articulos"):
            proyecto["titulo"] = str(dato.get("titulo") or proyecto["titulo"])[:120]
            proyecto["articulos"] = [
                {"titulo": str(a.get("titulo") or "Articulo")[:80],
                 "texto": str(a.get("texto") or "")[:500]}
                for a in dato["articulos"][:3] if isinstance(a, dict)]
            if isinstance(dato.get("efecto"), dict):
                proyecto["efecto"].update(dato["efecto"])
    except Exception:  # noqa: BLE001
        pass
    return proyecto


def _alineacion(ideologia, ejes):
    total = peso = 0.0
    for clave, valor in ejes.items():
        peso += 1.0
        total += 1.0 - abs(float(ideologia.get(clave, 0.5)) - float(valor))
    return total / max(1.0, peso)


def _voto_partidos(proyecto, rng):
    datos = constitucion()
    alineaciones = {}
    for partido in datos.get("partidos", []):
        alineaciones[partido["nombre"]] = _alineacion(partido["ideologia"],
                                                      proyecto["ejes"])
    # ALIANZAS vigentes: los aliados votan en bloque (promedio del bloque)
    for alianza in datos.get("alianzas", []):
        if not alianza.get("vigente", True):
            continue
        miembros = [m for m in alianza.get("partidos", [])
                    if m in alineaciones]
        if len(miembros) >= 2:
            promedio = sum(alineaciones[m] for m in miembros) / len(miembros)
            for miembro in miembros:
                alineaciones[miembro] = promedio
    detalle, si, no, abst = [], 0, 0, 0
    for partido in datos.get("partidos", []):
        alineacion = alineaciones[partido["nombre"]]
        disciplina = rng.uniform(-0.08, 0.08)
        if alineacion + disciplina >= 0.66:
            voto, bancas = "si", partido["bancas"]
            si += bancas
        elif alineacion + disciplina <= 0.52:
            voto, bancas = "no", partido["bancas"]
            no += bancas
        else:
            voto, bancas = "abstencion", partido["bancas"]
            abst += bancas
        detalle.append({"partido": partido["nombre"], "voto": voto,
                        "bancas": bancas, "alineacion": round(alineacion, 2)})
    return {"si": si, "no": no, "abstencion": abst, "detalle": detalle}


def _rey_vota(proyecto, rng):
    datos = constitucion()
    ideologia = {"orden": 0.7, "cambio": 0.4, "tecnica": 0.6,
                 "libertad": 0.5, "igualdad": 0.5}
    if datos.get("sistema") == "monarquia_absoluta":
        ideologia = {"orden": 0.85, "cambio": 0.2, "tecnica": 0.5,
                     "libertad": 0.4, "igualdad": 0.35}
    alineacion = _alineacion(ideologia, proyecto["ejes"]) + rng.uniform(-0.05, 0.05)
    return {"voto": "si" if alineacion >= 0.55 else "no",
            "alineacion": round(alineacion, 2)}


def _conflictos(proyecto):
    """Articulos NO reformables que el proyecto tocaria (para reforma agravada)."""
    efectos = proyecto.get("efecto") or {}
    conflictos = []
    for articulo in constitucion().get("articulos", []):
        if articulo.get("rango") != "fundamental" or articulo.get("reformable"):
            continue
        for clave, valor in (articulo.get("efecto") or {}).items():
            if clave in efectos and efectos[clave] != valor:
                conflictos.append({
                    "articulo": articulo["id"], "titulo": articulo["titulo"],
                    "clave": clave, "actual": valor, "nuevo": efectos[clave]})
    return conflictos


def revisar(proyecto):
    """Control de constitucionalidad (judicial). Devuelve (ok, motivo).

    Si toca un articulo NO reformable, no se bloquea para siempre: se tramita
    como REFORMA CONSTITUCIONAL (mayoria agravada). La dinamica decide.
    """
    conflictos = _conflictos(proyecto)
    if conflictos:
        return False, ("requiere reforma constitucional: %s" % ", ".join(
            "%s (%s)" % (c["articulo"], c["clave"]) for c in conflictos))
    return True, "constitucional"


def debatir(proyecto, rondas=2):
    """Cada partido da su discurso (una sola llamada en lote)."""
    datos = constitucion()
    consultas = []
    for partido in datos.get("partidos", []):
        consultas.append((
            "Sos el lider de %s. En 2 lineas, a favor o en contra del proyecto, "
            "con un argumento concreto." % partido["nombre"],
            "PROYECTO: %s\n%s" % (proyecto["titulo"], proyecto["texto"][:800])))
    try:
        import mirofish
        respuestas = mirofish.llm.lote(consultas, 220, hilos=4)
    except Exception:  # noqa: BLE001
        respuestas = [""] * len(consultas)
    discursos = []
    for partido, texto in zip(datos.get("partidos", []), respuestas):
        if texto:
            discursos.append({"partido": partido["nombre"],
                              "discurso": texto.strip()[:400]})
    return discursos


def votar(proyecto, rng=None):
    rng = rng or random.Random()
    datos = constitucion()
    sistema = SISTEMAS.get(datos.get("sistema"), SISTEMAS["republica_parlamentaria"])
    total = sum(p["bancas"] for p in datos.get("partidos", [])) or 100
    parlamento = _voto_partidos(proyecto, rng)
    resultado = {"parlamento": parlamento, "sistema": datos.get("sistema")}
    if sistema["poder"] == "rey":
        rey = _rey_vota(proyecto, rng)
        resultado["rey"] = rey
        resultado["resultado"] = "aprobado" if rey["voto"] == "si" else "rechazado"
        resultado["mayoria"] = round(rey["alineacion"], 2)
        return resultado
    if sistema["poder"] == "consejo":
        # consejo: parlamento + 3 goldfish espontaneos (voto de calidad)
        try:
            import egm
            goldfish = egm._generar_goldfish(proyecto["titulo"], n=3)
        except Exception:  # noqa: BLE001
            goldfish = []
        votos_gf = 0
        for _nombre, _persona in goldfish:
            votos_gf += 1 if rng.random() < 0.55 else 0
        umbral = sistema["mayoria"] * total
        aprobado = (parlamento["si"] >= umbral) and votos_gf >= 2
        resultado["goldfish"] = {"a_favor": votos_gf, "total": len(goldfish)}
        resultado["resultado"] = "aprobado" if aprobado else "rechazado"
        resultado["mayoria"] = round(parlamento["si"] / total, 2)
        return resultado
    # parlamento (con o sin veto)
    umbral = (sistema["reforma"] if proyecto.get("reforma_constitucional")
              else sistema["mayoria"]) * total
    aprobado = parlamento["si"] >= umbral
    resultado["resultado"] = "aprobado" if aprobado else "rechazado"
    resultado["mayoria"] = round(parlamento["si"] / total, 2)
    if aprobado and sistema.get("veto"):
        rey = _rey_vota(proyecto, rng)
        resultado["rey"] = rey
        if rey["voto"] == "no":
            if parlamento["si"] >= sistema["reforma"] * total:
                resultado["resultado"] = "aprobado (veto superado)"
            else:
                resultado["resultado"] = "vetado"
    return resultado


def _sancionar(proyecto):
    datos = constitucion()
    existentes = {_plano(a.get("titulo", "")) for a in datos.get("articulos", [])
                  if a.get("rango") == "ley"}
    if _plano(proyecto.get("titulo", "")) in existentes:
        return datos  # ya hay una ley con ese nombre: no se repite
    if proyecto.get("reforma_constitucional") and proyecto.get("conflictos"):
        por_id = {c["articulo"]: c for c in proyecto["conflictos"]}
        for articulo in datos.get("articulos", []):
            if articulo.get("id") in por_id:
                articulo.setdefault("efecto", {}).update(
                    {por_id[articulo["id"]]["clave"]:
                     por_id[articulo["id"]]["nuevo"]})
                articulo["texto"] = (articulo.get("texto", "") +
                                     " [reformado %s por %s]" % (
                                         time.strftime("%Y-%m-%d"),
                                         proyecto.get("titulo", "")))[:1200]
                articulo["reformado"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    datos.setdefault("articulos", []).append({
        "id": "ley-" + uuid.uuid4().hex[:6], "rango": "ley", "reformable": True,
        "titulo": proyecto["titulo"], "texto": proyecto["texto"][:800],
        "efecto": proyecto.get("efecto") or {},
        "sancionada": time.strftime("%Y-%m-%d"),
        "origen": proyecto.get("id"),
    })
    datos.setdefault("historial", []).append({
        "tipo": "ley", "titulo": proyecto["titulo"],
        "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    _escribir_json(CONSTITUCION, datos)
    _escribir_md(datos)
    return datos


def sesionar(tema, texto="", autor="gobierno", debate=True, semilla=None):
    """Sesion completa: proyecto -> judicial -> debate -> voto -> sancion."""
    rng = random.Random(semilla if semilla is not None else int(time.time() * 1000))
    proyecto = proponer(tema, texto, autor)
    if proyecto.get("error"):
        return proyecto
    conflictos = _conflictos(proyecto)
    ok, motivo = revisar(proyecto)
    explicito = any(k in _plano(tema + " " + texto)
                    for k in ("reforma", "constitucion", "constitución",
                              "articulo", "artículo", "enmienda"))
    if conflictos and explicito:
        proyecto["reforma_constitucional"] = True
        proyecto["conflictos"] = conflictos
        ok = True  # se puede tramitar, pero con mayoria agravada
    elif conflictos:
        ok = False
        motivo = ("bloqueado: para tocar %s hay que pedirlo como reforma "
                  "constitucional explicita" % ", ".join(
                      c["articulo"] for c in conflictos))
    proyecto["constitucionalidad"] = {
        "ok": not conflictos, "motivo": motivo,
        "reforma": bool(conflictos), "conflictos": conflictos}
    discursos = debatir(proyecto) if debate else []
    votacion = votar(proyecto, rng) if ok else {"resultado": "inconstitucional"}
    proyecto["votos"] = votacion
    proyecto["discursos"] = discursos
    sancionada = ok and str(votacion.get("resultado", "")).startswith("aprobado")
    proyecto["estado"] = ("sancionada" if sancionada else
                          "inconstitucional" if not ok else
                          votacion.get("resultado", "rechazada"))
    _anotar(PROYECTOS, proyecto)
    if sancionada:
        _sancionar(proyecto)
    return {
        "proyecto": proyecto, "sancionada": sancionada,
        "votacion": votacion, "discursos": discursos,
        "constitucionalidad": proyecto["constitucionalidad"],
        "flujo": flujo(),
    }


TEMAS_RONDA = (
    "presupuesto y prioridades del sistema",
    "transparencia de fuentes y auditoria de algoritmos",
    "verificacion obligatoria de decisiones",
    "debate en mas rondas antes de decidir",
    "uso del acervo compartido",
    "educacion y formacion de goldfish",
    "control del gasto de requests",
)


def _normalizar_bancas(partidos):
    total = sum(p["bancas"] for p in partidos) or 1
    for p in partidos:
        p["bancas"] = max(3, int(round(p["bancas"] * 100.0 / total)))
    diferencia = 100 - sum(p["bancas"] for p in partidos)
    if partidos:
        partidos[0]["bancas"] += diferencia
    return partidos


def _tension(datos, votacion=None, rng=None):
    """0..1: cuanto puede estallar el sistema (polarizacion + reformas + guerra)."""
    rng = rng or random.Random()
    total = sum(p["bancas"] for p in datos.get("partidos", [])) or 100
    polarizacion = 0.0
    if votacion and votacion.get("parlamento"):
        par = votacion["parlamento"]
        polarizacion = (par.get("no", 0) + par.get("abstencion", 0)) / total
    reformas = sum(1 for h in datos.get("historial", [])
                   if h.get("tipo") in ("reforma", "decreto"))
    guerra = 0.35 if datos.get("guerra") else 0.0
    return round(min(1.0, 0.55 * polarizacion + 0.08 * reformas + guerra
                     + rng.uniform(0.0, 0.15)), 2)


def _nuevo_rebelde(datos, rng, agravio):
    try:
        from mirofish import espontaneas
        nombre = espontaneas.nombre(rng)
    except Exception:  # noqa: BLE001
        nombre = "Frente %d" % rng.randint(10, 99)
    prefijo = rng.choice(("Frente", "Movimiento", "Ejercito", "Coalicion",
                          "Asamblea"))
    return {
        "id": "reb-" + uuid.uuid4().hex[:6],
        "nombre": "%s %s" % (prefijo, nombre),
        "fuerza": round(rng.uniform(0.25, 0.55), 2),
        "estado": "activo",
        "agravio": agravio,
        "cohesion": round(rng.uniform(0.55, 0.9), 2),
        "desde": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def _alianzas(datos, rng, tension):
    """Alianzas tacticas (para un voto) o estrategicas (para un objetivo)."""
    alianzas = datos.setdefault("alianzas", [])
    for alianza in alianzas:
        if not alianza.get("vigente", True):
            continue
        alianza["rondas"] = int(alianza.get("rondas", 0)) + 1
        if alianza["rondas"] > 3:
            alianza["vigente"] = False
    vigentes = [a for a in alianzas if a.get("vigente", True)]
    if tension >= 0.35 and len(vigentes) < 3 and rng.random() < 0.55:
        partidos = datos.get("partidos", [])
        if len(partidos) >= 2:
            a, b = rng.sample(partidos, 2)
            tipo = "estrategica" if rng.random() < 0.4 else "tactica"
            objetivo = rng.choice((
                "frenar la reforma", "aprobar el presupuesto",
                "bloquear al oficialismo", "impulsar la auditoria",
                "proteger el acervo", "cambiar el sistema"))
            alianza = {
                "id": "ali-" + uuid.uuid4().hex[:6],
                "partidos": [a["nombre"], b["nombre"]], "tipo": tipo,
                "objetivo": objetivo,
                "fuerza": round((a["bancas"] + b["bancas"]) / 100.0, 2),
                "desde": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "rondas": 0, "vigente": True,
            }
            alianzas.append(alianza)
            datos.setdefault("historial", []).append({
                "tipo": "alianza", "partidos": alianza["partidos"],
                "tipo_alianza": tipo, "objetivo": objetivo,
                "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    # alianza rebelde con un partido (legitima la causa y suma fuerza)
    rebeldes = [r for r in datos.get("rebeldes", [])
                if r.get("estado") == "activo" and not r.get("aliado")]
    if rebeldes and tension >= 0.5 and rng.random() < 0.35:
        rebelde = rng.choice(rebeldes)
        partido = rng.choice(datos.get("partidos", []))
        rebelde["aliado"] = partido["nombre"]
        rebelde["fuerza"] = round(min(1.0, rebelde["fuerza"] + 0.1), 2)
        datos.setdefault("historial", []).append({
            "tipo": "alianza_rebelde", "grupo": rebelde["nombre"],
            "partido": partido["nombre"],
            "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return datos


def _dinamica_rebelde(datos, rng, tension):
    """Grupos rebeldes: aparecen con tension alta y pueden desatar guerra civil."""
    rebeldes = datos.setdefault("rebeldes", [])
    for rebelde in rebeldes:
        if rebelde.get("estado") != "activo":
            continue
        rebelde["fuerza"] = round(min(1.0, rebelde["fuerza"]
                                      + rng.uniform(-0.05, 0.12)), 2)
        rebelde["cohesion"] = round(max(0.0, min(1.0,
                                      float(rebelde.get("cohesion", 0.7))
                                      + rng.uniform(-0.15, 0.05))), 2)
        # ESCISION: si la cohesion cae, una parte se va con otro lider
        if (rebelde["cohesion"] < 0.4 and len(rebeldes) < 6
                and rng.random() < 0.6 and rebelde["fuerza"] > 0.2):
            fuerza_hija = round(rebelde["fuerza"] * rng.uniform(0.25, 0.45), 2)
            rebelde["fuerza"] = round(rebelde["fuerza"] - fuerza_hija, 2)
            hija = _nuevo_rebelde(datos, rng, rebelde.get("agravio", ""))
            hija["fuerza"] = max(0.1, fuerza_hija)
            hija["madre"] = rebelde["id"]
            hija["cohesion"] = round(rng.uniform(0.5, 0.85), 2)
            rebeldes.append(hija)
            datos.setdefault("historial", []).append({
                "tipo": "escision", "de": rebelde["nombre"],
                "nuevo": hija["nombre"],
                "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    vivos = [r for r in rebeldes if r.get("estado") != "derrotado"]
    if tension >= 0.55 and len(vivos) < 3 and rng.random() < tension:
        agravios = ("no se respetan las fuentes expertas",
                    "las decisiones no se verifican",
                    "el acervo no se usa",
                    "el gobierno no escucha",
                    "la reforma fue impuesta")
        nuevo = _nuevo_rebelde(datos, rng, rng.choice(agravios))
        rebeldes.append(nuevo)
        datos.setdefault("historial", []).append({
            "tipo": "rebelion", "nombre": nuevo["nombre"],
            "agravio": nuevo["agravio"],
            "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if not datos.get("guerra"):
        activos = [r for r in rebeldes if r.get("estado") == "activo"]
        fuertes = [r for r in activos if r["fuerza"] >= 0.62]
        fuerza_total = sum(r["fuerza"] for r in activos)
        if (fuertes or fuerza_total >= 1.2) and rng.random() < 0.6:
            if not fuertes:
                fuertes = activos
            datos["guerra"] = {
                "inicio": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "gobierno": round(rng.uniform(0.5, 0.7), 2),
                "rebeldes": round(min(1.0, sum(r["fuerza"] for r in fuertes)), 2),
                "rondas": 0, "estado": "en curso",
                "bando_rebelde": [r["nombre"] for r in fuertes],
            }
            datos["historial"].append({
                "tipo": "guerra_civil", "cuando": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "bando": datos["guerra"]["bando_rebelde"]})
    return datos


def _avanzar_guerra(datos, rng):
    """Una batalla por ronda. Devuelve el desenlace o None si sigue."""
    guerra = datos.get("guerra")
    if not guerra or guerra.get("estado") != "en curso":
        return None
    guerra["rondas"] = int(guerra.get("rondas", 0)) + 1
    guerra["gobierno"] = round(max(0.0, guerra["gobierno"]
                                   + rng.uniform(-0.18, 0.12)), 2)
    guerra["rebeldes"] = round(max(0.0, guerra["rebeldes"]
                                   + rng.uniform(-0.20, 0.14)), 2)
    if guerra["rebeldes"] <= 0.12:
        guerra["estado"] = "gano el gobierno"
        for rebelde in datos.get("rebeldes", []):
            rebelde["estado"] = "derrotado"
    elif guerra["gobierno"] <= 0.12:
        guerra["estado"] = "ganaron los rebeldes"
        datos["sistema"] = "consejo_goldfish"
        datos["jefe"] = None
        datos.setdefault("historial", []).append({
            "tipo": "nuevo_regimen", "sistema": "consejo_goldfish",
            "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
        for rebelde in datos.get("rebeldes", []):
            rebelde["estado"] = "en el poder"
    elif guerra["rondas"] >= 3:
        guerra["estado"] = "paz negociada"
        datos.setdefault("articulos", []).append({
            "id": "pacto-" + uuid.uuid4().hex[:6], "rango": "ley",
            "reformable": True, "titulo": "Pacto de paz",
            "texto": "Acuerdo con los grupos rebeldes: %s" % ", ".join(
                r.get("agravio", "") for r in datos.get("rebeldes", [])),
            "efecto": {"autocritica": True},
            "sancionada": time.strftime("%Y-%m-%d")})
        for rebelde in datos.get("rebeldes", []):
            rebelde["estado"] = "negociando"
    if guerra["estado"] != "en curso":
        datos["historial"].append({
            "tipo": "fin_guerra", "resultado": guerra["estado"],
            "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return None if guerra["estado"] == "en curso" else guerra["estado"]


def elecciones(tema=None, cargo="parlamento", semilla=None, usar_mirofish=True):
    """Elecciones populares (si el sistema es democratico).

    cargo: "parlamento" (bancas), "jefe" (ejecutivo) o "tema" (referendo).
    El humor popular sale de una simulacion MiroFish (o de un sorteo si no).
    """
    datos = constitucion()
    sistema = SISTEMAS.get(datos.get("sistema"), {})
    if sistema.get("poder") == "rey":
        return {"error": "no hay elecciones bajo %s" % sistema.get("titulo")}
    rng = random.Random(semilla if semilla is not None else int(time.time() * 1000))
    humor, detalle = 0.0, {}
    if usar_mirofish:
        try:
            import mirofish
            sim = mirofish.simular(tema or "elecciones generales en el pais",
                                   n=6, rondas=1, modo="chico")
            stats = sim.get("estadisticas") or {}
            humor = float(stats.get("sentimiento_promedio") or 0)
            detalle = {"acciones": stats.get("acciones"),
                       "sentimiento": humor,
                       "informe": (sim.get("informe") or "")[:300]}
        except Exception as exc:  # noqa: BLE001
            detalle = {"error": repr(exc)[:160]}
    else:
        humor = rng.uniform(-0.6, 0.6)
    # humor positivo favorece el orden/oficialismo; negativo, el cambio
    ejes = {"orden": 0.5 + humor * 0.35, "cambio": 0.5 - humor * 0.35,
            "tecnica": 0.5, "libertad": 0.5, "igualdad": 0.5 - humor * 0.2}
    try:
        import conducta
        personales = conducta.prioridades()
        for eje in ejes:
            ejes[eje] = round(0.7 * ejes[eje] + 0.3 * personales.get(eje, 0.5), 2)
    except Exception:  # noqa: BLE001
        pass
    partidos = datos.get("partidos", [])
    try:
        import conducta
        conducta.influir(partidos)
    except Exception:  # noqa: BLE001
        pass
    puntajes = {}
    for partido in partidos:
        puntajes[partido["nombre"]] = max(
            0.05, _alineacion(partido["ideologia"], ejes)) ** 2
    total = sum(puntajes.values()) or 1
    for partido in partidos:
        partido["bancas"] = max(3, int(round(100 * puntajes[partido["nombre"]] / total)))
    _normalizar_bancas(partidos)
    datos["partidos"] = partidos
    datos["ultima_eleccion"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    resultado = {"cargo": cargo, "humor": round(humor, 2),
                 "bancas": {p["nombre"]: p["bancas"] for p in partidos},
                 "detalle": detalle}
    if cargo == "jefe":
        ganador = max(partidos, key=lambda p: p["bancas"])
        datos["jefe"] = "%s (electo)" % ganador["nombre"]
        resultado["jefe"] = datos["jefe"]
    elif cargo == "tema":
        datos.setdefault("referendos", []).append({
            "tema": tema or "consulta popular", "humor": round(humor, 2),
            "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
        resultado["referendo"] = {
            "tema": tema or "consulta popular",
            "a_favor": round(50 + humor * 40, 1),
            "en_contra": round(50 - humor * 40, 1)}
    datos.setdefault("historial", []).append({
        "tipo": "elecciones", "cargo": cargo, "humor": round(humor, 2),
        "bancas": {p["nombre"]: p["bancas"] for p in partidos},
        "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    _escribir_json(CONSTITUCION, datos)
    _escribir_md(datos)
    return resultado


def ronda(tema=None, semilla=None, debate=True, tension=None):
    """Avanza una ronda politica: elecciones + sesion legislativa + guardado."""
    datos = constitucion()
    numero = int(datos.get("rondas") or 0) + 1
    rng = random.Random(semilla if semilla is not None else int(time.time() * 1000))
    partidos = [dict(p) for p in datos.get("partidos", [])]
    partidos_antes = [dict(p) for p in partidos]
    cambios_opinion = []
    for partido in partidos:
        partido["bancas"] += rng.randint(-3, 3)
        ideologia = dict(partido.get("ideologia") or {})
        for eje in list(ideologia):
            previo = float(ideologia[eje])
            nuevo = max(0.0, min(1.0, previo + rng.uniform(-0.05, 0.05)))
            ideologia[eje] = round(nuevo, 2)
            if abs(nuevo - previo) >= 0.04:
                cambios_opinion.append({
                    "tipo": "cambio_de_opinion", "partido": partido["nombre"],
                    "eje": eje, "de": round(previo, 2), "a": round(nuevo, 2),
                    "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
        partido["ideologia"] = ideologia
    _normalizar_bancas(partidos)
    datos["partidos"] = partidos
    datos["rondas"] = numero
    datos["ultima_ronda"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    _escribir_json(CONSTITUCION, datos)
    _escribir_md(datos)

    ya = {_plano(a.get("titulo", "")) for a in datos.get("articulos", [])
          if a.get("rango") == "ley"}
    disponibles = [t for t in TEMAS_RONDA if not any(_plano(t)[:18] in y for y in ya)]
    tema = (tema or rng.choice(disponibles or TEMAS_RONDA)).strip()
    sesion = sesionar(tema, debate=debate, semilla=rng.randint(0, 10 ** 6))
    datos = constitucion()
    tension = (_tension(datos, sesion.get("votacion"), rng)
               if tension is None else max(0.0, min(1.0, float(tension))))
    datos["tension"] = tension
    _alianzas(datos, rng, tension)
    _dinamica_rebelde(datos, rng, tension)
    desenlace = _avanzar_guerra(datos, rng)
    datos.setdefault("historial", []).extend(cambios_opinion)
    datos.setdefault("historial", []).append({
        "tipo": "ronda", "n": numero, "tema": tema,
        "sancionada": bool(sesion.get("sancionada")), "tension": tension,
        "bancas": {p["nombre"]: p["bancas"] for p in datos.get("partidos", [])},
        "bancas_antes": {p["nombre"]: p["bancas"] for p in partidos_antes},
        "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    _escribir_json(CONSTITUCION, datos)
    _escribir_md(datos)
    return {"ronda": numero, "tema": tema, "elecciones": partidos,
            "sesion": sesion, "tension": tension,
            "rebeldes": datos.get("rebeldes", []),
            "guerra": datos.get("guerra"), "desenlace": desenlace,
            "flujo": flujo()}


def render_elecciones(r):
    if not r or r.get("error"):
        return "Elecciones: " + str((r or {}).get("error", "sin resultado"))
    lineas = ["🗳 ELECCIONES (%s) — humor popular %s" % (
        r.get("cargo"), r.get("humor"))]
    lineas.append("   bancas: " + ", ".join(
        "%s=%s" % kv for kv in (r.get("bancas") or {}).items()))
    if r.get("jefe"):
        lineas.append("   jefe electo: %s" % r["jefe"])
    if r.get("referendo"):
        ref = r["referendo"]
        lineas.append("   referendo «%s»: %s%% a favor / %s%% en contra" % (
            ref.get("tema"), ref.get("a_favor"), ref.get("en_contra")))
    return "\n".join(lineas)


def render_ronda(r):
    if not r or r.get("error"):
        return "Ronda politica: " + str((r or {}).get("error", "sin resultado"))
    lineas = ["🗳 RONDA POLITICA %s — %s" % (r.get("ronda"), r.get("tema")),
              "   bancas: " + ", ".join("%s=%s" % (p["nombre"], p["bancas"])
                                       for p in r.get("elecciones", []))]
    lineas.append("   tension: %s" % r.get("tension"))
    sesion = r.get("sesion") or {}
    lineas.append(render(sesion))
    rebeldes = r.get("rebeldes") or []
    if rebeldes:
        lineas.append("   grupos rebeldes: " + ", ".join(
            "%s (fuerza %s, cohesion %s, %s)" % (
                x["nombre"], x["fuerza"], x.get("cohesion"), x["estado"])
            for x in rebeldes))
    guerra = r.get("guerra")
    if guerra:
        lineas.append("   ⚔ GUERRA CIVIL: gobierno %s vs rebeldes %s — %s"
                      % (guerra.get("gobierno"), guerra.get("rebeldes"),
                         guerra.get("estado")))
    return "\n".join(lineas)


def cambiar_sistema(nuevo, semilla=None, decreto=False):
    """Reforma politica: cambiar de republica a monarquia, etc. (mayoria agravada)."""
    if nuevo not in SISTEMAS:
        return {"error": "sistema desconocido: %s" % nuevo}
    datos = constitucion()
    actual = datos.get("sistema")
    if nuevo == actual:
        return {"ok": True, "mensaje": "ya es %s" % nuevo}
    if decreto and actual in ("monarquia_absoluta",):
        datos["sistema"] = nuevo
        datos["jefe"] = None
        datos.setdefault("historial", []).append({
            "tipo": "decreto", "de": actual, "a": nuevo,
            "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
        _escribir_json(CONSTITUCION, datos)
        _escribir_md(datos)
        return {"ok": True, "de": actual, "a": nuevo, "decreto": True,
                "flujo": flujo()}
    proyecto = proponer("Reforma politica: pasar de %s a %s"
                        % (actual, nuevo), autor="reforma")
    # una reforma consensuada (ejes moderados) puede pasar; una polarizada no
    proyecto["ejes"].update({"cambio": 0.8, "orden": 0.5, "libertad": 0.5,
                             "igualdad": 0.5, "tecnica": 0.5})
    rng = random.Random(semilla if semilla is not None else int(time.time() * 1000))
    votacion = votar(proyecto, rng)
    sistema = SISTEMAS[nuevo]
    total = sum(p["bancas"] for p in datos.get("partidos", [])) or 100
    mayoria = votacion.get("parlamento", {}).get("si", 0) / total
    if mayoria < sistema["reforma"]:
        return {"ok": False, "motivo": "no alcanzo la mayoria agravada (%.0f%%)"
                % (sistema["reforma"] * 100), "votacion": votacion}
    datos["sistema"] = nuevo
    datos["jefe"] = None
    datos.setdefault("historial", []).append({
        "tipo": "reforma", "de": actual, "a": nuevo,
        "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")})
    _escribir_json(CONSTITUCION, datos)
    return {"ok": True, "de": actual, "a": nuevo, "votacion": votacion,
            "flujo": flujo()}


def render(r):
    if not r or r.get("error"):
        return "Politica: " + str((r or {}).get("error", "sin resultado"))
    proyecto = r.get("proyecto") or {}
    lineas = ["🏛 %s" % proyecto.get("titulo", "proyecto")]
    for art in proyecto.get("articulos", []):
        lineas.append("   %s: %s" % (art.get("titulo"), art.get("texto")[:200]))
    votacion = r.get("votacion") or {}
    parlamento = votacion.get("parlamento") or {}
    if parlamento:
        lineas.append("   parlamento: %s si / %s no / %s abst" % (
            parlamento.get("si"), parlamento.get("no"),
            parlamento.get("abstencion")))
    if votacion.get("rey"):
        lineas.append("   jefe de estado: %s" % votacion["rey"].get("voto"))
    lineas.append("   resultado: %s" % votacion.get("resultado", "?"))
    lineas.append("   constitucionalidad: %s" % (
        (r.get("constitucionalidad") or {}).get("motivo", "?")))
    if proyecto.get("reforma_constitucional"):
        lineas.append("   REFORMA CONSTITUCIONAL: %s" % ", ".join(
            "%s (%s)" % (c["articulo"], c["clave"])
            for c in proyecto.get("conflictos", [])))
    if r.get("sancionada"):
        lineas.append("   LEY SANCIONADA y agregada a la constitucion")
    return "\n".join(lineas)
