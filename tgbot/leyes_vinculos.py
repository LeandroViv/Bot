"""VINCULOS Y JERARQUIA SUPERIOR de las leyes matematicas.

IDEA (del usuario): "que los paneles vinculen entre si las leyes descubiertas para
seguir descubriendo y que tambien generen JERARQUIAS SUPERIORES de leyes en funcion
de la abstraccion".

QUE HACE (dos direcciones):
  1. VINCULAR (horizontal, determinista y barato): cada ley se CONECTA con las
     otras por CONCEPTOS y FORMULAS compartidas. Se guarda la lista `vinculos`
     (ids) en cada ley. Asi una ley "sabe" con quien se relaciona y por que.
  2. SUBIR (vertical, abstraccion): se toman GRUPOS de leyes que comparten
     conceptos, y los goldfish proponen una LEY SUPERIOR que las UNIFIQUE. La ley
     superior queda como PADRE y las agrupadas como HIJAS (sube el nivel).
     jcode VERIFICA que la ley superior IMPLICA a las hijas (corre un test).

Archivos:
  memoria/matematicas.jsonl -> cada ley gana los campos `vinculos` (lista de ids)
                               y `padre`/`hijos`/`nivel` (jerarquia vertical).
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, "/workspace/tgbot")

JCODE = os.path.expanduser("~/.local/bin/jcode")
BASE = "/workspace/tgbot/memoria"
REGLAS = os.path.join(BASE, "matematicas.jsonl")

# Palabras que NO son concepto (stopwords + ruido de las formulas).
_STOP = {
    "para", "como", "cuando", "donde", "porque", "esto", "esta", "este", "esos",
    "esas", "the", "and", "que", "con", "los", "las", "del", "una", "uno", "por",
    "son", "sus", "mas", "muy", "toda", "todo", "todas", "todos", "ser", "esta",
    "si", "no", "es", "al", "de", "la", "el", "en", "un", "y", "o", "a", "su",
    "ley", "regla", "teorema", "formula", "valor", "caso", "casos", "siempre",
}


def hay_jcode():
    return os.path.isfile(JCODE)


def _plano(s):
    import unicodedata
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _conceptos(ley):
    """Los CONCEPTOS de una ley: palabras significativas del nombre + de la formula
    + del 'cuando' (sin stopwords). Es la base para vincular."""
    txt = " ".join([str(ley.get("regla") or ""), str(ley.get("formula") or ""),
                    str(ley.get("cuando") or "")])
    ws = re.findall(r"[a-zñ]{4,}", _plano(txt))
    return {w for w in ws if w not in _STOP}


# OPERADORES/ESTRUCTURA LOGICA: si dos leyes comparten estructura (implicacion,
# equivalencia, negacion...), se vinculan por FORMA aunque el tema sea distinto
# (lo pidio el panel: "vinculo por estructura de inferencia, no solo conceptos").
def _estructura(ley):
    txt = _plano(" ".join([str(ley.get("formula") or ""),
                           str(ley.get("regla") or "")]))
    est = set()
    if re.search(r"->|=>|implica|entonces|si .* entonces", txt):
        est.add("implicacion")
    if re.search(r"<->|<=>|equivale|si y solo si|\bequiv\b", txt):
        est.add("equivalencia")
    if re.search(r"no |not |¬|~", txt):
        est.add("negacion")
    if re.search(r"sum|sigma|∑|total", txt):
        est.add("suma")
    if re.search(r"lim|converge|tiende|→", txt):
        est.add("limite")
    if re.search(r"max|min|monoton|crece|decrece", txt):
        est.add("monotonia")
    if re.search(r"p\(|probab|bayes", txt):
        est.add("probabilidad")
    return est


def _leer():
    try:
        return [json.loads(l) for l in open(REGLAS, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []


def _escribir(lista):
    os.makedirs(BASE, exist_ok=True)
    tmp = REGLAS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in lista:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, REGLAS)


# ---------------- 1) VINCULAR (horizontal) ----------------
def vincular(min_comun=2, maxv=4):
    """Vincula cada ley con las mas RELACIONADAS.

    Dos criterios (lo pidio el panel):
      - CONCEPTOS compartidos (mismo tema).
      - ESTRUCTURA logica compartida (misma FORMA de inferencia: implicacion,
        equivalencia, negacion, limite, probabilidad...). Asi se vinculan leyes de
        temas distintos pero con la MISMA forma (ej: Modus Ponens ~ Modus Tollens).
    Se guardan los `maxv` vinculos MAS fuertes en `ley["vinculos"]`.
    """
    lista = _leer()
    con = {r.get("id"): _conceptos(r) for r in lista}
    est = {r.get("id"): _estructura(r) for r in lista}
    total = 0
    for r in lista:
        rid = r.get("id")
        pares = []
        for o in lista:
            oid = o.get("id")
            if oid == rid:
                continue
            comunes = con[rid] & con[oid]
            forma = est[rid] & est[oid]
            # FUERZA = conceptos compartidos + 2 por cada estructura compartida.
            fuerza = len(comunes) + 2 * len(forma)
            if len(comunes) >= min_comun or len(forma) >= 2:
                pares.append((fuerza, oid, sorted(comunes), sorted(forma)))
        pares.sort(reverse=True)
        v = [{"id": oid, "fuerza": f, "conceptos": cs[:6], "forma": fm[:4]}
             for f, oid, cs, fm in pares[:maxv]]
        r["vinculos"] = v
        total += len(v)
    _escribir(lista)
    return total


def grafo():
    """Devuelve el grafo de vinculos: {id: [ids relacionados]}."""
    return {r.get("id"): [v.get("id") for v in (r.get("vinculos") or [])]
            for r in _leer()}


# ---------------- 2) SUBIR (abstraccion: ley superior) ----------------
def _llm(sistema, user, max_tokens=500):
    try:
        import egm as _eg
        return _eg._llm(sistema, user, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001
        return ""


def _jcode(prompt, timeout=180):
    if not hay_jcode():
        return ""
    e = dict(os.environ)
    e["JCODE_NO_TELEMETRY"] = "1"
    e["PATH"] = os.path.expanduser("~/.local/bin") + ":" + e.get("PATH", "")
    try:
        for ln in open("/workspace/.env.voz"):
            if "=" in ln and not ln.strip().startswith("#"):
                k, val = ln.split("=", 1)
                e.setdefault(k.strip(), val.strip().strip('"'))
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


def _grupos(min_comun=2, min_tam=2):
    """Agrupa leyes por CONCEPTOS compartidos (componentes conexas del grafo de
    vinculos). Cada grupo con >= `min_tam` leyes es candidato a ley superior."""
    lista = _leer()
    con = {r.get("id"): _conceptos(r) for r in lista}
    ids = [r.get("id") for r in lista]
    visto = set()
    grupos = []
    for rid in ids:
        if rid in visto:
            continue
        comp = [rid]
        visto.add(rid)
        i = 0
        while i < len(comp):
            a = comp[i]; i += 1
            for oid in ids:
                if oid in visto:
                    continue
                if len(con[a] & con[oid]) >= min_comun:
                    visto.add(oid); comp.append(oid)
        if len(comp) >= min_tam:
            grupos.append(comp)
    return grupos


def _insumo_web(consulta):
    """Trae material de la web como INSUMO (no para copiar): datos y contextos que
    el goldfish REFORMULA con su razonamiento. Devuelve texto corto ('' si falla)."""
    try:
        import egm as _eg
        return (_eg._web(consulta) or "")[:1200]
    except Exception:  # noqa: BLE001
        return ""


def _ley_superior(hijas, usar_web=True):
    """Los goldfish FORMULAN (con su propio razonamiento) un PRINCIPIO SUPERIOR que
    unifica las hijas. NO copian nombres de leyes reales: describen el MECANISMO
    comun con sus palabras (lo pidio el usuario). Devuelve un dict o None.
    """
    detalle = "\n".join(
        f"- {h.get('regla')}: {h.get('formula') or ''} ({h.get('cuando') or ''})"
        for h in hijas)
    # INSUMO web (opcional): solo para pensar mejor, NO para copiar.
    insumo = ""
    if usar_web:
        temas = " ".join(str(h.get("regla") or "") for h in hijas[:4])
        insumo = _insumo_web(temas[:120])
    prompt_web = (f"\n\nMATERIAL DE REFERENCIA (insumo; NO lo copies, reformulá con "
                  f"tu razonamiento):\n{insumo}" if insumo else "")
    r = _llm(
        "Sos un GOLDFISH que RAZONA por su cuenta. Te doy varias reglas que "
        "descubriste. Tu tarea: DESCUBRI el MECANISMO COMUN y formular un principio "
        "SUPERIOR que las unifique. Podes COMBINAR: si una ley conocida (Bayes, "
        "TLC, linealidad, conservacion...) encaja de verdad, nombrala; PERO tambien "
        "aporta TU PROPIA formulacion con TUS PALABRAS (un nombre propio/descriptivo, "
        "ej: 'Regla del Peso que se Reparte') y explica el mecanismo con tu "
        "razonamiento. Mejor si COMBINAS lo real con lo tuyo. Explica POR QUE el "
        "principio implica a cada regla. Responde SOLO JSON: "
        '{"regla":"<nombre (real y/o propio)>","formula":"<expresion general>",'
        '"cuando":"<que abarca>","implica":"<por que las implica, con tu razonamiento>",'
        '"base_real":"<la ley real conocida que usa, si hay>"}',
        f"TUS REGLAS A UNIFICAR:\n{detalle}{prompt_web}", max_tokens=500)
    if not r:
        return None
    m = re.search(r"\{.*\}", r, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def _ley_inferior(ley, usar_web=True):
    """BAJAR: de una ley, deriva una ley INFERIOR (un caso concreto/particular) con
    el propio razonamiento del goldfish. Devuelve un dict o None."""
    detalle = (f"{ley.get('regla')}: {ley.get('formula') or ''} "
               f"({ley.get('cuando') or ''})")
    insumo = _insumo_web(str(ley.get("regla") or "")[:100]) if usar_web else ""
    prompt_web = (f"\n\nMATERIAL DE REFERENCIA (insumo; NO copiar, reformulá):\n{insumo}"
                  if insumo else "")
    r = _llm(
        "Sos un GOLDFISH que RAZONA. Te doy una regla general. BAJA a una regla "
        "INFERIOR: un CASO PARTICULAR o una consecuencia CONCRETA que se desprende "
        "de ella, con TUS PALABRAS (sin nombres de teoremas de manual). Explica de "
        "que caso concreto habla. Responde SOLO JSON: "
        '{"regla":"<nombre del caso concreto>","formula":"<expresion particular>",'
        '"cuando":"<en que caso aplica>","porque":"<como se desprende de la general>"}',
        f"REGLA GENERAL:\n{detalle}{prompt_web}", max_tokens=400)
    if not r:
        return None
    m = re.search(r"\{.*\}", r, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def _verificar_jcode(superior, hijas):
    """jcode ESCRIBE y CORRE un test que comprueba que la ley superior IMPLICA a
    las hijas (sobre ejemplos numericos). Deja el veredicto en un .out."""
    if not hay_jcode():
        return None
    import uuid
    base = f"/tmp/sup_{uuid.uuid4().hex[:8]}"
    hs = "\n".join(f"- {h.get('regla')}: {h.get('formula') or ''}" for h in hijas)
    prompt = (
        f"Escribi un script Python AUTOCONTENIDO en {base}.py que VERIFIQUE que la "
        "LEY SUPERIOR IMPLICA a las leyes HIJAS, probando MUCHOS valores numericos "
        f"(>=200). Despues EJECUTALO con python3 y guarda la salida en {base}.out. "
        "Si la superior implica a TODAS las hijas, imprimi 'PASA'; si alguna no se "
        "desprende, imprimi 'FALLA: <motivo>'. Si la superior y las hijas son "
        "EQUIVALENTES (implicacion BIDIRECCIONAL), imprimi 'EQUIVALENTE'. Si no se "
        "puede verificar numericamente (es cualitativa), imprimi 'NO-VERIFICABLE'. "
        "Cuando termines, responde SOLO 'LISTO'.\n\n"
        f"LEY SUPERIOR: {superior.get('regla')} | {superior.get('formula')}\n"
        f"HIJAS:\n{hs}")
    _jcode(prompt, timeout=180)
    salida = ""
    for cand in (base + ".out", base + ".py.out"):
        try:
            salida = open(cand, encoding="utf-8", errors="replace").read()
            if salida.strip():
                break
        except OSError:
            continue
    if not salida.strip():
        try:
            r = subprocess.run([sys.executable, base + ".py"],
                               capture_output=True, text=True, timeout=60)
            salida = ((r.stdout or "") + (r.stderr or "")).strip()
        except Exception:  # noqa: BLE001
            salida = ""
    if not salida.strip():
        return None
    up = salida.upper()
    if "NO-VERIFICABLE" in up or "NO VERIFICABLE" in up:
        return {"ok": None, "motivo": "no verificable numericamente",
                "metodo": "jcode", "salida": salida[:300]}
    if "EQUIVALENTE" in up and "FALLA" not in up:
        return {"ok": True, "equivalente": True,
                "motivo": "equivalencia bidireccional (jcode)", "metodo": "jcode",
                "salida": salida[:300]}
    ok = "PASA" in up and "FALLA" not in up
    return {"ok": ok, "motivo": salida[:200], "metodo": "jcode",
            "salida": salida[:300]}


def subir(max_grupos=3, verificar=True, usar_web=True):
    """ABSTRACCION HACIA ARRIBA: por cada grupo de leyes vinculadas, propone una
    LEY SUPERIOR que las unifique, la guarda como PADRE y les pone el padre a las
    hijas (sube el nivel). jcode verifica que la superior implica a las hijas.

    Devuelve {"creadas":[...], "grupos":n}.
    """
    import matematicas as _mat
    grupos = _grupos()
    creadas = []
    for comp in grupos[:max_grupos]:
        lista = _leer()
        porid = {r.get("id"): r for r in lista}
        hijas = [porid[i] for i in comp if i in porid]
        if len(hijas) < 2:
            continue
        sup = _ley_superior(hijas, usar_web=usar_web)
        if not sup or not sup.get("regla"):
            continue
        ver = _verificar_jcode(sup, hijas) if verificar else None
        # Guardo la ley superior (nivel 0, sin padre) y le cuelgo las hijas.
        padre = _mat.guardar(str(sup["regla"]), str(sup.get("formula", "")),
                             str(sup.get("cuando", "")), fuente="ley-superior",
                             tipo="matematica")
        if not padre:
            continue
        # OJO: la ley superior NO puede ser hija de si misma. Saco su id del grupo.
        pid = padre.get("id")
        comp = [x for x in comp if x != pid]
        # Las hijas pasan a colgar de la superior (suben de nivel).
        lista = _leer()
        for r in lista:
            if r.get("id") in comp and not r.get("padre"):
                r["padre"] = pid
        # Guardo el motivo de la abstraccion + el veredicto en la ley superior.
        for r in lista:
            if r.get("id") == padre.get("id"):
                r["cuando"] = (str(sup.get("cuando", "")) +
                               (" | implica: " + str(sup.get("implica", ""))
                                if sup.get("implica") else ""))[:200]
                r["hijas_unificadas"] = comp
                # COMBINACION (lo pidio el usuario): guardo la ley REAL de base, si
                # el goldfish uso una, ademas de su formulacion propia.
                if sup.get("base_real"):
                    r["base_real"] = str(sup.get("base_real"))[:120]
                if ver:
                    r["verificacion"] = ver
        _mat._recalcular_niveles(lista)
        _mat._escribir(lista)
        creadas.append({"regla": padre.get("regla"), "id": padre.get("id"),
                        "hijas": [porid[i].get("regla") for i in comp if i in porid],
                        "verificacion": ver})
    return {"creadas": creadas, "grupos": len(grupos)}


def bajar(max_leyes=3, por_ley=1, verificar=False, usar_web=True):
    """BAJAR: de las leyes MAS GENERALES (nivel bajo, sin padre o nivel 0) deriva
    leyes INFERIORES (casos concretos) que cuelgan de ellas. Asi el descubrimiento
    va en AMBAS direcciones (lo pidio el usuario): subir (unificar) Y bajar
    (particularizar).

    Devuelve {"creadas":[...]}.
    """
    import matematicas as _mat
    lista = _leer()
    # Candidatas: las mas generales (nivel 0) y con mas vinculos (mas centrales).
    cand = [r for r in lista if r.get("nivel", 0) == 0 and not r.get("padre")]
    cand.sort(key=lambda r: len(r.get("vinculos") or []), reverse=True)
    creadas = []
    for base in cand[:max_leyes]:
        for _ in range(por_ley):
            inf = _ley_inferior(base, usar_web=usar_web)
            if not inf or not inf.get("regla"):
                continue
            hija = _mat.guardar(str(inf["regla"]), str(inf.get("formula", "")),
                                str(inf.get("cuando", "")), fuente="ley-inferior",
                                padre=base.get("id", ""), tipo=base.get("tipo", "matematica"))
            if not hija:
                continue
            lista2 = _leer()
            for r in lista2:
                if r.get("id") == hija.get("id"):
                    r["deriva_de"] = base.get("id")
                    r["razon"] = str(inf.get("porque", ""))[:200]
            _mat._recalcular_niveles(lista2)
            _mat._escribir(lista2)
            creadas.append({"regla": hija.get("regla"), "padre": base.get("regla"),
                            "razon": str(inf.get("porque", ""))[:150]})
    return {"creadas": creadas}


def render_bajar(r):
    """Texto legible del resultado de `bajar`."""
    if not r or not r.get("creadas"):
        return "🔽 No baje leyes nuevas (probá de nuevo)."
    out = [f"🔽 LEYES INFERIORES creadas ({len(r['creadas'])}):"]
    for c in r["creadas"]:
        out.append(f"\n- {c['regla']}")
        out.append(f"    deriva de: {c['padre']}")
        if c.get("razon"):
            out.append(f"    porque: {c['razon']}")
    return "\n".join(out)


def ciclo(max_grupos=2, max_bajar=2, verificar=True, usar_web=True):
    """CICLO DE DESCUBRIMIENTO en AMBAS direcciones (lo pidio el usuario):
    1. VINCULAR (conecta las leyes).
    2. SUBIR (unifica grupos en leyes superiores).
    3. BAJAR (deriva casos concretos de las generales).
    Asi la jerarquia crece hacia arriba Y hacia abajo en cada corrida.
    """
    nv = vincular()
    up = subir(max_grupos=max_grupos, verificar=verificar, usar_web=usar_web)
    dn = bajar(max_leyes=max_bajar, por_ley=1, usar_web=usar_web)
    return {"vinculos": nv, "subir": up, "bajar": dn, "estado": estado()}


def render_ciclo(r):
    out = [f"🔁 CICLO DE DESCUBRIMIENTO (vinculos: {r.get('vinculos', 0)})",
           render(r.get("subir") or {}),
           render_bajar(r.get("bajar") or {}),
           "", r.get("estado", "")]
    return "\n".join(out)


def render(r):
    """Texto legible del resultado de `subir`."""
    if not r:
        return "no pude subir leyes"
    out = [f"🔗 LEYES SUPERIORES (grupos detectados: {r.get('grupos', 0)})"]
    if not r.get("creadas"):
        out.append("(no encontre grupos para unificar)")
        return "\n".join(out)
    for c in r["creadas"]:
        out.append(f"\n== LEY SUPERIOR: {c['regla']} ==")
        out.append("  unifica: " + ", ".join(c["hijas"]))
        v = c.get("verificacion")
        if v:
            estado = ("VERIFICADA (jcode)" if v.get("ok") else
                      "NO VERIFICABLE" if v.get("ok") is None else "FALLO la verificacion")
            out.append(f"  jcode: {estado} — {str(v.get('motivo',''))[:120]}")
    return "\n".join(out)


def estado():
    """Resumen de vinculos y jerarquia (para el comando /leyes estado)."""
    lista = _leer()
    nv = sum(len(r.get("vinculos") or []) for r in lista)
    conpadre = sum(1 for r in lista if r.get("padre"))
    niveles = {}
    for r in lista:
        niveles[r.get("nivel", 0)] = niveles.get(r.get("nivel", 0), 0) + 1
    return (f"leyes: {len(lista)} | vinculos: {nv} | con padre: {conpadre}\n"
            f"niveles: {dict(sorted(niveles.items()))}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "estado"
    if cmd == "vincular":
        print("vinculos creados:", vincular())
    elif cmd == "subir":
        print(render(subir()))
    elif cmd == "bajar":
        print(render_bajar(bajar()))
    elif cmd == "ciclo":
        print(render_ciclo(ciclo()))
    elif cmd == "arbol":
        import matematicas as _m
        print(_m.arbol())
    else:
        print(estado())
