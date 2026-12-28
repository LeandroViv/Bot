"""VIGIA DE LA PLAYLIST (27/12): revisa el cierre y reintenta el agregado.

Cada 10 s mira si quedo una tanda pendiente de agregar a la playlist
(`guardar_pendiente` con hay+listo). Si a los 20 s la app no la tomo, re-arma la
orden (guardar_ts vencido) y cuenta los intentos. A los 3 deja el aviso en el
log. No usa LLM: es barato y corre siempre.
"""
import os
import sys
import time

VOZ = os.path.realpath("/workspace/voz")
P = os.path.dirname(VOZ)
sys.path.insert(0, os.path.join(P, "tgbot"))
import radio_levyra as r  # noqa: E402

ultimo = 0.0
intentos = 0
aviso = False
print("[vigia] arranco (cada 10 s) | proyecto %s" % P, flush=True)
while True:
    try:
        gp = r.guardar_pendiente()
        if gp.get("hay") and gp.get("listo"):
            if not ultimo:
                ultimo = time.time()
                print("[vigia] cierre de lista: orden de agregado pendiente (%d temas)"
                      % gp.get("n", 0), flush=True)
            elif time.time() - ultimo >= 20:
                d = r._leer()
                tanda = d.get("guardar_tanda") or []
                if tanda:
                    d["guardar_ts"] = time.time() - 60
                    r._guardar(d)
                    intentos += 1
                    ultimo = time.time()
                    print("[vigia] reintento de agregado #%d (%d temas)"
                          % (intentos, len(tanda)), flush=True)
                    if intentos >= 3 and not aviso:
                        aviso = True
                        print("[vigia] AVISO: la app no toma el agregado tras 3 "
                              "intentos; la orden queda igual", flush=True)
        else:
            if ultimo:
                print("[vigia] orden tomada por la app: ok", flush=True)
            ultimo, intentos, aviso = 0.0, 0, False
    except Exception as e:  # noqa: BLE001
        print("[vigia] error: %r" % (e,), flush=True)
    time.sleep(10)
