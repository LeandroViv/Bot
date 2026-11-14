"""CONGRESO DE GOLDFISH: un congreso segun el TEMA que se te ocurra.

Idea del usuario: "que pueda llamar a un congreso de goldfish segun el tema que se
me ocurra y que generen conocimiento utilizable ahi".

Como funciona (todo generado al vuelo, sin hardcodear):
- `congreso(tema)`: el MODELO arma las COMISIONES/ejes del congreso segun el tema.
- Cada comision aporta (en BATCH) PONENCIAS + CONCLUSIONES.
- Se sintetiza el CONOCIMIENTO UTILIZABLE (definiciones, reglas, pasos) que queda
  guardado (universidad + mejora) para que los goldfish lo USEN despues.
- Devuelve el acta del congreso.
"""
import re

_LLAMAR = ("congreso", "que se junten los goldfish", "convoca un congreso",
           "convoca al congreso", "arma un congreso", "armá un congreso",
           "junta a los goldfish", "junta un congreso", "que debatan a fondo",
           "mesa redonda", "simposio", "cumbre de goldfish")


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


def parece_congreso(texto):
    t = (texto or "").lower()
    return any(g in t for g in _LLAMAR)


def tema_de(texto):
    t = (texto or "").strip()
    for g in ("convoca un congreso sobre", "convoca al congreso sobre",
              "arma un congreso sobre", "armá un congreso sobre",
              "congreso sobre", "mesa redonda sobre", "simposio sobre",
              "cumbre sobre", "congreso de", "congreso"):
        i = t.lower().find(g)
        if i >= 0:
            resto = t[i + len(g):].strip(" ,.:;")
            if len(resto) > 2:
                return resto[:100]
    return ""


def comisiones(tema, n=4):
    """El MODELO arma las COMISIONES del congreso segun el tema (sin hardcodear)."""
    r = _llm(
        "Sos el ORGANIZADOR de un CONGRESO. Te doy un TEMA. Arma " + str(n) +
        " COMISIONES (ejes) para tratarlo a fondo (distintos enfoques). NO uses "
        "listas fijas: adecua las comisiones al TEMA. Responde SOLO JSON:\n"
        '[{"nombre":"...","foco":"que trata, 1 linea"}]',
        f"TEMA: {tema}", max_tokens=400)
    lista = _json(r, [])
    out = []
    for c in (lista if isinstance(lista, list) else [])[:6]:
        nom = str(c.get("nombre", "")).strip()[:50]
        foco = str(c.get("foco", "")).strip()[:200]
        if nom:
            out.append({"nombre": nom, "foco": foco or "trata el tema"})
    if not out:
        out = [{"nombre": "Fundamentos", "foco": "conceptos basicos"},
               {"nombre": "Aplicaciones", "foco": "usos practicos"},
               {"nombre": "Riesgos", "foco": "problemas y limites"}]
    return out


def sesionar(tema):
    """Corre el congreso: cada comision aporta ponencia+conclusion (en BATCH) y
    se destila CONOCIMIENTO UTILIZABLE que queda guardado.
    """
    coms = comisiones(tema)
    # BATCH: todas las comisiones sesionan EN PARALELO.
    consultas = [(
        "Sos la COMISION '" + c["nombre"] + "' de un congreso sobre '" + tema +
        "'. " + c["foco"] + ". Aporta: (a) 2-3 PONENCIAS (hechos/ideas concretas y "
        "correctas) y (b) 2 CONCLUSIONES UTILIZABLES (aplicables). Responde SOLO "
        'JSON: {"ponencias":["..."],"conclusiones":["..."]}',
        f"TEMA DEL CONGRESO: {tema}") for c in coms]
    respuestas = _llm_batch(consultas, max_tokens=400)
    acta = []
    for c, r in zip(coms, respuestas):
        d = _json(r, {})
        acta.append({"comision": c["nombre"],
                     "ponencias": [str(x)[:200] for x in (d.get("ponencias") or [])][:3],
                     "conclusiones": [str(x)[:200] for x in (d.get("conclusiones") or [])][:3]})
    # CONOCIMIENTO UTILIZABLE: el congreso entero destila lo aprovechable.
    detalle = "\n".join(
        f"[{a['comision']}] " + " | ".join(a["ponencias"] + a["conclusiones"])
        for a in acta if a["ponencias"] or a["conclusiones"])
    cono = _llm(
        "Sos el SECRETARIO del congreso. De las actas de las comisiones, destila el "
        "CONOCIMIENTO UTILIZABLE: definiciones, reglas, y PASOS practicos. Responde "
        'SOLO JSON: {"definiciones":["..."],"reglas":["..."],"pasos":["..."],'
        '"resumen":"2 frases"}',
        detalle[:6000], max_tokens=700)
    c = _json(cono, {})
    # GUARDA el conocimiento (universidad + mejora) para que los goldfish lo usen.
    hechos = ([f"def: {x}" for x in (c.get("definiciones") or [])[:4]] +
              [f"regla: {x}" for x in (c.get("reglas") or [])[:4]] +
              [f"paso: {x}" for x in (c.get("pasos") or [])[:4]])
    if not hechos:
        hechos = [a["conclusiones"][0] for a in acta if a["conclusiones"]][:4]
    if hechos:
        try:
            import universidad as _uni
            _uni._guardar_apunte(f"Congreso: {tema}", hechos, fuente="congreso",
                                 depto="general")
        except Exception:  # noqa: BLE001
            pass
        try:
            import mejora as _mej
            _mej._agregar_leccion("\n".join(f"- (Congreso: {tema}) {h}"
                                            for h in hechos[:5]))
        except Exception:  # noqa: BLE001
            pass
    return {"tema": tema, "acta": acta, "conocimiento": c}


def render(res, canal="texto"):
    if res.get("error"):
        return res["error"]
    c = res.get("conocimiento") or {}
    if canal == "voz":
        partes = [f"Se hizo un congreso sobre {res.get('tema')} con "
                  f"{len(res.get('acta', []))} comisiones."]
        for a in res.get("acta", [])[:4]:
            partes.append(f"{a['comision']}: " + "; ".join(a["conclusiones"][:2]))
        if c.get("resumen"):
            partes.append("Conclusion: " + c["resumen"])
        if c.get("pasos"):
            partes.append("Pasos: " + "; ".join(c["pasos"][:3]))
        return " ".join(partes)[:1200]
    out = f"*CONGRESO DE GOLDFISH: {res.get('tema')}*\n\n"
    for a in res.get("acta", []):
        out += f"*Comisión: {a['comision']}*\n"
        for p in a["ponencias"]:
            out += f"- {p}\n"
        if a["conclusiones"]:
            out += "_Conclusiones:_\n" + "\n".join(f"- {x}" for x in a["conclusiones"]) + "\n"
        out += "\n"
    if c:
        out += "**CONOCIMIENTO UTILIZABLE**\n"
        if c.get("resumen"):
            out += f"_{c['resumen']}_\n\n"
        for k, tit in (("definiciones", "Definiciones"), ("reglas", "Reglas"),
                       ("pasos", "Pasos")):
            if c.get(k):
                out += f"*{tit}:*\n" + "\n".join(f"- {x}" for x in c[k]) + "\n\n"
    return out.rstrip()
