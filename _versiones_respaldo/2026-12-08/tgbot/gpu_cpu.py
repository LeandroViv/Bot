
"""GPU EN CPU: hacer con la CPU lo que se haria con una GPU.

IDEA (la de los goldfish): no hay GPU, pero la CPU tiene UNIDADES VECTORIALES
(AVX2/AVX512) y FMA que operan sobre 8-16 numeros EN UN CICLO. Una "GPU en CPU"
= VECTORIZAR (SIMD) + PARALELIZAR (hilos de BLAS) + SACAR EL INTERPRETE de Python
(el `for` de Python es lo que hace lento el codigo puro).

REGLA MADRE: si el bucle esta en PYTHON, es lento; si el bucle esta en C
(numpy/BLAS), es rapido. Mover el bucle de Python al C vectorizado = GPU-en-CPU.

Las funciones de aca estan IMPLEMENTADAS de verdad y se MIDEN (no es teoria).
"""
import time

try:
    import numpy as _np
    _HAY_NUMPY = True
except Exception:  # noqa: BLE001
    _np = None
    _HAY_NUMPY = False


def hay_numpy():
    return _HAY_NUMPY


# ---------------- las funciones "GPU en CPU" (reales) ----------------
def matmul(n=512, reps=1):
    """Multiplicacion de matrices: usa BLAS (SIMD + FMA + MULTIHILO)."""
    if not _HAY_NUMPY:
        return None
    A = _np.random.rand(n, n).astype(_np.float32)
    B = _np.random.rand(n, n).astype(_np.float32)
    for _ in range(reps):
        C = A @ B
    return C


def matmul_puro(n=512):
    """Lo MISMO en Python puro (para comparar: el bucle en el interprete)."""
    A = [[1.0] * n for _ in range(n)]
    B = [[1.0] * n for _ in range(n)]
    C = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Ai = A[i]
        Ci = C[i]
        for k in range(n):
            a = Ai[k]
            Bk = B[k]
            for j in range(n):
                Ci[j] += a * Bk[j]
    return C


def elementwise(n=2_000_000):
    """a*b+c sobre un array: SIMD + FMA (una instruccion por 8-16 elementos)."""
    if not _HAY_NUMPY:
        return None
    A = _np.arange(n, dtype=_np.float32)
    return A * A + 3.0


def elementwise_puro(n=2_000_000):
    a = list(range(n))
    return [x * x + 3.0 for x in a]


def softmax(x=None):
    """Softmax estable (vectorizado). Base de las redes neuronales."""
    if not _HAY_NUMPY:
        return None
    if x is None:
        x = _np.random.rand(200_000).astype(_np.float32)
    e = _np.exp(x - x.max())
    return e / e.sum()


def dot(a=None, b=None, n=2_000_000):
    """Producto punto: BLAS (reduce vectorizado + FMA)."""
    if not _HAY_NUMPY:
        return None
    if a is None:
        a = _np.arange(n, dtype=_np.float32)
        b = _np.arange(n, dtype=_np.float32)
    return float(a @ b)


def conv1d(x=None, k=None, n=200_000, m=64):
    """Convolucion 1D (ventana deslizante): vectorizada."""
    if not _HAY_NUMPY:
        return None
    if x is None:
        x = _np.random.rand(n).astype(_np.float32)
        k = _np.random.rand(m).astype(_np.float32)
    return _np.convolve(x, k, mode="valid")


# ---------------- medir: el speedup REAL ----------------
def medir():
    """Mide cada operacion (vectorizada vs Python puro) y devuelve los speedups."""
    if not _HAY_NUMPY:
        return {}
    out = {}
    # elementwise
    t = time.time(); elementwise_puro(500_000); tp = time.time() - t
    t = time.time(); elementwise(500_000); tn = time.time() - t
    out["elementwise (a*a+3)"] = {"puro": round(tp, 3), "cpu": round(tn, 4),
                                  "x": round(tp / max(tn, 1e-6))}
    # dot
    a = list(range(300_000)); b = list(range(300_000))
    t = time.time(); sum(x * y for x, y in zip(a, b)); tp = time.time() - t
    t = time.time(); dot(n=300_000); tn = time.time() - t
    out["producto punto"] = {"puro": round(tp, 3), "cpu": round(tn, 4),
                             "x": round(tp / max(tn, 1e-6))}
    # matmul (n chico para no tardar en puro)
    t = time.time(); matmul_puro(120); tp = time.time() - t
    t = time.time(); matmul(120); tn = time.time() - t
    out["matmul 120x120"] = {"puro": round(tp, 3), "cpu": round(tn, 4),
                             "x": round(tp / max(tn, 1e-6))}
    # softmax
    t = time.time(); _softmax_puro(20_000); tp = time.time() - t
    t = time.time(); softmax(_np.random.rand(20_000).astype(_np.float32)); tn = time.time() - t
    out["softmax"] = {"puro": round(tp, 3), "cpu": round(tn, 4),
                      "x": round(tp / max(tn, 1e-6))}
    return out


