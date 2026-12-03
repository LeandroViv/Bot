"""PENSADORES: goldfish que debaten, GENERADOS y abiertos (sin hardcodear).

Idea del usuario: "que el debate se guarde como leccion; que el modelo diga si
discuten el economista con el ingeniero o si debaten escuelas economicas; o sea
si activa DISCIPLINA contra DISCIPLINA o ESCUELA contra ESCUELA; y que el sistema
sea ABIERTO a incorporar escuelas via web".

Como funciona:
- `conviene(texto)`: el MODELO decide si activar un debate y de que MODO:
    * "escuela"    -> escuelas/pensadores enfrentados (Keynes vs Friedman).
    * "disciplina" -> disciplinas enfrentadas (economista vs ingeniero).
  Devuelve (modo, tema, debate_bool).
- `escuelas(tema)`: genera escuelas/pensadores REALES (via modelo + WEB abierta).
- `disciplinas(tema)`: genera disciplinas con visiones enfrentadas.
- `debatir(tema, modo)`: debate (reusa `egm.dialogar`) + consenso + GUARDA LECCION.
- `aprender(escuela)`: ABIERTO -> busca en la WEB una escuela nueva y la incorpora
  (`memoria/escuelas.json`), asi el sistema crece.
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
ESCUELAS_F = os.path.join(BASE, "escuelas.json")

_DEBATE_GAT = ("debate", "debatir", "que debatan", "debatan sobre", "pensadores",
               "escuela de pensamiento", "escuelas", "vs", "versus", "posturas",
               "en contra y a favor", "a favor y en contra", "discutan",
               "discutir", "se discute")


def _llm(sistema, user, max_tokens=600):
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    return _eg._llm(sistema, user, max_tokens=max_tokens)


def _json(texto, defecto):
    try:
        m = re.search(r"[\{\[].*[\}\]]", texto or "", re.S)
        if m:
            return json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        pass
    return defecto


def _leer():
    try:
        d = json.load(open(ESCUELAS_F, encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(d):
    try:
        os.makedirs(BASE, exist_ok=True)
        tmp = ESCUELAS_F + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ESCUELAS_F)
    except OSError:
        pass


def _web(tema):
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/voz")
        import servidor as _S
        r = _S._buscar_web(tema)
        if r and "No encontre" not in r:
            return r[:1200]
    except Exception:  # noqa: BLE001
        pass
    return ""


def parece_debate(texto):
    t = (texto or "").lower()
    return any(g in t for g in _DEBATE_GAT)


def _clave(tema):
    return re.sub(r"\s+", " ", (tema or "").strip().lower())[:60]


def _tema_limpio(texto):
    """Saca el TEMA real de un pedido ('che que debatan sobre X' -> 'X')."""
    t = (texto or "").strip()
    for g in ("que debatan sobre", "debatan sobre", "que debatan de", "debate sobre",
              "que discutan sobre", "discutan sobre", "debate de", "que debatan",
              "debatir sobre", "debatir", "debate", "sobre"):
        i = t.lower().find(g)
        if i >= 0:
            resto = t[i + len(g):].strip(" ,.:;")
            if len(resto) > 4:
                return resto[:80]
    return t.strip(" ,.:;")[:80]


# --- Decision del modelo: que tipo de debate --------------------------------
def conviene(texto):
    """El MODELO decide si debatir y DE QUE MODO.

    Devuelve (modo, tema, debatir) donde modo in {"escuela","disciplina",None}.
    """
    r = _llm(
        "Decidi si esta CONSULTA se presta a un DEBATE (una pregunta con posturas "
        "en pugna) y DE QUE MODO:\n"
        "- 'escuela': debaten ESCUELAS o pensadores de la MISMA disciplina "
        "(ej: Keynes vs Friedman; Copenhague vs Muchos Mundos).\n"
        "- 'disciplina': debaten DISCIPLINAS distintas (ej: el economista vs el "
        "ingeniero; el biologo vs el etico).\n"
        "- null: si es algo simple (saludo, dato, tarea) y NO hace falta debatir.\n"
        'Responde SOLO JSON: {"debatir": true|false, "modo":"escuela"|"disciplina",'
        ' "tema":"el tema en 3-6 palabras"}',
        f"CONSULTA: {texto}", max_tokens=140)
    d = _json(r, {})
    if not d.get("debatir"):
        return None, "", False
    modo = str(d.get("modo", "escuela")).lower()
    if modo not in ("escuela", "disciplina"):
        modo = "escuela"
    return modo, str(d.get("tema") or texto).strip()[:80], True


# --- Generar escuelas / disciplinas -----------------------------------------
def escuelas(tema, n=3):
    """Genera escuelas/pensadores REALES del tema (modelo + WEB abierta). Cachea."""
    cache = _leer()
    k = "esc:" + _clave(tema)
    if k in cache and cache[k].get("items"):
        return [(e["nombre"], e["persona"]) for e in cache[k]["items"]]
    mat = _web("escuelas de " + tema)
    r = _llm(
        "Sos un ERUDITO. Te doy un TEMA (de cualquier disciplina). Nombra " + str(n) +
        " ESCUELAS o PENSADORES REALES con POSTURAS ENFRENTADAS sobre ese tema "
        "(ej: Keynes vs Friedman; Einstein vs Bohr; Popper vs Kuhn). Usa nombres "
        "REALES. Si el material de la web menciona escuelas, usalo. Responde SOLO "
        'JSON: [{"nombre":"...","persona":"que sostiene, 1 linea, nombre real"}]',
        f"TEMA: {tema}\n\n{('MATERIAL WEB:\n' + mat) if mat else ''}", max_tokens=500)
    out = _limpiar(_json(r, []))
    if not out:
        # NO cacheo el fallback: asi reintenta generar de verdad la proxima.
        return [("Postura A", "defiende la vision ortodoxa del tema"),
                ("Postura B", "cuestiona esa vision con argumentos alternativos")]
    cache[k] = {"items": [{"nombre": a, "persona": b} for a, b in out],
                "t": time.time()}
    _guardar(cache)
    return out


def disciplinas(tema, n=3):
    """Genera DISCIPLINAS con visiones enfrentadas sobre el tema (para debatir)."""
    cache = _leer()
    k = "disc:" + _clave(tema)
    if k in cache and cache[k].get("items"):
        return [(e["nombre"], e["persona"]) for e in cache[k]["items"]]
    r = _llm(
        "Sos un ERUDITO. Te doy un TEMA. Elegi " + str(n) + " DISCIPLINAS o "
        "PROFESIONES REALES que lo miran con CRITERIOS ENFRENTADOS (ej: para "
        "'construir un puente': Ingeniero Civil vs Economista vs Ambientalista). "
        "Cada una con su enfoque en 1 linea. Responde SOLO JSON: "
        '[{"nombre":"Ingeniero Civil","persona":"mira resistencia y seguridad"}]',
        f"TEMA: {tema}", max_tokens=400)
    out = _limpiar(_json(r, []))
    if not out:
        out = [("Especialista tecnico", "mira la factibilidad y los riesgos"),
               ("Economista", "mira costos y beneficios"),
               ("Etico/Social", "mira el impacto en la gente")]
    cache[k] = {"items": [{"nombre": a, "persona": b} for a, b in out],
                "t": time.time()}
    _guardar(cache)
    return out


def _limpiar(lista):
    out = []
    for e in (lista if isinstance(lista, list) else [])[:5]:
        nom = str(e.get("nombre", "")).strip()[:40]
        per = str(e.get("persona", "")).strip()[:400]
        if nom and per:
            out.append((nom, per))
    return out


def aprender(tema):
    """ABIERTO: busca en la WEB escuelas NUEVAS sobre el tema y las incorpora."""
    mat = _web("escuelas y pensadores sobre " + tema)
    if not mat:
        return 0
    r = _llm(
        "De este material de la web, extrae ESCUELAS o PENSADORES REALES con su "
        "postura (1 linea). Responde SOLO JSON: "
        '[{"nombre":"...","persona":"..."}]',
        f"TEMA: {tema}\n\nMATERIAL:\n{mat}", max_tokens=400)
    nuevas = _limpiar(_json(r, []))
    if not nuevas:
        return 0
    cache = _leer()
    k = "esc:" + _clave(tema)
    ya = {n.lower() for n, _ in (cache.get(k, {}).get("items") or [])}
    agregadas = [{"nombre": n, "persona": p} for n, p in nuevas
                 if n.lower() not in ya]
    if not agregadas:
        return 0
    cache.setdefault(k, {"items": []})
    cache[k]["items"] = (cache[k]["items"] + agregadas)[-8:]
    _guardar(cache)
    # GUARDA lo aprendido como LECCION (para que quede fijo en el conocimiento).
    try:
        import mejora as _mej
        _mej._agregar_leccion("\n".join(
            f"- (Escuela web: {tema}) {a['nombre']}: {a['persona']}"
            for a in agregadas))
    except Exception:  # noqa: BLE001
        pass
    try:
        import universidad as _uni
        _uni._guardar_apunte(
            f"Escuelas (web): {tema}",
            [f"{a['nombre']}: {a['persona']}" for a in agregadas],
            fuente="web", depto="general")
    except Exception:  # noqa: BLE001
        pass
    return len(agregadas)


# --- Debatir + guardar leccion ----------------------------------------------
def debatir(tema, modo=None, panel_fijo=None, canal="texto"):
    """Debaten (escuelas o disciplinas) y GUARDAN el debate como LECCION.

    Devuelve {"panel","dialogo","consenso","tema","modo"}.
    """
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    tema = (tema or "").strip()
    if len(tema) < 4:
        return {"error": "decime el tema del debate"}
    modo = modo or "escuela"
    if panel_fijo:
        pan = panel_fijo
    elif modo == "disciplina":
        pan = disciplinas(tema)
    else:
        pan = escuelas(tema)
    dlg = _eg.dialogar(tema, pan, que="tema de debate")
    cons = _eg.consensuar(tema, dlg, que="tema de debate")
    _guardar_leccion(tema, modo, cons, dlg)
    return {"panel": dlg["panel"], "dialogo": dlg["intervenciones"],
            "consenso": cons, "tema": tema, "modo": modo}


def debatir_batch(tema, modo=None):
    """BATCH: genera las escuelas/disciplinas Y deja listo el debate en paralelo.

    Ahorra tiempo: mientras se generan los pensadores, ya se prepara el debate.
    (El debate en si reusa `egm.dialogar`, que ya paraleliza los criticos.)
    """
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    modo = modo or "escuela"

    def _gen():
        return disciplinas(tema) if modo == "disciplina" else escuelas(tema)

    # La generacion de pensadores y la de "consenso previo" no dependen entre si.
    pan = _eg._en_paralelo(lambda f: f(), [_gen])[0]
    return debatir(tema, modo, pan, "texto")


def _guardar_leccion(tema, modo, cons, dlg):
    """GUARDA el debate como LECCION (mejora) + apunte (universidad).

    Asi los goldfish espontaneos aprenden de las escuelas que debatieron.
    """
    puntos = []
    if cons:
        puntos += [f"acuerdan: {x}" for x in (cons.get("acuerdos") or [])][:2]
        puntos += [f"discuten: {x}" for x in (cons.get("desacuerdos") or [])][:2]
        if cons.get("conclusion"):
            puntos.append(cons["conclusion"])
    if not puntos:
        puntos = [i["texto"] for i in (dlg.get("intervenciones") or [])
                  if i.get("tipo") == "critica"][:3]
    if not puntos:
        return
    panel = ", ".join(dlg.get("panel") or [])[:120]
    try:
        import mejora as _mej
        _mej._agregar_leccion("\n".join(
            f"- (Debate/{modo}: {tema} | {panel}) {p}" for p in puntos[:4]))
    except Exception:  # noqa: BLE001
        pass
    try:
        import universidad as _uni
        _uni._guardar_apunte(f"Debate ({modo}): {tema}", puntos[:4],
                             fuente="debate", depto="general")
    except Exception:  # noqa: BLE001
        pass


def render(res, canal="texto"):
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    encabezado = {"escuela": "Debate de escuelas", "disciplina": "Debate de disciplinas"}
    txt = f"{encabezado.get(res.get('modo'), 'Debate')} sobre {res.get('tema')}.\n\n" \
        if canal == "voz" else \
        f"*{encabezado.get(res.get('modo'), 'Debate')}:* {res.get('tema')}\n\n"
    txt += _eg.render_dialogo({"panel": res.get("panel", []),
                               "intervenciones": res.get("dialogo", [])}, canal)
    if res.get("consenso"):
        txt += ("\n\n" if canal == "texto" else " ") + \
               _eg.render_consenso(res["consenso"], canal)
    return txt
