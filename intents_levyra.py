"""Corre en TERMUX: baja, reproduce y borra los temas de Vera por intent.

NO usa M3U ni listas: pide el proximo tema al server, lo BAJA por intent,
lo manda a SONAR por intent, y cuando pasa al siguiente BORRA el anterior.

USO (en Termux):
    python3 intents_levyra.py            # loop cada 5 s
    python3 intents_levyra.py --una      # una sola pasada (para probar)
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

URL = "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev"
PKGS = ("com.luc4n3x.levyra.debug", "com.luc4n3x.levyra")
ESTADO = os.path.expanduser("~/.vera_levyra.json")


def pedir_siguiente():
    try:
        req = urllib.request.Request(URL + "/cola_siguiente", data=b"{}",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8", "replace") or "{}")
    except Exception as e:
        print("  [intents] no pude pedir: %r" % (e,))
        return {}


def estado_leer():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def estado_guardar(d):
    try:
        with open(ESTADO, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def disparar(args, pkg):
    cmd = ["am"] + args + ["-p", pkg]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
        salida = ((r.stdout or "") + (r.stderr or "")).strip()
        if "Error" not in salida and "Exception" not in salida:
            return True, salida[:80]
        return False, salida[:80]
    except Exception as e:
        return False, repr(e)


def en_todos(args):
    for pkg in PKGS:
        ok, salida = disparar(args, pkg)
        if ok:
            return pkg, salida
    return "", ""


def bajar(tema):
    """Baja el audio del tema por intent (Levyra lo guarda offline)."""
    return en_todos(["broadcast", "-a", "com.vera.action.DOWNLOAD",
                     "--es", "videoId", tema.get("id", ""),
                     "--es", "titulo", tema.get("q", ""),
                     "--es", "artista", tema.get("q", "").split(" - ")[0],
                     "--ei", "dur", str(int(tema.get("dur") or 210))])


def sonar(tema):
    """Manda a reproducir el tema por intent (busqueda)."""
    q = tema.get("q") or ""
    return en_todos(["start", "-a", "android.media.action.MEDIA_PLAY_FROM_SEARCH",
                     "--es", "query", q,
                     "--ez", "levyra.autoplay", "true",
                     "--ez", "levyra.auto", "true"])


def borrar(video_id):
    """Borra el archivo del tema anterior."""
    if not video_id:
        return
    en_todos(["broadcast", "-a", "com.vera.action.DELETE",
              "--es", "videoId", video_id])


def main():
    una = "--una" in sys.argv
    while True:
        d = pedir_siguiente()
        if not d.get("ok") or not d.get("q"):
            print("  [intents] sin tema nuevo:", d.get("error") or d)
            if una:
                return
            time.sleep(8)
            continue
        tema = {"q": d.get("q"), "dur": d.get("dur")}
        # el server manda el id en el campo "id" si esta
        if d.get("id"):
            tema["id"] = d["id"]
        est = estado_leer()
        anterior = est.get("id") or ""
        # 1) bajar el que viene
        pkg, salida = bajar(tema)
        print("  [intents] baja %s -> %s %s" % (tema["q"][:40], pkg or "-", salida))
        # 2) mandarlo a sonar
        pkg, salida = sonar(tema)
        print("  [intents] suena %s -> %s %s" % (tema["q"][:40], pkg or "-", salida))
        # 3) borrar el anterior (ya no se usa)
        if anterior and anterior != tema.get("id"):
            borrar(anterior)
            print("  [intents] borrado anterior %s" % anterior)
        estado_guardar({"id": tema.get("id") or "", "q": tema["q"], "ts": time.time()})
        if una:
            return
        # espera lo que dura el tema antes de pedir el siguiente
        time.sleep(max(60, int(tema.get("dur") or 210)))


if __name__ == "__main__":
    main()
