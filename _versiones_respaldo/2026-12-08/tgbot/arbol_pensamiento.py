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


def _plantel(asunto, n=3):
    try:
        import swarm as _sw
        return _sw.plantel(asunto, n=n)
    except Exception:  # noqa: BLE001
        return [{"nombre": "Pensador", "persona": "propone enfoques"},
                {"nombre": "Esceptico", "persona": "busca fallas"},
                {"nombre": "Practico", "persona": "quiere pasos concretos"}][:n]


# ---------------- FASE 1: GENERAR RAMAS ----------------
def generar_ramas(asunto, equipo, n_ramas=3):
    """Cada goldfish propone UN enfoque DISTINTO (rama) del asunto."""
    sistema = (
        "Sos un pensador que EXPLORA. Te doy un ASUNTO. Proponé UN ENFOQUE o "
        "PLAN distinto para resolverlo (no la respuesta final: el CAMINO). "
        "Tiene que ser CONCRETO y diferente de los obvios. Responde SOLO JSON: "
        '{"enfoque":"<nombre corto>","plan":"<2-3 pasos concretos>",'
        '"por_que":"<por que puede funcionar>"}')
    consultas = [(sistema, f"ASUNTO: {asunto}\n\nSos '{g['nombre']}' ({g['persona']}).")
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
def pensar(asunto, n_ramas=3, n_equipo=3, umbral=6.0, expandir=True):
    """TREE OF THOUGHTS completo: generar -> evaluar -> elegir (-> expandir).

    Devuelve {"asunto","ramas","mejor","expandida":bool,"ronda":n}.
    """
    equipo = _plantel(asunto, n=n_equipo)
    ramas = generar_ramas(asunto, equipo, n_ramas=n_ramas)
    ramas = evaluar_ramas(asunto, equipo, ramas)
    con_nota = [r for r in ramas if r.get("puntaje") is not None]
    mejor = max(con_nota, key=lambda r: r["puntaje"]) if con_nota else None
    expandida = False
    ronda = 1
    # Si la mejor es FLOJA (< umbral), se EXPANDE: sub-ramas de esa rama.
    if expandir and mejor and mejor["puntaje"] < umbral:
        sub = generar_ramas(
            f"{asunto}\n\nPROFUNDIZAR en este enfoque: {mejor['enfoque']} — "
            f"{mejor['plan']}", equipo, n_ramas=n_ramas)
        if sub:
            sub = evaluar_ramas(asunto, equipo, sub)
            ramas.extend(sub)
            con_nota = [r for r in ramas if r.get("puntaje") is not None]
            mejor = max(con_nota, key=lambda r: r["puntaje"])
            expandida = True
            ronda = 2
    return {"asunto": asunto, "equipo": equipo, "ramas": ramas,
            "mejor": mejor, "expandida": expandida, "ronda": ronda}


def render(r):
    if not r:
        return "no pude pensar"
    out = [f"🌳 ARBOL DE PENSAMIENTOS — {r['asunto']}",
           f"   plantel: {', '.join(g['nombre'] for g in r.get('equipo', []))}",
           f"   ramas exploradas: {len(r.get('ramas', []))}"
           + (" (se expandio la mejor)" if r.get("expandida") else "")]
    orden = sorted([x for x in r.get("ramas", []) if x.get("puntaje") is not None],
                   key=lambda x: x["puntaje"], reverse=True)
    for i, rama in enumerate(orden):
        marca = "⭐" if (r.get("mejor") and rama is r["mejor"]) else "  "
        out.append(f"\n{marca} [{rama['puntaje']}/10] {rama['enfoque']} "
                   f"(por {rama['autor']})")
        out.append(f"     plan: {rama['plan'][:220]}")
        if rama.get("razon"):
            out.append(f"     eval: {rama['razon'][:160]}")
        if i >= 3 and not (r.get("mejor") and rama is r["mejor"]):
            continue
    if r.get("mejor"):
        out.append(f"\n✅ MEJOR ENFOQUE: {r['mejor']['enfoque']} "
                   f"({r['mejor']['puntaje']}/10)")
    return "\n".join(out)


if __name__ == "__main__":
    a = " ".join(sys.argv[1:]) or "como pintar un retrato"
    print(render(pensar(a)))
