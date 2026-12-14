"""Recordatorios y llamadas programadas: "llamame en 5 minutos con X".

El bot guarda el pedido (cuando, que tema, que info junta) y un loop lo dispara
en el momento justo, llamando por Telegram con el ring.

Archivo: /workspace/tgbot/memoria/recordatorios.json
"""
import json
import os
import sys
import time

sys.path.insert(0, "/workspace/tgbot")
BASE = "/workspace/tgbot/memoria"
ARCHIVO = os.path.join(BASE, "recordatorios.json")


def _leer():
    try:
        return json.load(open(ARCHIVO, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _escribir(lista):
    os.makedirs(BASE, exist_ok=True)
    with open(ARCHIVO, "w", encoding="utf-8") as f:
        json.dump(lista, f, ensure_ascii=False, indent=1)


def agregar(cuando, tema, info="", motivo=None):
    """Agrega un recordatorio. `cuando` es un timestamp (epoch)."""
    lista = _leer()
    lista.append({"cuando": float(cuando), "tema": tema, "info": info,
                  "motivo": motivo or tema, "hecho": False})
    _escribir(lista)
    return lista[-1]


def pendientes():
    return [r for r in _leer() if not r.get("hecho")]


def vencidos(ahora=None):
    ahora = ahora or time.time()
    return [r for r in _leer() if not r.get("hecho") and r["cuando"] <= ahora]


def marcar_hecho(cuando):
    lista = _leer()
    for r in lista:
        if abs(r["cuando"] - cuando) < 0.01:
            r["hecho"] = True
    _escribir(lista)


def disparar_vencidos(seco=False):
    """Dispara los recordatorios vencidos (llama por Telegram).

    Con `seco=True` NO llama: solo dice que habria llamado. Sirve para testear.
    """
    import llamar as L
    seco = seco or os.environ.get("LLAMADAS_SECO", "").strip() in ("1", "si", "true")
    n = 0
    for r in vencidos():
        try:
            texto = r.get("motivo") or r.get("tema") or "Recordatorio"
            # MOTIVO CORTO: no copiar la frase literal del usuario en el
            # mensaje de la llamada ("llamame para..." -> "contarte ...").
            try:
                from cerebro import _motivo_corto
                texto = _motivo_corto(texto)
            except Exception:  # noqa: BLE001
                pass
            L.llamar(motivo=texto, seco=seco)
            marcar_hecho(r["cuando"])
            print(f"  recordatorio {'(SECO) ' if seco else ''}disparado: {r['tema']}", flush=True)
            n += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  [recordatorio] fallo: {exc!r}", flush=True)
    return n


def loop(cada=20):
    """Revisa cada N segundos si hay algo para disparar."""
    print(f"recordatorios: revisando cada {cada}s", flush=True)
    while True:
        try:
            disparar_vencidos()
        except Exception as exc:  # noqa: BLE001
            print(f"  [recordatorios] error: {exc!r}", flush=True)
        time.sleep(cada)


if __name__ == "__main__":
    if "--loop" in sys.argv:
        i = sys.argv.index("--loop")
        cada = int(sys.argv[i + 1]) if len(sys.argv) > i + 1 else 20
        loop(cada)
    elif "--ver" in sys.argv:
        print(json.dumps(pendientes(), ensure_ascii=False, indent=2))
    elif "--disparar" in sys.argv:
        print("disparados:", disparar_vencidos())
    else:
        print("uso: recordatorios.py --loop [seg] | --ver | --disparar")
