"""VIBE CODING: que la voz, el bot y la agenda se programen solos.

Cómo: se le pide al cerebro una edición EXACTA en JSON sobre un archivo del
proyecto. Se aplica con respaldo previo, se verifica que compile y, si no
compila, se revierte. Todo queda anotado en el diario y el respaldo automático
lo sube a GitHub.

Reglas de seguridad:
- Solo archivos DENTRO del proyecto y con extensiones conocidas.
- `buscar` tiene que aparecer UNA sola vez (si no, no se toca nada).
- Se guarda `.bak` antes de escribir; `py_compile` / `bash -n` después.
- `proponer()` NO escribe: devuelve la propuesta. `auto()` aplica.
"""
import json
import os
import re
import shutil
import subprocess

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
PERMITIDAS = (".py", ".sh", ".html", ".js", ".json", ".md")
MAX_BYTES = 60000  # no se le pasan al modelo archivos mas grandes


def _cerebro(texto, historial=None):
    try:
        import sys
        if AQUI not in sys.path:
            sys.path.insert(0, AQUI)
        import cerebro_llm  # type: ignore
        return cerebro_llm.responder(texto, historial=historial) or ""
    except Exception:  # noqa: BLE001
        return ""


def _por_delimitadores(texto):
    """Parsea el formato ===BUSCAR=== / ===REEMPLAZAR=== / ===FIN===."""
    if not texto:
        return None
    m = re.search(r"===BUSCAR===\s*\n?(.*?)\n?===REEMPLAZAR===\s*\n?(.*?)\n?===FIN===",
                  texto, re.S)
    if not m:
        return None
    return {"buscar": m.group(1), "reemplazar": m.group(2)}


