"""DSP de las PERILLAS NUEVAS (las que agregan los planteles).

Cuando un plantel propone una perilla que no existe, jcode ESCRIBE una funcion
de audio y se guarda en `perillas_extra.json` (campo `dsp`). Aca se ejecuta esa
funcion para APLICARLA de verdad a la voz.

Contrato de una funcion de perilla:
    def p_clave(a, sr, valor):   # a: numpy float32 mono -1..1
        ...                      # devuelve el audio modificado
    # opcional: p_clave.ESCALA = (min, max)  -> se normaliza el valor 0..1

SEGURIDAD (mismo criterio que `leyes.py`, que ya ejecuta codigo generado): la
funcion corre en un proceso APARTE con un conjunto acotado de nombres (numpy,
math, scipy.signal) y SIN builtins peligrosos. Se bloquean accesos a red/sistema
(open, os, sys, subprocess, socket, import de modulos raros, atributos dunder).
"""
import json
import re
import subprocess
import sys

_PERMITIDAS = ("numpy", "math", "scipy", "scipy.signal")

# Lo que NO se permite: acceso a sistema/red, atributos dunder, builtins
# peligrosos. El control de flujo (while/for/with) y las librerias de audio SI.
_PROHIBIDO = (
    # imports que NO sean de las librerias permitidas
    r"^\s*import\s+(?!numpy\b|math\b|scipy\b)",
    r"^\s*from\s+(?!numpy\b|math\b|scipy\b)",
    # atributos dunder (__globals__, __builtins__, ...)
    r"__\w+__",
    # builtins / funciones peligrosas
    r"\b(open|exec|eval|compile|globals|locals|getattr|setattr|delattr|"
    r"vars|input|breakpoint|memoryview|__import__|exit|quit)\s*\(",
)


def _segura(codigo):
    """True si el codigo parece una funcion de audio aceptable."""
    if not isinstance(codigo, str) or "def " not in codigo or "return" not in codigo:
        return False
    if len(codigo) > 12000:
        return False
    for pat in _PROHIBIDO:
        if re.search(pat, codigo, re.MULTILINE):
            return False
    return True


def _normalizar(fn, valor):
    """Aplica la ESCALA declarada por la funcion (si la hay) para pasar el valor
    de la GUI (0..1 tipico) al rango real que espera la funcion."""
    esc = getattr(fn, "ESCALA", None)
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return valor
    if esc and len(esc) == 2:
        try:
            mn, mx = float(esc[0]), float(esc[1])
        except (TypeError, ValueError):
            return v
        # valor 0..1 -> [mn, mx]; si ya viene en el rango, se respeta.
        if 0.0 <= v <= 1.0:
            return mn + (mx - mn) * v
    return v


# El audio se pasa al subproceso por un .npy temporal; el resultado vuelve igual.
_RUNNER = r'''
import sys, json
import numpy as _np
import math
try:
    import scipy.signal as _ss
except Exception:
    _ss = None
_cfg = json.load(open(sys.argv[1]))
CODIGO, CLAVE, VALORES = _cfg["codigo"], _cfg["clave"], _cfg["valores"]
a = _np.load(sys.argv[2])
_SEGUROS = {k: getattr(__builtins__, k, None) if not isinstance(__builtins__, dict)
            else __builtins__.get(k) for k in (
            "abs","min","max","len","int","float","round","range","sum","pow",
            "bool","list","tuple","dict","set","enumerate","zip","map","filter",
            "sorted","reversed","any","all","isinstance","print")}
_ns = {"__builtins__": {k: v for k, v in _SEGUROS.items() if v is not None},
       "_n": _np, "np": _np, "numpy": _np, "math": math,
       "scipy": __import__("scipy")}
_OK_MOD = ("numpy", "math", "scipy")
def _imp(nombre, *a, **k):
    if nombre.split(".")[0] not in _OK_MOD:
        raise ImportError("modulo no permitido: " + nombre)
    return __import__(nombre, *a, **k)
_ns["__builtins__"]["__import__"] = _imp
if _ss is not None:
    _ns["signal"] = _ss
exec(compile(CODIGO, "<perilla>", "exec"), _ns)
_fn = _ns.get("p_" + CLAVE) or _ns.get("aplicar")
if not callable(_fn):
    _cands = [v for k, v in _ns.items() if callable(v) and k.startswith("p_")]
    _fn = _cands[0] if len(_cands) == 1 else None
if not callable(_fn):
    sys.exit(3)
# Aplica TODOS los valores y devuelve el RMS de cada cambio (un solo proceso).
_difs = []
for _v in VALORES:
    _out = _np.asarray(_fn(a, 22050, _v), dtype=_np.float32)
    if _out.shape != a.shape or not _np.all(_np.isfinite(_out)):
        sys.exit(4)
    _difs.append(float(_np.sqrt(_np.mean((_out - a) ** 2))))
json.dump(_difs, open(sys.argv[3], "w"))
'''


