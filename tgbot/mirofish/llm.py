"""Cliente LLM de MiroFish: usa la cascada de Vera (NVIDIA) y paraleliza.

MiroFish original habla con cualquier API compatible con OpenAI. Aca se reusa
`egm._llm`, que ya resuelve la clave y cachea respuestas identicas.
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

try:
    import egm
except ImportError:  # cuando se importa desde otro cwd
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import egm


def disponible():
    return bool(egm._llm("Responde solo: OK", "ping", 8))


def texto(sistema, user, max_tokens=400, intentos=3):
    """Una llamada con reintentos y espera creciente (cuota/429)."""
    for intento in range(max(1, intentos)):
        salida = (egm._llm(sistema, user, max_tokens) or "").strip()
        if salida:
            return salida
        time.sleep(0.6 * (2 ** intento))
    return ""


def lote(pares, max_tokens=400, hilos=4, tandas=3):
    """Corre varios (sistema, user) en paralelo, por TANDAS y con reintentos.

    Si hay tope de requests (429/cuota), los que fallan se reintentan en tandas
    mas chicas: el pedido se completa igual, solo tarda un poco mas.
    """
    if not pares:
        return []
    salida = [""] * len(pares)
    pendientes = list(range(len(pares)))
    actuales = max(1, int(hilos))
    for ronda in range(max(1, tandas)):
        if not pendientes:
            break
        with ThreadPoolExecutor(max_workers=max(1, min(actuales, len(pendientes)))) as pool:
            futuros = {i: pool.submit(texto, pares[i][0], pares[i][1], max_tokens)
                       for i in pendientes}
            fallidos = []
            for i, futuro in futuros.items():
                salida[i] = futuro.result() or ""
                if not salida[i]:
                    fallidos.append(i)
        pendientes = fallidos
        if pendientes:
            time.sleep(1.0 * (ronda + 1))
            actuales = max(1, actuales // 2)
    return salida


def _limpiar_json(crudo):
    crudo = (crudo or "").strip()
    crudo = re.sub(r"^```(?:json)?|```$", "", crudo, flags=re.M).strip()
    inicios = [i for i in (crudo.find("{"), crudo.find("[")) if i >= 0]
    if not inicios:
        return crudo
    inicio = min(inicios)
    abre = crudo[inicio]
    cierra = "}" if abre == "{" else "]"
    nivel = 0
    for i, ch in enumerate(crudo[inicio:], inicio):
        if ch == abre:
            nivel += 1
        elif ch == cierra:
            nivel -= 1
            if nivel == 0:
                return crudo[inicio:i + 1]
    return crudo[inicio:]


def _parsear(crudo, defecto):
    limpio = _limpiar_json(crudo)
    intentos = (limpio,
                re.sub(r",\s*([}\]])", r"\1", limpio),
                re.sub(r'([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:', r'\1"\2":', limpio),
                re.sub(r"(?<=[:\[])\s*'([^']*)'", r'"\1"', limpio))
    for intento in intentos:
        try:
            return json.loads(intento)
        except (ValueError, TypeError):
            continue
    return defecto


def objeto(sistema, user, max_tokens=600, defecto=None):
    """Pide JSON y devuelve dict/list. Reintenta una vez con instruccion dura."""
    vacio = defecto if defecto is not None else {}
    crudo = texto(sistema + "\nResponde SOLO con JSON valido, sin explicar.",
                  user, max_tokens)
    dato = _parsear(crudo, None)
    if dato is not None:
        return dato
    crudo = texto(
        "Devolve SOLO un JSON valido (comillas dobles, sin texto afuera, sin "
        "comentarios). Si no podes, devolve {}.",
        "%s\n\nFORMATO PEDIDO:\n%s" % (user, sistema), max_tokens)
    dato = _parsear(crudo, None)
    return vacio if dato is None else dato


def lineas(sistema, user, max_tokens=600):
    """Pide lineas 'CAMPO | valor | ...' (mas robusto que JSON en modelos chicos)."""
    crudo = texto(sistema + "\nResponde solo con las lineas pedidas, sin JSON, "
                  "sin explicar, sin numerar.", user, max_tokens)
    salida = []
    for linea in (crudo or "").splitlines():
        linea = linea.strip().strip("-*• \t")
        if "|" in linea:
            partes = [p.strip() for p in linea.split("|")]
            if len(partes) >= 2 and partes[0]:
                salida.append(partes)
    return salida


def lineas_lote(pares, max_tokens=600, hilos=4):
    crudos = lote([(s + "\nResponde solo con las lineas pedidas, sin JSON, sin "
                    "explicar, sin numerar.", u) for s, u in pares], max_tokens, hilos)
    salidas = []
    for crudo in crudos:
        filas = []
        for linea in (crudo or "").splitlines():
            linea = linea.strip().strip("-*• \t")
            if "|" in linea:
                partes = [p.strip() for p in linea.split("|")]
                if len(partes) >= 2 and partes[0]:
                    filas.append(partes)
        salidas.append(filas)
    return salidas


def objetos(pares, max_tokens=600, hilos=4, defecto=None):
    vacio = defecto if defecto is not None else {}
    crudos = lote([(s + "\nResponde SOLO con JSON valido, sin explicar.", u)
                   for s, u in pares], max_tokens, hilos)
    salida = []
    for (sistema, user), crudo in zip(pares, crudos):
        dato = _parsear(crudo, None)
        salida.append(objeto(sistema, user, max_tokens, vacio)
                      if dato is None else dato)
    return salida
