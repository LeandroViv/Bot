# -*- coding: utf-8 -*-
"""PEDIDOS DE LLAMADA CON VENTANA: "en estos dos dias llamame con X".

Leandro (01/01): *"con lo de sin horario me referia tambien a que si yo le digo
'ponele en estos dos dias llamame con tal cosa' sea sin fijar eso"*. O sea: NO
se fija una hora; se abre una VENTANA (por ejemplo 2 dias) y Vera elige el
momento, de dia.

Como funciona:
  - `agregar_ventana(motivo, dias)` guarda el pedido con desde/hasta.
  - `revisar()` (lo llama el bucle de llamada_espontanea) mira si hay ventanas
    vigentes, si es hora decente y si ya no se llamo por ese pedido; si toca,
    LLAMA con ese motivo y lo marca hecho.
"""
import json
import os
import random
import time

BASE = os.path.dirname(os.path.abspath(__file__))
MEM = os.path.join(BASE, "memoria")
ARCH = os.path.join(MEM, "ventanas_llamada.json")

HORA_DESDE = int(os.environ.get("VENTANA_HORA_DESDE", "9"))
HORA_HASTA = int(os.environ.get("VENTANA_HORA_HASTA", "22"))
# RE-LLAMAR (01/01): Leandro: *"puede rellamarme de haber motivo"*. La ventana NO
# se cierra con la primera llamada: puede volver a llamar si hay motivo nuevo,
# con anti-spam y un tope por ventana.
ANTI_SPAM = int(os.environ.get("VENTANA_ANTI_SPAM", "7200"))   # 2 h entre llamadas
MAX_VENTANA = int(os.environ.get("VENTANA_MAX", "4"))          # tope por ventana


def _leer():
    try:
        with open(ARCH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _guardar(items):
    try:
        os.makedirs(MEM, exist_ok=True)
        tmp = ARCH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ARCH)
        return True
    except OSError:
        return False


def agregar_ventana(motivo, dias=2):
    """Abre una ventana de `dias` para llamarlo en algun momento con ese motivo."""
    ahora = time.time()
    item = {
        "motivo": (motivo or "").strip()[:400],
        "desde": ahora,
        "hasta": ahora + max(1, int(dias)) * 86400,
        "hecho": False,
        "creado": ahora,
    }
    items = _leer()
    items.append(item)
    _guardar(items)
    return item


def vigentes():
    ahora = time.time()
    return [x for x in _leer()
            if not x.get("hecho") and float(x.get("hasta") or 0) > ahora]


def revisar():
    """Si toca llamar por alguna ventana, llama (y puede volver a llamar).

    Leandro: *"puede rellamarme de haber motivo"*. Cada llamada genera contenido
    NUEVO (llamar() convierte la consigna en contenido fresco), asi que la
    ventana queda abierta: se vuelve a llamar si paso el anti-spam y no se llego
    al tope.
    """
    items = _leer()
    ahora = time.time()
    hora = int(time.localtime(ahora).tm_hour)
    if not (HORA_DESDE <= hora < HORA_HASTA):
        return None
    for it in items:
        if it.get("hecho"):
            continue
        if float(it.get("hasta") or 0) <= ahora:
            continue
        n = int(it.get("n") or 0)
        if n >= MAX_VENTANA:
            continue
        ultimo = float(it.get("ultimo") or 0)
        if ultimo and (ahora - ultimo) < ANTI_SPAM:
            continue
        # PROBABILIDAD: reparte en el dia, no llama apenas arranca la ventana.
        if random.random() > 0.3:
            continue
        try:
            import llamar as L
            ok = L.llamar(motivo=it.get("motivo") or None)
        except Exception as exc:  # noqa: BLE001
            print("  [ventana] fallo: %r" % (exc,))
            return None
        if ok:
            it["n"] = n + 1
            it["ultimo"] = ahora
            it["ultima"] = time.strftime("%Y-%m-%d %H:%M")
            _guardar(items)
            print("  [ventana] LLAME (#%d) por pedido: %s"
                  % (it["n"], (it.get("motivo") or "")[:60]))
            return it
    return None
