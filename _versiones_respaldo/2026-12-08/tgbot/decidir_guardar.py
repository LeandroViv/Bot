
"""Guarda cuando fue la ultima llamada (para no repetir seguido)."""
import time

ULTIMO = "/workspace/tgbot/ultima_llamada.txt"


def marcar_llamada():
    try:
        open(ULTIMO, "w").write(str(time.time()))
    except OSError:
        pass
