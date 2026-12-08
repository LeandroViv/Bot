"""UNIVERSIDAD DE LOS GOLDFISH — con DEPARTAMENTOS (facultades).

Cada DEPARTAMENTO tiene GOLDFISH FIJOS (profesores con su especialidad). Cuando
el usuario pide estudiar un tema, se activa el departamento que corresponde y
SON ESOS goldfish los que aprenden; el apunte se GUARDA en ese departamento.

Cuando aparecen GOLDFISH ESPONTANEOS (los que el panel arma para una charla,
idea, codigo...), TOMAN el conocimiento de los departamentos relevantes: eso
alimenta a `pensar()` via `pistas()`, asi lo aprendido se usa solo.

Archivos:
  memoria/universidad.jsonl  -> apuntes, cada uno con su "departamento"
  memoria/universidad.md     -> apuntes legibles, agrupados por departamento
  memoria/universidad.estado -> activa + temas estudiados + ultimo_estudio
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
APUNTES = os.path.join(BASE, "universidad.jsonl")
APUNTES_MD = os.path.join(BASE, "universidad.md")
ESTADO = os.path.join(BASE, "universidad.estado")

# --- FACULTADES / DEPARTAMENTOS ------------------------------------------------
DEPARTAMENTOS = {
    # ---- TURISMO: asesor de viajes con acceso REAL a mapas ----
    # Pedido de Leandro: "decime como convocar a universidad turistica de
    # goldfish para tenerlos listos para asesorarme y que se guarde".
    # Tienen `mapas.py` para no inventar distancias ni tiempos.
    "turismo": {
        "titulo": "Turismo y Viajes",
        "profs": [
            ("Guia de Viaje", "traslados, distancias, tiempos reales de viaje"),
            ("Planificador de Itinerario", "orden de las visitas, cuanto dura cada cosa"),
            ("Experto en Transporte Local", "taxi, colectivo, metro, tren, cuanto sale"),
            ("Conocedor del Destino", "que vale la pena ver, que conviene evitar"),
            ("Analista de Presupuesto de Viaje", "alojamiento, comida, entradas, total"),
        ],
        # Se le dan MAS claves y especificas: si el tema es de viaje, gana sobre
        # economia aunque mencione "precios" (bug real: "manejarme en europa en
        # cuanto a transporte y precios" caia en economia).
        "peso": 3,
        "claves": ("europa", "transporte", "tren", "trenes", "bus", "micro",
                   "vuelo barato", "low cost", "itinerario", "recorrer",
                   "viaj", "turism", "turist", "vacacion", "aeropuerto", "vuelo",
                   "hotel", "hostel", "traslado", "excursion", "paseo", "itinerario",
                   "recorrer", "conocer", "visitar", "que ver", "que hacer en",
                   "como llego", "cuanto tardo", "distancia", "mapa", "ciudad",
                   "museo", "playa", "montaña", "montana", "viaje", "maleta",
                   "pasaje", "terminal", "estacion", "estación", "checkin",
                   "reserva", "alojamiento", "tour", "guia", "guía",
                   # FALTABAN (medido 28/11: "a donde ir desde madrid" caia en
                   # general porque NINGUNA clave matcheaba: no habia ciudades,
                   # ni visa/pasaporte, ni frases de "a donde ir").
                   "a donde", "adonde", "donde ir", "donde puedo ir",
                   "visa", "visado", "visados", "pasaporte", "schengen",
                   "embajada", "consulado", "seguro de viaje", "etias",
                   "desenvolver", "desenvolverse", "manejarme", "arreglarme",
                   "madrid", "barcelona", "edimburgo", "edinburgh", "londres",
                   "paris", "roma", "berlin", "amsterdam", "lisboa", "praga",
                   "viena", "dublin", "atenas", "florencia",
                   "barajas", "ezeiza"),
    },
    "economia": {
        "titulo": "Economia y Finanzas",
        "profs": [("Economista", "macro, inflacion, mercado"),
                  ("Contador", "costos, impuestos, balances"),
                  ("Analista de Inversiones", "riesgo, rendimiento, ahorro")],
        "claves": ("econom", "plata", "guita", "dinero", "inflacion", "impuesto",
                   "banco", "dolar", "inversion", "presupuesto", "ahorro", "sueldo",
                   "negocio", "empresa", "financ", "mercado", "precio", "cripto"),
    },
    "ingenieria": {
        "titulo": "Ingenieria",
        "profs": [("Ingeniero Civil", "estructuras, materiales, obras"),
                  ("Ingeniero Mecanico", "maquinas, motores, mecanismos"),
                  ("Ingeniero Electrico", "circuitos, potencia, energia")],
        "claves": ("ingenier", "estructura", "motor", "maquina", "circuito",
                   "electric", "obra", "construccion", "mecanic", "energia",
                   "turbina", "puente", "robot"),
    },
    "tecnologia": {
        "titulo": "Tecnologia y Software",
        "profs": [("Arquitecto de Software", "sistemas, escalabilidad, patrones"),
                  ("Experto en IA", "modelos, datos, machine learning"),
                  ("Seguridad Informatica", "vulnerabilidades, redes, cifrado")],
        "claves": ("tecnolog", "software", "program", "codigo", "python",
                   "inteligencia artificial", "comput", "internet", "app", "web",
                   "servidor", "base de datos", "algoritmo", "machine learning",
                   "digital"),
    },
    "salud": {
        "titulo": "Salud",
        "profs": [("Medico Clinico", "sintomas, prevencion, tratamientos"),
                  ("Nutricionista", "dieta, alimentacion, calorias"),
                  ("Psicologo", "mente, emociones, conducta")],
        "claves": ("salud", "medic", "enferm", "sintoma", "dieta", "nutri",
                   "ejercicio", "dormir", "estres", "ansiedad", "depres", "vacuna",
                   "virus", "cancer", "corazon", "psi"),
    },
    "derecho": {
        "titulo": "Derecho y Legal",
        "profs": [("Abogado Civil", "contratos, propiedad, familia"),
                  ("Abogado Laboral", "trabajo, indemnizacion, despido"),
                  ("Constitucionalista", "derechos, leyes, estado")],
        "claves": ("derecho", "ley", "legal", "abogad", "contrato", "juicio",
                   "demanda", "juez", "tribunal", "laboral", "despido", "indemniz",
                   "alquiler", "propiedad", "constituc", "delito"),
    },
    "arte": {
        "titulo": "Arte y Cultura",
        "profs": [("Historiador de Arte", "movimientos, epocas, autores"),
                  ("Critico de Cine", "peliculas, directores, generos"),
                  ("Musicologo", "musica, generos, artistas")],
        "claves": ("arte", "pintura", "barroco", "cuadro", "pintor", "escultura",
                   "musica", "cine", "pelicula", "teatro", "literatura", "libro",
                   "novela", "poesia", "tango", "rock", "cancion", "museo"),
    },
    "ciencias": {
        "titulo": "Ciencias",
        "profs": [("Fisico", "fuerzas, energia, materia"),
                  ("Quimico", "elementos, reacciones, compuestos"),
                  ("Biologo", "seres vivos, ecosistemas, genetica")],
        "claves": ("ciencia", "fisica", "quimica", "biolog", "atomo", "celula",
                   "adn", "planeta", "universo", "espacio", "animal", "planta",
                   "ecosistema", "evolucion"),
    },
    "historia": {
        "titulo": "Historia y Geografia",
        "profs": [("Historiador", "fechas, procesos, personajes"),
                  ("Geografo", "paises, regiones, clima"),
                  ("Politologo", "gobiernos, ideologias, conflictos")],
        "claves": ("historia", "guerra", "revolucion", "imperio", "antig",
                   "edad media", "pais", "ciudad", "geograf", "mapa", "politic",
                   "presidente", "gobierno", "independencia", "siglo",
                   "civilizacion"),
    },
    "idiomas": {
        "titulo": "Idiomas y Rioplatense",
        "profs": [("Linguista Rioplatense", "voseo, lunfardo, expresiones"),
                  ("Profesor de Ingles", "gramatica, vocabulario, traduccion"),
                  ("Traductor", "matices, frases hechas, cultura")],
        "claves": ("idioma", "lengua", "castellano", "espanol", "ingles", "lunfardo",
                   "voseo", "modismo", "expresion", "palabra", "gramatica",
                   "traduc", "jerga", "argentinismo", "rioplatense"),
    },
    "gastronomia": {
        "titulo": "Gastronomia",
        "profs": [("Chef", "tecnicas, recetas, ingredientes"),
                  ("Sommelier", "vinos, maridaje, bebidas"),
                  ("Nutricionista Culinario", "comida saludable, porciones")],
        "claves": ("comida", "cocina", "receta", "asado", "empanada", "pizza",
                   "mate", "yerba", "vino", "cerveza", "postre", "pan", "carne",
                   "verdura", "guiso", "tarta", "milanesa", "choripan"),
    },
    "general": {
        "titulo": "Estudios Generales",
        "profs": [("Investigador", "busca y resume lo esencial"),
                  ("Verificador", "comprueba datos y fechas"),
                  ("Divulgador", "explica simple y claro")],
        "claves": (),   # fallback: si no matchea ningun otro
    },
}

# Frases que ACTIVAN/DESACTIVAN la universidad.
# OJO (fallo real 28/11): "que los goldfish estudien <TEMA>" estaba en la lista
# de ACTIVACION. Resultado: en vez de estudiar lo que el usuario pidio, se
# ACTIVABA el modo y se estudiaba un tema AL AZAR ("Economia sostenible en
# Argentina" ante un pedido de turismo) en 284 s. La activacion solo es
# explicita; pedir que estudien un tema va por `parece_estudio`.
_ACTIVAR = ("activa la universidad", "activá la universidad", "prende la universidad",
            "abri la universidad", "abrí la universidad", "modo universidad",
            "universidad de los goldfish", "que la universidad estudie sola",
            "a estudiar che", "estudien che")
_DESACTIVAR = ("desactiva la universidad", "desactivá la universidad",
               "apaga la universidad", "cerra la universidad", "cerrá la universidad",
               "basta de estudiar", "modo universidad off")


def _leer_estado():
    try:
        d = json.load(open(ESTADO, encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_estado(d):
    try:
        os.makedirs(BASE, exist_ok=True)
        tmp = ESTADO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, ESTADO)
    except OSError:
        pass


def activa():
    return bool(_leer_estado().get("activa"))


def activar():
    d = _leer_estado()
    d["activa"] = True
    d.setdefault("temas", [])
    _guardar_estado(d)
    return True


def desactivar():
    d = _leer_estado()
    d["activa"] = False
    _guardar_estado(d)
    return True


# --- Departamentos -------------------------------------------------------------
def _plano(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                   if unicodedata.category(c) != "Mn")


def depto_de(tema):
    """Elige la FACULTAD (departamento) del tema.

    Primero por palabras clave (rapido, sin gastar modelo). Si NINGUNA clave
    matchea, lo decide la IA: una palabra suelta ("edimburgo") caia en `general`
    y el goldfish estudiaba sin especialidad. Pedido de Leandro: *"Eso lo tiene
    que detectar la ia"*.
    """
    t = " " + _plano(tema) + " "
    mejor, mejor_n = "", 0
    for nombre, d in DEPARTAMENTOS.items():
        n = sum(1 for c in d["claves"] if _plano(c).strip() in t)
        # "peso" desempata a favor de la facultad mas especifica (turismo tiene
        # 3 porque un tema de viaje NO debe caer en economia por "precios").
        n = n * int(d.get("peso", 1))
        if n > mejor_n:
            mejor, mejor_n = nombre, n
    if mejor:
        return mejor
    return _ia_depto(tema) or "general"


def _ia_depto(tema):
    """La IA elige la facultad. Devuelve el nombre del departamento o "".

    Se le da la LISTA CERRADA de facultades: el modelo solo puede contestar una
    de esas (asi no inventa una que no existe).
    """
    try:
        import egm as _eg
        lista = "\n".join("- %s: %s" % (n, d["titulo"])
                           for n, d in DEPARTAMENTOS.items() if n != "general")
        r = _eg._llm(
            "Elegi en que FACULTAD de esta universidad cae un tema. Contesta "
            "SOLO con la clave de la lista (una palabra), sin explicar. Si no "
            "encaja en ninguna, contesta `general`.\n\n" + lista,
            f"TEMA: {tema}", max_tokens=8)
        a = _sinac_txt(r).strip().lower()
        for n in DEPARTAMENTOS:
            if n != "general" and (a.startswith(n) or n in a):
                return n
        return ""
    except Exception:  # noqa: BLE001
        return ""


def profes(depto, tema=None):
    """Los goldfish del departamento (lista de (nombre, especialidad)).

    Con `depto="goldfish"` se arman EN EL MOMENTO con el plantel espontaneo de
    `swarm`, que es el mismo que usan los paneles: asi el departamento no tiene
    una lista fija. `tema` solo hace falta para ese caso.
    """
    if depto == "goldfish":
        try:
            import swarm as _sw
            return [(g["nombre"], (g.get("persona") or "")[:120])
                    for g in _sw.plantel(tema or "tema general", n=3)]
        except Exception:  # noqa: BLE001
            pass
    return DEPARTAMENTOS.get(depto, DEPARTAMENTOS["general"])["profs"]


def titulo(depto):
    return DEPARTAMENTOS.get(depto, DEPARTAMENTOS["general"])["titulo"]


def parece_activacion(texto):
    t = (texto or "").strip().lower()
    return any(g in t for g in _ACTIVAR)


def parece_desactivacion(texto):
    t = (texto or "").strip().lower()
    return any(g in t for g in _DESACTIVAR)


def parece_estudio(texto):
    """True SOLO si el usuario PIDE estudiar/aprender (a pedido, no en todos).

    CORRECCION DE LEANDRO (28/11): *"Estudiar es a pedido unicamente"*. Antes yo
    habia puesto "universidad en cualquier pedido" y eso estaba MAL: un saludo o
    una pregunta normal terminaba disparando una investigacion web y Vera
    contestaba cualquier cosa. La universidad corre cuando el usuario lo pide.

    OJO: esto es el piso barato (sin gastar modelo). La DECISION FINA de si el
    pedido es un pedido de estudio la toma la IA: ver `_ia_decide_estudio`."""
    t = (texto or "").strip().lower()
    if len(t) < 6:
        return False
    import re as _re
    import unicodedata as _ud

    def _sinac(x):
        return "".join(c for c in _ud.normalize("NFD", x)
                       if _ud.category(c) != "Mn")
    tn = _sinac(t)
    # 1) VERBO de estudio en cualquier posicion ("que estudien...", "salgan a
    #    aprender...", "investigá...").
    if _re.search(r"\b(estudia|estudien|estudiemos|estudiar|estudie|estudio|"
                  r"aprende|aprendan|aprendamos|aprender|aprenda|"
                  r"investiga|investiguen|investigar|averigua|averiguen|"
                  r"averiguar|instruite|instruyete|capacitate)\b", tn):
        return True
    # 2) Sustantivo con "en la universidad/facultad" ("que vayan a la facultad",
    #    "en la universidad de turismo").
    if _re.search(r"\b(universidad|facultad|goldfish)\b", tn):
        return True
    # 3) Frasear el estudio sin el verbo ("quiero que sepan sobre X",
    #    "que los goldfish aprendan X" ya entra por (1)).
    return any(g in tn for g in (
        "salgan a aprender", "sali a aprender", "anda a aprender",
        "vayan a aprender", "aprendan sobre", "aprendan de",
        "que aprendan", "estudien sobre", "estudien de",
    ))


def _ia_decide_estudio(texto):
    """LA IA DECIDE si el pedido es un pedido de ESTUDIO. True/False/None.

    Pedido de Leandro: *"Eso lo tiene que detectar la ia"*. Una lista de gatillos
    siempre se queda corta: "dejá que se instruyan sobre el transporte europeo"
    o "mandalos a la facultad a ver lo de las visas" no matchean ninguna palabra
    fija. Aca se le pregunta al modelo con una clasificacion CERRADA (SI/NO).
    None = no hay modelo disponible -> decide `parece_estudio()` (el piso barato).
    """
    try:
        import egm as _eg
        r = _eg._llm(
            "Clasifica un pedido de un usuario. Responde UNA sola palabra: SI o NO.\n"
            "SI = el usuario pide ESTUDIAR/APRENDER/INVESTIGAR algo (quiere que "
            "alguien vaya a informarse y aprenda: 'estudia X', 'que aprendan de X', "
            "'mandalos a la facultad a ver X', 'averiguá sobre X').\n"
            "NO = cualquier otra cosa (saludos, charla, pedir un dato concreto, "
            "musica, agenda, una pregunta suelta).\n"
            "Ejemplos: 'que estudien el transporte en europa' -> SI. "
            "'cuanto sale el tren a edimburgo' -> NO. "
            "'hola como estas' -> NO. 'instruite sobre las visas schengen' -> SI.",
            f"PEDIDO: {texto}", max_tokens=5)
        a = _sinac_txt(r).strip().upper()
        if a.startswith("SI"):
            return True
        if a.startswith("NO"):
            return False
        return None
    except Exception:  # noqa: BLE001
        return None


def _sinac_txt(s):
    import unicodedata as _ud
    return "".join(c for c in _ud.normalize("NFD", (s or ""))
                   if _ud.category(c) != "Mn")


def _parece_tramite(texto):
    """True si el pedido es un tramite (NO amerita estudiar). Es el negativo de
    `parece_estudio`, separado para poder leerlo claro en los llamadores."""
    return not parece_estudio(texto)


def _quiere_silencio(texto):
    t = (texto or "").strip().lower()
    return any(g in t for g in (
        "no me cuentes", "no me digas", "no me muestres", "sin contarme",
        "no me lo cuentes", "por ahora no me cuentes", "no me cuentes lo que",
    ))


def _tema_de(texto):
    """Saca el TEMA del pedido ('...sobre X' / tras el gatillo)."""
    t = (texto or "").strip()
    tl = t.lower()
    i = tl.rfind(" sobre ")
    if i >= 0:
        tema = t[i + len(" sobre "):].strip(" ,.:;")
        for corte in ("por ahora", "no me cuentes", "no me digas", "sin contarme"):
            j = tema.lower().find(corte)
            if j > 0:
                tema = tema[:j].strip(" ,.:;")
        if tema:
            return tema
    # VERBO al principio con CUALQUIER conector: "estudia como manejarme en
    # europa" devolvia "" -> `estudiar(None)` elegia un tema AL AZAR (estudio
    # economia argentina cuando el pedido era Europa). Fallo real.
    #
    # OJO ACENTOS (medido 28/11): con "cómo" (con tilde, como se escribe y como
    # lo transcribe el oido) el conector NO matcheaba -> tema vacio -> el
    # departamento estudiaba CUALQUIER COSA y el usuario veia una respuesta que
    # no tenia nada que ver con lo que pidio. Los conectores van SIN acento y
    # el texto se compara normalizado (NFD sin diacriticos).
    import re as _re
    import unicodedata as _ud

    def _sinac(s):
        return "".join(c for c in _ud.normalize("NFD", s)
                       if _ud.category(c) != "Mn")

    _t_norm = _sinac(t)
    m = _re.match(r"^(?:vera[ ,]+)?(?:estudia|estudia|estudien|estudiemos|"
                  r"aprende|aprende|aprendan|aprendamos|investiga|investiga|"
                  r"investiguen|averigua|averigua|averiguen)\s+"
                  r"(?:como|sobre|de|que|para|acerca de|en|a donde|adonde)\s+(.+)$",
                  _t_norm, _re.I)
    if m:
        # Se recorta el ORIGINAL con el mismo largo para conservar tildes.
        tema = t[len(t) - len(m.group(1)):].strip(" ,.:;")
        for corte in ("por ahora", "no me cuentes", "no me digas", "sin contarme"):
            j = tema.lower().find(corte)
            if j > 0:
                tema = tema[:j].strip(" ,.:;")
        if tema:
            return tema

    for g in ("estudien sobre", "estudiá sobre", "estudia sobre", "aprendan sobre",
              "aprenda sobre", "aprendas sobre", "aprende sobre", "aprendé sobre",
              "aprendan de", "aprenda en la web", "aprendas en la web",
              "aprende en la web", "aprendé en la web", "investiguen sobre",
              "investigá sobre", "que estudien sobre", "que aprendan sobre",
              "andá a aprender", "anda a aprender"):
        i = tl.find(g)
        if i >= 0:
            return t[i + len(g):].strip(" ,.:;")
    return ""


# --- Apuntes -------------------------------------------------------------------
def _apuntes():
    try:
        return [json.loads(l) for l in open(APUNTES, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []


def _guardar_apunte(tema, hechos, fuente="", depto="general"):
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(APUNTES, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "tema": tema[:120],
                                "departamento": depto,
                                "hechos": [h[:200] for h in hechos][:8],
                                "fuente": fuente[:200]}, ensure_ascii=False) + "\n")
        with open(APUNTES_MD, "a", encoding="utf-8") as f:
            f.write(f"\n## [{titulo(depto)}] {tema} ({time.strftime('%Y-%m-%d')})\n"
                    + "\n".join(f"- {h}" for h in hechos) + "\n")
    except OSError:
        pass


def _curriculum(n=5):
    """El ELEPHANT propone TEMAS utiles (variados, para distintos departamentos)."""
    try:
        import egm as _eg
        ya = ", ".join(sorted({a["tema"] for a in _apuntes()}))[:400]
        r = _eg._llm(
            "Sos el ELEPHANT que arma el PLAN DE ESTUDIOS de un bot de voz "
            "argentino. Propone temas UTILES y variados para aprender (economia, "
            "tecnologia, salud, arte, historia, gastronomia, etc.). Nada de relleno. "
            "Responde SOLO un JSON: [\"tema 1\", \"tema 2\", ...].",
            f"Ya estudio: {ya or '(nada todavia)'}\nPropone {n} temas NUEVOS.",
            max_tokens=300)
        m = re.search(r"\[.*\]", r or "", re.S)
        if m:
            lista = json.loads(m.group(0))
            return [str(x).strip()[:80] for x in lista if str(x).strip()][:n]
    except Exception:  # noqa: BLE001
        pass
    return ["inflacion y precios", "energia solar", "cultura rioplatense"][:n]


def _material(tema, usar_web=True):
    partes = []
    if usar_web:
        try:
            import sys as _s
            _s.path.insert(0, "/workspace/voz")
            import servidor as _S
            res = _S._buscar_web(tema)
            if res and "No encontre" not in res:
                partes.append("WEB:\n" + res[:1500])
        except Exception:  # noqa: BLE001
            pass
    return "\n\n".join(partes)


def estudiar(tema=None, usar_web=True, rapido=False):
    """El DEPARTAMENTO que corresponde SALE A APRENDER el tema y lo INCORPORA."""
    import egm as _eg
    tema = (tema or "").strip()
    if not tema:
        temas = _curriculum(1)
        tema = temas[0] if temas else "cultura rioplatense"
    depto = depto_de(tema)
    panel = profes(depto)
    material = _material(tema, usar_web)
    angulos = "\n".join(f"- {n} ({e})" for n, e in panel)
    apunte = _eg._llm(
        "Sos el DEPARTAMENTO de " + titulo(depto) + " de una universidad. Tus "
        "profesores son:\n" + angulos + "\n\n"
        "Estudia el TEMA y escribi de 3 a 5 cosas UTILES y CONCRETAS (datos, "
        "nombres, fechas, reglas practicas), una por linea empezando con '- '. "
        "Evita frases vacias ('es complejo', 'es importante') y NO inventes datos "
        "exactos que no sepas. Contesta siempre con lineas '- '.\n\n"
        # PEDIDO DE LEANDRO: aprender CRITICAMENTE de la web, no copiar titulos.
        "CRITERIO CRITICO (obligatorio): el MATERIAL es lo que devolvio un "
        "buscador, con titulos y frases sueltas. NO lo copies: destilalo en "
        "conocimiento. Descarta resultados que hablen de OTRA COSA (si el TEMA "
        "es viajar por Europa y el material habla de conectar el WiFi eduroam "
        "o de desarrollo web, NO sirve: ignoralo). Si el material no alcanza "
        "para el TEMA, decilo con '- MATERIAL INSUFICIENTE' y no inventes.",
        f"TEMA: {tema}\n\n{('MATERIAL (tiene prioridad):\n' + material) if material else ''}",
        max_tokens=600)
    if "MATERIAL INSUFICIENTE" in (apunte or "").upper():
        print("  [universidad] el material no alcanzaba para %r" % (tema[:60],))
        hechos = []
    else:
        hechos = [ln.strip()[2:].strip() for ln in (apunte or "").splitlines()
                  if ln.strip().startswith("- ") and len(ln.strip()) > 8]
    if not hechos:
        return {"tema": tema, "departamento": depto, "hechos": [], "incorporados": 0}
    # CRITICA EN EL MISMO PROMPT (no una segunda llamada).
    # MEDIDO 28/11: la cadena de estudio hacia 4-5 llamadas al modelo grande
    # (apunte + critico + reflexion + abstraccion + respuesta) sobre un proveedor
    # saturado: tardaba 280 s. El propio prompt de arriba ya pide descartar el
    # material de otro tema y contestar MATERIAL INSUFICIENTE, asi que la pasada
    # extra del "CRITICO" no aportaba y costaba un minuto mas.
    _ = re  # (se mantiene el import para el resto del modulo)
    if not hechos:
        return {"tema": tema, "departamento": depto, "hechos": [], "incorporados": 0}
    _guardar_apunte(tema, hechos, fuente=("web" if material else "modelo"), depto=depto)
    inc = 0
    # REFLEXION: SALTADA si hay poco tiempo (`rapido=True`).
    # Medido 28/11: cada llamada extra al modelo grande son ~20-70 s con el
    # proveedor saturado, y el usuario esta esperando la voz. La reflexion se
    # guarda para cuando corra en segundo plano (paneles).
    consejos = []
    try:
        if rapido:
            raise RuntimeError("reflexion salteada (modo rapido)")
        r = _eg._llm(
            "Sos un goldfish que REFLEXIONA sobre lo que acaba de aprender. Te doy "
            "un tema y unos hechos. Saca 2-3 CONSEJOS PRACTICOS y APLICABLES para "
            "una persona comun (que hacer, que evitar, que tener en cuenta). Cada "
            "linea empieza con '- '. Nada de repetir el dato: tiene que ser un "
            "consejo accionable.",
            f"TEMA: {tema}\n\nLO APRENDIDO:\n" + "\n".join(f"- {h}" for h in hechos),
            max_tokens=300)
        consejos = [ln.strip()[2:].strip() for ln in (r or "").splitlines()
                    if ln.strip().startswith("- ") and len(ln.strip()) > 12]
    except Exception:  # noqa: BLE001
        pass
    if consejos:
        _guardar_apunte(f"Consejos sobre {tema}", consejos, fuente="reflexion",
                        depto=depto)
    try:
        import mejora as _mej
        lecc = [f"- (Universidad/{titulo(depto)}: {tema}) {h}" for h in hechos]
        lecc += [f"- (Consejo/{titulo(depto)}: {tema}) {c}" for c in consejos]
        n = _mej._agregar_leccion("\n".join(lecc))
        inc += int(n or 0)
    except Exception:  # noqa: BLE001
        pass
    try:
        import abstraer as _abs
        for h in hechos:
            mm = re.match(r"^(?:el|la|los|las|un|una)?\s*([\wáéíóúñ ]{2,30}?)\s+es\s+"
                          r"(?:un|una|el|la)\s+([\wáéíóúñ ]{2,30})", h.strip(), re.I)
            if mm:
                _abs.guardar_concepto(mm.group(1).strip(), mm.group(2).strip(),
                                      fuente="universidad")
    except Exception:  # noqa: BLE001
        pass
    d = _leer_estado()
    temas = d.get("temas") or []
    if tema not in temas:
        temas.append(tema)
    d["temas"] = temas[-50:]
    d["ultimo_estudio"] = time.time()
    _guardar_estado(d)
    return {"tema": tema, "departamento": depto, "titulo": titulo(depto),
            "hechos": hechos, "incorporados": inc or len(hechos)}


def estudiar_para_responder(texto):
    """UNA sola llamada al modelo: estudia CON LA WEB y contesta.

    POR QUE UNA SOLA (medido 28/11): la version anterior llamaba a `estudiar()`
    (que hace su propio pedido al modelo para sacar los hechos) y DESPUES hacia
    OTRO pedido para redactar la respuesta. Sobre un modelo que tarda ~19 s por
    llamada, eso son ~53 s de espera por voz. Aca se pide todo junto: el modelo
    recibe el MATERIAL de la web y devuelve los hechos Y la respuesta armada.

    Devuelve {"tema", "hechos", "respuesta", "facultad"}. `respuesta` vacia =
    no hubo nada util (el llamador sigue con la cascada).
    """
    import egm as _eg
    tema = _tema_de(texto) or (texto or "").strip()
    tema = " ".join(tema.split())[:200]
    if not tema:
        return {"tema": "", "hechos": [], "respuesta": "", "facultad": ""}
    depto = depto_de(tema)
    material = _material(tema, True)          # web (gratis, sin modelo)
    sabido = apuntes_para(tema, max_deptos=1, max_hechos=4) or []
    bloque = material + ("\n" + "\n".join("- " + h for h in sabido)
                         if sabido else "")
    sistema = (
        "Sos Vera, la asistente de Leandro, del departamento de "
        + titulo(depto) + ". Estudiaste el TEMA con material de internet.\n"
        "Contesta en rioplatense, en 2-3 frases CORTAS (esto se escucha por "
        "voz). Usa SOLO lo que dicen los DATOS: no inventes precios, horarios ni "
        "requisitos. Si los DATOS no alcanzan, decilo en una frase en vez de "
        "rellenar. NO listes titulos de paginas ni nombres de buscadores.\n"
        "Despues de la respuesta, en lineas aparte, escribi 2 o 3 hechos "
        "concretos que aprendiste, cada uno empezando con '#'."
    )
    salida = _eg._llm(sistema,
                     f"PEDIDO: {texto}\n\nTEMA: {tema}\n\n"
                     f"DATOS DE LA WEB:\n{bloque[:2200] if bloque else '(sin material)'}",
                     max_tokens=420)
    texto_out = (salida or "").strip()
    if not texto_out:
        return {"tema": tema, "hechos": [], "respuesta": "", "facultad": titulo(depto)}
    # Se separa la respuesta (prosa) de los hechos (lineas con '#').
    lineas = texto_out.splitlines()
    prosa = [ln for ln in lineas if not ln.strip().startswith("#")]
    hechos = [ln.strip().lstrip("#").strip() for ln in lineas
              if ln.strip().startswith("#") and len(ln.strip()) > 4]
    respuesta = " ".join(" ".join(prosa).split()).strip()
    if hechos:
        _guardar_apunte(tema, hechos, fuente=("web" if material else "modelo"),
                        depto=depto)
    return {"tema": tema, "hechos": hechos, "respuesta": respuesta,
            "facultad": titulo(depto)}


def estudiar_si_toca(cada_seg=1200):
    """Si la universidad esta ACTIVA y paso el tiempo, un departamento estudia."""
    if not activa():
        return None
    d = _leer_estado()
    if time.time() - float(d.get("ultimo_estudio", 0)) < cada_seg:
        return None
    return estudiar()


# --- Conocimiento para los GOLDFISH ESPONTANEOS --------------------------------
def apuntes_para(texto, max_deptos=2, max_hechos=6):
    """Lo que SABEN los departamentos relevantes al texto (para los espontaneos)."""
    t = " " + _plano(texto or "") + " "
    punt = {}
    for nombre, d in DEPARTAMENTOS.items():
        n = sum(1 for c in d["claves"] if _plano(c).strip() in t)
        if n:
            punt[nombre] = n
    deptos = [k for k, _ in sorted(punt.items(), key=lambda x: -x[1])][:max_deptos]
    ap = _apuntes()
    if not deptos:
        # SIN COINCIDENCIA: NO devolver "los ultimos apuntes" (eso metia
        # apuntes de viaje en una consulta del dolar). Mejor devolver solo los
        # del departamento GENERAL, y si no hay, nada.
        ap = [a for a in ap if a.get("departamento") == "general"]
    else:
        ap = [a for a in ap if a.get("departamento") in deptos]
    hechos = []
    for a in reversed(ap):
        for h in a.get("hechos", []):
            if h not in hechos:
                hechos.append(h)
            if len(hechos) >= max_hechos:
                break
        if len(hechos) >= max_hechos:
            break
    return hechos


def pistas(texto):
    """Texto para el prompt: lo que saben los departamentos relevantes.

    Esto es lo que hace que los GOLDFISH ESPONTANEOS tomen el conocimiento Y LO
    APLIQUEN (los hechos + los CONSEJOS practicos que salieron de la reflexion).
    """
    hechos = apuntes_para(texto)
    if not hechos:
        return ""
    # sumo los consejos (reflexion) de los departamentos relevantes.
    consejos = []
    try:
        t = " " + _plano(texto) + " "
        punt = {}
        for nombre, d in DEPARTAMENTOS.items():
            n = sum(1 for c in d["claves"] if _plano(c).strip() in t)
            if n:
                punt[nombre] = n
        deptos = [k for k, _ in sorted(punt.items(), key=lambda x: -x[1])][:2]
        for a in _apuntes():
            if a.get("tema", "").startswith("Consejos sobre") and \
                    (not deptos or a.get("departamento") in deptos):
                consejos += a.get("hechos", [])
    except Exception:  # noqa: BLE001
        pass
    out = ("\nCONOCIMIENTO DE LA UNIVERSIDAD (aplicalo y usalo para ACONSEJAR si "
           "viene al caso):\n" + "\n".join(f"- {h}" for h in hechos[:6]))
    if consejos:
        out += "\nCONSEJOS PRACTICOS (usados para aconsejar):\n" + \
               "\n".join(f"- {c}" for c in consejos[:4])
    return out


def que_sabe(depto=None):
    ap = _apuntes()
    if depto:
        ap = [a for a in ap if a.get("departamento") == depto]
    return ap


def resumen(canal="texto", depto=None):
    ap = _apuntes()
    est = _leer_estado()
    if not ap:
        return "La universidad todavia no estudio nada, che."
    if canal == "voz":
        deptos = sorted({a.get("departamento", "general") for a in ap})
        titulos = ", ".join(titulo(d) for d in deptos[:5])
        return (f"La universidad tiene {len(ap)} apuntes en departamentos: "
                f"{titulos}" + (" y mas." if len(deptos) > 5 else "."))
    out = "\U0001F393 *Universidad de los Goldfish* "
    out += ("(activa" if est.get("activa") else "(pausada") + f", {len(ap)} apuntes)\n"
    por_depto = {}
    for a in ap:
        por_depto.setdefault(a.get("departamento", "general"), []).append(a)
    for dep, lista in por_depto.items():
        out += f"\n*{titulo(dep)}*\n"
        for a in lista[-3:]:
            out += f"_{a['tema']}_\n" + "\n".join(f"- {h}" for h in a["hechos"]) + "\n"
    return out.rstrip()
