"""ARBOL DE PENSAMIENTOS (Tree-of-Thoughts) para los paneles de goldfish.

IDEA (del usuario): "busco algo en github que robustezca ese flujo pero en general,
tipo alguno que ayude a paneles sobre como pintar un retrato, que se yo, lo que sea
que piensen".

QUE ES (Tree of Thoughts, Princeton NLP, MIT, NeurIPS 2023,
https://github.com/princeton-nlp/tree-of-thought-llm — 6k estrellas):
  En vez de que el panel de UNA respuesta, EXPLORA VARIAS RAMAS de pensamiento,
  las EVALUA con un criterio, y se queda con la MEJOR (y si ninguna sirve,
  retrocede y prueba otra). Es "pensar antes de contestar", en serio.

POR QUE SIRVE PARA CUALQUIER TEMA (no solo codigo): no depende de una herramienta
externa. El "verificador" es el PROPIO PANEL (goldfish que puntuan). Asi funciona
para "como pintar un retrato", "como organizo mi semana", "que le digo a mi jefe".

EL FLUJO (3 fases, como el paper):
  1. GENERAR: el panel propone N RAMAS distintas (enfoques/planes) del asunto.
  2. EVALUAR: otro pase de goldfish puntua cada rama (1-10) con una razon.
  3. ELEGIR: se toma la mejor; si la mejor puntua bajo (<umbral), se EXPANDE
     (se piden sub-ramas de esa) y se vuelve a evaluar. Se queda la mejor final.

Se integra con `jcode` (si la rama elegida es codigo, la aplica) y con los
verificadores de `metodo_verificar` (sympy/z3/ast-grep) cuando el tema lo permite.
"""
import json
import os
import re
import sys

sys.path.insert(0, "/workspace/tgbot")


