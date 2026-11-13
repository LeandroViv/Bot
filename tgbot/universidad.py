"""UNIVERSIDAD DE LOS GOLDFISH: los goldfish salen a APRENDER y lo incorporan.

Idea del usuario: "si la activo, los goldfish salgan a aprender e incorporen
conocimientos". Es un MODO de estudio: se activa, eligen un TEMA, investigan
(web + modelo), un panel critica lo aprendido (para no incorporar humo), y lo
GUARDAN como conocimiento que despues se usa solo (via `mejora.pistas` y
`abstraer.pistas_abstraccion`, que ya alimentan a todas las respuestas).

Archivos:
  memoria/universidad.jsonl  -> cada apunte aprendido (tema, hechos, fuente)
  memoria/universidad.md     -> los apuntes legibles (lo que "saben")
  memoria/universidad.estado -> si el modo esta activo y que temas ya estudio
"""
import json
import os
import re
import time  # noqa: F401

BASE = "/workspace/tgbot/memoria"
APUNTES = os.path.join(BASE, "universidad.jsonl")
APUNTES_MD = os.path.join(BASE, "universidad.md")
ESTADO = os.path.join(BASE, "universidad.estado")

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
    """True si el modo universidad esta activo."""
    return bool(_leer_estado().get("activa"))


def parece_activacion(texto):
    t = (texto or "").strip().lower()
    return any(g in t for g in _ACTIVAR)


def parece_desactivacion(texto):
    t = (texto or "").strip().lower()
    return any(g in t for g in _DESACTIVAR)


def parece_estudio(texto):
    """True si pide estudiar algo puntual ('estudien sobre X', 'aprendé en la web
    sobre X', 'andá a aprender X'...)."""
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
    """True si pide estudiar SIN contarle (modo silencioso)."""
    t = (texto or "").strip().lower()
    return any(g in t for g in (
        "no me cuentes", "no me digas", "no me muestres", "sin contarme",
        "no me lo cuentes", "por ahora no me cuentes", "no me cuentes lo que",
    ))


def _tema_de(texto):
    """Saca el TEMA del pedido. Busca 'sobre X' / 'de X' o el texto tras el gatillo."""
    t = (texto or "").strip()
    tl = t.lower()
    # 1) "sobre X" es lo mas confiable ("...en la web sobre pintura barroca").
    i = tl.rfind(" sobre ")
    if i >= 0:
        tema = t[i + len(" sobre "):].strip(" ,.:;")
        # saco coletillas del final ("por ahora no me cuentes...")
        for corte in ("por ahora", "no me cuentes", "no me digas", "sin contarme"):
            j = tema.lower().find(corte)
            if j > 0:
                tema = tema[:j].strip(" ,.:;")
        if tema:
            return tema
    # 2) Tras el gatillo.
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


def _apuntes():
    try:
        return [json.loads(l) for l in open(APUNTES, encoding="utf-8")
                if l.strip()]
    except (OSError, ValueError):
        return []


def _guardar_apunte(tema, hechos, fuente=""):
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(APUNTES, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "tema": tema[:120],
                                "hechos": [h[:200] for h in hechos][:8],
                                "fuente": fuente[:200]},
                               ensure_ascii=False) + "\n")
        with open(APUNTES_MD, "a", encoding="utf-8") as f:
            f.write(f"\n## {tema} ({time.strftime('%Y-%m-%d')})\n"
                    + "\n".join(f"- {h}" for h in hechos) + "\n")
    except OSError:
        pass


def _curriculum(n=5):
    """El ELEPHANT propone TEMAS utiles para estudiar (segun lo que ya sabe)."""
    try:
        import egm as _eg
        ya = ", ".join(sorted({a["tema"] for a in _apuntes()}))[:400]
        r = _eg._llm(
            "Sos el ELEPHANT que arma el PLAN DE ESTUDIOS de un bot de voz "
            "argentino (agenda, charla, mate, tecnologia, cultura rioplatense). "
            "Propone temas UTILES y variados para aprender (nada de relleno). "
            "Responde SOLO un JSON: [\"tema 1\", \"tema 2\", ...].",
            f"Ya estudio: {ya or '(nada todavia)'}\nPropone {n} temas NUEVOS.",
            max_tokens=300)
        m = re.search(r"\[.*\]", r or "", re.S)
        if m:
            lista = json.loads(m.group(0))
            return [str(x).strip()[:80] for x in lista if str(x).strip()][:n]
    except Exception:  # noqa: BLE001
        pass
    return ["mate y yerba", "cultura rioplatense", "tecnologia util"][:n]


