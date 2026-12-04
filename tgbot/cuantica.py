"""Logica/circuitos CUANTICOS a pedido (simulados, sin hardware).

Permite convocar a los equipos para problemas de computacion cuantica:
  - armar un circuito (compuertas H, X, Y, Z, S, T, CNOT, CZ, SWAP, RY),
  - simular el estado con numpy (statevector exacto, hasta 12 qubits),
  - dar probabilidades, amplitudes, entrelazamiento y verificar identidades.

No hace falta qiskit ni un quantum computer: es algebra lineal exacta.
"""
import cmath
import json
import math
import re

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

MAX_QUBITS = 12

I2 = [[1, 0], [0, 1]]
X = [[0, 1], [1, 0]]
Y = [[0, -1j], [1j, 0]]
Z = [[1, 0], [0, -1]]
H = [[1 / math.sqrt(2), 1 / math.sqrt(2)], [1 / math.sqrt(2), -1 / math.sqrt(2)]]
S = [[1, 0], [0, 1j]]
T = [[1, 0], [0, cmath.exp(1j * math.pi / 4)]]

COMPUERTAS = {"I": I2, "X": X, "Y": Y, "Z": Z, "H": H, "S": S, "T": T}


def _ry(theta):
    c, s = math.cos(theta / 2), math.sin(theta / 2)
    return [[c, -s], [s, c]]


def _rx(theta):
    c, s = math.cos(theta / 2), -1j * math.sin(theta / 2)
    return [[c, s], [s, c]]


def _rz(theta):
    return [[cmath.exp(-1j * theta / 2), 0], [0, cmath.exp(1j * theta / 2)]]


def _matriz(nombre, parametro=None):
    nombre = (nombre or "").upper()
    if nombre in ("RY", "RX", "RZ"):
        return {"RY": _ry, "RX": _rx, "RZ": _rz}[nombre](float(parametro or 0))
    if nombre == "CNOT":
        return [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]]
    if nombre == "CZ":
        return [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, -1]]
    if nombre == "SWAP":
        return [[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]]
    return COMPUERTAS.get(nombre, I2)


def _aplicar(estado, matriz, objetivos, n):
    """Aplica una matriz (2^k) sobre los qubits `objetivos` del statevector."""
    k = len(objetivos)
    tensor = np.zeros((2 ** n, 2 ** n), dtype=complex)
    for i in range(2 ** n):
        bits = [(i >> (n - 1 - q)) & 1 for q in range(n)]
        for fila in range(2 ** k):
            nuevo = list(bits)
            for j, q in enumerate(objetivos):
                nuevo[q] = (fila >> (k - 1 - j)) & 1
            j = 0
            for q in range(n):
                j = (j << 1) | nuevo[q]
            tensor[j, i] = matriz[fila][sum(bits[q] << (k - 1 - idx)
                                            for idx, q in enumerate(objetivos))]
    return tensor @ estado


def _entropia(estado, n):
    """Entrelazamiento (entropia de von Neumann) del primer qubit contra el resto."""
    if n < 2:
        return 0.0
    psi = estado.reshape([2] * n)
    matriz = np.tensordot(psi, psi.conj(), axes=(list(range(1, n)), list(range(1, n))))
    vals = np.linalg.eigvalsh(matriz)
    vals = [max(0.0, float(v)) for v in vals if v > 1e-12]
    entropia = -sum(v * math.log2(v) for v in vals)
    return round(max(0.0, entropia), 4)


