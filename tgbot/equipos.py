"""EQUIPOS DE GOLDFISH: arma equipos y SUBDIVISIONES al vuelo (sin hardcodear).

Idea del usuario: "que pueda llamar equipos de goldfish especificos (de codigo o
lo que sea) y el sistema genere en el momento subdivisiones sin hardcodeo, y que
el agente me transmita el consenso al que arribaron".

Como funciona:
- `equipo(tema)`: el MODELO decide que EQUIPO hace falta (ej. "Equipo de Codigo")
  y en que SUBDIVISIONES se divide (backend, frontend, seguridad...), todo segun
  el tema. No hay listas fijas.
- `revisar(tema, objeto)`: cada subdivision mira el objeto (una idea, un codigo,
  un plan...) y luego se juntan y sacan un CONSENSO por subdivision + uno global.
  Todo en BATCH (paralelo) para ahorrar tokens y tiempo.
"""
import re

_LLAMAR = ("llama al equipo", "llamá al equipo", "equipo de goldfish",
           "armá un equipo", "arma un equipo", "que venga el equipo",
           "convocá al equipo", "convocá goldfish", "traeme el equipo",
           "equipo de codigo", "equipo de código", "que revise el equipo",
           "junta un equipo", "equipo de")


def _llm(sistema, user, max_tokens=500):
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    return _eg._llm(sistema, user, max_tokens=max_tokens)


def _llm_batch(consultas, max_tokens=400):
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    return _eg._llm_batch(consultas, max_tokens=max_tokens)


def _json(texto, defecto):
    try:
        m = re.search(r"[\{\[].*[\}\]]", texto or "", re.S)
        if m:
            return __import__("json").loads(m.group(0))
    except Exception:  # noqa: BLE001
        pass
    return defecto


def parece_llamar(texto):
    t = (texto or "").lower()
    return any(g in t for g in _LLAMAR)


def tema_de(texto):
    """Saca el TEMA del pedido ('llama al equipo de X' -> 'X')."""
    t = (texto or "").strip()
    for g in ("equipo de codigo", "equipo de código", "llama al equipo de",
              "llamá al equipo de", "equipo de goldfish de", "equipo de",
              "arma un equipo de", "armá un equipo de", "convocá al equipo de",
              "traeme el equipo de", "junta un equipo de", "que revise el equipo de",
              "llama al equipo", "llamá al equipo", "arma un equipo", "armá un equipo"):
        i = t.lower().find(g)
        if i >= 0:
            resto = t[i + len(g):].strip(" ,.:;")
            if len(resto) > 2:
                return resto[:80]
    return ""


def equipo(tema, n_sub=3):
    """El MODELO arma el EQUIPO y sus SUBDIVISIONES segun el tema (sin hardcodear).

    Devuelve {"nombre": "...", "subdivisiones":[{"nombre","mira"}...]}.
    """
    tema = (tema or "").strip() or "un tema general"
    r = _llm(
        "Sos el ELEPHANT que ARMA un EQUIPO de revisores (Goldfish) para un tema. "
        "Decidi: (1) como se llama el EQUIPO, y (2) en que " + str(n_sub) + " "
        "SUBDIVISIONES se divide (cada una con un foco distinto). Ejemplos: para "
        "'codigo' -> Backend, Frontend, Seguridad; para 'una cafeteria' -> "
        "Operaciones, Finanzas, Marketing. NO uses listas fijas: adecua las "
        "subdivisiones al TEMA. Responde SOLO JSON:\n"
        '{"nombre":"Equipo de ...","subdivisiones":[{"nombre":"...","mira":"..."}]}',
        f"TEMA: {tema}", max_tokens=400)
    d = _json(r, {})
    nombre = str(d.get("nombre") or f"Equipo de {tema}")[:60]
    subs = []
    for s in (d.get("subdivisiones") or [])[:6]:
        nom = str(s.get("nombre", "")).strip()[:40]
        mira = str(s.get("mira", "")).strip()[:200]
        if nom:
            subs.append({"nombre": nom, "mira": mira or "revisa el tema"})
    if not subs:
        subs = [{"nombre": "Revision general", "mira": "mira el tema completo"},
                {"nombre": "Riesgos", "mira": "busca riesgos y huecos"}]
    return {"nombre": nombre, "subdivisiones": subs, "tema": tema}


