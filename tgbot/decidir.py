"""El bot DECIDE si te llama, RAZONANDO (no al azar).

Usa cerebro.razonar_llamada(): mira la hora, la agenda, el diario de charlas,
sus reflexiones acumuladas y (si hace falta) busca en la web. Encadena los
pasos y decide SI/NO y con que MOTIVO.

Uso:
  python3 decidir.py              # decide una vez (llama si corresponde)
  python3 decidir.py --loop 30    # decide cada 30 min
  python3 decidir.py --reflexion  # ademas, saca un aprendizaje nuevo
"""
import argparse
import sys
import time

sys.path.insert(0, "/workspace/tgbot")
import cerebro
import llamar as L
from decidir_guardar import marcar_llamada


def una_vez(reflexionar=False, automejora=False):
    llamar_si, motivo, cadena = cerebro.razonar_llamada()
    print("\n".join(cadena))
    print(f"=> llamar={llamar_si} | motivo={motivo}")
    if reflexionar:
        ap = cerebro.reflexionar()
        if ap:
            print(f"\n[reflexion nueva]\n{ap}")
    if automejora:
        try:
            import mejora
            r = mejora.autocriticar()
            if r:
                print(f"\n[automejora]\n{r}")
        except Exception as exc:  # noqa: BLE001
            print(f"  [automejora] fallo: {exc!r}")
        try:
            import abstraer
            casos = mejora._leer() if hasattr(mejora, "_leer") else []
            d = abstraer.profundizar(casos)
            if d:
                print(f"\n[abstraccion]\n{d}")
        except Exception as exc:  # noqa: BLE001
            print(f"  [abstraccion] fallo: {exc!r}")
    if llamar_si:
        L.llamar(motivo=motivo)
        marcar_llamada()
    return llamar_si


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=int, help="decide cada N minutos")
    ap.add_argument("--reflexion", action="store_true", help="reflexiona antes de decidir")
    ap.add_argument("--automejora", action="store_true",
                    help="ademas, corre la secuencia de automejora")
    a = ap.parse_args()
    if a.loop:
        print(f"razonando: el AGENTE decide el proximo momento (base {a.loop} min)")
        while True:
            una_vez(a.reflexion, a.automejora)
            _espera = cerebro.espera_min()
            if _espera:
                print(f"proximo chequeo en {_espera} min (lo decidio el agente)",
                      flush=True)
            else:
                _espera = a.loop
                print(f"proximo chequeo en {_espera} min (base: el agente no "
                      f"dijo cuando)", flush=True)
            time.sleep(_espera * 60)
    else:
        una_vez(a.reflexion, a.automejora)


if __name__ == "__main__":
    main()