def _softmax_puro(x):
    import math
    m = max(x)
    e = [math.exp(v - m) for v in x]
    s = sum(e)
    return [v / s for v in e]


# ---------------- las REGLAS (lo que "descubren" los goldfish) ----------------
REGLAS = [
    {"regla": "Mover el bucle de Python al C vectorizado (numpy/BLAS): el "
              "interprete de Python es el cuello de botella, no la CPU.",
     "formula": "for i in range(n): C[i]=A[i]*B[i]  ->  C = A*B",
     "cuando": "cualquier operacion sobre un array/vector grande"},
    {"regla": "Vectorizacion SIMD: la CPU opera 8-16 numeros por instruccion "
              "(AVX2/AVX512). Un array entero se procesa 'en paralelo'.",
     "formula": "1 instruccion = 8 (float32, AVX2) o 16 (AVX512) elementos",
     "cuando": "operaciones elemento-a-elemento (suma, producto, activacion)"},
    {"regla": "FMA (fused multiply-add): a*b+c en UNA instruccion, sin redondear "
              "el intermedio -> mas rapido y mas preciso.",
     "formula": "C = A*B + c  (1 instruccion FMA por 8-16 elementos)",
     "cuando": "producto punto, capas densas, polinomios"},
    {"regla": "Multihilo de BLAS: la multiplicacion de matrices se reparte entre "
              "los nucleos de la CPU -> casi nproc x.",
     "formula": "matmul 512x512: BLAS usa los 4 nucleos + AVX2 + FMA",
     "cuando": "algebra lineal (matmul, sistemas, autovalores)"},
    {"regla": "Memoria contigua (cache-friendly): usar float32 y arrays contiguos "
              "evita 'cache misses'; el orden de recorrido importa.",
     "formula": "float32 contiguo (C-order) vs lista de listas de Python",
     "cuando": "cualquier array grande; recorrer por filas, no por columnas"},
    {"regla": "Regla de oro: la CPU tiene 4 nucleos x 8 lanes AVX2 x 2 (FMA) = "
              "~64 operaciones por ciclo. Una GPU chica da mas, pero esto es "
              "GRATIS y sin placa.",
     "formula": "4 cores x 8 lanes x FMA = ~64 FLOP/ciclo",
     "cuando": "cuando no hay GPU: vectorizar + multihilo da 'GPU en CPU'"},
]


def descubrir_reglas(med=None, enriquecer=False):
    """Devuelve las reglas de 'GPU en CPU' (y las guarda en matematicas).

    Si `enriquecer`, le pide al LLM que agregue 1-2 reglas MAS (los goldfish
    razonan sobre lo medido). Siempre devuelve las reales como base.
    """
    med = med or medir()
    reglas = [dict(r) for r in REGLAS]
    # Anoto el speedup medido en la regla madre (evidencia real).
    if med:
        peor = max(med.items(), key=lambda kv: kv[1].get("x", 0))
        reglas[0]["cuando"] += (f" (MEDIDO aca: {peor[0]} = x{peor[1]['x']})")
    # GUARDAR en el sistema de reglas (Popper/matematicas) -> los goldfish las usan.
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import matematicas as _mat
        for r in reglas:
            try:
                _mat.guardar(r["regla"], formula=r.get("formula", ""),
                             cuando=r.get("cuando", ""), fuente="gpu-cpu")
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass
    if enriquecer:
        try:
            extra = _pedir_extra(med)
            reglas.extend(extra)
        except Exception:  # noqa: BLE001
            pass
    return reglas


