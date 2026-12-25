#!/usr/bin/env python3
"""Generador CONTINUO de la radio: cada CADA_SEG segundos crea un tema nuevo.

La receta la inventa la IA (`radio_vibe.receta_ia`). Si la IA falla, se usa una
receta aleatoria (sin presets) para no cortar la musica. Despues de guardar,
poda los mas viejos y dispara el rescan de Navidrome para que SUB/WAVE lo vea.
"""
import os
import sys
import time
import traceback

sys.path.insert(0, "/workspace")
import radio_vibe as rv  # noqa: E402

CADA = int(os.environ.get("CADA_SEG", "300"))
TOPE = int(os.environ.get("TOPE_TEMAS", "40"))
OUT = os.environ.get("SALIDA", "/workspace/subwave/musica")


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def main():
    log("generador continuo: cada %ss, tope %s temas, salida %s" % (CADA, TOPE, OUT))
    while True:
        t0 = time.time()
        try:
            rec = rv.receta_ia()
            if rec:
                log("receta IA: %s" % (rec.get("titulo") or "?"))
            else:
                rec = rv.receta_random()
                log("receta random: %s" % rec["titulo"])
            rv.guardar(rec, OUT)
            rv.podar(OUT, TOPE)
            log("rescan: %s" % ("ok" if rv.rescan() else "fallo"))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        falta = CADA - (time.time() - t0)
        if falta > 0:
            time.sleep(falta)


if __name__ == "__main__":
    main()
