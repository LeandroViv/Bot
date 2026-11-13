"""PENSADORES: goldfish con ESCUELAS de pensamiento REALES que DEBATEN.

Idea del usuario: "que haya critica segun pensadores posta, que debata un goldfish
keynesiano con uno monetarista o las variantes que sea".

Cada pensador es un goldfish fijo con una escuela real (Keynes, Friedman, Hayek,
Marx, North, Kahneman...). Se los convoca segun el tema, DEBATEN entre si
(reutilizando `egm.dialogar`, que ya hace criticas + rectificaciones) y sacan un
CONSENSO. Sirve para politica, economia, sociedad, historia, etc.
"""
import re

# Escuelas: nombre -> (titulo, persona/ideas clave).
ESCUELAS = {
    "keynesiano": ("Keynesiano", "Keynes: el Estado debe intervenir con gasto "
                   "publico para sostener la demanda; en crisis hay que gastar."),
    "monetarista": ("Monetarista (Friedman)", "Friedman: la inflacion es SIEMPRE "
                    "un fenomeno monetario; controlar la oferta de dinero y no "
                    "intervenir de mas."),
    "austriaco": ("Austriaco (Hayek)", "Hayek: el mercado libre asigna mejor; el "
                  "ciclo lo causa el credito barato; el Estado estorba."),
    "marxista": ("Marxista", "Marx: la economia se explica por la lucha de clases "
                 "y la plusvalia; las crisis son del propio capitalismo."),
    "institucionalista": ("Institucionalista (North)", "North: las INSTITUCIONES "
                          "(reglas, derechos de propiedad) determinan el desarrollo."),
    "conductual": ("Conductual (Kahneman)", "Kahneman: la gente decide con SESGOS, "
                   "no es racional; la economia debe considerar la psicologia."),
    "desarrollo": ("Estructuralista (Prebisch)", "Prebisch: la periferia vende "
                   "materias primas y compra manufactura; hace falta industrializar."),
}

# Gatillos por tema -> escuelas relevantes.
_TEMAS = {
    ("inflacion", "inflación", "precios", "monetari", "plata", "dinero", "banco",
     "tasa", "interes", "interés"): ["keynesiano", "monetarista", "austriaco"],
    ("desigualdad", "pobreza", "clase", "trabajador", "salario", "distribucion",
     "distribución"): ["marxista", "keynesiano", "institucionalista"],
    ("crecimiento", "desarrollo", "inversion", "inversión", "industria",
     "productividad"): ["institucionalista", "desarrollo", "austriaco"],
    ("crisis", "recesion", "recesión", "desempleo", "ajuste", "deuda"): ["keynesiano",
     "austriaco", "monetarista"],
    ("regulacion", "regulación", "estado", "impuesto", "subsidio", "libre mercado"):
    ["austriaco", "keynesiano", "institucionalista"],
    ("decision", "decisión", "conducta", "consumidor", "ahorro"): ["conductual",
     "keynesiano", "monetarista"],
}


def parece_debate(texto):
    t = (texto or "").lower()
    return any(g in t for g in (
        "debate", "debatir", "que debatan", "keynesiano", "monetarista",
        "austriaco", "hayek", "friedman", "keynes", "marxista", "marx",
        "institucionalista", "conductual", "kahneman", "pensadores",
        "escuela de pensamiento", "economistas", "que opinen los economistas",
    ))


def _tema_de(texto):
    t = (texto or "").strip()
    for g in ("debate sobre", "debatan sobre", "debate de", "debatan",
              "que debatan", "debate", "pensadores sobre", "sobre"):
        i = t.lower().find(g)
        if i >= 0:
            resto = t[i + len(g):].strip(" ,.:;")
            if len(resto) > 4:
                return resto
    return t.strip(" ,.:;")


def _escuelas_para(tema):
    t = (tema or "").lower()
    for claves, esc in _TEMAS.items():
        if any(k in t for k in claves):
            return esc
    return ["keynesiano", "monetarista", "austriaco"]


def panel(tema=None, escuelas=None):
    """Los pensadores (nombre, persona) que debaten ese tema."""
    esc = escuelas or _escuelas_para(tema)
    return [ESCUELAS[e] for e in esc if e in ESCUELAS] or \
           [ESCUELAS["keynesiano"], ESCUELAS["monetarista"]]


def debatir(tema, canal="texto"):
    """Los pensadores DEBATEN el tema y sacan consenso.

    Devuelve {"panel":[...], "dialogo":[...], "consenso":{...}}.
    """
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    tema = (tema or "").strip()
    if len(tema) < 4:
        return {"error": "decime el tema del debate (ej: la inflacion)"}
    pan = panel(tema)
    dlg = _eg.dialogar(tema, pan, que="tema de debate")
    cons = _eg.consensuar(tema, dlg, que="tema de debate")
    return {"panel": dlg["panel"], "dialogo": dlg["intervenciones"],
            "consenso": cons, "tema": tema}


def render(res, canal="texto"):
    """Texto del debate + consenso."""
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    txt = _eg.render_dialogo({"panel": res.get("panel", []),
                              "intervenciones": res.get("dialogo", [])}, canal)
    if res.get("consenso"):
        txt += ("\n\n" if canal == "texto" else " ") + \
               _eg.render_consenso(res["consenso"], canal)
    return txt
