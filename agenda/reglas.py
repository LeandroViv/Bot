"""REGLAS LÓGICAS Y MATEMÁTICAS: se aplican a CUALQUIER razonamiento.

Por qué: un goldfish o el cerebro pueden razonar bien el contenido y mal la
forma. Estas reglas son el "control de calidad" del razonamiento: se eligen
según el texto y se inyectan en el prompt (cerebro, paneles, universidad).

Dos fuentes:
1. BASE curada (lógica y matemática elementales, siempre disponibles).
2. LO APRENDIDO: piezas del acervo de tipo `logica` / `ley` / `silogismo`.

No usa LLM para elegir: `aplicables()` es instantáneo.
"""
import os
import re
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))

# (id, area, regla, cuando se aplica)
BASE = [
    ("mp", "logica", "Modus ponens: si A implica B y A es verdadero, B es verdadero.",
     ("si ", "entonces", "implica", "por lo tanto", "conclu")),
    ("mt", "logica", "Modus tollens: si A implica B y B es falso, A es falso.",
     ("si ", "entonces", "no ", "falso", "niega")),
    ("trans", "logica", "Transitividad: si A→B y B→C, entonces A→C.",
     ("entonces", "implica", "lleva a", "consecuencia")),
    ("contra", "logica", "Contradicción: dos afirmaciones incompatibles no pueden ser "
     "ambas verdaderas; hay que elegir o matizar.", ("siempre", "nunca", "todos", "ninguno")),
    ("cuant", "logica", "Cuidado con los cuantificadores: 'todos' se refuta con UN caso; "
     "'alguno' no autoriza generalizar.", ("todos", "ninguno", "algunos", "siempre", "nunca")),
    ("corr", "logica", "Correlación no es causalidad: que dos cosas pasen juntas no "
     "prueba que una cause la otra.", ("porque", "causa", "provoca", "gracias a", "debido")),
    ("muestra", "logica", "Muestra: una experiencia personal no alcanza para una regla "
     "general; hace falta tamaño y variedad.", ("siempre", "nunca", "me paso", "a mi")),
    ("autoridad", "logica", "Apelación a autoridad: que lo diga alguien famoso no lo "
     "hace verdadero; pide el dato.", ("dijo", "experto", "estudio", "cientifico")),
    ("falsa_dic", "logica", "Falsa dicotomía: casi nunca hay solo dos opciones; buscá "
     "una tercera.", ("o ", "sino", "opciones", "elegir")),
    ("popper", "logica", "Popper: una regla vale mientras no aparezca un caso que la "
     "contradiga; si aparece, se REFORMULA (no se defiende).", ("regla", "siempre", "nunca", "ley")),
    ("unidad", "matematica", "Unidades: no se suman magnitudes distintas (pesos con "
     "minutos). Convertí antes de operar.", ("km", "minutos", "pesos", "horas", "metros", "euros")),
    ("orden", "matematica", "Orden de operaciones: paréntesis, potencias, multiplicación, "
     "suma.", ("calcular", "cuenta", "resultado", "porcentaje")),
    ("porc", "matematica", "Porcentajes: el porcentaje es sobre una BASE; aclarar la base "
     "evita el 80% de los errores.", ("por ciento", "%", "porcentaje", "descuento", "aumento")),
    ("prom", "matematica", "Promedio vs mediana: si hay valores extremos, la mediana "
     "describe mejor.", ("promedio", "media", "mediana", "sueldo", "precio")),
    ("prob", "matematica", "Probabilidad: los eventos independientes se multiplican; no "
     "'se suma suerte'.", ("probabilidad", "chance", "suerte", "posible")),
    ("bayes", "matematica", "Bayes: la probabilidad final depende de la tasa base. Un "
     "test positivo no es diagnóstico sin ella.", ("test", "diagnostico", "positivo", "probabilidad")),
    ("esperado", "matematica", "Valor esperado: multiplicá cada resultado por su "
     "probabilidad y sumá. Sirve para decidir con riesgo.", ("conviene", "riesgo", "apuesta", "invertir")),
    ("costo", "matematica", "Costo total = costo directo + tiempo + oportunidad. "
     "Comparar solo el precio engaña.", ("costo", "precio", "barato", "caro", "conviene")),
    ("interes", "matematica", "Interés compuesto: crece exponencial, no lineal. "
     "Estimá con la regla del 72.", ("interes", "inversion", "credito", "prestamo", "ahorro")),
    ("margen", "matematica", "Margen vs markup: sobre el precio es margen; sobre el "
     "costo es markup. No son lo mismo.", ("margen", "ganancia", "markup", "precio")),
    ("limites", "matematica", "Órdenes de magnitud: antes de calcular fino, verificá "
     "que el resultado tenga sentido (no 10 ni 10 millones).", ("calcular", "resultado", "total")),
    ("falsos_pos", "matematica", "Falsos positivos: con poblaciones grandes y eventos "
     "raros, la mayoria de los positivos puede ser falsa.", ("positivo", "test", "raro", "porcentaje")),
]


def _plano(texto):
    t = unicodedata.normalize("NFD", texto or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip().lower()


def _aprendidas():
    """Reglas del acervo (logica/ley/silogismo) como (id, area, texto, cuando)."""
    try:
        import sys
        if AQUI not in sys.path:
            sys.path.insert(0, AQUI)
        import acervo  # type: ignore
    except Exception:  # noqa: BLE001
        return []
    salida = []
    for i, p in enumerate(acervo._leer()):
        if p.get("tipo") not in ("logica", "ley", "silogismo", "abstraccion"):
            continue
        salida.append(("ac%d" % i, "aprendida", p.get("texto") or "", ()))
    return salida


def todas():
    return BASE + _aprendidas()


def aplicables(texto, limite=6):
    """Reglas que vienen al caso para ESTE texto (instantáneo)."""
    plano = " " + _plano(texto) + " "
    elegidas = []
    for rid, area, regla, cuando in todas():
        puntaje = sum(1 for c in (cuando or ()) if c in plano)
        if puntaje:
            elegidas.append((puntaje, rid, area, regla))
    # Las aprendidas siempre entran (son lecciones del proyecto), con 1 punto.
    for rid, area, regla, cuando in todas():
        if area == "aprendida" and not cuando:
            elegidas.append((0, rid, area, regla))
    elegidas.sort(key=lambda x: -x[0])
    return [{"id": r, "area": a, "regla": t} for _, r, a, t in elegidas[:limite]]


def bloque(texto, limite=6):
    """Texto para inyectar en el prompt: 'REGLAS A APLICAR ...'."""
    reglas = aplicables(texto, limite)
    if not reglas:
        return ""
    lineas = ["REGLAS LOGICAS/MATEMATICAS A APLICAR (obligatorio, aunque el tema "
              "no sea de logica ni de matematica):"]
    for r in reglas:
        lineas.append("- [%s] %s" % (r["area"], r["regla"]))
    lineas.append("Si una regla no se puede aplicar, decilo; no la ignores en silencio.")
    return "\n".join(lineas)


def agregar(regla, area="logica"):
    """Guarda una regla aprendida en el acervo (para que se use siempre)."""
    try:
        import sys
        if AQUI not in sys.path:
            sys.path.insert(0, AQUI)
        import acervo  # type: ignore
        return acervo.agregar(area if area in acervo.TIPOS else "logica", regla,
                              fuente="reglas", nivel=2)
    except Exception:  # noqa: BLE001
        return None


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "agregar":
        print(agregar(" ".join(sys.argv[2:])))
    else:
        print(bloque(" ".join(sys.argv[1:]) or "¿conviene invertir con interes compuesto?"))