def _material(tema, usar_web=True):
    """Consigue MATERIAL sobre el tema: web (si se puede) + lo que sabe el modelo."""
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
    """Los goldfish SALEN A APRENDER sobre `tema` (o eligen uno) y lo INCORPORAN.

    Pasos: material (web) -> el panel saca APUNTES -> un critico descarta humo ->
    se guardan como CONOCIMIENTO (apuntes + lecciones + conceptos).
    Devuelve {"tema":..., "hechos":[...], "incorporados":n}.
    """
    import egm as _eg
    tema = (tema or "").strip()
    if not tema:
        temas = _curriculum(1)
        tema = temas[0] if temas else "cultura rioplatense"
    material = _material(tema, usar_web)
    # 1) El panel arma los APUNTES (hechos/rules concretos).
    apunte = _eg._llm(
        "Sos un PANEL de Goldfish que ESTUDIA un tema. Te doy el tema (y material "
        "de la web si hay). Escribi de 3 a 5 cosas UTILES y CONCRETAS sobre el "
        "tema, una por linea empezando con '- ' (datos, nombres, fechas, reglas "
        "practicas, como se usa). Evita frases vacias tipo 'es complejo' o 'es "
        "importante', y NO inventes datos exactos que no sepas (si dudas de un "
        "numero, deci la regla general). Contesta siempre con las lineas '- '.",
        f"TEMA: {tema}\n\n{('MATERIAL (tiene prioridad):\n' + material) if material else ''}",
        max_tokens=600)
    hechos = [ln.strip()[2:].strip() for ln in (apunte or "").splitlines()
              if ln.strip().startswith("- ") and len(ln.strip()) > 8]
    if not hechos or (apunte or "").strip().upper().startswith("NADA"):
        return {"tema": tema, "hechos": [], "incorporados": 0}
    # 2) CRITICO: descarta los apuntes flojos/dudosos (no incorporar humo).
    try:
        crit = _eg._llm(
            "Sos un CRITICO que controla CALIDAD de unos apuntes. Te doy hechos "
            "sobre un tema. Marca los que sean FALSOS, DUDOSOS, GENERICOS/VACIOS "
            "('X es complejo', 'X es importante') o IRRELEVANTES (trivia con el "
            "mismo nombre). Responde SOLO JSON: "
            '{"malos":[1,3,...]} (indices 1-based a DESCARTAR).',
            "\n".join(f"{i+1}. {h}" for i, h in enumerate(hechos)), max_tokens=120)
        m = re.search(r"\{.*\}", crit or "", re.S)
        if m:
            malos = set(int(x) for x in (json.loads(m.group(0)).get("malos") or []))
            hechos = [h for i, h in enumerate(hechos) if (i + 1) not in malos]
    except Exception:  # noqa: BLE001
        pass
    if not hechos:
        return {"tema": tema, "hechos": [], "incorporados": 0}
    # 3) INCORPORAR: apuntes + lecciones (que `pistas` ya usa) + conceptos.
    _guardar_apunte(tema, hechos, fuente=("web" if material else "modelo"))
    inc = 0
    try:
        import mejora as _mej
        n = _mej._agregar_leccion(
            "\n".join(f"- (Universidad: {tema}) {h}" for h in hechos))
        inc += int(n or 0)
    except Exception:  # noqa: BLE001
        pass
    try:
        import abstraer as _abs
        for h in hechos:
            # "X es un/una Y" -> guardo el concepto hijo->padre.
            mm = re.match(r"^(?:el|la|los|las|un|una)?\s*([\wáéíóúñ ]{2,30}?)\s+es\s+(?:un|una|el|la)\s+([\wáéíóúñ ]{2,30})",
                          h.strip(), re.I)
            if mm:
                _abs.guardar_concepto(mm.group(1).strip(), mm.group(2).strip(),
                                      fuente="universidad")
    except Exception:  # noqa: BLE001
        pass
    # 4) Anoto el tema estudiado y la hora (para el estudio periodico).
    d = _leer_estado()
    temas = d.get("temas") or []
    if tema not in temas:
        temas.append(tema)
    d["temas"] = temas[-50:]
    d["ultimo_estudio"] = time.time()
    _guardar_estado(d)
    return {"tema": tema, "hechos": hechos, "incorporados": inc or len(hechos)}


def estudiar_si_toca(cada_seg=1200):
    """Si la universidad esta ACTIVA y paso el tiempo, estudia un tema nuevo.

    Pensado para el vigilante (corre cada pocos minutos): asi, con la universidad
    activa, los goldfish siguen aprendiendo solos de a poco (no de golpe).
    """
    if not activa():
        return None
    d = _leer_estado()
    if time.time() - float(d.get("ultimo_estudio", 0)) < cada_seg:
        return None
    return estudiar()


def que_sabe(tema=None):
    """Lo que los goldfish APRENDIERON (todo, o sobre un tema)."""
    ap = _apuntes()
    if tema:
        tl = tema.lower()
        ap = [a for a in ap if tl in (a.get("tema", "").lower())]
    return ap


def resumen(canal="texto"):
    """Texto de lo que la universidad sabe (para mostrar)."""
    ap = _apuntes()
    est = _leer_estado()
    if not ap:
        return "La universidad todavia no estudio nada, che."
    temas = sorted({a["tema"] for a in ap})
    if canal == "voz":
        return ("Estudiamos " + str(len(ap)) + " temas: " + ", ".join(temas[:6])
                + (" y mas." if len(temas) > 6 else "."))
    out = f"\U0001F393 *Universidad de los Goldfish* ({len(ap)} apuntes, "
    out += ("activa" if est.get("activa") else "pausada") + ")\n\n"
    for a in ap[-6:]:
        out += f"*{a['tema']}*\n" + "\n".join(f"- {h}" for h in a["hechos"]) + "\n\n"
    return out.rstrip()
