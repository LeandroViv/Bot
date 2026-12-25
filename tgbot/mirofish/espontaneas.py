"""Personas y voces que SURGEN EN EL MOMENTO (sin listas fijas).

Antes habia listas de nombres, oficios y sesgos. Ahora:
- los nombres se generan por silabas (morfologia, no un catalogo),
- los roles/sesgos salen de un LLM que lee el material (o, si no hay modelo,
  de las entidades del grafo),
- las frases de los agentes que no piensan tambien se generan por corrida.

Nada de esto queda fijo entre simulaciones: dos corridas del mismo tema dan
personas y voces distintas.
"""
import random
import re

from . import llm

ONSETS = ("b", "c", "d", "f", "g", "j", "l", "m", "n", "p", "r", "s", "t",
          "v", "ch", "ll", "br", "cl", "dr", "fl", "fr", "gr", "pl", "pr",
          "tr")
NUCLEI = ("a", "e", "i", "o", "u", "ia", "ie", "io", "ua", "ue")
CODAS = ("", "", "", "n", "r", "s", "l", "d")
FINALES = ("ez", "os", "as", "in", "an", "etti", "ini", "aga", "ola", "ero",
           "ino", "ada", "on", "ari")

_SESGOS_GLUE = ("mira el tema desde", "desconfia de", "defiende", "celebra",
                "cuestiona", "prioriza")


def _silaba(rng):
    return rng.choice(ONSETS) + rng.choice(NUCLEI) + rng.choice(CODAS)


def nombre(rng, usados=None):
    """Nombre inventado en el momento (2 silabas, a veces 3)."""
    usados = usados if usados is not None else set()
    for _ in range(80):
        partes = [_silaba(rng) for _ in range(rng.choice((2, 2, 2, 3)))]
        candidato = "".join(partes).capitalize()
        if not (4 <= len(candidato) <= 10) or candidato in usados:
            continue
        if any(v * 2 in candidato.lower() for v in "aeiou"):
            continue
        if re.search(r"(.)\1\1", candidato.lower()):
            continue
        if candidato.lower()[-2:] in ("ia", "io", "ua", "ue") and len(candidato) > 7:
            continue
        usados.add(candidato)
        return candidato
    candidato = "".join(_silaba(rng) for _ in range(3)).capitalize() + str(len(usados))
    usados.add(candidato)
    return candidato


def apellido(rng):
    return (_silaba(rng) + rng.choice(FINALES)).capitalize()


def lugar(rng):
    return rng.choice(("Villa", "Barrio", "Paraje", "Zona")) + " " + nombre(rng)


def _frase_corta(texto, tope=220):
    texto = re.sub(r"\s+", " ", (texto or "")).strip()
    return texto[:tope]


def _arquetipos_del_material(entidades, tema, n):
    """Plan B sin LLM: roles derivados de las entidades del grafo."""
    rng = random.Random()
    roles = []
    for entidad in entidades or []:
        nombre_ent = str(entidad.get("nombre") or "").strip()
        tipo = str(entidad.get("tipo") or "").lower()
        if not nombre_ent:
            continue
        if any(p in tipo for p in ("organiz", "empresa", "instituc", "partido")):
            rol = "vocero/a de " + nombre_ent
        elif any(p in tipo for p in ("persona", "actor", "funcionari")):
            rol = "colega de " + nombre_ent
        elif any(p in tipo for p in ("lugar", "ciudad", "zona", "region")):
            rol = "vecino/a de " + nombre_ent
        else:
            rol = "especialista en " + nombre_ent
        roles.append({"rol": rol, "sesgo": rng.choice(_SESGOS_GLUE) + " " + nombre_ent,
                      "sentimiento": round(rng.uniform(-0.7, 0.7), 2),
                      "interes": tema or nombre_ent,
                      "habla": "frases cortas, sin tecnicismos"})
    while len(roles) < n:
        lugar_rng = lugar(rng)
        roles.append({"rol": "vecino/a de " + lugar_rng,
                      "sesgo": rng.choice(_SESGOS_GLUE) + " lo que pasa en " + lugar_rng,
                      "sentimiento": round(rng.uniform(-0.8, 0.8), 2),
                      "interes": tema or "la actualidad",
                      "habla": "habla de lo cotidiano"})
    return roles[:n]


