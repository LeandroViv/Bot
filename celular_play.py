
#!/usr/bin/env python3
"""Reproductor remoto para Android (Termux) — usa el mismo bot @lv_vibebot.

No habla con Telegram (dos procesos con el mismo token dan 409 Conflict). En su
lugar le pregunta a la AGENDA si hay musica en cola: cuando el bot recibe un
pedido de musica (por voz o texto), lo deja en la cola del servidor, y este
script lo saca y lo suena en el telefono.

Requisitos en el celu (Termux):
    pkg update && pkg install python mpv ffmpeg
    pip install yt-dlp
    termux-wake-lock        # que Android no lo duerma

Config (variables de entorno):
    AGENDA_URL      base de la agenda (default: el runtime publico)
    AGENDA_TOKEN    token de la agenda (esta en /workspace/agenda/.agenda_token)

Uso: correrlo en Termux y dejarlo. Hablale a @lv_vibebot: "che poneme soda
stereo" -> suena aca. Ctrl-C para cortar.
"""

import json
import os
import subprocess
import time
import urllib.parse
import urllib.request

BASE = os.environ.get(
    "AGENDA_URL",
    "https://work-2-svhtmsdhvxgwktur.prod-runtime.all-hands.dev").rstrip("/")
TOKEN = os.environ.get("AGENDA_TOKEN", "").strip()
ESPERA = float(os.environ.get("PLAY_ESPERA", "5"))


def api(ruta):
    url = f"{BASE}{ruta}"
    sep = "&" if "?" in ruta else "?"
    if TOKEN:
        url += f"{sep}t={urllib.parse.quote(TOKEN)}"
    req = urllib.request.Request(url)
    req.add_header("X-Agenda-Token", TOKEN)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def siguiente():
    try:
        d = api("/api/musica_siguiente")
    except Exception:  # noqa: BLE001
        return None
    return (d or {}).get("tema")


def reproducir(tema):
    print(f"🎵 {tema}", flush=True)
    # yt-dlp resuelve la mejor pista y la tira por stdout; mpv la suena en el celu.
    # La IP del celu es residencial: YouTube no la bloquea como a la del sandbox.
    p1 = subprocess.Popen(
        ["yt-dlp", "-f", "bestaudio/best", "-o", "-", f"ytsearch1:{tema}"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    p2 = subprocess.Popen(["mpv", "--no-video", "-"], stdin=p1.stdout)
    p1.stdout.close()
    p2.wait()


def main():
    print(f"✅ Reproductor listo. Cola: {BASE}  (Ctrl-C para cortar)", flush=True)
    while True:
        tema = siguiente()
        if tema:
            try:
                reproducir(tema)
            except Exception as exc:  # noqa: BLE001
                print(f"⚠️ fallo al reproducir: {exc!r}", flush=True)
        else:
            time.sleep(ESPERA)


if __name__ == "__main__":
    main()
