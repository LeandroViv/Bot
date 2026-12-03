"""PANELES DE GOLDFISH CON ARBOL: A PEDIDO y con WEB OBLIGATORIA.

Pedido de Leandro (28/11): *"Listo los paneles de goldfish espontaneos con arbol
mantenerlos pero a pedido con acceso web si o si"*.

Como quedan las cosas:
  - A PEDIDO: solo se arman cuando el usuario lo pide ("hacele un panel",
    "que los goldfish piensen esto", "arbol de decisiones sobre X"). Antes
    `_espontaneo_antes()` los lanzaba solos en cada pedido "que ameritaba pensar"
    y competian con el agente por el mismo cerebro (NVIDIA en 429) -> 20-60 s
    de espera y respuestas peores.
  - CON WEB SI O SI: antes de pensar, se busca material real en internet y se
    les pasa a los goldfish. Si la busqueda no trae nada, se les dice que NO
    inventen (mejor una respuesta corta y honesta que un plan de fantasia).

El arbol (`arbol_pensamiento.pensar`) y los paneles (`swarm`) siguen intactos:
esto solo cambia CUANDO se disparan y que material reciben.
"""

import os
import sys


def _tb():
    """La carpeta tgbot (donde viven los modulos), sin depender del cwd."""
    return os.path.dirname(os.path.abspath(__file__))


def parece_pedido_paneles(texto):
    """True si el usuario PIDE un panel / arbol explicitamente.

    Se exige un pedido explicito: un sustantivo (panel, goldfish, arbol,
    junta, comite) o un verbo de convocatoria ("convocá", "reuni", "que
    piensen"). NO alcanza con "esto amerita pensar": eso era el disparo
    automatico que se saco.
    """
    t = (texto or "").strip().lower()
    if len(t) < 8:
        return False
    import re as _re
    import unicodedata as _ud

    def sinac(s):
        return "".join(c for c in _ud.normalize("NFD", s)
                       if _ud.category(c) != "Mn")
    tn = sinac(t)
    # Sustantivos del mecanismo.
    if _re.search(r"\b(paneles?|goldfish|arbol de decisiones|arbol|"
                  r"junta de goldfish|comite|mesa de expertos|equipo de goldfish)\b",
                  tn):
        # Pero "arbol" solo no: "arbol" de una calle no es un panel.
        if "arbol de decisiones" in tn or "arbol" not in tn:
            return True
        if any(k in tn for k in ("decision", "pensar", "pensemos", "opciones")):
            return True
    # Verbos de convocatoria.
    return any(k in tn for k in (
        "convoca", "convoca a", "convocalos", "reuni a", "reunilos",
        "que piensen", "que lo piensen", "que debatan", "que debatan esto",
        "hacele un panel", "haceme un panel", "armame un panel",
        "armale un panel", "que opinen los goldfish",
    ))


def _web(tema, maximo=1400):
    """Material REAL de internet. "" si no se pudo (no se inventa)."""
    try:
        sys.path.insert(0, _tb())
        import cerebro as _cb
        r = _cb.buscar_web(tema)
        if r and "No encontre" not in r and "No tengo buscador" not in r:
            return r[:maximo]
    except Exception as exc:  # noqa: BLE001
        print("  [paneles] web fallo: %r" % (exc,))
    return ""


def armar(tema, n_ramas=3, n_equipo=3):
    """Arma el panel + arbol CON MATERIAL DE LA WEB. Devuelve texto para el chat.

    Devuelve "" si no se pudo armar (el que llama sigue con la cascada).
    """
    tema = (tema or "").strip()
    if not tema:
        return ""
    print("  [paneles] a pedido: %r" % (tema[:70],))
    material = _web(tema)
    print("  [paneles] web: %s" % ("si (%d chars)" % len(material)
                                   if material else "NO (se avisa)"))
    return pensar_con_material(tema, material, n_ramas, n_equipo)


def pensar_con_material(tema, material, n_ramas=3, n_equipo=3):
    """Corre el arbol de goldfish pasandole el material de la web."""
    try:
        sys.path.insert(0, _tb())
        import arbol_pensamiento as _arb
    except Exception as exc:  # noqa: BLE001
        print("  [paneles] no pude importar el arbol: %r" % (exc,))
        return ""
    # El arbol recibe el asunto CON el material pegado: asi cada goldfish piensa
    # sobre datos reales y no sobre lo que se imagina.
    if material:
        asunto = (tema + "\n\n=== MATERIAL REAL DE LA WEB (usalo, no inventes) "
                  "===\n" + material)
    else:
        asunto = (tema + "\n\n=== SIN MATERIAL DE LA WEB: si no sabes un dato, "
                  "decilo; NO inventes numeros ni nombres ===")
    try:
        r = _arb.pensar(asunto, n_ramas=n_ramas, n_equipo=n_equipo)
    except Exception as exc:  # noqa: BLE001
        print("  [paneles] el arbol fallo: %r" % (exc,))
        return ""
    if not r or not r.get("mejor"):
        return ""
    try:
        _arb.guardar(tema, r)
    except Exception:  # noqa: BLE001
        pass
    texto = _arb.render(r)
    if not material:
        texto += ("\n\n(Ojo: no encontre material fresco en la web; esto es "
                  "razonamiento, no datos verificados.)")
    return texto
