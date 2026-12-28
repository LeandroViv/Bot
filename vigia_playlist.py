"""VIGIA DE LA PLAYLIST (27/12): (1) reintenta el agregado, (2) mantiene la cola.

Por que el (2): el refill depende del LLM y con el proxy en 402 la cola quedaba
VACIA -> al llegar el tema de cierre no habia nada para agregar ("armando (0 ids
de 0 temas)"). Si la cola baja de 5 temas con id, se siembra de un catalogo por
vibra y se resuelven los ids (YouTube). Cero LLM.
"""
import os
import sys
import time

VOZ = os.path.realpath("/workspace/voz")
P = os.path.dirname(VOZ)
sys.path.insert(0, os.path.join(P, "tgbot"))
import radio_levyra as r  # noqa: E402

CATALOGO = {
    "blues": [
        "Muddy Waters - Hoochie Coochie Man", "Howlin Wolf - Spoonful",
        "Elmore James - The Sky Is Crying", "B.B. King - Sweet Little Angel",
        "T-Bone Walker - T-Bone Shuffle", "Etta James - At Last",
        "Little Walter - My Babe", "Sonny Boy Williamson - Bring It On Home",
        "Jimmy Reed - Baby What You Want Me to Do", "Freddie King - Going Down",
        "Otis Rush - I Cant Quit You Baby", "Albert King - The Hunter",
        "Willie Dixon - I Just Want to Make Love to You",
        "Big Mama Thornton - Ball and Chain", "Snooks Eaglin - Thats All Right",
    ],
}
GENERICO = ["B.B. King - Rock Me Baby", "Muddy Waters - Rollin Stone",
            "Howlin Wolf - Smokestack Lightning", "Etta James - Id Rather Go Blind"]


def mantener_cola():
    d = r._leer()
    vib = (d.get("vibe") or "").strip()
    if not vib:
        return
    cola = r._cola_actual(d)
    con_id = [x for x in cola if x.get("id")]
    if len(con_id) >= 5:
        return
    if time.time() - float(d.get("siembra_ts") or 0) < 120:
        return
    pool = CATALOGO.get(vib.lower(), GENERICO)
    hist = set(x.lower() for x in (d.get("historial") or []) if isinstance(x, str))
    ya = set((x.get("q") or "").lower() for x in cola)
    nuevos = [q for q in pool if q.lower() not in hist and q.lower() not in ya][:10]
    if not nuevos:
        nuevos = [q for q in pool if q.lower() not in ya][:10]
    if not nuevos:
        return
    d["siembra_ts"] = time.time()
    d["cola"] = cola + [{"q": q, "dur": 210} for q in nuevos]
    r._guardar(d)
    print("[vigia] cola baja (%d con id): siembro %d temas de %r"
          % (len(con_id), len(nuevos), vib), flush=True)
    try:
        r._resolver_ids([{"q": q, "dur": 210} for q in nuevos], tope_seg=45)
    except Exception as e:  # noqa: BLE001
        print("[vigia] resolver ids: %r" % (e,), flush=True)


ultimo = 0.0
intentos = 0
aviso = False
print("[vigia] arranco (cada 10 s) | proyecto %s" % P, flush=True)
while True:
    try:
        mantener_cola()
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
                              "intentos", flush=True)
        else:
            if ultimo:
                print("[vigia] orden tomada por la app: ok", flush=True)
            ultimo, intentos, aviso = 0.0, 0, False
    except Exception as e:  # noqa: BLE001
        print("[vigia] error: %r" % (e,), flush=True)
    time.sleep(10)
