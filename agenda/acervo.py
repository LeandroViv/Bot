"""ACERVO: lo que Vera va descubriendo (leyes, lógica, silogismos, abstracciones).

Por qué existe: los paneles de goldfish y el agente vuelven a razonar de cero
cada vez. El acervo guarda lo ya conquistado y lo inyecta en cada pedido, con
CUPO POR TIPO para no inflar el prompt.

Se COMPLEJIZA: un silogismo se arma con dos premisas; una abstracción de nivel
N sale de dos de nivel N-1; una lección corrige una regla. Nada se borra: se
agrega con nivel y origen, y se deduplica por texto normalizado.

Archivo: agenda/acervo.jsonl (una línea por pieza). Sin LLM para leer/escribir:
`bloque()` es instantáneo. Para crear piezas nuevas está `complejizar()`, que sí
usa el cerebro (opcional).
"""
import json
import os
import re
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(AQUI, "acervo.jsonl")

# Cuántas piezas de cada tipo entran en el bloque que se inyecta en el prompt.
CUPO = {
    "ley": 8, "logica": 6, "silogismo": 5, "abstraccion": 6,
    "leccion": 8, "popper": 4, "ejemplo": 4, "definicion": 4,
    # lo que produce el enjambre y los paneles/arboles
    "mirofish": 4, "panel": 4, "arbol": 3, "cuantica": 3,
}

TIPOS = tuple(CUPO)


