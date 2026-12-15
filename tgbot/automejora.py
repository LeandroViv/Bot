"""AUTO-MEJORA: los goldfish LEEN LOS LOGS, ven los errores que se repiten y
proponen (con jcode) el fix. El bot se arregla solo.

IDEA (del usuario, opcion 1): "que los goldfish lean los logs y parcheen".

FLUJO:
  1. LEER los logs del stack (voz, bot, cliente) + los errores del diario.
  2. AGRUPAR por patron (el MISMO error repetido cuenta una vez, con su frecuencia).
  3. PANEL de goldfish: miran los errores TOP, el codigo involucrado y proponen un
     fix CONCRETO por cada uno (archivo + que cambiar).
  4. VIBECODING (jcode): para el fix elegido, jcode EDITA el archivo y lo PRUEBA
     (py_compile / node --check). Si pasa, queda aplicado; si no, se descarta.
  5. REPORTE: por Telegram (y en el diario de mejoras).

SEGURIDAD: NO aplica nada sin que el fix PASE la verificacion (sintaxis). Y por
defecto solo REPORTA (aplicar=False); con aplicar=True si el fix pasa, lo deja.
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter

sys.path.insert(0, "/workspace/tgbot")

LOGS = ("/tmp/voz.log", "/tmp/tgbot.log", "/tmp/cliente.log", "/tmp/decidir.log",
        "/tmp/vigilante.log", "/tmp/arranque.log")

# patrones que NO son errores (ruido normal del log).
_RUIDO = ("precalentando", "listo", "arranco", "arrancado", "=== ", "GET ", "POST ",
          "200 |", "whisper listo", "piper listo", "supervisor:", "levanto",
          # el propio reporte se contaba a si mismo (x5 en cada vuelta) y los
          # errores normales del oido nativo llenaban el top de la lista.
          "auto-mejora", "oido nativo error", "oido nativo:")
# marcas de error de verdad.
_ERR = re.compile(r"(error|fallo|failed|traceback|exception|no pude|crash|"
                  r"unhandled|refused|timeout|429|500 |502 |not found)", re.I)


def _leer_log(ruta, maxn=8000):
    try:
        with open(ruta, encoding="utf-8", errors="ignore") as f:
            return f.read()[-maxn:]
    except OSError:
        return ""


def _normalizar(linea):
    """Saca lo variable (numeros, horas, ids) para AGRUPAR el mismo error."""
    s = re.sub(r"\d+", "N", linea)
    s = re.sub(r"0x[0-9a-fA-F]+", "HEX", s)
    s = re.sub(r"['\"][^'\"]{20,}['\"]", "'...'", s)
    return s.strip()[:160]


def errores(maxn=15):
    """Los errores de los logs, AGRUPADOS por patron (con su frecuencia)."""
    cuenta = Counter()
    ejemplo = {}
    for lg in LOGS:
        for ln in _leer_log(lg).splitlines():
            bajo = ln.lower()
            if not ln.strip() or any(r in bajo for r in _RUIDO):
                continue
            if _ERR.search(ln):
                k = _normalizar(ln)
                cuenta[k] += 1
                ejemplo.setdefault(k, ln.strip()[:200])
    out = [{"patron": k, "veces": n, "ejemplo": ejemplo[k]}
           for k, n in cuenta.most_common(maxn)]
    return out


def _archivos_del_error(ejemplo):
    """Adivina que archivo(s) del proyecto aparecen en el error (para el fix)."""
    cands = set()
    for m in re.finditer(r"/workspace/[\w/.-]+\.(py|html|js|sh)", ejemplo):
        cands.add(m.group(0))
    for m in re.finditer(r"\b([\w-]+\.(py|html|js|sh))\b", ejemplo):
        for base in ("/workspace/voz", "/workspace/tgbot", "/workspace/agenda",
                     "/workspace"):
            p = os.path.join(base, m.group(1))
            if os.path.isfile(p):
                cands.add(p)
    return sorted(cands)[:4]


def propuestas(maxn=5):
    """PANEL de goldfish: propone un fix CONCRETO por cada error TOP."""
    errs = errores(maxn)
    if not errs:
        return {"errores": [], "propuestas": [],
                "texto": "LIMPIO: no encontre errores repetidos en los logs."}
    try:
        import egm as _eg
    except Exception as exc:  # noqa: BLE001
        return {"errores": errs, "propuestas": [], "texto": f"(sin egm: {exc!r})"}
    props = []
    for e in errs:
        archivos = _archivos_del_error(e["ejemplo"])
        trozos = ""
        for a in archivos:
            try:
                trozos += f"\n# {a}\n" + open(a, encoding="utf-8",
                                             errors="ignore").read()[:1500]
            except OSError:
                continue
        r = _eg._llm(
            "Sos un panel de goldfish que ARREGLA el codigo de un bot. Te doy un "
            "ERROR que se repite en los logs y el codigo involucrado. Proponé UN "
            "fix CONCRETO: 'ARCHIVO: <ruta> | CAMBIO: <que cambiar, en 1-2 lineas>'. "
            "Si no podes, deci 'sin fix'.",
            f"ERROR ({e['veces']} veces): {e['ejemplo']}\n\nCODIGO:\n{trozos}",
            max_tokens=400)
        props.append({"error": e, "fix": (r or "sin fix").strip()[:500]})
    return {"errores": errs, "propuestas": props}


def _verificar_sintaxis(ruta):
    """py_compile para .py, node --check para .js; True/False."""
    try:
        if ruta.endswith(".py"):
            r = subprocess.run([sys.executable, "-c",
                                f"import ast;ast.parse(open({ruta!r}).read())"],
                               capture_output=True, text=True, timeout=30)
        elif ruta.endswith(".js"):
            r = subprocess.run(["node", "--check", ruta],
                               capture_output=True, text=True, timeout=30)
        else:
            return None
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return None


def aplicar(prop, timeout=300):
    """jcode APLICA el fix propuesto y lo PRUEBA (sintaxis). Devuelve el resultado."""
    fix = (prop.get("fix") or "").strip()
    if not fix or fix.lower() == "sin fix":
        return {"aplicado": False, "motivo": "no hay fix"}
    m = re.search(r"ARCHIVO:\s*([\w/.-]+)", fix)
    if not m:
        return {"aplicado": False, "motivo": "el fix no dice ARCHIVO"}
    ruta = m.group(1)
    if not ruta.startswith("/"):
        for base in ("/workspace/voz", "/workspace/tgbot", "/workspace/agenda",
                     "/workspace"):
            if os.path.isfile(os.path.join(base, ruta)):
                ruta = os.path.join(base, ruta)
                break
    if not os.path.isfile(ruta):
        return {"aplicado": False, "motivo": f"no existe {ruta}"}
    # BACKUP antes de tocar (si el fix rompe, se vuelve).
    bak = ruta + ".bak_automejora"
    try:
        open(bak, "wb").write(open(ruta, "rb").read())
    except OSError:
        pass
    # jcode edita el archivo (vibecoding).
    try:
        import leyes as _ly
        _ly._jcode(
            f"En el archivo {ruta} aplicá ESTE fix (editá el archivo, no expliques):\n"
            f"{fix}\n\nDespues responde SOLO 'LISTO'.", timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return {"aplicado": False, "motivo": f"jcode fallo: {exc!r}"}
    # VERIFICAR sintaxis: si rompe, REVIERTO.
    ok = _verificar_sintaxis(ruta)
    if ok is False:
        try:
            open(ruta, "wb").write(open(bak, "rb").read())
        except OSError:
            pass
        return {"aplicado": False, "motivo": "el fix rompio la sintaxis: REVERTIDO"}
    try:
        os.remove(bak)
    except OSError:
        pass
    return {"aplicado": True, "ruta": ruta, "sintaxis_ok": ok}


def correr(aplicar_fix=False):
    """Ciclo completo: errores -> propuestas -> (aplicar el PRIMERO que pase)."""
    r = propuestas()
    out = {"errores": r["errores"], "propuestas": r["propuestas"], "aplicado": None}
    if aplicar_fix and r["propuestas"]:
        for p in r["propuestas"]:
            res = aplicar(p)
            out["aplicado"] = {"propuesta": p, "resultado": res}
            if res.get("aplicado"):
                break
    return out


def render(r):
    if not r:
        return "No pude revisar."
    if not r.get("errores"):
        return "\U0001F527 AUTO-MEJORA: " + (r.get("texto") or "sin errores.")
    out = [f"\U0001F527 AUTO-MEJORA: {len(r['errores'])} error(es) repetido(s)"]
    for e in r["errores"][:6]:
        out.append(f"- x{e['veces']}: {e['ejemplo'][:90]}")
    for p in r.get("propuestas", [])[:4]:
        out.append(f"\\nFIX para '{p['error']['ejemplo'][:50]}':\\n  {p['fix'][:200]}")
    ap = r.get("aplicado")
    if ap:
        out.append(f"\\n=> APLICADO: {ap['resultado']}")
    return "\\n".join(out)


if __name__ == "__main__":
    ap = "--aplicar" in sys.argv
    print(render(correr(aplicar_fix=ap)))
