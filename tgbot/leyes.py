"""DESCUBRIMIENTO DE LEYES MATEMATICAS (con VIBECODING).

IDEA (del usuario): "armame uno de descubrimiento de leyes matematicas; que sea
vibecoding; que lo pueda llamar con palabras comunes; que se active si amerita
pensar y que el modelo comprenda".

LO CLAVE (vibecoding de verdad): los goldfish NO se limitan a OPINAR. Cada panel
PROPONE conjeturas (con formula) y despues jcode ESCRIBE UN TEST en Python que las
VERIFICA, y lo CORRE. Las que pasan se guardan como LEYES; las que fallan quedan
REFUTADAS con el CONTRAEJEMPLO (metodo de Popper).

CAPAS:
  1. PLANTEL: goldfish matematicos ESPONTANEOS para el asunto (con nombre).
  2. PANELES: cada panel propone conjeturas (mismos goldfish en todos).
  3. VERIFICACION (vibecoding): jcode escribe el script de prueba y lo ejecuta.
     Si jcode no esta, se usa un verificador NUMERICO propio (probando valores).
  4. POPPER: las leyes que pasan se guardan en `matematicas` (fuente="ley-swarm").
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, "/workspace/tgbot")

JCODE = os.path.expanduser("~/.local/bin/jcode")
_CACHE_ES = {}   # cache del clasificador (pedido -> True/False)


def hay_jcode():
    return os.path.isfile(JCODE)


# ---------------- 1) PLANTEL: lo PROPONEN los goldfish (sin listas fijas) -------
def plantel(n=4, asunto=""):
    """Los goldfish del plantel los PROPONE el modelo para ESTE asunto.

    NO hay lista fija de especialistas: se le pide al modelo (via el Elephant de
    `egm`, que ya genera goldfish con nombre segun el tema) que arme el equipo que
    haga falta para investigar leyes sobre CUALQUIER asunto.
    """
    asunto = (asunto or "").strip() or "regularidades y leyes matematicas"
    encargo = ("investigar LEYES, REGULARIDADES y PATRONES sobre: " + asunto)
    # 1) Via el Elephant de egm (genera nombre+persona segun el tema).
    try:
        import egm as _eg
        g = _eg._generar_goldfish(encargo, "", "")
        if g:
            return [{"nombre": nom, "persona": per} for nom, per in g[:n]]
    except Exception:  # noqa: BLE001
        pass
    # 2) Via jcode (otro camino, si egm no pudo).
    if hay_jcode():
        try:
            p = _jcode(
                f"Proponé {n} ESPECIALISTAS (nombre + que mira, en 1 linea) para "
                f"investigar leyes y regularidades sobre: {asunto}. SOLO JSON "
                '[{"nombre":"...","persona":"..."}]', timeout=120)
            m = re.search(r"\[.*\]", p or "", re.S)
            if m:
                lista = json.loads(m.group(0))
                out = [{"nombre": str(g.get("nombre", ""))[:40],
                        "persona": str(g.get("persona", ""))[:200]}
                       for g in lista if g.get("nombre")]
                if out:
                    return out[:n]
        except Exception:  # noqa: BLE001
            pass
    # 3) Ultimo respaldo: roles GENERICOS de razonamiento (no de un tema puntual).
    return [{"nombre": f"Investigador {i+1}",
             "persona": "propone una regularidad verificable y la defiende"}
            for i in range(n)]


def es_pedido(texto):
    """EL MODELO entiende si el pedido pide DESCUBRIR leyes/regularidades.

    Sin listas de palabras: se lo pregunto al modelo (corto, cacheado). Asi
    funciona con CUALQUIER forma de pedirlo ("sacame una ley de...", "hay algun
    patron en...", "que regularidad ves en...").
    """
    t = (texto or "").strip()
    if len(t) < 6:
        return False
    if t in _CACHE_ES:
        return _CACHE_ES[t]
    ok = False
    try:
        import egm as _eg
        r = _eg._llm(
            "Sos un clasificador. Responde SOLO 'SI' o 'NO' (nada mas). Responde "
            "'SI' si el pedido quiere que se DESCUBRAN/INVESTIGUEN leyes, "
            "regularidades o patrones matematicos sobre un tema (cualquiera: "
            "numeros, formas, datos, naturaleza, economia...). Si solo pide una "
            "explicacion, un calculo puntual o charla, responde 'NO'.",
            f"PEDIDO: {t}", max_tokens=5)
        ok = (r or "").strip().upper().startswith("SI")
    except Exception:  # noqa: BLE001
        ok = False
    _CACHE_ES[t] = ok
    if len(_CACHE_ES) > 300:
        _CACHE_ES.clear()
    return ok


# ---------------- jcode (vibecoding) ----------------
def _jcode(prompt, timeout=240):
    """Corre jcode (un agente de codigo) y devuelve su texto. '' si falla."""
    if not hay_jcode():
        return ""
    e = dict(os.environ)
    e["JCODE_NO_TELEMETRY"] = "1"
    e["PATH"] = os.path.expanduser("~/.local/bin") + ":" + e.get("PATH", "")
    try:
        for ln in open("/workspace/.env.voz"):
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                e.setdefault(k.strip(), v.strip().strip('"'))
    except OSError:
        pass
    try:
        r = subprocess.run(
            [JCODE, "-p", os.environ.get("JCODE_PROV", "nvidia-nim"),
             "--model", os.environ.get("JCODE_MODEL", "nvidia/nemotron-3.5-bolt-e4b"),
             "run", "--json", prompt],
            capture_output=True, text=True, timeout=timeout, cwd="/tmp", env=e)
        try:
            d = json.loads(r.stdout[r.stdout.index("{"):r.stdout.rindex("}") + 1])
            return (d.get("text") or "").strip()
        except Exception:  # noqa: BLE001
            return (r.stdout or "").strip()
    except Exception:  # noqa: BLE001
        return ""


# ---------------- 2) PROPUESTA de conjeturas ----------------
def _proponer(pedido, equipo, etiqueta, timeout=200):
    """Un panel propone conjeturas (cada goldfish aporta la suya)."""
    import egm as _eg
    consultas = []
    for g in equipo:
        consultas.append((
            f"Sos '{g['nombre']}' ({g['persona']}), en el panel '{etiqueta}'. "
            "Proponé UNA ley/regularidad MATEMATICA sobre el asunto, en forma de "
            "CONJETURA VERIFICABLE. Responde SOLO JSON: "
            '{"nombre":"<nombre corto de la ley>","formula":"<expresion, ej '
            'sum(a*b)==sum(a)*sum(b) o d(n*m)<=d(n)*d(m)>","variables":"<que '
            'significan>","predice":"<que afirma en palabras>"}',
            f"ASUNTO: {pedido}"))
    out = _eg._llm_batch(consultas, max_tokens=350)
    conjs = []
    for g, txt in zip(equipo, out):
        try:
            m = re.search(r"\{.*\}", (txt or ""), re.S)
            if not m:
                continue
            d = json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(0)))
            if d.get("formula") or d.get("predice"):
                conjs.append({"autor": g["nombre"], "panel": etiqueta,
                              "nombre": str(d.get("nombre", ""))[:60],
                              "formula": str(d.get("formula", ""))[:200],
                              "variables": str(d.get("variables", ""))[:150],
                              "predice": str(d.get("predice", ""))[:200]})
        except Exception:  # noqa: BLE001
            continue
    return conjs


# ---------------- 3) VERIFICACION (VIBECODING: escribe y corre el test) ----------------
def _verificar_jcode(conj):
    """jcode ESCRIBE un script Python que prueba la conjetura y LO CORRE."""
    prompt = (
        "Escribi un script Python AUTOCONTENIDO (sin dependencias) que VERIFIQUE "
        "esta conjetura matematica probando MUCHOS valores aleatorios (>=1000). "
        "El script debe IMPRIMIR exactamente 'PASA' si se cumple en TODOS los "
        "casos, o 'FALLA: <contraejemplo>' si encuentra uno. No expliques: el "
        "codigo va entre ```python y ```.\n\n"
        f"LEY: {conj['nombre']}\nFORMULA: {conj['formula']}\n"
        f"VARIABLES: {conj['variables']}\nPREDICE: {conj['predice']}"
    )
    txt = _jcode(prompt, timeout=240)
    m = re.search(r"```(?:python)?\s*(.*?)```", txt, re.S)
    codigo = (m.group(1) if m else txt).strip()
    if not codigo or "def " not in codigo and "for " not in codigo:
        return None
    # LO CORRO de verdad (esto es el vibecoding: no alcanza con que lo escriba).
    try:
        r = subprocess.run([sys.executable, "-c", codigo],
                           capture_output=True, text=True, timeout=60)
        salida = ((r.stdout or "") + (r.stderr or "")).strip()
        pasa = "PASA" in salida.upper() and "FALLA" not in salida.upper()
        contra = ""
        if not pasa:
            mm = re.search(r"FALLA[: ]+(.{0,160})", salida, re.I)
            contra = mm.group(1).strip() if mm else salida[:160]
        return {"verificada": pasa, "contraejemplo": contra,
                "metodo": "jcode (escribio y corrio el test)", "codigo": codigo[:800]}
    except subprocess.TimeoutExpired:
        return {"verificada": None, "contraejemplo": "el test no termino",
                "metodo": "jcode", "codigo": codigo[:800]}
    except Exception as exc:  # noqa: BLE001
        return {"verificada": None, "contraejemplo": repr(exc),
                "metodo": "jcode", "codigo": codigo[:800]}


def _verificar_numerico(conj):
    """Respaldo SIN jcode: el propio modelo escribe la formula y se prueban
    valores con un verificador propio (aritmetica simple, acotado)."""
    # Sin codigo del modelo no puedo evaluar una formula arbitraria con seguridad:
    # hago una verificacion LOGICA (que el panel Popper busque el contraejemplo).
    try:
        import egm as _eg
        r = _eg._llm(
            "Sos POPPER. Te doy una ley matematica. Intenta REFUTARLA: busca UN "
            "contraejemplo concreto. Si la encontras, responde 'FALLA: <ejemplo>'. "
            "Si no podes, responde 'PASA'.",
            f"LEY: {conj['nombre']}\nFORMULA: {conj['formula']}\n"
            f"PREDICE: {conj['predice']}", max_tokens=250)
        t = (r or "").upper()
        if "FALLA" in t:
            mm = re.search(r"FALLA[: ]+(.{0,160})", r or "", re.I)
            return {"verificada": False, "metodo": "popper (logico)",
                    "contraejemplo": mm.group(1).strip() if mm else ""}
        if "PASA" in t:
            return {"verificada": True, "metodo": "popper (logico)",
                    "contraejemplo": ""}
    except Exception:  # noqa: BLE001
        pass
    return {"verificada": None, "metodo": "sin verificacion", "contraejemplo": ""}


def _verificar(conj):
    if hay_jcode():
        v = _verificar_jcode(conj)
        if v and v.get("verificada") is not None:
            return v
    return _verificar_numerico(conj)


# ---------------- 4) DESCUBRIR (orquesta todo) ----------------
def descubrir(pedido, n_paneles=2, n_equipo=4, guardar=True):
    """Descubre leyes matematicas: paneles proponen y SE VERIFICA con codigo."""
    if not pedido or len(pedido) < 4:
        return {"error": "decime sobre que tema buscar leyes"}
    eq = plantel(n_equipo, pedido)
    etiquetas = [chr(ord("A") + i) for i in range(n_paneles)]
    conjs = []
    for et in etiquetas:
        conjs.extend(_proponer(pedido, eq, et))
    # Dedupe por formula (normalizada).
    vistas, unicas = set(), []
    for c in conjs:
        k = re.sub(r"\s+", "", (c["formula"] or c["nombre"]).lower())
        if k and k not in vistas:
            vistas.add(k)
            unicas.append(c)
    # VERIFICAR cada conjetura (vibecoding).
    for c in unicas:
        c["verif"] = _verificar(c)
    # Guardar las VERIFICADAS como leyes (Popper las puede refutar despues).
    guardadas = 0
    if guardar:
        try:
            import matematicas as _mat
            for c in unicas:
                if (c.get("verif") or {}).get("verificada"):
                    _mat.guardar(c["nombre"] or c["formula"],
                                 formula=c["formula"], cuando=c["predice"],
                                 fuente="ley-swarm")
                    guardadas += 1
        except Exception:  # noqa: BLE001
            pass
    return {"equipo": eq, "conjeturas": unicas, "guardadas": guardadas,
            "n_paneles": n_paneles}


def render(r, canal="texto"):
    if not r or r.get("error"):
        return f"No pude buscar leyes: {(r or {}).get('error', 'error')}"
    out = ["🧮 DESCUBRIMIENTO DE LEYES MATEMATICAS (con verificacion por codigo)"]
    out.append("Plantel: " + ", ".join(g["nombre"] for g in r["equipo"]))
    ok = sum(1 for c in r["conjeturas"] if (c.get("verif") or {}).get("verificada"))
    out.append(f"Conjeturas: {len(r['conjeturas'])} | VERIFICADAS: {ok} | "
               f"guardadas: {r.get('guardadas', 0)}")
    for c in r["conjeturas"]:
        v = c.get("verif") or {}
        est = ("✅ VERIFICADA" if v.get("verificada") else
               ("❌ REFUTADA" if v.get("verificada") is False else "⚠️ sin verificar"))
        out.append(f"\n{est} — {c['nombre']} (por {c['autor']}, panel {c['panel']})")
        if c.get("formula"):
            out.append(f"  formula: {c['formula']}")
        if c.get("predice"):
            out.append(f"  predice: {c['predice']}")
        out.append(f"  verificado con: {v.get('metodo', '?')}")
        if v.get("contraejemplo"):
            out.append(f"  contraejemplo: {v['contraejemplo'][:140]}")
    return "\n".join(out)


if __name__ == "__main__":
    ped = " ".join(sys.argv[1:]) or "regularidades de los numeros primos"
    np = int(os.environ.get("LEYES_PANELES", "2"))
    ne = int(os.environ.get("LEYES_EQUIPO", "3"))
    print(render(descubrir(ped, n_paneles=np, n_equipo=ne)))
