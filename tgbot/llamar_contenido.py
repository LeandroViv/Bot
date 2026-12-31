"""Contenido de las llamadas de Vera.

El llamador guardaba como "motivo" el TITULO de la tarea ("Compartir consejos de
cocina practicos y rapidos") y Vera lo leia tal cual, en vez de contar el
contenido. Aca se detecta la consigna y se genera lo que tiene que decir.
"""

VERBOS_CONSIGNA = (
    "compartir", "contar", "hablar", "explicar", "recomendar",
    "dar", "avisar", "conversar", "preguntar", "preparar",
)


def es_consigna(texto):
    """True si el motivo es un TEMA/TITULO (hay que generar el contenido).

    Un motivo YA es contenido si es una oracion (termina en . ! ? ...)
    o es largo. Un titulo corto ("El Prado y el Palacio Real"), un
    infinitivo ("Compartir ...", "Explorar ...") o una frase nominal es
    un TEMA: hay que generar lo que Vera tiene que DECIR.
    """
    t = str(texto or "").strip()
    if not t:
        return False
    palabras = t.split()
    primera = palabras[0].lower().strip(",:;¡¿!\"'()")
    # verbo en infinitivo al inicio (compartir, explorar, hacer, resumir...)
    if len(primera) > 3 and primera.endswith(("ar", "er", "ir")):
        return True
    if primera in VERBOS_CONSIGNA:
        return True
    # titulo/frase nominal corta sin punto final: es un TEMA
    if len(palabras) <= 12 and not t.endswith((".", "!", "?", "…")):
        return True
    return False


def contenido_de(tema, frases=3, responder=None):
    """2 o 3 frases sobre el TEMA, para contar en la llamada.

    `responder` permite inyectar el generador (tests); por defecto usa el
    cerebro de Vera (cerebro_llm), sin api keys nuevas.
    """
    tema = (tema or "").strip()
    if not tema:
        return ""
    generador = responder
    if generador is None:
        try:
            import cerebro_llm as _c
            generador = _c.responder
        except Exception as exc:  # noqa: BLE001
            print("  [llamar] sin cerebro: %r" % (exc,), flush=True)
            return ""
    sistema = ("Sos Vera, la asistente de Leandro (rioplatense, calida y breve). "
               "Contas el dato en %d frases, concreto, sin preambulos, sin comillas "
               "y sin decir que sos una IA." % frases)
    try:
        salida = generador(sistema + "\n\nTEMA: " + tema) or ""
    except Exception as exc:  # noqa: BLE001
        print("  [llamar] no pude generar el contenido: %r" % (exc,), flush=True)
        return ""
    salida = " ".join(str(salida).split()).strip().strip('"')
    if salida:
        print("  [llamar] contenido generado: %r" % (salida[:90],), flush=True)
    return salida
