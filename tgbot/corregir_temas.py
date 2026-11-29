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
    # OJO: esta regla general ("the thrill is" -> "thrill is gone") rompia el
    # caso CORRECTO "the thrill is gone" y lo dejaba "thrill is gone gone"
    # (medido). Solo se aplica cuando NO viene ya el "gone" detras.
    ("the thrill is fine", "thrill is gone"),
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


def corregir_tema(consulta, usar_ia=True):
    """Devuelve la consulta corregida. Si no reconoce nada, la deja igual."""
    if not consulta:
        return consulta
    orig = consulta.strip()
    # 0) PALABRA BASURA PEGADA ADELANTE (fallo real 28/11): el oido transcribio
    #    "poneme de thrill is gone de bb king" como
    #    "free li poneme de thrill is gone de bb king". Ese "free li" hacia que
    #    la busqueda no encontrara nada. Se saca lo que este antes del gatillo
    #    ("poneme", "poné", ...) cuando el gatillo esta EN EL MEDIO.
    limpio = _limpiar_prefijo(orig)
    # SACAR LA MULETILLA DEL PEDIDO: "poneme de thrill is gone" busca con
    # "poneme de" adelante y YouTube no encuentra el tema. La orden no es parte
    # del titulo. Se quita el verbo y el "de/del" que le sigue.
    limpio = _sacar_muletilla(limpio)
    t = _sin_acentos(limpio)
    # 1) reemplazos del diccionario (los mas largos primero, para no pisarse)
    # Aplico TODOS los reemplazos (no corto en el primero): una frase puede
    # tener dos errores ("free is gone de bb cream" -> "thrill is gone de bb king").
    salida = limpio
    hubo = limpio != orig
    for mal, bien in sorted(_TEMAS, key=lambda x: -len(x[0])):
        if mal in _sin_acentos(salida):
            salida = _reconstruir(salida, mal, bien)
            hubo = True
    if hubo:
        # Red de seguridad: las reglas encadenadas pueden duplicar el "gone"
        # ("thrill is gone gone"). Se colapsa SIEMPRE.
        salida = re.sub(r"\bgone\s+gone\b", "gone", salida, flags=re.I)
        return salida
    # EL DICCIONARIO NO LO RECONOCIO -> que la IA busque en la WEB el titulo
    # real (pedido de Leandro). Si tampoco puede, se deja como vino.
    _ia = corregir_con_ia(orig) if usar_ia else ""
    return _ia or orig


_VERBOS_MUSICA = ("poneme", "poné", "pone ", "pon ", "reproducí", "reproduce",
                  "reproducime", "reproducímelo", "tocá", "toca ", "tocame",
                  "quiero escuchar", "hacé sonar", "haceme escuchar",
                  "poneme.", "dejame escuchar")


def _sacar_muletilla(t):
    """Saca "poneme de", "poneme", "tocá el tema" del principio.

    "poneme de thrill is gone de bb king" -> "thrill is gone de bb king".
    Si al sacarlo el texto queda muy corto, se deja como estaba.
    """
    tl = _sin_acentos(t).strip()
    # OJO (fallo medido): "poneme un blues" salia como "me un blues" porque
    # "pone " (mas corto) matcheaba antes que "poneme". Se prueba del MAS LARGO
    # al mas corto y se exige que termine en palabra completa.
    for v in sorted(_VERBOS_MUSICA, key=len, reverse=True):
        vv = v.strip()
        if not tl.startswith(vv):
            continue
        if len(tl) > len(vv) and tl[len(vv)] not in " ,.:;":
            continue        # "poneme" no puede cortar "ponemes..."
        resto = t.strip()[len(vv):].lstrip()
        # se come el conector que sigue ("de", "el", "la", "un", ":")
        for pre in ("de el ", "del ", "de la ", "de ", "el ", "la ", "un ",
                    "una ", "eso ", "esto ", ": "):
            if _sin_acentos(resto).startswith(pre):
                resto = resto[len(pre):]
                break
        resto = resto.strip(" ,.:;-")
        if len(resto) >= 6:
            return resto
    return t


def corregir_con_ia(consulta):
    """LA IA BUSCA EN LA WEB el nombre real del tema. Devuelve "" si no puede.

    Pedido de Leandro: *"es the thrill is gone, tiene que tener acceso web para
    darse cuenta"*. El diccionario solo cubre las confusiones que YA vimos: ante
    una nueva ("free li", "mesril isgan") no reconoce nada. Aca se le pide a la
    IA que busque en internet y devuelva el titulo real.

    Se usa SOLO como respaldo (si el diccionario no corrigio nada), para no
    gastar un pedido en cada tema.
    """
    try:
        import cerebro as _cb
    except Exception:  # noqa: BLE001
        return ""
    base = (consulta or "").strip()
    if len(base) < 4:
        return ""
    try:
        # 1) WEB: buscar la frase tal como la entendio el oido.
        r = _cb.buscar_web(base + " cancion")
        if not r or "No encontre" in r:
            r = _cb.buscar_web(base)
        if not r or "No encontre" in r:
            return ""
        # 2) El modelo elige el TITULO real entre lo que trajo la web.
        import egm as _eg
        titulo = _eg._llm(
            "El usuario pidio una cancion, pero el reconocimiento de voz la "
            "transcribio mal. Te doy lo que DIJO y lo que trajo internet. "
            "Responde SOLO el titulo real (artista incluido si aparece), sin "
            "explicar, sin comillas. Si no estas seguro, responde NADA.",
            f"LO QUE DIJO: {base}\n\nLO QUE TRAJO INTERNET:\n{r[:1200]}",
            max_tokens=60)
        titulo = " ".join((titulo or "").split()).strip(' ."\'')
        if not titulo or titulo.upper() == "NADA" or len(titulo) > 90:
            return ""
        print("  [corregir-ia] %r -> %r" % (base, titulo))
        return titulo
    except Exception as _exc:  # noqa: BLE001
        print("  [corregir-ia] fallo: %r" % (_exc,))
        return ""


def _limpiar_prefijo(t):
    """Saca la basura que el oido pega ANTES del verbo del pedido.

    "free li poneme de thrill is gone" -> "poneme de thrill is gone".
    Solo actua si el verbo NO esta al principio (si esta al principio no hay
    nada que limpiar) y queda un pedido con contenido.
    """
    tl = _sin_acentos(t)
    for v in _VERBOS_MUSICA:
        i = tl.find(v)
        if i > 0:                      # el verbo esta corrido -> hay basura antes
            resto = t[i:].strip()
            if len(resto) > 8:
                print("  [corregir] saco la basura del oido: %r" % (t[:i].strip(),))
                return resto
    return t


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
