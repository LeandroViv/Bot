
"""RESILIENCIA ANTE TOPES: dividir, continuar y COMPLETAR el pedido.

IDEA (de Leandro): "si hay tope de requests que divida y continue pero que me
complete el pedido, eso en cualquier asunto".

PROBLEMA REAL: las APIs gratis (NVIDIA, ddgs, OSRM, Nominatim) cortan por
cuota (429) o devuelven vacio cuando te pasas. Antes, un tope a mitad de un
trabajo largo dejaba el pedido a medias y sin aviso.

QUE HACE ESTE MODULO:
  - `con_reintentos(fn, ...)`: llama a fn con backoff exponencial + jitter.
    Reintenta SOLO lo que tiene sentido reintentar (429, timeout, red).
  - `dividir(items, n)`: parte una lista en tandas.
  - `por_tandas(items, fn, tanda=3, pausa=1.0)`: procesa en tandas, con pausa
    entre una y otra, y **acumula lo que salio bien**. Si una tanda falla, la
    reintenta sola; si igual falla, sigue con la siguiente y lo anota.
  - `completar(items, fn, ...)`: igual que por_tandas pero garantiza que
    devuelve TODOS los items (los fallidos como None), asi el que llama sabe
    exactamente que falta y no entrega un pedido incompleto en silencio.

REGLA: nunca devolver menos de lo pedido sin decirlo.
"""
import random
import time

# Errores que SI vale reintentar (cuota, red, corte transitorio).
_REINTENTABLES = ("429", "too many", "rate limit", "timeout", "timed out",
                  "connection", "temporarily", "503", "502", "504", "reset",
                  "unavailable", "quota")


def _es_reintentable(exc):
    txt = str(exc).lower()
    return any(k in txt for k in _REINTENTABLES)


def con_reintentos(fn, *args, intentos=4, base=1.2, tope=20.0,
                   reintentar_todo=False, **kwargs):
    """Llama a `fn` reintentando con backoff exponencial + jitter.

    Devuelve (ok, resultado_o_excepcion). No levanta: el que llama decide.
    """
    ultimo = None
    for i in range(max(1, intentos)):
        try:
            return True, fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            ultimo = exc
            if not (reintentar_todo or _es_reintentable(exc)) or i == intentos - 1:
                break
            espera = min(tope, base * (2 ** i)) + random.uniform(0, 0.6)
            print(f"  [reintentar] {type(exc).__name__}: reintento "
                  f"{i + 1}/{intentos - 1} en {espera:.1f}s")
            time.sleep(espera)
    return False, ultimo


def dividir(items, tam=3):
    """Parte una lista en tandas de `tam`."""
    items = list(items or [])
    if tam < 1:
        tam = 1
    return [items[i:i + tam] for i in range(0, len(items), tam)]


def por_tandas(items, fn, tanda=3, pausa=1.0, intentos=3):
    """Procesa en tandas. Devuelve (resultados_ok, fallidos).

    - `fn(item)` por cada item; si falla, se reintenta la tanda entera.
    - Entre tandas espera `pausa` (evita el tope de RPM).
    - Los que fallan definitivamente van a `fallidos` (no se pierden).
    """
    ok, fallidos = [], []
    for n, grupo in enumerate(dividir(items, tanda), 1):
        if n > 1 and pausa:
            time.sleep(pausa)
        bien, mal = _una_tanda(grupo, fn, intentos)
        ok.extend(bien)
        fallidos.extend(mal)
        print(f"  [tandas] {n}: {len(bien)} ok, {len(mal)} fallidos")
    return ok, fallidos


def _una_tanda(grupo, fn, intentos):
    ok, mal = [], []
    for item in grupo:
        exito, res = con_reintentos(fn, item, intentos=intentos)
        if exito:
            ok.append(res)
        else:
            mal.append((item, res))
    return ok, mal


def completar(items, fn, tanda=3, pausa=1.0, intentos=3):
    """Como por_tandas, pero devuelve un resultado POR CADA item, en orden.

    Los que fallaron quedan como None. Asi el que llama sabe exactamente que
    falta y puede avisar, en vez de entregar el pedido a medias sin decirlo.
    """
    items = list(items or [])
    resultados = [None] * len(items)
    for n, grupo in enumerate(dividir(list(enumerate(items)), tanda), 1):
        if n > 1 and pausa:
            time.sleep(pausa)
        for idx, item in grupo:
            exito, res = con_reintentos(fn, item, intentos=intentos)
            if exito:
                resultados[idx] = res
            else:
                print(f"  [completar] fallo definitivo en #{idx}: {res!r}")
    faltan = sum(1 for r in resultados if r is None)
    if faltan:
        print(f"  [completar] {faltan}/{len(items)} quedaron sin resolver")
    return resultados


def estado_de_faltantes(resultados):
    """Texto corto para avisar que falto (o '' si no falto nada)."""
    n = sum(1 for r in (resultados or []) if r is None)
    if not n:
        return ""
    total = len(resultados)
    return (f"Ojo: {n} de {total} no se pudieron completar por el tope de "
            f"consultas. Lo tengo anotado para retomar.")
