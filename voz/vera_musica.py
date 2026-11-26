#!/usr/bin/env python3
# ============================================================
#  VERA MUSICA (Termux) - Python, un solo archivo, sin dependencias
# ============================================================
# Le pedis musica a Vera (por voz o Telegram) y este script la ABRE en el celu.
# LEGAL: solo abre la app con una busqueda (deep links). No baja musica.
#
# USO EN TERMUX:
#   1. pkg install python termux-api
#   2. python musica.py
#
# La key va en una variable de entorno o en ~/.vera_key (NUNCA en el codigo).
# ============================================================
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request

_RID = os.environ.get("RUNTIME_ID", "").strip()
VERA_URL = os.environ.get(
    "VERA_URL",
    ("https://work-2-%s.prod-runtime.all-hands.dev" % _RID) if _RID
    else "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev").rstrip("/")
CADA = int(os.environ.get("CADA", "5"))


def _key():
    k = os.environ.get("OPENHANDS_API_KEY", "").strip()
    if k:
        return k
    try:
        return open(os.path.expanduser("~/.vera_key")).read().strip()
    except OSError:
        return ""


def url_actual():
    """Saca la URL del server sola (si hay key)."""
    k = _key()
    if not k:
        return ""
    try:
        req = urllib.request.Request(
            "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100",
            headers={"Authorization": f"Bearer {k}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read().decode())
        for s in d.get("items", []):
            if s.get("status") == "RUNNING":
                for u in (s.get("exposed_urls") or []):
                    if u.get("name") == "WORKER_2":
                        return u.get("url", "")
    except Exception:
        pass
    return ""


def pedir(url):
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            return json.loads(r.read().decode() or "{}")
    except Exception:
        return None


def abrir(comando):
    """Abre el comando en Android (termux-open-url o am start)."""
    print("->", comando)
    try:
        if "termux-open-url" in comando:
            subprocess.run(["sh", "-c", comando], timeout=20,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except Exception:
        pass
    # Respaldo: saco la URL y la abro con am start.
    url = ""
    if '-d "' in comando:
        url = comando.split('-d "', 1)[1].rsplit('"', 1)[0]
    elif 'termux-open-url "' in comando:
        url = comando.split('termux-open-url "', 1)[1].rsplit('"', 1)[0]
    if url:
        for cmd in (["am", "start", "-a", "android.intent.action.VIEW", "-d", url],
                    ["termux-open-url", url]):
            try:
                subprocess.run(cmd, timeout=20,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except Exception:
                continue
    return False


def main():
    global VERA_URL
    print("== VERA MUSICA ==")
    print("escuchando (cada %ss) | server: %s" % (CADA, VERA_URL))
    if not _key():
        print("(sin key: si el sandbox cambia de URL, pone la nueva en VERA_URL)")
    while True:
        # LATIDO: aviso que el CELU esta vivo (y disponible para que me llame).
        # Si el celu se apaga (o me lo olvido), esto se corta y Vera lo sabe.
        pedir(VERA_URL + "/vivo?latir=1&nota=termux")
        d = pedir(VERA_URL + "/musica")
        if d is None:
            n = url_actual()
            if n and n.rstrip("/") != VERA_URL:
                VERA_URL = n.rstrip("/")
                print("URL nueva:", VERA_URL)
            time.sleep(8)
            continue
        for item in d.get("pendientes", []):
            cmd = item.get("comando", "")
            if cmd and abrir(cmd):
                enc = urllib.parse.quote(cmd)
                pedir(VERA_URL + "/musica?hecho=" + enc)
                print("   listo!")
        time.sleep(CADA)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nchau!")