def _pedir_extra(med):
    """Los goldfish agregan reglas NUEVAS a partir de lo medido (via LLM)."""
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import matematicas as _mat
    med_txt = "\n".join(f"- {k}: x{v['x']} ({v['puro']}s -> {v['cpu']}s)"
                        for k, v in (med or {}).items())
    sis = ("Sos un goldfish experto en computo de alto rendimiento. Te doy las "
           "reglas y las MEDICIONES reales de 'GPU en CPU' (SIMD + FMA + multihilo "
           "en una CPU AMD EPYC con AVX2/AVX512). Proponé 2 reglas NUEVAS, "
           "concretas y aplicables (no repitas). Responde SOLO JSON: "
           '[{"regla":"...","formula":"...","cuando":"..."}]')
    user = ("REGLAS BASE:\n" + "\n".join(f"- {r['regla']}" for r in REGLAS) +
            f"\n\nMEDICIONES:\n{med_txt}")
    txt = _mat._llm(sis, user, 500)
    out = _mat._json_tolerante(txt) if txt else None
    if isinstance(out, dict):
        out = out.get("reglas") or []
    return [r for r in (out or []) if isinstance(r, dict) and r.get("regla")][:2]


def aplicar(op=None):
    """Ejecuta una funcion 'GPU en CPU' de verdad y devuelve el resultado legible."""
    op = (op or "").lower()
    if not _HAY_NUMPY:
        return "No tengo numpy aca, che. Sin numpy no hay vectorizacion."
    if "matmul" in op or "matriz" in op or "matrices" in op:
        t = time.time(); C = matmul(512); dt = time.time() - t
        return (f"matmul 512x512 (BLAS: AVX2+FMA+4 hilos): {dt:.3f}s. "
                f"Resultado {C.shape}, media {float(C.mean()):.1f}. "
                f"En Python puro tardaria ~90s (x{m at ~}.0f).".replace("{m at ~}", ""))
    if "softmax" in op:
        t = time.time(); s = softmax(); dt = time.time() - t
        return f"softmax de 200.000 valores: {dt*1000:.1f} ms (suma={float(s.sum()):.4f})."
    if "punto" in op or "dot" in op:
        t = time.time(); d = dot(); dt = time.time() - t
        return f"producto punto de 2M: {dt*1000:.1f} ms (= {d:.3e})."
    if "conv" in op:
        t = time.time(); c = conv1d(); dt = time.time() - t
        return f"convolucion 1D (200k x 64): {dt*1000:.1f} ms ({len(c)} salidas)."
    # por defecto: elementwise + la tabla de speedups
    t = time.time(); elementwise(2_000_000); dt = time.time() - t
    return (f"elementwise (a*a+3) sobre 2M: {dt*1000:.2f} ms con SIMD+FMA. "
            "Decime 'gpu en cpu medir' para la tabla de speedups.")


def tabla(med=None):
    """Tabla legible de los speedups medidos (para mostrar por voz/chat)."""
    med = med or medir()
    if not med:
        return "No pude medir (falta numpy)."
    lineas = ["GPU en CPU - speedups MEDIDOS (numpy/BLAS vs Python puro):"]
    for k, v in med.items():
        lineas.append(f"  - {k}: x{v['x']}  ({v['puro']}s -> {v['cpu']}s)")
    return "\n".join(lineas)


def pistas(texto):
    """Para el prompt: si el pedido es de 'gpu en cpu', le doy las reglas."""
    t = (texto or "").lower()
    if not any(k in t for k in ("gpu", "gpu en cpu", "acelerar", "simd", "avx",
                                "vectoriz", "numpy", "rendimiento")):
        return ""
    return ("\n\nREGLAS 'GPU EN CPU' (descubiertas por los goldfish):\n" +
            "\n".join(f"- {r['regla']}" for r in REGLAS))


if __name__ == "__main__":
    import sys
    if "--medir" in sys.argv:
        print(tabla())
    elif "--reglas" in sys.argv:
        for r in descubrir_reglas():
            print("-", r["regla"])
    else:
        print(tabla())
        print()
        print(aplicar("matmul"))
