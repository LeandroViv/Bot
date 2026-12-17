"""Corre en TERMUX: pide los intents al server y los dispara a Levyra.

USO (en Termux):
    python3 intents_levyra.py            # loop cada 5 s
    python3 intents_levyra.py --una      # una sola pasada (para probar)

OJO: Android 10+ NO deja abrir activities desde segundo plano. Termux tiene que
estar en PRIMER PLANO (o darle "iniciar actividades en segundo plano" en Ajustes
-> Apps -> Termux).
"""
import json
import subprocess
import sys
import time
import urllib.request

URL = "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev"
PKGS = ("com.luc4n3x.levyra", "com.luc4n3x.levyra.debug")


def pedir():
    try:
        with urllib.request.urlopen(URL + "/intent_levyra", timeout=15) as r:
            return json.loads(r.read().decode("utf-8", "replace") or "{}")
    except Exception as e:
        print("  [intents] no pude pedir: %r" % (e,))
        return {}


def disparar(it):
    tipo = (it.get("tipo") or "").strip()
    texto = (it.get("texto") or "").strip()
    if not tipo or not texto:
        return
    for pkg in PKGS:
        comp = pkg + "/com.luc4n3x.levyra.MainActivity"
        if tipo == "playlist":
            cmd = ["am", "start", "-a", "android.intent.action.SEND",
                   "-t", "text/plain", "--es",
                   "android.intent.extra.TEXT", texto, "-n", comp]
        else:
            cmd = ["am", "start", "-a",
                   "android.media.action.MEDIA_PLAY_FROM_SEARCH",
                   "--es", "query", texto,
                   "--ez", "levyra.autoplay", "false",
                   "--ez", "levyra.auto", "false", "-n", comp]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            print("  [intents] %s -> %s %s" % (tipo, texto[:40],
                                               (r.stdout or r.stderr).strip()[:80]))
            if "Error" not in (r.stdout or "") and "Exception" not in (r.stderr or ""):
                return
        except Exception as e:
            print("  [intents] %s fallo: %r" % (pkg, e))


def main():
    una = "--una" in sys.argv
    while True:
        d = pedir()
        for it in (d.get("items") or []):
            disparar(it)
        if una:
            break
        time.sleep(5)


if __name__ == "__main__":
    main()