def simular(qubits=2, pasos=None):
    """Corre el circuito y devuelve estado, probabilidades y entrelazamiento."""
    if np is None:
        return {"error": "falta numpy"}
    n = max(1, min(MAX_QUBITS, int(qubits or 2)))
    estado = np.zeros(2 ** n, dtype=complex)
    estado[0] = 1.0
    aplicadas = []
    for paso in pasos or []:
        nombre = str(paso.get("gate") or paso.get("compuerta") or "").upper()
        objetivos = paso.get("qubits") or paso.get("targets") or [0]
        if isinstance(objetivos, int):
            objetivos = [objetivos]
        objetivos = [int(q) for q in objetivos if 0 <= int(q) < n]
        if not objetivos:
            continue
        if nombre in ("CNOT", "CZ", "SWAP") and len(objetivos) < 2:
            continue
        if nombre not in ("CNOT", "CZ", "SWAP") and len(objetivos) != 1:
            objetivos = objetivos[:1]
        matriz = _matriz(nombre, paso.get("param") or paso.get("theta"))
        estado = _aplicar(estado, matriz, objetivos, n)
        aplicadas.append({"gate": nombre, "qubits": objetivos})
    norma = float(np.linalg.norm(estado))
    probabilidades = {}
    for i, amp in enumerate(estado):
        p = float(abs(amp) ** 2)
        if p > 1e-6:
            bits = format(i, "0%db" % n)
            probabilidades[bits] = round(p, 4)
    return {
        "qubits": n, "pasos": aplicadas, "norma": round(norma, 6),
        "probabilidades": dict(sorted(probabilidades.items())),
        "amplitudes": {format(i, "0%db" % n): [round(float(a.real), 4),
                                               round(float(a.imag), 4)]
                       for i, a in enumerate(estado) if abs(a) > 1e-6},
        "entrelazamiento": _entropia(estado, n),
        "verificado": abs(norma - 1.0) < 1e-6,
    }


def render(r):
    if not r or r.get("error"):
        return "Cuantica: " + str((r or {}).get("error", "sin resultado"))
    lineas = ["⚛ CIRCUITO CUANTICO (%d qubits)" % r["qubits"]]
    if r.get("pasos"):
        lineas.append("   pasos: " + " -> ".join(
            "%s%s" % (p["gate"], p["qubits"]) for p in r["pasos"]))
    lineas.append("   probabilidades: " + ", ".join(
        "|%s> = %.3f" % (k, v) for k, v in r["probabilidades"].items()))
    if r.get("entrelazamiento"):
        lineas.append("   entrelazamiento (entropia): %.3f" % r["entrelazamiento"])
    lineas.append("   norma: %.6f (%s)" % (
        r["norma"], "verificada" if r["verificado"] else "MAL"))
    return "\n".join(lineas)


def _spec_por_defecto(pedido):
    bajo = (pedido or "").lower()
    if any(k in bajo for k in ("bell", "entrelaz", "epr")):
        return {"qubits": 2, "pasos": [{"gate": "H", "qubits": [0]},
                                       {"gate": "CNOT", "qubits": [0, 1]}]}
    if "teleport" in bajo:
        return {"qubits": 3, "pasos": [{"gate": "H", "qubits": [0]},
                                       {"gate": "CNOT", "qubits": [0, 1]},
                                       {"gate": "CNOT", "qubits": [0, 2]},
                                       {"gate": "H", "qubits": [0]}]}
    if "hadamard" in bajo:
        return {"qubits": 1, "pasos": [{"gate": "H", "qubits": [0]}]}
    return {"qubits": 1, "pasos": [{"gate": "H", "qubits": [0]}]}


def desde_pedido(pedido):
    """Pide al modelo un circuito en JSON; si falla, usa un caso tipico."""
    try:
        import mirofish
        dato = mirofish.llm.objeto(
            "Sos un fisico cuantico. Traduci el pedido a un CIRCUITO CUANTICO. "
            'Devolve JSON: {"qubits":2,"pasos":[{"gate":"H","qubits":[0]},'
            '{"gate":"CNOT","qubits":[0,1]}],"explicacion":"1 linea"}. '
            "Compuertas: H, X, Y, Z, S, T, RX, RY, RZ (con 'param' en radianes), "
            "CNOT, CZ, SWAP. Maximo 12 qubits.",
            "PEDIDO: " + pedido, 700, {})
        if not isinstance(dato, dict) or not dato.get("pasos"):
            return _spec_por_defecto(pedido)
        dato.setdefault("qubits", 2)
        return dato
    except Exception:  # noqa: BLE001
        return _spec_por_defecto(pedido)
