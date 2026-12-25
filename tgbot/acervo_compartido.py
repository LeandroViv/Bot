"""Puente al ACERVO COMPARTIDO (agenda/acervo.jsonl) para todos los modulos.

Voz, bot, agenda y MiroFish escriben en el mismo archivo. Como son procesos
distintos, se usa un lock de archivo (fcntl) alrededor de leer+escribir para no
perder piezas cuando dos escriben a la vez.
"""
import fcntl
import os
import sys
import threading

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENDA = os.path.join(RAIZ, "agenda")
LOCK = os.path.join(AGENDA, "acervo.lock")
_LOCK = threading.Lock()


def _modulo():
    if AGENDA not in sys.path:
        sys.path.insert(0, AGENDA)
    import acervo  # type: ignore
    return acervo


def guardar(tipo, texto, fuente="", nivel=1, de=None, cosechar=True):
    """Agrega una pieza (y cosecha lecciones del texto). Devuelve las piezas."""
    texto = (texto or "").strip()
    if not texto:
        return []
    piezas = []
    with _LOCK:
        os.makedirs(AGENDA, exist_ok=True)
        with open(LOCK, "w") as candado:
            fcntl.flock(candado, fcntl.LOCK_EX)
            try:
                ac = _modulo()
                pieza = ac.agregar(tipo, texto, fuente, nivel, de)
                if pieza:
                    piezas.append(pieza)
                if cosechar:
                    piezas.extend(ac.cosechar(texto, fuente) or [])
            finally:
                fcntl.flock(candado, fcntl.LOCK_UN)
    return piezas


def cosechar(texto, fuente="", tipo="leccion"):
    """Saca lecciones/reglas de un texto largo y las guarda (sin LLM)."""
    texto = (texto or "").strip()
    if not texto:
        return []
    with _LOCK:
        os.makedirs(AGENDA, exist_ok=True)
        with open(LOCK, "w") as candado:
            fcntl.flock(candado, fcntl.LOCK_EX)
            try:
                return _modulo().cosechar(texto, fuente, tipo) or []
            finally:
                fcntl.flock(candado, fcntl.LOCK_UN)


def bloque():
    return _modulo().bloque()


def relevante(texto, limite=6, tipos=("ley", "logica", "definicion", "leccion")):
    """Piezas del acervo que comparten palabras con el pedido (sin volcar todo)."""
    palabras = {p for p in _normalizar(texto).split() if len(p) > 3}
    if not palabras:
        return ""
    elegidas = []
    for pieza in reversed(_modulo()._leer()):
        if pieza.get("tipo") not in tipos:
            continue
        contenido = set(_normalizar(pieza.get("texto")).split())
        if len(palabras & contenido) >= 2:
            elegidas.append("- " + (pieza.get("texto") or "")[:220])
        if len(elegidas) >= limite:
            break
    return "\n".join(elegidas)


def _normalizar(texto):
    import unicodedata
    plano = unicodedata.normalize("NFKD", texto or "")
    plano = plano.encode("ascii", "ignore").decode().lower()
    return " ".join(plano.split())


def estado():
    return _modulo().estado()
