"""PENSADORES: goldfish de ESCUELAS reales, GENERADOS (sin hardcodear).

Idea del usuario: "que se generen los goldfish de escuelas posta espontaneamente
sin hardcodearlos y en cualquier disciplina; cuando pregunto algo, que el modelo
piense si activar los goldfish por disciplina o por escuela".

Como funciona:
- `escuelas(tema)`: el MODELO arma las escuelas/pensadores REALES de CUALQUIER
  disciplina (economia, fisica, filosofia, medicina, historia, arte, biologia...).
  No hay lista fija: las inventa segun el tema (Keynes vs Friedman en economia;
  Einstein vs Bohr en fisica; Popper vs Kuhn en filosofia de la ciencia...).
- `conviene(tema)`: el MODELO decide si el pedido amerita un DEBATE de escuelas.
- `debatir(tema)`: los pensadores debaten (reusa `egm.dialogar`) y sacan consenso.

Se guardan las escuelas generadas (`memoria/escuelas.json`) para reusarlas.
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
ESCUELAS_F = os.path.join(BASE, "escuelas.json")

_DEBATE_GAT = ("debate", "debatir", "que debatan", "debatan sobre", "pensadores",
               "escuela de pensamiento", "escuelas", "keynesiano", "monetarista",
               "austriaco", "hayek", "friedman", "keynes", "marxista", "marx",
               "institucionalista", "conductual", "kahneman", "vs", "versus",
               "posturas", "en contra y a favor", "a favor y en contra")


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


def parece_debate(texto):
    t = (texto or "").lower()
    return any(g in t for g in _DEBATE_GAT)


def _clave(tema):
    return re.sub(r"\s+", " ", (tema or "").strip().lower())[:60]


def escuelas(tema, n=3):
    """El MODELO genera las escuelas/pensadores REALES de esa disciplina.

    Devuelve [(nombre, persona), ...]. Cachea por tema.
    """
    cache = _leer()
    k = _clave(tema)
    if k in cache and cache[k].get("escuelas"):
        return [(e["nombre"], e["persona"]) for e in cache[k]["escuelas"]]
    r = _llm(
        "Sos un ERUDITO. Te doy un TEMA (de cualquier disciplina: economia, fisica, "
        "filosofia, medicina, historia, arte, biologia, derecho, psicologia...). "
        "Nombra " + str(n) + " ESCUELAS o PENSADORES REALES que tienen POSTURAS "
        "ENFRENTADAS sobre ese tema (ej: Keynes vs Friedman; Einstein vs Bohr; "
        "Popper vs Kuhn). Usa nombres y escuelas REALES. Responde SOLO JSON:\n"
        '[{"nombre":"...", "persona":"que sostiene, en 1 linea, con su nombre real"}]',
        f"TEMA: {tema}", max_tokens=500)
    lista = _json(r, [])
    out = []
    for e in (lista if isinstance(lista, list) else [])[:5]:
        nom = str(e.get("nombre", "")).strip()[:40]
        per = str(e.get("persona", "")).strip()[:400]
        if nom and per:
            out.append((nom, per))
    if not out:
        # Fallback generico (sin hardcodear disciplinas): dos posturas opuestas.
        out = [("Postura A", "defiende la vision dominante/ortodoxa del tema"),
               ("Postura B", "cuestiona esa vision con argumentos alternativos")]
    cache[k] = {"escuelas": [{"nombre": n2, "persona": p} for n2, p in out],
                "t": time.time()}
    _guardar(cache)
    return out


def conviene(tema):
    """El MODELO decide si el pedido amerita un debate de escuelas.

    Devuelve (bool, escuelas[(nom,persona)]).
    """
    r = _llm(
        "Decidi si esta CONSULTA se presta a un DEBATE de escuelas/pensadores "
        "enfrentados (una pregunta con posturas reales en pugna: economia, "
        "politica, ciencia, filosofia, salud, sociedad...) o si es algo simple "
        "(un saludo, un dato, una tarea) donde NO hace falta. "
        'Responde SOLO JSON: {"debate": true|false, "tema":"el tema en 3-6 palabras"}',
        f"CONSULTA: {tema}", max_tokens=120)
    d = _json(r, {})
    if not d.get("debate"):
        return False, []
    t = str(d.get("tema") or tema).strip()[:80]
    return True, escuelas(t)


def debatir(tema, escuelas_fijas=None, canal="texto"):
    """Los pensadores DEBATEN el tema y sacan consenso.

    Si `escuelas_fijas` es None, las GENERA el modelo para ese tema.
    """
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    tema = (tema or "").strip()
    if len(tema) < 4:
        return {"error": "decime el tema del debate"}
    pan = escuelas_fijas or escuelas(tema)
    dlg = _eg.dialogar(tema, pan, que="tema de debate")
    cons = _eg.consensuar(tema, dlg, que="tema de debate")
    return {"panel": dlg["panel"], "dialogo": dlg["intervenciones"],
            "consenso": cons, "tema": tema}


def render(res, canal="texto"):
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    txt = _eg.render_dialogo({"panel": res.get("panel", []),
                              "intervenciones": res.get("dialogo", [])}, canal)
    if res.get("consenso"):
        txt += ("\n\n" if canal == "texto" else " ") + \
               _eg.render_consenso(res["consenso"], canal)
    return txt
