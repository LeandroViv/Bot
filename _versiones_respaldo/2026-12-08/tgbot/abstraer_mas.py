
"""ABSTRACTION ACUMULADA: TODO lo descubierto, sumado a CUALQUIER pedido.

IDEA (del usuario): "todo esto que sume abstraccion al modelo; que se sume a todo
lo ya descubierto y aplique a cualquier pedido, incluso como hacer guiso".

QUE HACE:
  * Junta TODO lo descubierto por los goldfish en el proyecto:
    - LEYES matematicas verificadas (fuente ley-swarm / original).
    - LEYES LOGICAS / SILOGISMOS (fuente ley-logica / logica).
    - REGLAS DE POPPER (reformuladas por contraejemplo).
    - CONCEPTOS y SILOGISMOS del modulo `abstraer` (jerarquias).
  * Los ORDENA por "cuanto aplican" al pedido (solapamiento de palabras) pero
    SIEMPRE incluye las LEYES MADRE (las mas generales/verificadas) -> asi sirve
    hasta para "como hacer un guiso" (razona con lo que sabe, aunque no sea del tema).
  * Devuelve un bloque corto y ordenado para el prompt del modelo.
"""
import re
import sys

sys.path.insert(0, "/workspace/tgbot")


def _norm(s):
    return re.sub(r"[^a-z0-9áéíóúñ ]", " ", (s or "").lower())


def _palabras(t):
    return set(w for w in _norm(t).split() if len(w) > 3)


def _leyes_matematicas():
    out = []
    try:
        import matematicas as _m
        for r in _m._leer():
            if r.get("fuente") in ("ley-swarm", "original", "logica", "ley-logica"):
                out.append({
                    "tipo": "ley",
                    "texto": str(r.get("regla"))[:140],
                    "formula": str(r.get("formula") or "")[:100],
                    "fuente": r.get("fuente"),
                    "usos": int(r.get("usos") or 0),
                })
    except Exception:  # noqa: BLE001
        pass
    return out


def _reglas_popper():
    out = []
    try:
        import popper as _p
        for r in (_p.listar() or []) if hasattr(_p, "listar") else []:
            if isinstance(r, dict) and r.get("regla"):
                out.append({"tipo": "regla", "texto": str(r["regla"])[:140],
                            "formula": str(r.get("formula") or "")[:100],
                            "fuente": "popper", "usos": int(r.get("usos") or 0)})
    except Exception:  # noqa: BLE001
        pass
    return out


def _conceptos_silogismos():
    out = []
    try:
        import abstraer as _a
        for s in _a._leer_silogismos()[-20:]:
            out.append({"tipo": "silogismo",
                        "texto": f"SI {s.get('mayor','')} ENTONCES {s.get('conclusion','')}"[:160],
                        "formula": "", "fuente": "abstraer", "usos": 0})
    except Exception:  # noqa: BLE001
        pass
    return out


def todo():
    """TODO lo descubierto, en una lista (para contar/mostrar)."""
    return _leyes_matematicas() + _reglas_popper() + _conceptos_silogismos()


def resumen(texto, maxn=10):
    """Bloque para el prompt: lo descubierto, ordenado por aplicabilidad AL PEDIDO.

    SIEMPRE incluye las LEYES MADRE (generales) -> aplica a CUALQUIER pedido.
    """
    items = todo()
    if not items:
        return ""
    pw = _palabras(texto)
    for it in items:
        it["score"] = len(pw & _palabras(it["texto"] + " " + it["formula"]))
    # Ordeno: primero las que APLICAN al pedido, despues las generales (por usos).
    items.sort(key=lambda x: (x["score"], x["usos"]), reverse=True)
    elegidas = items[:maxn]
    if not elegidas:
        return ""
    lineas = []
    for it in elegidas:
        f = f"  [{it['formula']}]" if it.get("formula") else ""
        lineas.append(f"- ({it['tipo']}) {it['texto']}{f}")
    return ("\n\nTU ABSTRACCION ACUMULADA (TODO lo que descubriste; usalo para "
            "razonar CUALQUIER pedido, aunque no sea del tema; si algo lo "
            "contradice, REFORMULALO):\n" + "\n".join(lineas))


if __name__ == "__main__":
    t = " ".join(sys.argv[1:]) or "como hacer un guiso"
    print("total descubierto:", len(todo()))
    print(resumen(t))