def _json_de(texto):
    """Saca el primer objeto JSON del texto (los modelos agregan prosa)."""
    if not texto:
        return None
    m = re.search(r"\{.*\}", texto, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def _ruta_segura(rel):
    rel = (rel or "").strip().lstrip("/")
    if rel.startswith("project/"):
        rel = rel.split("/", 1)[1]
    raiz = os.path.realpath(RAIZ)
    ruta = os.path.realpath(os.path.join(raiz, rel))
    if not ruta.startswith(raiz + os.sep):
        return None
    if not ruta.endswith(PERMITIDAS):
        return None
    if not os.path.isfile(ruta):
        return None
    return ruta


def _verificar(ruta):
    """Devuelve (ok, detalle). Compila python o chequea sintaxis de bash."""
    try:
        if ruta.endswith(".py"):
            r = subprocess.run(["python3", "-m", "py_compile", ruta],
                               capture_output=True, text=True, timeout=60)
            return r.returncode == 0, (r.stderr or "")[-400:]
        if ruta.endswith(".sh"):
            r = subprocess.run(["bash", "-n", ruta], capture_output=True,
                               text=True, timeout=30)
            return r.returncode == 0, (r.stderr or "")[-400:]
        if ruta.endswith(".json"):
            json.load(open(ruta, encoding="utf-8"))
            return True, ""
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, repr(exc)[:300]


def proponer(pedido, archivo=None):
    """Pide una edición concreta. Devuelve dict con la propuesta o error."""
    pedido = (pedido or "").strip()
    if not pedido:
        return {"error": "falta el pedido"}
    candidatos = []
    if archivo:
        ruta = _ruta_segura(archivo)
        if ruta:
            candidatos.append(ruta)
    else:
        # Busqueda simple por nombre mencionado en el pedido.
        for rel in _archivos():
            nombre = os.path.basename(rel)
            if nombre.lower() in pedido.lower():
                candidatos.append(os.path.join(RAIZ, rel))
    if not candidatos:
        return {"error": "decime el archivo (ej: voz/servidor.py)"}
    ruta = candidatos[0]
    rel = os.path.relpath(ruta, RAIZ)
    try:
        contenido = open(ruta, encoding="utf-8", errors="replace").read()
    except OSError as exc:
        return {"error": "no pude leer %s: %r" % (rel, exc)}
    if len(contenido) > MAX_BYTES:
        return {"error": "%s es muy grande (%d bytes) para editarlo de una" % (rel, len(contenido))}
    # Formato con DELIMITADORES (no JSON): los modelos rompen el escapado de
    # comillas y saltos de linea y despues el JSON no parsea.
    pedido_modelo = (
        "Sos un programador. Te doy un archivo y un pedido. Contestá EXACTAMENTE "
        "con este formato, sin nada mas:\n"
        "===BUSCAR===\n<texto literal que YA esta en el archivo>\n"
        "===REEMPLAZAR===\n<texto nuevo>\n===FIN===\n"
        "Reglas: 'BUSCAR' tiene que ser copia LITERAL y aparecer UNA sola vez. "
        "Si hay que agregar codigo, inclui las lineas vecinas en BUSCAR. "
        "No expliques nada.\n\n"
        "PEDIDO: %s\n\nARCHIVO %s:\n%s" % (pedido, rel, contenido))
    salida = _cerebro(pedido_modelo)
    propuesta = _por_delimitadores(salida)
    if not propuesta:
        propuesta = _json_de(salida)
    if not propuesta or "buscar" not in propuesta or "reemplazar" not in propuesta:
        return {"error": "el modelo no devolvio una edicion valida", "crudo": salida[:400]}
    propuesta["archivo"] = rel
    propuesta["_ruta"] = ruta
    return propuesta


def aplicar(propuesta):
    """Aplica la propuesta con respaldo y verificacion. Devuelve (ok, detalle)."""
    ruta = propuesta.get("_ruta") or _ruta_segura(propuesta.get("archivo"))
    buscar = propuesta.get("buscar") or ""
    reemplazar = propuesta.get("reemplazar") or ""
    if not ruta or not buscar:
        return False, "propuesta incompleta"
    try:
        original = open(ruta, encoding="utf-8", errors="surrogateescape").read()
    except OSError as exc:
        return False, "no pude leer: %r" % (exc,)
    veces = original.count(buscar)
    if veces != 1:
        return False, "'buscar' aparece %d veces (tiene que ser 1)" % veces
    respaldo = ruta + ".bak"
    shutil.copy2(ruta, respaldo)
    try:
        with open(ruta, "w", encoding="utf-8", errors="surrogateescape") as fh:
            fh.write(original.replace(buscar, reemplazar, 1))
        ok, detalle = _verificar(ruta)
        if not ok:
            shutil.copy2(respaldo, ruta)
            return False, "no compila, revertido: " + detalle
        return True, "aplicado en %s" % os.path.relpath(ruta, RAIZ)
    except Exception as exc:  # noqa: BLE001
        shutil.copy2(respaldo, ruta)
        return False, "error al escribir, revertido: %r" % (exc,)


def auto(pedido, archivo=None):
    """Propone y aplica. Devuelve dict con el resultado."""
    propuesta = proponer(pedido, archivo)
    if propuesta.get("error"):
        return propuesta
    ok, detalle = aplicar(propuesta)
    resultado = {"ok": ok, "detalle": detalle,
                 "archivo": propuesta.get("archivo"),
                 "buscar": (propuesta.get("buscar") or "")[:200],
                 "reemplazar": (propuesta.get("reemplazar") or "")[:400]}
    _anotar(pedido, resultado)
    return resultado


def _anotar(pedido, resultado):
    try:
        import sys
        if AQUI not in sys.path:
            sys.path.insert(0, AQUI)
        import diario  # type: ignore
        diario.anotar("vibecoding", "auto: " + pedido, "codigo")
        diario.anotar("vibecoding",
                      ("OK " if resultado.get("ok") else "FALLO ") + resultado.get("detalle", ""),
                      "codigo")
    except Exception:  # noqa: BLE001
        pass
    if resultado.get("ok"):
        try:
            subprocess.run(["git", "-C", RAIZ, "-c", "user.email=openhands@all-hands.dev",
                            "-c", "user.name=openhands", "commit", "-aqm",
                            "vibecoding: " + pedido[:60]], timeout=60,
                           capture_output=True)
        except Exception:  # noqa: BLE001
            pass


def _archivos():
    salida = []
    for base, dirs, archivos in os.walk(RAIZ):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "_otros",
                                                "ollama2", "gtfs", "gtfs_madrid",
                                                "Bot", "node_modules")]
        for a in archivos:
            if a.endswith(PERMITIDAS):
                salida.append(os.path.relpath(os.path.join(base, a), RAIZ))
    return salida


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "auto":
        print(auto(" ".join(sys.argv[2:])))
    else:
        print(proponer(" ".join(sys.argv[1:]) or "agregá un comentario arriba"))