def _plano(texto):
    t = unicodedata.normalize("NFD", texto or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip().lower()


def _leer():
    piezas = []
    try:
        with open(ARCHIVO, encoding="utf-8") as fh:
            for linea in fh:
                linea = linea.strip()
                if linea:
                    try:
                        piezas.append(json.loads(linea))
                    except ValueError:
                        pass
    except OSError:
        pass
    return piezas


def _guardar(piezas):
    tmp = ARCHIVO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for p in piezas:
            fh.write(json.dumps(p, ensure_ascii=False) + "\n")
    os.replace(tmp, ARCHIVO)


def agregar(tipo, texto, fuente="", nivel=1, de=None):
    """Suma una pieza. Devuelve la pieza (o la existente si ya estaba)."""
    tipo = (tipo or "").strip().lower()
    texto = (texto or "").strip()
    if tipo not in TIPOS or len(texto) < 8:
        return None
    piezas = _leer()
    clave = _plano(texto)
    for p in piezas:
        if p.get("clave") == clave:
            return p
    import time
    pieza = {"tipo": tipo, "texto": texto[:1200], "fuente": (fuente or "")[:120],
             "nivel": int(nivel or 1), "de": de or [],
             "cuando": time.strftime("%Y-%m-%dT%H:%M:%S"), "clave": clave}
    piezas.append(pieza)
    _guardar(piezas)
    return pieza


def _ultimas_por_tipo(piezas, tipo, cupo):
    """Las mas nuevas de cada tipo (lo viejo ya esta consolidado)."""
    de_tipo = [p for p in piezas if p.get("tipo") == tipo]
    de_tipo.sort(key=lambda p: (p.get("nivel") or 1, p.get("cuando") or ""), reverse=True)
    return de_tipo[:cupo]


def bloque(cupo=None):
    """Texto listo para el prompt. Instantáneo (sin LLM)."""
    piezas = _leer()
    if not piezas:
        return ""
    cupo = cupo or CUPO
    lineas = ["ACERVO (lo ya conquistado; no lo expliques, usalo):"]
    for tipo in TIPOS:
        elegidas = _ultimas_por_tipo(piezas, tipo, cupo.get(tipo, 0))
        if not elegidas:
            continue
        lineas.append("· %s:" % tipo)
        for p in elegidas:
            nivel = p.get("nivel") or 1
            marca = (" [n%d]" % nivel) if nivel > 1 else ""
            lineas.append("  - %s%s" % (p["texto"], marca))
    return "\n".join(lineas)


def estado():
    """Conteo por tipo y nivel (para /salud y la UI)."""
    piezas = _leer()
    por_tipo = {}
    por_nivel = {}
    for p in piezas:
        por_tipo[p.get("tipo")] = por_tipo.get(p.get("tipo"), 0) + 1
        por_nivel[p.get("nivel") or 1] = por_nivel.get(p.get("nivel") or 1, 0) + 1
    return {"total": len(piezas), "por_tipo": por_tipo, "por_nivel": por_nivel,
            "cupo": CUPO}


def _limpiar(txt):
    txt = re.sub(r"^[\-\*\d\.\)\s]+", "", (txt or "").strip())
    return re.sub(r"\s+", " ", txt).strip()


def cosechar(texto, fuente="panel", tipo="leccion"):
    """Saca piezas de un texto (panel, respuesta, apunte) sin LLM.

    Busca líneas que suenen a regla/ley/lección ("si... entonces", "siempre",
    "nunca", "conviene", "no se puede") y las guarda.
    """
    nuevas = []
    for linea in re.split(r"[\n\.]+", texto or ""):
        limpia = _limpiar(linea)
        if len(limpia) < 20 or len(limpia) > 400:
            continue
        bajo = _plano(limpia)
        if not any(c in bajo for c in ("si ", "entonces", "siempre", "nunca",
                                       "conviene", "no se puede", "hay que",
                                       "regla", "leccion", "aprend")):
            continue
        pieza = agregar(tipo, limpia, fuente)
        if pieza and pieza.get("texto") == limpia:
            nuevas.append(pieza)
    return nuevas


def _cerebro(texto, historial=None):
    try:
        import sys
        raiz = os.path.dirname(AQUI)
        if raiz not in sys.path:
            sys.path.insert(0, raiz)
        from tgbot import cerebro_llm  # type: ignore
        return cerebro_llm.responder(texto, historial=historial)
    except Exception:  # noqa: BLE001
        return ""


def complejizar(veces=1, tipo_salida="abstraccion"):
    """Sube de nivel: combina DOS piezas del mismo nivel en una de nivel+1.

    Es lo que hace que el acervo "se vaya complejizando": nivel 1 = datos,
    nivel 2 = relaciones entre datos, nivel 3 = principios.
    """
    creadas = []
    for _ in range(max(1, int(veces))):
        piezas = _leer()
        if len(piezas) < 2:
            break
        # Se combinan las dos mas nuevas del nivel mas alto disponible.
        nivel_max = max(p.get("nivel") or 1 for p in piezas)
        candidatas = [p for p in piezas if (p.get("nivel") or 1) == nivel_max]
        candidatas.sort(key=lambda p: p.get("cuando") or "", reverse=True)
        if len(candidatas) < 2:
            if nivel_max > 1:
                candidatas = sorted(piezas, key=lambda p: p.get("cuando") or "",
                                    reverse=True)[:2]
            else:
                break
        a, b = candidatas[0], candidatas[1]
        pregunta = (
            "Tenés dos piezas del acervo. Escribí UNA sola frase (máx 30 palabras) "
            "que sea una generalización de nivel superior: qué principio común "
            "las explica o qué regla sale de juntarlas. Sin repetir las frases.\n\n"
            "A (%s): %s\nB (%s): %s" % (a.get("tipo"), a.get("texto"),
                                        b.get("tipo"), b.get("texto")))
        salida = _cerebro(pregunta)
        salida = _limpiar((salida or "").split("\n")[0])
        if len(salida) < 15:
            break
        pieza = agregar(tipo_salida, salida, fuente="complejizar",
                        nivel=nivel_max + 1, de=[a.get("clave"), b.get("clave")])
        if not pieza or pieza.get("texto") != salida:
            break
        creadas.append(pieza)
    return creadas


def silogismo(premisa_1, premisa_2):
    """Arma un silogismo con dos premisas y lo guarda. Devuelve el texto."""
    salida = _cerebro(
        "Armá un silogismo válido en 3 líneas (Premisa mayor / Premisa menor / "
        "Conclusión) con estas dos ideas. No inventes datos nuevos.\n\n"
        "1) %s\n2) %s" % (premisa_1, premisa_2))
    salida = (salida or "").strip()
    if salida:
        agregar("silogismo", salida, fuente="silogismo", nivel=2)
    return salida


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "estado":
        print(json.dumps(estado(), ensure_ascii=False, indent=1))
    elif len(sys.argv) > 1 and sys.argv[1] == "complejizar":
        print(complejizar(int(sys.argv[2]) if len(sys.argv) > 2 else 1))
    elif len(sys.argv) > 2:
        print(agregar(sys.argv[1], " ".join(sys.argv[2:])))
    else:
        print(bloque() or "(acervo vacío)")
