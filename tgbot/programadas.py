"""LLAMADAS PROGRAMADAS: "llamame a las 9", "llamame en 20 minutos".

Se guardan en memoria/llamadas_programadas.jsonl y un bucle (`bucle()`) las
dispara cuando llega la hora, usando `llamar.llamar(motivo=...)`.

Se puede correr aparte:  python3 programadas.py
"""
import json
import os
import time

BASE = os.path.dirname(os.path.abspath(__file__))
MEM = os.path.join(BASE, "memoria")
ARCH = os.path.join(MEM, "llamadas_programadas.jsonl")


def _leer():
    filas = []
    try:
        with open(ARCH, encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    filas.append(json.loads(ln))
                except ValueError:
                    continue
    except OSError:
        pass
    return filas


def _guardar(filas):
    try:
        os.makedirs(MEM, exist_ok=True)
        tmp = ARCH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for f in filas:
                fh.write(json.dumps(f, ensure_ascii=False) + "\n")
        os.replace(tmp, ARCH)
        return True
    except OSError:
        return False


def agregar(cuando, motivo=""):
    """Programa una llamada. `cuando` en epoch (segundos). Devuelve la fila."""
    fila = {"cuando": float(cuando), "motivo": (motivo or "")[:200],
            "hecho": False, "creado": time.time()}
    filas = _leer()
    filas.append(fila)
    _guardar(filas)
    return fila


def pendientes():
    ahora = time.time()
    return [f for f in _leer() if not f.get("hecho") and f.get("cuando", 0) > ahora]


def cancelar():
    """Borra las pendientes (no toca las ya hechas)."""
    filas = [f for f in _leer() if f.get("hecho")]
    _guardar(filas)
    return len(filas)


def revisar():
    """Llama las que ya vencieron. Devuelve cuantas disparo."""
    ahora = time.time()
    filas = _leer()
    n = 0
    for f in filas:
        if f.get("hecho") or f.get("cuando", 0) > ahora:
            continue
        try:
            import llamar as L  # type: ignore
            L.llamar(motivo=f.get("motivo") or None)
            n += 1
        except Exception as exc:  # noqa: BLE001
            print("  [programadas] no pude llamar: %r" % (exc,))
        f["hecho"] = True
        f["disparada"] = ahora
    if n:
        _guardar(filas)
    return n


def bucle(cada=30):
    print("programadas: revisando cada %d s" % cada, flush=True)
    while True:
        try:
            revisar()
        except Exception as exc:  # noqa: BLE001
            print("  [programadas] %r" % (exc,), flush=True)
        time.sleep(cada)


if __name__ == "__main__":
    bucle()
