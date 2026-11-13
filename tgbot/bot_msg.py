"""Arranca el bot de MENSAJES (el segundo bot, para los avisos).

Es el MISMO bot.py, pero con el token del bot de mensajes. Va en un archivo
aparte (bot_msg.py) para que `pgrep -f 'bot_msg.py'` lo distinga del de llamada
y el arrancador sea idempotente.

Los avisos que manda este bot caen en SU chat, que tiene el sonido normal de
Android (no el ring). Asi una llamada y un mensaje suenan distinto.

Uso:  TELEGRAM_TOKEN=<token del bot de mensajes> python3 bot_msg.py
"""
import os
import sys

sys.path.insert(0, "/workspace/tgbot")

# El token tiene que venir del archivo del bot de mensajes si no esta en el env.
if not os.environ.get("TELEGRAM_TOKEN"):
    try:
        with open("/workspace/tgbot/token_msg.txt") as f:
            os.environ["TELEGRAM_TOKEN"] = f.read().strip()
    except OSError:
        pass

import bot  # noqa: E402

if __name__ == "__main__":
    bot.main()
