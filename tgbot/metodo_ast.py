"""METODO AST-GREP: paneles de goldfish que PROPONEN y se VERIFICAN con estructura.

IDEA (del usuario): "el ast-grep aplica a cualquier cosa; lo podemos integrar como
METODO en cualquier pensamiento al de goldfish y jcode, tipo el de las leyes
matematicas: que laburen los paneles revisados por ast-grep con ese metodo".

EL METODO (igual que leyes.py, pero la verificacion es ESTRUCTURAL):
  1. PLANTEL: los goldfish del asunto los PROPONE el modelo (sin lista fija).
  2. PROPONEN: cada goldfish da una PROPUESTA concreta (una regla, un arreglo, un
     patron de codigo) en JSON.
  3. ast-grep VERIFICA LA ESTRUCTURA: en vez de "correr un test numerico", se
     comprueba con ast-grep que la propuesta EXISTE / NO EXISTE / SE CUMPLE en el
     codigo REAL, por ESTRUCTURA (AST), no por texto.
  4. jcode CIERRA: si la propuesta es un ARREGLO, jcode lo aplica y se re-verifica
     con ast-grep (el patron viejo ya no aparece, el nuevo si).
  5. Se GUARDA el hallazgo verificado (acervo) -> alimenta el razonamiento.

Sirve para CUALQUIER tema: "donde se gasta el modelo", "por que la agenda
remite a fechas viejas", "que funciones no tienen docstring", etc.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, "/workspace/tgbot")

JCODE = os.path.expanduser("~/.local/bin/jcode")


def hay_ast_grep():
    try:
        import codigo_ast as _ca
        return _ca.hay_ast_grep()
    except Exception:  # noqa: BLE001
        return False


def hay_jcode():
    return os.path.isfile(JCODE)


# ---------------- 1) PLANTEL (los propone el modelo) ----------------
def plantel(asunto, n=3):
    """Los goldfish para ESTE asunto (via egm; respaldo generico)."""
    try:
        import swarm as _sw
        return _sw.plantel(asunto, n=n)
    except Exception:  # noqa: BLE001
        return [{"nombre": "Ingeniero", "persona": "mira la estructura del codigo"},
                {"nombre": "Esceptico", "persona": "busca lo que puede fallar"},
                {"nombre": "Arquitecto", "persona": "mira el diseno global"}][:n]


# ---------------- 2) PROPONEN (patron estructural verificable) ----------------
def _proponer(asunto, equipo, ruta):
    """Cada goldfish propone un PATRON ESTRUCTURAL de ast-grep que demuestre algo
    del asunto. Devuelve [{goldfish, patron, lenguaje, espera, para}]."""
    import egm as _eg
    ctx = ""
    try:
        import codigo_ast as _ca
        ctx = _ca.revisar(ruta)[:900]
    except Exception:  # noqa: BLE001
        pass
    sistema = (
        "Sos un INGENIERO que usa ast-grep (busqueda por ESTRUCTURA de codigo). "
        "Te doy un ASUNTO y lo que YA se ve en el codigo. Proponé UN patron "
        "ESTRUCTURAL de ast-grep que sirva para INVESTIGAR el asunto. Responde "
        "SOLO JSON: "
        '{"patron":"<patron ast-grep, ej _llm($$$A) o $A < $B>",'
        '"lenguaje":"python","espera":"existe"|"no_existe",'
        '"para":"<que demuestra ese patron>"}')
    consultas = [(sistema, f"ASUNTO: {asunto}\n\nLO QUE YA SE VE:\n{ctx}")
                 for _g in equipo]
    try:
        resp = _eg._llm_batch(consultas, max_tokens=300)
    except Exception:  # noqa: BLE001
        resp = [None] * len(equipo)
    props = []
    for g, txt in zip(equipo, resp):
        m = re.search(r"\{.*\}", txt or "", re.S)
        if not m:
            continue
        try:
            d = json.loads(m.group(0))
        except ValueError:
            continue
        patron = str(d.get("patron") or "").strip()
        if not patron or len(patron) > 200:
            continue
        props.append({"goldfish": g["nombre"], "patron": patron,
                      "lenguaje": str(d.get("lenguaje") or "python"),
                      "espera": str(d.get("espera") or "existe"),
                      "para": str(d.get("para") or "")[:200]})
    return props


# ---------------- 3) ast-grep VERIFICA la estructura ----------------
def _verificar(prop, ruta):
    """Corre ast-grep con el patron. La propuesta se CUMPLE si el resultado
    coincide con lo que esperaba (existe/no_existe)."""
    import codigo_ast as _ca
    hall = _ca.buscar(prop["patron"], ruta, prop.get("lenguaje", "python"))
    existe = len(hall) > 0
    espera = prop.get("espera", "existe")
    ok = (existe if espera == "existe" else not existe)
    return {"ok": ok, "existe": existe, "hallazgos": hall[:6],
            "cantidad": len(hall), "metodo": "ast-grep (estructura)"}


# ---------------- 4) jcode aplica el arreglo (si es de codigo) ----------------
def _jcode(prompt, timeout=240):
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


# ---------------- EL METODO COMPLETO ----------------
def investigar(asunto, ruta="/workspace/tgbot", n_equipo=3, guardar=True):
    """METODO: paneles proponen -> ast-grep verifica la estructura -> se guarda.

    Devuelve {"asunto","equipo","hallazgos":[...],"verificados":n}.
    """
    equipo = plantel(asunto, n=n_equipo)
    props = _proponer(asunto, equipo, ruta)
    hallazgos = []
    for p in props:
        v = _verificar(p, ruta)
        hallazgos.append({**p, "verificacion": v})
    verificados = [h for h in hallazgos if h["verificacion"]["ok"]]
    # GUARDAR en el acervo (asi el razonamiento lo usa despues).
    if guardar and verificados:
        try:
            import mejora as _mej
            for h in verificados[:4]:
                _mej._agregar_leccion(
                    f"- (AST) {h['goldfish']}: '{h['patron']}' -> "
                    f"{h['verificacion']['cantidad']} hallazgo(s) en {ruta} "
                    f"({h['para'][:80]})")
        except Exception:  # noqa: BLE001
            pass
    return {"asunto": asunto, "equipo": equipo, "ruta": ruta,
            "hallazgos": hallazgos, "verificados": len(verificados),
            "propuestos": len(props)}


def render(r):
    if not r:
        return "no pude investigar"
    if r.get("error"):
        return f"error: {r['error']}"
    out = [f"🔬 METODO AST-GREP — asunto: {r['asunto']}",
           f"   plantel: {', '.join(g['nombre'] for g in r.get('equipo', []))}",
           f"   propuestas: {r.get('propuestos', 0)} | verificadas: {r.get('verificados', 0)}"]
    for h in r.get("hallazgos", []):
        v = h["verificacion"]
        marca = "✅" if v["ok"] else "❌"
        out.append(f"\n{marca} {h['goldfish']}: {h['patron']!r}")
        out.append(f"    demuestra: {h['para'][:110]}")
        out.append(f"    ast-grep: {v['cantidad']} hallazgo(s) "
                   f"({v['metodo']})")
        for x in v["hallazgos"][:2]:
            import os as _os
            out.append(f"      {_os.path.basename(x['archivo'])}:{x['linea']}  {x['texto'][:60]}")
    return "\n".join(out)


if __name__ == "__main__":
    a = " ".join(sys.argv[1:]) or "donde se gasta el modelo"
    print(render(investigar(a)))