def _correr(a, clave, valores, codigo, timeout=60):
    """Corre la funcion en un subproceso aislado y devuelve el RMS de cada valor.

    Devuelve una lista (o None si fallo). UN subproceso por buffer (aplica todos
    los valores de una) -> mucho mas rapido que uno por valor.
    """
    import numpy as _np
    import os as _os
    import tempfile
    d = tempfile.mkdtemp(prefix="perilla_")
    try:
        inp = _os.path.join(d, "in.npy")
        out = _os.path.join(d, "out.json")
        cfg = _os.path.join(d, "cfg.json")
        run = _os.path.join(d, "run.py")
        _np.save(inp, _np.asarray(a, dtype=_np.float32))
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"codigo": codigo, "clave": clave, "valores": valores}, f)
        with open(run, "w", encoding="utf-8") as f:
            f.write(_RUNNER)
        r = subprocess.run([sys.executable, run, cfg, inp, out],
                           capture_output=True, timeout=timeout, cwd="/tmp")
        if r.returncode != 0 or not _os.path.isfile(out):
            return None
        with open(out, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None
    finally:
        import shutil as _sh
        _sh.rmtree(d, ignore_errors=True)


def aplicar(a, sr, clave, valor, codigo):
    """Aplica la perilla `clave` (valor) al audio `a` con la funcion `codigo`.

    La funcion corre en un SUBPROCESO aislado (sin builtins peligrosos). Devuelve
    el audio procesado; si la funcion falla o es insegura, devuelve `a` igual.
    """
    if not _segura(codigo):
        return a
    import numpy as _np
    import os as _os
    import tempfile
    d = tempfile.mkdtemp(prefix="perilla_")
    try:
        inp = _os.path.join(d, "in.npy")
        out = _os.path.join(d, "out.npy")
        cfg = _os.path.join(d, "cfg.json")
        run = _os.path.join(d, "run.py")
        _np.save(inp, _np.asarray(a, dtype=_np.float32))
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"codigo": codigo, "clave": clave, "valor": valor}, f)
        with open(run, "w", encoding="utf-8") as f:
            f.write(_RUNNER_APLICAR)
        r = subprocess.run([sys.executable, run, cfg, inp, out],
                           capture_output=True, timeout=30, cwd="/tmp")
        if r.returncode != 0 or not _os.path.isfile(out):
            return a
        res = _np.load(out)
        if res.shape != a.shape or not _np.all(_np.isfinite(res)):
            return a
        return res.astype(a.dtype)
    except Exception:  # noqa: BLE001
        return a
    finally:
        import shutil as _sh
        _sh.rmtree(d, ignore_errors=True)


_RUNNER_APLICAR = r'''
import sys, json
import numpy as _np
import math
try:
    import scipy.signal as _ss
except Exception:
    _ss = None
_cfg = json.load(open(sys.argv[1]))
CODIGO, CLAVE, VALOR = _cfg["codigo"], _cfg["clave"], _cfg["valor"]
a = _np.load(sys.argv[2])
_SEGUROS = {k: getattr(__builtins__, k, None) if not isinstance(__builtins__, dict)
            else __builtins__.get(k) for k in (
            "abs","min","max","len","int","float","round","range","sum","pow",
            "bool","list","tuple","dict","set","enumerate","zip","map","filter",
            "sorted","reversed","any","all","isinstance","print")}
_ns = {"__builtins__": {k: v for k, v in _SEGUROS.items() if v is not None},
       "_n": _np, "np": _np, "numpy": _np, "math": math,
       "scipy": __import__("scipy")}
_OK_MOD = ("numpy", "math", "scipy")
def _imp(nombre, *a, **k):
    if nombre.split(".")[0] not in _OK_MOD:
        raise ImportError("modulo no permitido: " + nombre)
    return __import__(nombre, *a, **k)
_ns["__builtins__"]["__import__"] = _imp
if _ss is not None:
    _ns["signal"] = _ss
exec(compile(CODIGO, "<perilla>", "exec"), _ns)
_fn = _ns.get("p_" + CLAVE) or _ns.get("aplicar")
if not callable(_fn):
    _cands = [v for k, v in _ns.items() if callable(v) and k.startswith("p_")]
    _fn = _cands[0] if len(_cands) == 1 else None
if not callable(_fn):
    sys.exit(3)
_out = _np.asarray(_fn(a, 22050, VALOR), dtype=_np.float32)
if _out.shape != a.shape or not _np.all(_np.isfinite(_out)):
    sys.exit(4)
_np.save(sys.argv[3], _out)
'''

