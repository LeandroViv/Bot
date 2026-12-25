"""AST-GREP para el flujo jcode/goldfish: los goldfish MIRAN EL CODIGO por ESTRUCTURA.

IDEA (del usuario): "revisa si hay alguna herramienta de coding que podamos agregar
de github al flujo jcode goldfish".

QUE APORTA (ast-grep, MIT, 16k estrellas, https://github.com/ast-grep/ast-grep):
  Busca y reemplaza codigo por **ESTRUCTURA (AST)**, no por texto. Un goldfish que
  "mira el codigo" con grep se pierde con comentarios, strings y formato; con ast-grep
  encuentra el PATRON REAL ("llamadas a _llm", "comparaciones de fecha", "except que
  se come el error"...). Es a los goldfish lo que el microscopio al biologo.

POR QUE ESTA Y NO OTRAS (evaluado con la API de GitHub):
  * ast-grep (MIT, Rust, 16.6k): liviano, un binario, 20+ lenguajes. ELEGIDA.
  * aider (Apache-2.0, 50k): buen editor con git, pero PESA y ya tenemos jcode.
  * tree-sitter (MIT, 27k): es la libreria DEBAJO de ast-grep (mas bajo nivel).
  * aichat (MIT, 10k): CLI de chat, no aporta sobre jcode.

USO:
  buscar(patron, ruta)  -> lista de coincidencias con linea y texto
  pistas(ruta)          -> bloque corto con los HALLAZGOS UTILES para el prompt
"""
import json
import os
import shutil
import subprocess
import sys

AST_GREP = shutil.which("ast-grep") or os.path.expanduser("~/.local/bin/ast-grep")


def hay_ast_grep():
    return bool(AST_GREP and os.path.isfile(AST_GREP))


# Patrones que SIRVEN de verdad para revisar un proyecto (estructura, no texto).
PATRONES_UTILES = {
    "llamadas_llm": ("_llm($$$A)", "cuantas veces se pide al modelo (gasto/latencia)"),
    "except_mudo": ("except Exception:\n    pass", "errores que se TRAGAN en silencio"),
    "fecha_como_string": ("$A < $B", "comparaciones (ojo con fechas como texto)"),
    "funciones": ("def $F($$$A): $$$B", "todas las funciones"),
    "sin_docstring": ("def $F($$$A):\n    return $$$B", "funciones de una linea (sin doc)"),
    "imports_requests": ("requests.$M($$$A)", "llamadas HTTP directas"),
    "dict_get_default": ("$D.get($K, $V)", "defaults (posibles bugs de tipo)"),
}


def _correr(patron, ruta, lenguaje="python", limite=40):
    """Corre ast-grep con un patron ESTRUCTURAL. Devuelve [{archivo,linea,texto}]."""
    if not hay_ast_grep():
        return []
    try:
        r = subprocess.run(
            [AST_GREP, "run", "-p", patron, "-l", lenguaje, "--json=stream", ruta],
            capture_output=True, text=True, timeout=60)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for ln in (r.stdout or "").splitlines():
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        out.append({"archivo": d.get("file", ""),
                    "linea": (d.get("range") or {}).get("start", {}).get("line", 0) + 1,
                    "texto": (d.get("text") or "").strip()[:120]})
        if len(out) >= limite:
            break
    return out


def buscar(patron, ruta="/workspace", lenguaje="python"):
    """Busca un patron ESTRUCTURAL en una ruta. Ej: buscar('_llm($$$A)')."""
    return _correr(patron, ruta, lenguaje)


def pistas(ruta="/workspace/tgbot", maxn=3):
    """Hallazgos UTILES para el prompt de un goldfish (codigo real, no texto).

    Junta: excepciones mudas, llamadas al modelo, y comparaciones sospechosas.
    """
    if not hay_ast_grep():
        return ""
    partes = []
    for nombre in ("except_mudo", "llamadas_llm", "fecha_como_string"):
        patron, _desc = PATRONES_UTILES[nombre]
        hall = _correr(patron, ruta, limite=maxn)
        if not hall:
            continue
        muestra = "; ".join(f"{os.path.basename(h['archivo'])}:{h['linea']}"
                            for h in hall[:maxn])
        partes.append(f"- {nombre}: {len(hall)} en {muestra}")
    if not partes:
        return ""
    return ("\nHALLAZGOS EN EL CODIGO (ast-grep, por ESTRUCTURA):\n"
            + "\n".join(partes))


def revisar(ruta="/workspace/tgbot"):
    """Informe completo (para mostrar al usuario o al bot)."""
    if not hay_ast_grep():
        return "ast-grep no esta instalado (pip install ast-grep-cli)."
    out = [f"🔬 REVISION DEL CODIGO con ast-grep (estructura, no texto): {ruta}"]
    for nombre, (patron, desc) in PATRONES_UTILES.items():
        if nombre in ("funciones", "sin_docstring"):
            continue
        hall = _correr(patron, ruta, limite=8)
        out.append(f"\n• {nombre} ({desc}): {len(hall)}")
        for h in hall[:5]:
            out.append(f"    {os.path.basename(h['archivo'])}:{h['linea']}  {h['texto'][:80]}")
    return "\n".join(out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "revisar"
    if cmd == "buscar" and len(sys.argv) > 2:
        for h in buscar(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "/workspace"):
            print(f"{h['archivo']}:{h['linea']}  {h['texto']}")
    elif cmd == "pistas":
        print(pistas(sys.argv[2] if len(sys.argv) > 2 else "/workspace/tgbot"))
    else:
        print(revisar(sys.argv[2] if len(sys.argv) > 2 else "/workspace/tgbot"))
