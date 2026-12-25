"""METODO DE VERIFICACION: paneles que PROPONEN y una HERRAMIENTA RIGUROSA VERIFICA.

IDEA (del usuario): "aplicar alguna herramienta que ayude al flujo de los paneles
que sirva tambien en temas aparte de lo estrictamente codigo... que ayude a
descubrir leyes matematicas a planteles jcode goldfish".

EL PROBLEMA: los paneles (goldfish) OPINAN, pero "opinion" no es prueba. Para que
un descubrimiento valga, algo tiene que VERIFICARLO de forma rigurosa.

LA CLAVE: hay una herramienta DISTINTA para cada TIPO de asunto, pero el METODO es
el MISMO (proponer -> verificar -> guardar). Igual que ast-grep verifica CODIGO,
estas verifican MATEMATICA y LOGICA de verdad (no probando numeros al azar):

  * SYMPY  (matematica simbolica): demuestra identidades/sumas/limites de forma
    EXACTA. Ej: sum_{k=1..n}(2k-1) - n^2 == 0 -> True. Caza las leyes falsas.
  * Z3     (solver SMT): decide si una FORMULA LOGICA es valida (tautologia) o da
    un CONTRAEJEMPLO. Ej: Modus Ponens valido; "necesariamente" invalido.
  * ast-grep (AST): verifica la ESTRUCTURA del codigo (metodo_ast.py).

Asi el flujo de los paneles sirve para CUALQUIER tema, no solo codigo.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, "/workspace/tgbot")

JCODE = os.path.expanduser("~/.local/bin/jcode")


def hay(herramienta):
    try:
        if herramienta == "sympy":
            import sympy  # noqa: F401
            return True
        if herramienta == "z3":
            import z3  # noqa: F401
            return True
        if herramienta == "ast-grep":
            import codigo_ast as _ca
            return _ca.hay_ast_grep()
    except Exception:  # noqa: BLE001
        return False
    return False


def hay_jcode():
    return os.path.isfile(JCODE)


def _llm(sistema, user, max_tokens=400):
    try:
        import egm as _eg
        return _eg._llm(sistema, user, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001
        return ""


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


# ==================== VERIFICADORES (uno por tipo de asunto) ====================

def _verificar_sympy(codigo):
    """SYMPY: corre un script que DEBE imprimir 'VERDADERO' o 'FALSO'/'CONTRAEJEMPLO'.

    El codigo usa sympy para DEMOSTRAR (simplify/solve/summation), no para probar
    numeros al azar. Devuelve {"ok", "detalle", "metodo"}.
    """
    if not codigo:
        return {"ok": False, "detalle": "sin codigo", "metodo": "sympy"}
    arnes = (
        "import sympy as sp\n"
        "import sympy\n"
        "try:\n"
        + "\n".join("    " + ln for ln in codigo.splitlines()) + "\n"
        "except Exception as _e:\n"
        "    print('ERROR', repr(_e))\n")
    try:
        r = subprocess.run([sys.executable, "-c", arnes],
                           capture_output=True, text=True, timeout=60)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        up = out.upper()
        ok = "VERDADERO" in up and "FALSO" not in up
        return {"ok": ok, "detalle": out[-300:], "metodo": "sympy (simbolico)"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detalle": repr(exc), "metodo": "sympy"}


def _verificar_z3(codigo):
    """Z3: corre un script que DEBE imprimir 'VALIDO' o 'INVALIDO: <contraejemplo>'."""
    if not codigo:
        return {"ok": False, "detalle": "sin codigo", "metodo": "z3"}
    arnes = (
        "import z3\n"
        "from z3 import *\n"
        "try:\n"
        + "\n".join("    " + ln for ln in codigo.splitlines()) + "\n"
        "except Exception as _e:\n"
        "    print('ERROR', repr(_e))\n")
    try:
        r = subprocess.run([sys.executable, "-c", arnes],
                           capture_output=True, text=True, timeout=60)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        up = out.upper()
        ok = "VALIDO" in up and "INVALIDO" not in up
        return {"ok": ok, "detalle": out[-300:], "metodo": "z3 (SMT)"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detalle": repr(exc), "metodo": "z3"}


# ==================== EL METODO (igual que leyes, pero general) ====================

def plantel(asunto, n=3):
    try:
        import swarm as _sw
        return _sw.plantel(asunto, n=n)
    except Exception:  # noqa: BLE001
        return [{"nombre": "Matematico", "persona": "busca la estructura formal"},
                {"nombre": "Logico", "persona": "busca la validez formal"},
                {"nombre": "Esceptico", "persona": "busca el contraejemplo"}][:n]


def _tipo_de(asunto):
    """Decide QUE verificador corresponde al asunto (sin hardcodear la respuesta)."""
    t = (asunto or "").lower()
    if any(k in t for k in ("silogismo", "logica", "lógica", "valido", "válido",
                            "implica", "razonamiento", "deduc", "modus")):
        return "z3"
    if any(k in t for k in ("codigo", "código", "funcion", "estructura", "ast",
                            "refactor", "bug")):
        return "ast-grep"
    return "sympy"     # por defecto: matematica


def _pedir_propuesta(asunto, equipo, tipo):
    """Cada goldfish propone una CONJETURA VERIFICABLE en el lenguaje del verificador."""
    if tipo == "sympy":
        sistema = (
            "Sos un MATEMATICO. Proponé UNA CONJETURA verificable sobre el asunto, "
            "en forma de SCRIPT PYTHON con sympy que IMPRIMA 'VERDADERO' si se "
            "demuestra o 'FALSO' si no. Usa sp.simplify/sp.summation/sp.solve "
            "(DEMOSTRACION simbolica, NO probar numeros al azar). Define TODOS "
            "los simbolos con sp.symbols, incluso el indice de la suma. "
            "Responde SOLO JSON: {\"nombre\":\"...\",\"afirma\":\"...\","
            "\"codigo\":\"import sympy as sp\\n...\"}")
    elif tipo == "z3":
        sistema = (
            "Sos un LOGICO. Proponé UNA FORMA de razonamiento y escribi un SCRIPT "
            "PYTHON con z3 que IMPRIMA 'VALIDO' si es tautologia o "
            "'INVALIDO: <contraejemplo>' si no. Usa z3.Solver + z3.Bool/Int. "
            "Responde SOLO JSON: {\"nombre\":\"...\",\"afirma\":\"...\","
            "\"codigo\":\"from z3 import *\\n...\"}")
    else:
        sistema = (
            "Sos un INGENIERO. Proponé UN PATRON ast-grep que investigue el asunto "
            "en el codigo. Comodines: $VAR y $$$ARGS ('$$' NO existe). "
            "Responde SOLO JSON: {\"nombre\":\"...\",\"patron\":\"...\","
            "\"espera\":\"existe\"}")
    consultas = [(sistema, f"ASUNTO: {asunto}") for _g in equipo]
    try:
        import egm as _eg
        resp = _eg._llm_batch(consultas, max_tokens=900)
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
        p = {"goldfish": g["nombre"], "nombre": str(d.get("nombre") or "")[:80],
             "afirma": str(d.get("afirma") or "")[:200],
             "codigo": str(d.get("codigo") or ""),
             "patron": str(d.get("patron") or ""),
             "espera": str(d.get("espera") or "existe")}
        if (tipo in ("sympy", "z3") and p["codigo"]) or (tipo == "ast-grep" and p["patron"]):
            props.append(p)
    return props


def _reparar(asunto, prop, tipo, error):
    """Si el script fallo, pide UNA correccion con el error a la vista."""
    sistema = (
        "Sos un programador cientifico. Tu script fallo al ejecutarse. Corregilo. "
        "Devolve SOLO JSON: {\"codigo\":\"<script completo>\"}. Define todos los "
        "simbolos (sp.symbols / z3.Bool) antes de usarlos. No cambies la conjetura.")
    user = ("ASUNTO: %s\nTIPO: %s\nCODIGO:\n%s\nERROR:\n%s"
            % (asunto, tipo, (prop.get("codigo") or "")[:2500], str(error)[:600]))
    try:
        txt = _llm(sistema, user, 900)
    except Exception:  # noqa: BLE001
        return ""
    m = re.search(r"\{.*\}", txt or "", re.S)
    if not m:
        return ""
    try:
        return str(json.loads(m.group(0)).get("codigo") or "")
    except ValueError:
        return ""


def _verificar(prop, tipo, ruta="/workspace/tgbot"):
    if tipo == "sympy":
        return _verificar_sympy(prop["codigo"])
    if tipo == "z3":
        return _verificar_z3(prop["codigo"])
    # ast-grep
    try:
        import codigo_ast as _ca
        hall = _ca.buscar(prop["patron"], ruta)
        existe = len(hall) > 0
        ok = existe if prop.get("espera") == "existe" else not existe
        return {"ok": ok, "detalle": f"{len(hall)} hallazgo(s)",
                "metodo": "ast-grep (estructura)", "hallazgos": hall[:4]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detalle": repr(exc), "metodo": "ast-grep"}


def investigar(asunto, n_equipo=3, guardar=True):
    """EL METODO GENERAL: paneles proponen -> herramienta rigurosa verifica -> guarda.

    Elige el verificador segun el asunto (sympy/z3/ast-grep). Sirve para CUALQUIER
    tema, no solo codigo.
    """
    tipo = _tipo_de(asunto)
    equipo = plantel(asunto, n=n_equipo)
    props = _pedir_propuesta(asunto, equipo, tipo)
    hallazgos = []
    for p in props:
        v = _verificar(p, tipo)
        intentos = 0
        while (not v["ok"] and intentos < 2 and p.get("codigo")
               and any(x in str(v.get("detalle", "")).upper()
                       for x in ("ERROR", "FALSO", "INVALIDO"))):
            corregido = _reparar(asunto, p, tipo, v.get("detalle"))
            if not corregido or corregido.strip() == p["codigo"].strip():
                break
            p["codigo"] = corregido
            p["reparado"] = True
            v = _verificar(p, tipo)
            intentos += 1
        hallazgos.append({**p, "verificacion": v})
    verificados = [h for h in hallazgos if h["verificacion"]["ok"]]
    if guardar and verificados:
        try:
            import mejora as _mej
            for h in verificados[:4]:
                _mej._agregar_leccion(
                    f"- ({tipo.upper()}) {h['goldfish']}: {h['afirma'][:100]} "
                    f"[verificado por {h['verificacion']['metodo']}]")
        except Exception:  # noqa: BLE001
            pass
        try:
            import acervo_compartido
            for h in verificados[:4]:
                acervo_compartido.guardar(
                    "logica" if tipo == "z3" else "ley",
                    "%s (verificado con %s)" % (
                        h.get("afirma") or h.get("nombre"),
                        h["verificacion"]["metodo"]),
                    "descubrimiento:" + tipo, nivel=2, cosechar=False)
        except Exception:  # noqa: BLE001
            pass
    return {"asunto": asunto, "tipo": tipo, "equipo": equipo,
            "hallazgos": hallazgos, "verificados": len(verificados),
            "propuestos": len(props)}


def render(r):
    if not r:
        return "no pude investigar"
    _nombres = {"sympy": "SYMPY (matematica simbolica)", "z3": "Z3 (logica formal)",
                "ast-grep": "AST-GREP (estructura de codigo)"}
    out = [f"🔬 METODO DE VERIFICACION — asunto: {r['asunto']}",
           f"   verificador: {_nombres.get(r['tipo'], r['tipo'])}",
           f"   plantel: {', '.join(g['nombre'] for g in r.get('equipo', []))}",
           f"   propuestas: {r.get('propuestos', 0)} | verificadas: {r.get('verificados', 0)}"]
    for h in r.get("hallazgos", []):
        v = h["verificacion"]
        marca = "✅" if v["ok"] else "❌"
        out.append(f"\n{marca} {h['goldfish']}: {h.get('nombre') or h.get('patron')}")
        if h.get("afirma"):
            out.append(f"    afirma: {h['afirma'][:140]}")
        out.append(f"    {v['metodo']}: {str(v.get('detalle'))[:160]}")
    return "\n".join(out)


if __name__ == "__main__":
    a = " ".join(sys.argv[1:]) or "suma de los primeros n impares"
    print(render(investigar(a)))