def material_concreto(texto=None, archivo=None, max_chars=4000):
    """Junta MATERIAL CONCRETO para darle al equipo (no solo el pedido).

    - Si viene un ARCHIVO (ruta), lo lee (codigo, texto...).
    - Si el texto menciona un archivo (/workspace/... o ./x.py), lo lee.
    - Si no, devuelve el texto tal cual (la idea/plan concreta que dio el usuario).
    """
    partes = []
    if archivo:
        try:
            with open(archivo, encoding="utf-8", errors="replace") as f:
                partes.append(f"=== {archivo} ===\n" + f.read()[:max_chars])
        except OSError:
            partes.append(f"(no pude leer {archivo})")
    # busca rutas de archivo en el texto.
    if texto:
        import re as _re
        for m in _re.findall(r"(/workspace/[\w./-]+\.\w+|\./[\w./-]+\.\w+)", texto):
            try:
                with open(m, encoding="utf-8", errors="replace") as f:
                    partes.append(f"=== {m} ===\n" + f.read()[:max_chars])
            except OSError:
                pass
    if not partes:
        partes.append(texto or "(sin material)")
    return "\n\n".join(partes)[:max_chars * 2]


def revisar(tema, objeto):
    """Cada SUBDIVISION revisa el objeto (en BATCH) y sacan CONSENSO por division
    y uno GLOBAL. `objeto` puede ser codigo/texto concreto o una idea.
    Devuelve {"equipo","por_sub","consenso","n"}.
    """
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    eq = equipo(tema)
    subs = eq["subdivisiones"]
    # ¿Es codigo? Si el material tiene pinta de codigo, las subs lo miran como tal.
    _es_codigo = bool(re.search(r"(def |class |import |function |\{\s*\n|;\s*\n)",
                                objeto or ""))
    _tipo = "el CODIGO" if _es_codigo else "el OBJETO"
    # BATCH: todas las subdivisiones revisan EN PARALELO.
    consultas = [(
        "Sos la subdivision '" + s["nombre"] + "' de un equipo de revisores. "
        + s["mira"] + ". Revisá " + _tipo + " y dá tu veredicto en 2-3 lineas: el "
        "problema principal, el riesgo y UNA recomendacion CONCRETA (si es codigo, "
        "nombra archivo/funcion). Se concreto.",
        f"MATERIAL A REVISAR:\n{objeto}") for s in subs]
    respuestas = _llm_batch(consultas, max_tokens=300)
    por_sub = []
    for s, r in zip(subs, respuestas):
        if r:
            por_sub.append({"subdivision": s["nombre"], "veredicto": r.strip()[:500]})
    if not por_sub:
        return {"error": "el equipo no pudo revisar"}
    # CONSENSO: el equipo junto saca el acuerdo final (global) + por sub.
    detalle = "\n".join(f"[{p['subdivision']}] {p['veredicto']}" for p in por_sub)
    cons = _eg._llm(
        "Sos el COORDINADOR del equipo. Te doy el veredicto de cada SUBDIVISION. "
        "Arma el CONSENSO del equipo en JSON: "
        '{"conclusion":"1-2 frases","acuerdos":["..."],"desacuerdos":["..."],'
        '"acciones":["..."],"por_sub":[{"subdivision":"...","resumen":"..."}]}',
        detalle, max_tokens=600)
    c = _json(cons, {})
    # GUARDA como leccion (aprenden del equipo).
    try:
        import mejora as _mej
        lineas = [f"- (Equipo {eq['nombre']}) {x}" for x in (c.get("acuerdos") or [])[:2]]
        if c.get("conclusion"):
            lineas.append(f"- (Equipo {eq['nombre']}) {c['conclusion']}")
        if lineas:
            _mej._agregar_leccion("\n".join(lineas))
    except Exception:  # noqa: BLE001
        pass
    return {"equipo": eq["nombre"], "tema": eq["tema"], "por_sub": por_sub,
            "consenso": c, "n": len(por_sub)}


def render(res, canal="texto"):
    """Texto del equipo + consenso (para el agente)."""
    if res.get("error"):
        return res["error"]
    c = res.get("consenso") or {}
    if canal == "voz":
        partes = [f"El {res.get('equipo')} reviso y llego a esto:"]
        for p in res.get("por_sub", [])[:4]:
            partes.append(f"{p['subdivision']}: {p['veredicto'][:140]}")
        if c.get("conclusion"):
            partes.append("Consenso: " + c["conclusion"])
        if c.get("acciones"):
            partes.append("Acciones: " + "; ".join(c["acciones"][:3]))
        return " ".join(partes)[:1200]
    out = f"*{res.get('equipo')}* sobre {res.get('tema')}\n\n"
    for p in res.get("por_sub", []):
        out += f"*{p['subdivision']}*: {p['veredicto']}\n\n"
    if c:
        out += "**CONSENSO DEL EQUIPO**\n"
        if c.get("conclusion"):
            out += f"_{c['conclusion']}_\n\n"
        if c.get("acuerdos"):
            out += "Coinciden:\n" + "\n".join(f"- {x}" for x in c["acuerdos"]) + "\n\n"
        if c.get("desacuerdos"):
            out += "No coinciden:\n" + "\n".join(f"- {x}" for x in c["desacuerdos"]) + "\n\n"
        if c.get("acciones"):
            out += "Que hacer:\n" + "\n".join(f"- {x}" for x in c["acciones"])
    return out.rstrip()
