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
_ACTIVAR = ("activa la universidad", "activá la universidad", "prende la universidad",
            "universidad de los goldfish", "que los goldfish estudien",
            "que estudien los goldfish", "salgan a aprender", "vayan a estudiar",
            "mandalos a estudiar", "abri la universidad", "abrí la universidad",
            "modo universidad", "a estudiar che", "estudien che")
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
    """Elige el DEPARTAMENTO por palabras clave (rapido, sin gastar modelo)."""
    t = " " + _plano(tema) + " "
    mejor, mejor_n = "general", 0
    for nombre, d in DEPARTAMENTOS.items():
        n = sum(1 for c in d["claves"] if _plano(c).strip() in t)
        if n > mejor_n:
            mejor, mejor_n = nombre, n
    return mejor


def profes(depto):
    """Los goldfish FIJOS del departamento (lista de (nombre, especialidad))."""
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
    t = (texto or "").strip().lower()
    return any(g in t for g in (
        "estudien sobre", "estudiá sobre", "estudia sobre", "estudien de",
        "aprendan sobre", "aprendan de", "aprenda sobre", "aprendas sobre",
        "aprende sobre", "aprendé sobre", "aprender sobre",
        "aprenda en la web", "aprendas en la web", "aprende en la web",
        "aprendé en la web", "aprender en la web",
        "aprenda de", "aprendas de", "aprendé de", "aprender de",
        "investiguen sobre", "investigá sobre", "investiga sobre",
        "investigá en la web", "investiga en la web",
        "busca en la web sobre", "buscá en la web sobre",
        "que aprendan", "que estudien sobre", "que estudien de",
        "andá a aprender", "anda a aprender", "vayan a aprender",
        "salí a aprender", "sali a aprender",
    ))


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


def estudiar(tema=None, usar_web=True):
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
        "exactos que no sepas. Contesta siempre con lineas '- '.",
        f"TEMA: {tema}\n\n{('MATERIAL (tiene prioridad):\n' + material) if material else ''}",
        max_tokens=600)
    hechos = [ln.strip()[2:].strip() for ln in (apunte or "").splitlines()
              if ln.strip().startswith("- ") and len(ln.strip()) > 8]
    if not hechos:
        return {"tema": tema, "departamento": depto, "hechos": [], "incorporados": 0}
    try:
        crit = _eg._llm(
            "Sos un CRITICO que controla CALIDAD de unos apuntes. Marca los FALSOS, "
            "DUDOSOS, GENERICOS/VACIOS o IRRELEVANTES. Responde SOLO JSON: "
            '{"malos":[1,3,...]} (indices 1-based a DESCARTAR).',
            "\n".join(f"{i+1}. {h}" for i, h in enumerate(hechos)), max_tokens=120)
        m = re.search(r"\{.*\}", crit or "", re.S)
        if m:
            malos = set(int(x) for x in (json.loads(m.group(0)).get("malos") or []))
            hechos = [h for i, h in enumerate(hechos) if (i + 1) not in malos]
    except Exception:  # noqa: BLE001
        pass
    if not hechos:
        return {"tema": tema, "departamento": depto, "hechos": [], "incorporados": 0}
    _guardar_apunte(tema, hechos, fuente=("web" if material else "modelo"), depto=depto)
    inc = 0
    # REFLEXION: un goldfish piensa QUE CONSEJO PRACTICO sale de lo aprendido,
    # para poder ACONSEJAR al usuario (no solo repetir datos).
    consejos = []
    try:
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
        ap = ap[-2:]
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