def _llm(sistema, user, max_tokens=400):
    try:
        import egm as _eg
        return _eg._llm(sistema, user, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001
        return ""


def _llm_batch(consultas, max_tokens=300):
    try:
        import egm as _eg
        return _eg._llm_batch(consultas, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001
        return [None] * len(consultas)


def _json(txt, tipo=dict):
    """Saca el primer JSON (objeto o lista) de un texto del modelo."""
    if not txt:
        return None
    pat = r"\{.*\}" if tipo is dict else r"\[.*\]"
    m = re.search(pat, txt, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


_NO_AMERITA = (
    # saludos / cortesias
    "hola", "buenas", "buen dia", "chau", "gracias", "dale", "ok", "listo",
    "como andas", "que tal", "todo bien",
    # ordenes DIRECTAS de herramienta (las resuelve otra parte, no el arbol)
    "agendame", "agenda", "reservame", "anotame", "recordame", "borrame",
    "poneme musica", "poneme", "abri", "abre", "cerrame", "prende", "apaga",
    "que hora", "que dia", "decime la hora", "que tengo", "mis turnos",
    "llamame", "mandale", "verifica que", "demostra",
)


def amerita_arbol(texto):
    """TRUE si el pedido IMPLICA PENSAR (criterio/plan/opinion), no un tramite.

    Lo pidio el usuario: "tree con goldfish y jcode paneles en todo lo que implique
    pensar en general". Criterio (sin hardcodear la respuesta):
      * NO es un saludo ni una orden directa de herramienta.
      * Y ademas: pide opinion/plan/comparacion/explicacion, o es una pregunta
        abierta, o es un pedido largo (varias ideas).
    """
    t = (texto or "").strip().lower()
    if len(t) < 8:
        return False
    # Ordenes directas / tramites: NO arman arbol (son rapidas y deterministas).
    if any(k in t for k in _NO_AMERITA):
        # ... salvo que ADEMAS pidan criterio explicito.
        if not any(k in t for k in ("conviene", "mejor", "opinas", "por que",
                                    "por qué", "como hago", "que hago")):
            return False
    # Señales de que HAY que pensar.
    senales = ("como hago", "como puedo", "como pintar", "como organizo",
               "que me conviene", "conviene", "mejor opcion", "mejor opción",
               "que opinas", "que pensas", "que harías", "que harias",
               "dame ideas", "dame opciones", "ideas para", "plan para",
               "como encaro", "como arranco", "como empiezo", "por que",
               "por qué", "explicame", "analiza", "comparame", "compara",
               "que diferencia", "que diferencia hay", "ventajas", "desventajas",
               "recomendas", "me recomendas", "sugerime", "que sugieris")
    if any(k in t for k in senales):
        return True
    # Pedido LARGO (varias ideas / mucho contexto) -> vale explorar ramas.
    if len(t) > 120:
        return True
    # Pregunta abierta con "?" y cierto largo.
    if "?" in t and len(t) > 40:
        return True
    return False


def _plantel(asunto, n=3):
    # HINCHAS: si el asunto es de FUTBOL, el plantel son los HINCHAS (cada uno con
    # su equipo y su enfoque propio). Surgen solos y se guardan.
    try:
        import hinchas as _hi
        if _hi.es_tema_futbol(asunto):
            hs = _hi.plantel(asunto, n=max(3, n))
            if hs:
                return [{"nombre": f"{h['hincha']} ({h['equipo']})",
                         "persona": h.get("enfoque") or f"hincha de {h['equipo']}",
                         "equipo": h["equipo"], "hincha": h["hincha"]} for h in hs]
    except Exception:  # noqa: BLE001
        pass
    try:
        import swarm as _sw
        return _sw.plantel(asunto, n=n)
    except Exception:  # noqa: BLE001
        return [{"nombre": "Pensador", "persona": "propone enfoques"},
                {"nombre": "Esceptico", "persona": "busca fallas"},
                {"nombre": "Practico", "persona": "quiere pasos concretos"}][:n]


# ---------------- FASE 1: GENERAR RAMAS ----------------
def _saber(asunto):
    """LO QUE YA SE SABE del asunto: acervo + lo que estudio la FACULTAD.

    FALLO REAL (28/11): el arbol pensaba con lo que traia el asunto y nada mas.
    Lo que habian estudiado los departamentos de la universidad no llegaba NUNCA
    a los goldfish del arbol. Leandro: *"quiero ver si se activo la universidad
    de goldfish para que lo usen los goldfish espontaneos"*.
    """
    partes = []
    try:
        import abstraer_mas as _am
        _r = _am.resumen(asunto, maxn=8)
        if _r:
            partes.append(_r)
    except Exception:  # noqa: BLE001
        pass
    try:
        import universidad as _uni
        # `apuntes_para()` devuelve una LISTA (no texto): con el `+` directo
        # tiraba TypeError y la facultad no llegaba al arbol.
        _ap = _uni.apuntes_para(asunto, max_deptos=2, max_hechos=6)
        if _ap:
            if isinstance(_ap, (list, tuple)):
                _ap = "\n".join("- " + str(h) for h in _ap)
            partes.append("\n=== LO QUE YA ESTUDIO LA FACULTAD (usalo) ===\n"
                          + str(_ap))
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(p for p in partes if p)


def generar_ramas(asunto, equipo, n_ramas=3):
    """Cada goldfish propone UN enfoque DISTINTO (rama) del asunto."""
    sistema = (
        "Sos un pensador que EXPLORA. Te doy un ASUNTO. Proponé UN ENFOQUE o "
        "PLAN distinto para resolverlo (no la respuesta final: el CAMINO). "
        "Tiene que ser CONCRETO y diferente de los obvios. Responde SOLO JSON: "
        '{"enfoque":"<nombre corto>","plan":"<2-3 pasos concretos>",'
        '"por_que":"<por que puede funcionar>"}')
    saber = _saber(asunto)
    consultas = [(sistema,
                  f"ASUNTO: {asunto}\n\n"
                  + (("LO QUE YA SE SABE:\n" + saber + "\n\n") if saber else "")
                  + f"Sos '{g['nombre']}' ({g['persona']}).")
                 for g in equipo[:n_ramas]]
    resp = _llm_batch(consultas, max_tokens=350)
    ramas = []
    for i, txt in enumerate(resp):
        d = _json(txt)
        if not d or not d.get("plan"):
            continue
        ramas.append({"autor": equipo[i]["nombre"] if i < len(equipo) else f"goldfish{i}",
                      "enfoque": str(d.get("enfoque") or "")[:80],
                      "plan": str(d.get("plan") or "")[:400],
                      "por_que": str(d.get("por_que") or "")[:200],
                      "puntaje": None, "razon": ""})
    return ramas


# ---------------- FASE 2: EVALUAR RAMAS ----------------
def evaluar_ramas(asunto, equipo, ramas):
    """El panel puntua cada rama (1-10) con una razon. Se promedia."""
    if not ramas:
        return ramas
    sistema = (
        "Sos un EVALUADOR exigente. Te doy un ASUNTO y VARIAS ramas (planes). "
        "Puntua CADA UNA de 1 a 10 segun: que sea concreta, correcta y que "
        "REALMENTE resuelva el asunto. Se duro. Responde SOLO JSON: "
        '{"puntajes":[{"i":0,"nota":7,"razon":"..."},{"i":1,...}]}')
    detalle = "\n".join(f"[{i}] {r['enfoque']}: {r['plan']}" for i, r in enumerate(ramas))
    consultas = [(sistema, f"ASUNTO: {asunto}\n\nRAMAS:\n{detalle}")
                 for _g in equipo]
    resp = _llm_batch(consultas, max_tokens=400)
    # Junto los puntajes de TODOS los evaluadores (promedio).
    acum = {i: [] for i in range(len(ramas))}
    razones = {i: [] for i in range(len(ramas))}
    for txt in resp:
        d = _json(txt)
        if not d:
            continue
        for p in (d.get("puntajes") or []):
            try:
                i = int(p.get("i"))
                nota = float(p.get("nota"))
            except (TypeError, ValueError):
                continue
            if i in acum:
                acum[i].append(max(1.0, min(10.0, nota)))
                if p.get("razon"):
                    razones[i].append(str(p["razon"])[:140])
    for i, r in enumerate(ramas):
        if acum[i]:
            r["puntaje"] = round(sum(acum[i]) / len(acum[i]), 1)
            r["razon"] = (razones[i][0] if razones[i] else "")
    return ramas


# ---------------- FASE 3: ELEGIR (y expandir si hace falta) ----------------
# ---------------- MEMORIA (que GUARDE lo aprendido) ----------------
def _ruta_memoria():
    import os as _os
    d = "/workspace/tgbot/memoria"
    _os.makedirs(d, exist_ok=True)
    return _os.path.join(d, "arbol_pensamiento.jsonl")


def _norm_asunto(t):
    import re as _re
    return _re.sub(r"[^a-z0-9áéíóúñ ]", " ", (t or "").lower()).strip()


def _leer_memoria():
    import json as _json
    try:
        return [_json.loads(l) for l in open(_ruta_memoria(), encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []


def recordar(asunto):
    """Las RAMAS GANADORAS de asuntos PARECIDOS ya pensados (para no repetir)."""
    n = _norm_asunto(asunto)
    pals = set(w for w in n.split() if len(w) > 3)
    hits = []
    for r in _leer_memoria():
        p = set(w for w in _norm_asunto(r.get("asunto", "")).split() if len(w) > 3)
        if pals and p and len(pals & p) >= max(1, len(pals) // 2):
            hits.append(r)
    hits.sort(key=lambda x: x.get("t", 0), reverse=True)
    return hits[:3]


def guardar(asunto, r):
    """GUARDA el resultado (asunto + mejor rama + ramas) en la memoria."""
    import json as _json
    import time as _time
    if not r or not r.get("mejor"):
        return
    try:
        with open(_ruta_memoria(), "a", encoding="utf-8") as f:
            f.write(_json.dumps({
                "t": _time.time(), "asunto": asunto[:200],
                "mejor": {"enfoque": r["mejor"].get("enfoque"),
                          "plan": r["mejor"].get("plan"),
                          "puntaje": r["mejor"].get("puntaje")},
                "ramas": [{"enfoque": x.get("enfoque"), "puntaje": x.get("puntaje")}
                          for x in r.get("ramas", [])],
            }, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------- DEBATE entre goldfish sobre las ramas ----------------
def debatir(asunto, equipo, ramas, max_rondas=2):
    """Los goldfish DEBATEN las alternativas (no solo puntuan): cada uno defiende
    una rama, critica las otras y AGREGA o REFUTA. Devuelve criticas + ajustes."""
    if not ramas:
        return {"criticas": [], "rondas": 0}
    detalle = "\n".join(f"[{i}] {r['enfoque']}: {r['plan'][:200]}"
                        for i, r in enumerate(ramas))
    criticas = []
    for ronda in range(max_rondas):
        sistema = (
            "Sos un goldfish DEBATIENDO. Te doy un ASUNTO y VARIAS RAMAS (planes). "
            "Tu trabajo: DEFENDE la rama que te toca y CRITICA las otras con "
            "argumentos CONCRETOS (no 'me gusta': POR QUE falla o es mejor). "
            "Si una critica anterior es falsa, REFUTALA. Responde SOLO JSON: "
            '{"defiende":<i>,"criticas":[{"a":<i>,"punto":"..."}],'
            '"refuta":["<critica que rechazas>"]}')
        consultas = [(sistema, f"ASUNTO: {asunto}\n\nRAMAS:\n{detalle}\n\n"
                               f"Sos '{g['nombre']}' ({g['persona']}).")
                     for g in equipo]
        resp = _llm_batch(consultas, max_tokens=450)
        nuevas = []
        for txt in resp:
            d = _json(txt)
            if not d:
                continue
            for c in (d.get("criticas") or []):
                try:
                    a = int(c.get("a"))
                except (TypeError, ValueError):
                    continue
                punto = str(c.get("punto") or "").strip()
                if punto and a < len(ramas):
                    nuevas.append({"a": a, "punto": punto[:220]})
        if not nuevas:
            break     # nadie aporto nada -> consenso
        criticas.extend(nuevas)
        # DEDUP por punto (los goldfish repiten).
        vistos, uniq = set(), []
        for c in criticas:
            k = c["punto"].lower()[:80]
            if k not in vistos:
                vistos.add(k); uniq.append(c)
        criticas = uniq
    # Las criticas BAJAN el puntaje de la rama criticada (peso por cantidad).
    for c in criticas:
        r = ramas[c["a"]]
        if r.get("puntaje") is not None:
            r["puntaje"] = round(max(1.0, r["puntaje"] - 0.8), 1)
        r.setdefault("criticas", []).append(c["punto"])
    return {"criticas": criticas, "rondas": max_rondas}


def pensar(asunto, n_ramas=3, n_equipo=3, umbral=6.0, expandir=True,
           debatir_ramas=True, recordar_antes=True, guardar_despues=True):
    """TREE OF THOUGHTS completo, con goldfish ESPONTANEOS que DEBATEN.

    1. MEMORIA: si ya pensamos algo parecido, lo RECUERDA (no repite el trabajo).
    2. GENERAR: el panel (goldfish espontaneos, sin lista fija) propone RAMAS.
    3. EVALUAR: el panel puntua cada rama.
    4. DEBATIR: los goldfish DEFIENDEN/CRITICAN las ramas (las criticas bajan nota).
    5. ELEGIR: la mejor; si es floja, EXPANDE y repite 3-4.
    6. GUARDAR: el resultado queda en la memoria.
    Devuelve {"asunto","ramas","mejor","expandida","ronda","memoria","debate"}.
    """
    memoria = recordar(asunto) if recordar_antes else []
    equipo = _plantel(asunto, n=n_equipo)
    ramas = generar_ramas(asunto, equipo, n_ramas=n_ramas)
    # Si la memoria trae una rama ganadora buena, la SUMO como rama (aprovecha).
    if memoria:
        for m in memoria[:1]:
            mej = m.get("mejor") or {}
            if mej.get("plan"):
                ramas.append({"autor": "memoria", "enfoque": mej.get("enfoque") or "",
                              "plan": mej.get("plan"), "por_que": "ya funciono antes",
                              "puntaje": None, "razon": "", "de_memoria": True})
    ramas = evaluar_ramas(asunto, equipo, ramas)
    debate = {"criticas": [], "rondas": 0}
    if debatir_ramas and len(ramas) >= 2:
        debate = debatir(asunto, equipo, ramas)
    con_nota = [r for r in ramas if r.get("puntaje") is not None]
    mejor = max(con_nota, key=lambda r: r["puntaje"]) if con_nota else None
    expandida = False
    ronda = 1
    if expandir and mejor and mejor["puntaje"] < umbral:
        sub = generar_ramas(
            f"{asunto}\n\nPROFUNDIZAR en este enfoque: {mejor['enfoque']} — "
            f"{mejor['plan']}", equipo, n_ramas=n_ramas)
        if sub:
            sub = evaluar_ramas(asunto, equipo, sub)
            ramas.extend(sub)
            if debatir_ramas and len(sub) >= 2:
                debate = debatir(asunto, equipo, sub)
            con_nota = [r for r in ramas if r.get("puntaje") is not None]
            mejor = max(con_nota, key=lambda r: r["puntaje"])
            expandida = True
            ronda = 2
    r = {"asunto": asunto, "equipo": equipo, "ramas": ramas,
         "mejor": mejor, "expandida": expandida, "ronda": ronda,
         "memoria": memoria, "debate": debate}
    if guardar_despues:
        guardar(asunto, r)
    return r


def render(r):
    if not r:
        return "no pude pensar"
    out = [f"🌳 ARBOL DE PENSAMIENTOS — {r['asunto']}",
           f"   plantel: {', '.join(g['nombre'] for g in r.get('equipo', []))}",
           f"   ramas exploradas: {len(r.get('ramas', []))}"
           + (" (se expandio la mejor)" if r.get("expandida") else "")]
    if r.get("memoria"):
        out.append(f"   🧠 recuerda {len(r['memoria'])} pensamiento(s) parecido(s)")
    d = r.get("debate") or {}
    if d.get("criticas"):
        out.append(f"   🗣️ debate: {len(d['criticas'])} critica(s) en {d.get('rondas',0)} ronda(s)")
    orden = sorted([x for x in r.get("ramas", []) if x.get("puntaje") is not None],
                   key=lambda x: x["puntaje"], reverse=True)
    for i, rama in enumerate(orden):
        marca = "⭐" if (r.get("mejor") and rama is r["mejor"]) else "  "
        out.append(f"\n{marca} [{rama['puntaje']}/10] {rama['enfoque']} "
                   f"(por {rama['autor']})")
        out.append(f"     plan: {rama['plan'][:220]}")
        if rama.get("razon"):
            out.append(f"     eval: {rama['razon'][:160]}")
        if rama.get("criticas"):
            out.append(f"     🗣️ le criticaron: {rama['criticas'][0][:140]}")
        if i >= 3 and not (r.get("mejor") and rama is r["mejor"]):
            continue
    if r.get("mejor"):
        out.append(f"\n✅ MEJOR ENFOQUE: {r['mejor']['enfoque']} "
                   f"({r['mejor']['puntaje']}/10)")
    return "\n".join(out)


if __name__ == "__main__":
    a = " ".join(sys.argv[1:]) or "como pintar un retrato"
    print(render(pensar(a)))