def arquetipos(tema, contexto, n=10, entidades=None):
    """Roles y sesgos derivados del material (LLM). Devuelve lista de dicts."""
    dato = llm.objeto(
        "Sos el generador de ARQUETIPOS de MiroFish. Del material deduci %d "
        "perfiles DISTINTOS de gente que opinaria sobre el tema (no son personas "
        "con nombre: son roles). Cada uno con un sesgo propio y un sentimiento "
        "de -1 (muy en contra) a 1 (muy a favor). Devolve JSON: "
        '{"arquetipos":[{"rol":"...","sesgo":"...","sentimiento":0.0,'
        '"interes":"...","habla":"como habla, en 1 linea"}]}' % n,
        "TEMA: %s\nMATERIAL:\n%s" % (tema, (contexto or "")[:1600]), 1400, {})
    lista = dato.get("arquetipos") if isinstance(dato, dict) else None
    if not isinstance(lista, list) or len(lista) < 3:
        return _arquetipos_del_material(entidades, tema, n)
    limpios = []
    for item in lista:
        if not isinstance(item, dict) or not item.get("rol"):
            continue
        try:
            sentimiento = max(-1.0, min(1.0, float(item.get("sentimiento") or 0)))
        except (TypeError, ValueError):
            sentimiento = 0.0
        limpios.append({
            "rol": str(item.get("rol"))[:120],
            "sesgo": str(item.get("sesgo") or "")[:160],
            "sentimiento": round(sentimiento, 2),
            "interes": str(item.get("interes") or tema)[:120],
            "habla": str(item.get("habla") or "")[:160],
        })
    return limpios[:n] if len(limpios) >= 3 else _arquetipos_del_material(
        entidades, tema, n)


def _frases_del_material(material, tema):
    """Plan B: usa oraciones del propio material, marcadas por postura."""
    oraciones = [s.strip() for s in re.split(r"(?<=[.!?])\s+", material or "")
                 if 40 <= len(s.strip()) <= 220]
    if not oraciones:
        oraciones = ["Sobre %s todavia no hay datos suficientes." % (tema or "el tema")]
    banco = {"pro": [], "contra": [], "neutro": []}
    marcas = {"pro": ("A favor: ", "Coincido: "),
              "contra": ("En contra: ", "No me cierra: "),
              "neutro": ("Duda: ", "Dicen que ")}
    for i, oracion in enumerate(oraciones[:12]):
        clave = ("pro", "contra", "neutro")[i % 3]
        banco[clave].append(marcas[clave][i % 2] + oracion)
    for clave in banco:
        if not banco[clave]:
            banco[clave].append(_frase_corta("%s %s" % (
                {"pro": "Puede servir:", "contra": "No me convence:",
                 "neutro": "Habria que ver:"}[clave], tema or "el tema")))
    return banco


def frases(tema, material="", n=4):
    """Mensajes cortos para los agentes que no piensan (se generan por corrida)."""
    dato = llm.objeto(
        "Sos el generador de VOCES de MiroFish. Escribi %d mensajes cortos "
        "distintos por postura (a favor, en contra y neutros) sobre el tema, en "
        "espaniol rioplatense, como los escribiria gente comun en redes. Sin "
        "comillas ni numeracion. Devolve JSON: "
        '{"pro":["..."],"contra":["..."],"neutro":["..."]}' % n,
        "TEMA: %s\nMATERIAL:\n%s" % (tema, (material or "")[:1600]), 1200, {})
    banco = {}
    for clave in ("pro", "contra", "neutro"):
        lista = dato.get(clave) if isinstance(dato, dict) else None
        banco[clave] = [_frase_corta(x) for x in (lista or [])
                        if isinstance(x, str) and len(x) > 12][:n]
    if any(len(banco[c]) < 2 for c in banco):
        respaldo = _frases_del_material(material, tema)
        for clave in banco:
            if len(banco[clave]) < 2:
                banco[clave] = (banco[clave] + respaldo[clave])[:n]
    return banco
