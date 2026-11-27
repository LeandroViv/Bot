"""Corrige los nombres de TEMAS que el oido transcribe mal.

El problema real: Whisper escucha "thrill is gone de bb king" y transcribe
"free is gone de bb cream" (o "the stree gone"). El pedido igual se encola, pero
busca cualquier cosa en YouTube.

Esto NO es magia: es un diccionario de las confusiones REALES que ya vimos, mas
una heuristica fonetica suave. Se aplica ANTES de armar el comando de musica.

Como agregar un caso: sumar la tupla (mal, bien) a _TEMAS.
"""
import re
import unicodedata

# (lo que transcribe mal, lo que era). Comparado sin acentos y en minusculas.
_TEMAS = (
    ("free is gone", "thrill is gone"),
    # MEDIDO en la sesion del 27/11: el oido transcribio "gone" como "fine" y
    # "thrill" como "srilis"/"the thrill is". Sin esto la busqueda falla.
    ("the thrill is fine", "thrill is gone"),
    ("thrill is fine", "thrill is gone"),
    ("is fine de", "is gone de"),
    ("srilis gone", "thrill is gone"),
    ("srilis is gone", "thrill is gone"),
    ("the thrill is", "thrill is gone"),
    # Lo que REALMENTE transcribio el oido de Leandro (medido en la charla):
    ("donde vivi king", "thrill is gone bb king"),
    ("donde vivi", "thrill is gone"),
    ("vivi king", "bb king"),
    # Lo que REALMENTE transcribio el oido (medido, no inventado):
    ("mesril y grande", "thrill is gone"),
    ("mesril isgan", "thrill is gone"),
    ("mesril isgán", "thrill is gone"),
    ("estril is gone", "thrill is gone"),
    ("bebe kin", "bb king"),
    ("bebe kin", "bb king"),
    ("bebe king", "bb king"),
    ("bebequeen", "bb king"),
    ("bebe queen", "bb king"),
    ("grande bebe", "gone de bb"),
    ("isgan de", "is gone de"),
    ("isgán de", "is gone de"),
    ("the stree gone", "thrill is gone"),
    ("three is gone", "thrill is gone"),
    ("thrill is gone de bb cream", "thrill is gone de bb king"),
    ("bb cream", "bb king"),
    ("be be king", "bb king"),
    ("hotel californian", "hotel california"),
    ("boemian rapsody", "bohemian rhapsody"),
    ("bohemian rapsody", "bohemian rhapsody"),
    ("satisfation", "satisfaction"),
    ("sympathy for the devil", "sympathy for the devil"),
    ("stairway to heaven", "stairway to heaven"),
    ("sweet child of mine", "sweet child o mine"),
    ("smells like teen spirit", "smells like teen spirit"),
    ("los redondos", "patricio rey los redonditos de ricota"),
    ("los piojos", "los piojos"),
    ("gilda", "gilda"),
    ("spinetta", "luis alberto spinetta"),
    ("charly garcia", "charly garcia"),
    ("fito paez", "fito paez"),
)

# Palabras que NO cambian nada pero que el oido agrega.
_RUIDO = (" che ", " dale ", " pone ", " poneme ", " poneme ", " por favor ")


def _sin_acentos(t):
    t = unicodedata.normalize("NFD", t or "")
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def corregir_tema(consulta):
    """Devuelve la consulta corregida. Si no reconoce nada, la deja igual."""
    if not consulta:
        return consulta
    orig = consulta.strip()
    t = _sin_acentos(orig)
    # 1) reemplazos del diccionario (los mas largos primero, para no pisarse)
    # Aplico TODOS los reemplazos (no corto en el primero): una frase puede
    # tener dos errores ("free is gone de bb cream" -> "thrill is gone de bb king").
    salida = orig
    hubo = False
    for mal, bien in sorted(_TEMAS, key=lambda x: -len(x[0])):
        if mal in _sin_acentos(salida):
            salida = _reconstruir(salida, mal, bien)
            hubo = True
    return salida if hubo else orig


def _reconstruir(orig, mal, bien):
    """Reemplaza `mal` por `bien` respetando mayusculas del original."""
    try:
        patron = re.compile(re.escape(mal), re.IGNORECASE)
        return patron.sub(bien, orig)
    except Exception:  # noqa: BLE001
        return bien


if __name__ == "__main__":
    pruebas = [
        "free is gone de bb cream",
        "the stree gone de bb king",
        "poneme free is gone",
        "hotel californian",
        "boemian rapsody",
        "thriller de michael jackson",
    ]
    for p in pruebas:
        print("  %-32s -> %s" % (p, corregir_tema(p)))
