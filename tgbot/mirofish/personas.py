"""Personas tipo OASIS: perfiles con personalidad, sesgo, interes y memoria.

Las personas NO salen de listas fijas: los roles y sesgos se derivan del
material en el momento (`espontaneas.arquetipos`) y los nombres se generan por
silabas. Dos corridas del mismo tema dan gente distinta.
"""
import random
import re
import time
import unicodedata

from . import espontaneas, llm


def _slug(nombre, plataforma):
    plano = unicodedata.normalize("NFKD", nombre or "agente")
    plano = plano.encode("ascii", "ignore").decode().lower()
    plano = re.sub(r"[^a-z0-9]+", "_", plano).strip("_")
    if plataforma == "reddit":
        return "u/" + plano.replace("_", "")[:14] or "u/anon"
    return "@" + plano.replace("_", "")[:14] or "@anon"


def _perfil(plataforma, nombre, bio, intereses):
    return {
        "usuario": _slug(nombre, plataforma),
        "bio": bio,
        "intereses": intereses,
        "estilo": ("mensajes cortos, hashtags, ironia" if plataforma == "twitter"
                   else "posts con titulo y cuerpo, tono de foro, respuestas largas"),
    }


def _completar(persona, rng, tema, plataformas):
    """Rellena lo que falte con valores generados en el momento (sin catalogos)."""
    persona.setdefault("edad", rng.randint(18, 74))
    persona.setdefault("genero", rng.choice(("mujer", "varon", "otro")))
    persona.setdefault("pais", "Argentina")
    persona.setdefault("ciudad", espontaneas.lugar(rng))
    if not persona.get("profesion"):
        persona["profesion"] = espontaneas._arquetipos_del_material(
            [], tema, 1)[0]["rol"]
    if not persona.get("sesgo"):
        persona["sesgo"] = rng.choice(espontaneas._SESGOS_GLUE) + " " + (
            tema or "el tema")
    persona.setdefault("bio", "%s. %s." % (persona["profesion"], persona["sesgo"]))
    persona.setdefault("persona", persona["bio"])
    if not isinstance(persona.get("intereses"), list):
        persona["intereses"] = [str(persona.get("intereses") or tema)]
    persona.setdefault("postura", "")
    try:
        persona["sentimiento_base"] = max(-1.0, min(1.0, float(
            persona.get("sentimiento_base") if persona.get("sentimiento_base")
            is not None else rng.uniform(-0.6, 0.6))))
    except (TypeError, ValueError):
        persona["sentimiento_base"] = round(rng.uniform(-0.6, 0.6), 2)
    persona["actividad"] = max(0.15, min(1.0, float(
        persona.get("actividad") or rng.uniform(0.18, 0.85))))
    persona["influencia"] = max(0.05, min(1.0, float(
        persona.get("influencia") or min(0.95, rng.paretovariate(3.2) / 22))))
    persona.setdefault("comunidad", persona["ciudad"])
    persona.setdefault("es_referente", False)
    persona.setdefault("plataforma_preferida", rng.choice(plataformas))
    persona["perfiles"] = {pl: _perfil(pl, persona["nombre"], persona["bio"],
                                       persona["intereses"])
                           for pl in plataformas}
    return persona


def _persona_procedural(tema, rng, plataformas, usados, arquetipos, lugares):
    arq = rng.choice(arquetipos)
    nombre = "%s %s" % (espontaneas.nombre(rng, usados), espontaneas.apellido(rng))
    sentimiento = max(-1.0, min(1.0, float(arq.get("sentimiento") or 0)
                                + rng.uniform(-0.25, 0.25)))
    intereses = [tema or "actualidad"]
    if arq.get("interes") and arq["interes"] not in intereses:
        intereses.append(arq["interes"])
    persona = {
        "nombre": nombre,
        "edad": rng.randint(18, 74),
        "genero": rng.choice(("mujer", "varon", "otro")),
        "pais": "Argentina",
        "ciudad": rng.choice(lugares) if lugares else espontaneas.lugar(rng),
        "profesion": arq.get("rol") or "gente del barrio",
        "mbti": espontaneas.nombre(rng)[:4].upper(),
        "bio": "%s. %s." % (arq.get("rol"), arq.get("sesgo")),
        "persona": "%s. %s. Habla %s." % (arq.get("rol"), arq.get("sesgo"),
                                          arq.get("habla") or "de forma simple"),
        "sesgo": arq.get("sesgo") or "",
        "intereses": intereses,
        "actividad": round(rng.uniform(0.18, 0.85), 2),
        "influencia": round(min(0.95, rng.paretovariate(3.2) / 22), 2),
        "postura": "",
        "sentimiento_base": round(sentimiento, 2),
        "comunidad": rng.choice(lugares) if lugares else espontaneas.lugar(rng),
        "plataforma_preferida": rng.choices(
            plataformas, weights=[3 if p == "twitter" else 2
                                  for p in plataformas])[0],
        "es_referente": False,
    }
    persona["perfiles"] = {pl: _perfil(pl, nombre, persona["bio"], intereses)
                           for pl in plataformas}
    return persona


def generar(tema, contexto, n=6, plataformas=("twitter", "reddit")):
    """Personas con el LLM (modo chico). Si falla, cae al generador espontaneo."""
    dato = llm.objeto(
        "Sos el generador de PERSONAS de MiroFish. Inventa %d personas DIFERENTES "
        "que opinarian sobre el tema, con roles, edades y sesgos variados (no "
        "repitas perfiles). Devolve JSON: "
        '{"personas":[{"nombre":"...","edad":30,"genero":"...","pais":"...",'
        '"ciudad":"...","profesion":"...","mbti":"...","bio":"1 linea",'
        '"persona":"2 lineas de personalidad y forma de hablar",'
        '"sesgo":"...","intereses":["..."],"actividad":0.6,"influencia":0.4,'
        '"sentimiento_base":0.0,"postura":"que opina al empezar"}]}' % n,
        "TEMA: %s\nLO QUE SE SABE:\n%s" % (tema, (contexto or "")[:1500]), 1600, {})
    gente = (dato or {}).get("personas") if isinstance(dato, dict) else None
    if not isinstance(gente, list) or len(gente) < max(2, n // 2):
        return generar_masivo(tema, contexto, n, plataformas, referentes=0)
    rng = random.Random()
    limpias = []
    for item in gente:
        if not isinstance(item, dict) or not item.get("nombre"):
            continue
        limpias.append(_completar(item, rng, tema, plataformas))
    return limpias[:n]


def generar_masivo(tema, contexto, n=1000, plataformas=("twitter", "reddit"),
                   referentes=6, semilla=None, entidades=None):
    """Miles de personas: arquetipos del material + nombres generados al vuelo.

    El costo del LLM no crece con n: se piden los arquetipos (1 llamada) y unos
    pocos referentes; el resto se inventa con morfologia + muestreo.
    """
    rng = random.Random(semilla if semilla is not None else
                        (int(time.time() * 1000) ^ hash(tema or "tema")))
    arqs = espontaneas.arquetipos(tema, contexto, 10, entidades)
    lugares = [str(e.get("nombre")) for e in (entidades or [])
               if any(p in str(e.get("tipo") or "").lower()
                      for p in ("lugar", "ciudad", "zona", "region"))]
    gente, usados = [], set()
    if referentes > 0:
        for persona in generar(tema, contexto, min(referentes, n), plataformas):
            if persona["nombre"] in usados:
                continue
            usados.add(persona["nombre"])
            persona["es_referente"] = True
            gente.append(persona)
    while len(gente) < n:
        gente.append(_persona_procedural(tema, rng, plataformas, usados, arqs,
                                         lugares))
    return gente


def _acervo():
    try:
        import acervo_compartido
        return acervo_compartido.bloque()
    except Exception:  # noqa: BLE001
        return ""


def _cuerpo_prompt(pregunta, memoria, contexto):
    """Arma el contexto del agente: acervo + datos del grafo + memoria."""
    cuerpo = []
    acervo = _acervo()
    if acervo:
        cuerpo.append("LO QUE VERA YA APRENDIO (acervo compartido):\n" + acervo[:900])
    try:
        import universidad
        pistas = universidad.pistas(pregunta)
        if pistas:
            cuerpo.append(pistas[:1200])
    except Exception:  # noqa: BLE001
        pass
    if contexto:
        cuerpo.append("DATOS QUE CONOCES:\n" + contexto[:1200])
    if memoria:
        cuerpo.append("LO QUE YA DIJISTE:\n" + "\n".join(memoria[-6:]))
    cuerpo.append("PREGUNTA: %s" % pregunta)
    return "\n\n".join(cuerpo)


def responder(persona, plataforma, pregunta, memoria, contexto):
    perfil = (persona.get("perfiles") or {}).get(plataforma) or {}
    sistema = (
        "Sos %s (%s), %s anos, %s. Tu forma de ser: %s. Tu sesgo: %s. "
        "Estas dentro de una simulacion social de MiroFish sobre: %s. "
        "Contestas en primera persona, en 3 o 4 lineas, con tu estilo de %s."
        % (persona.get("nombre"), perfil.get("usuario", ""), persona.get("edad"),
           persona.get("profesion"), persona.get("persona"), persona.get("sesgo"),
           persona.get("tema") or "el tema", plataforma))
    return llm.texto(sistema, _cuerpo_prompt(pregunta, memoria, contexto), 350)
