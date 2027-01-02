"""Comandos REANUDAR y REINICIAR (se perdieron con el sandbox).

Vienen de la epoca de VLC (23/11) y siguen valiendo:

  REANUDAR -> el audio focus se lo saco otra app (Vera al hablar, el micro).
              VLC Android NO tiene opcion de ignorarlo, asi que se le manda
              play: `am broadcast MEDIA_BUTTON --es command 126` +
              `input keyevent KEYCODE_MEDIA_PLAY`.
  REINICIAR -> volver el tema al segundo 0. Como el tema es una URL firmada,
              "reiniciar" = volver a cargarlo: `force-stop` + `am start` con la
              misma URL (sirve para el tema actual o para el de la cola).

Los dos se piden por voz: "reanudá", "seguí", "dale play" / "reiniciá", "de
nuevo", "desde el principio".
"""
import unicodedata

# --- frases que piden cada cosa ---
_REANUDAR = (
    "reanuda", "reanudar", "reanudalo", "segui", "seguilo", "dale play",
    "play", "continua", "continua la musica", "que siga", "ponelo de nuevo en marcha",
)
_REINICIAR = (
    "reinicia", "reiniciar", "reinicialo", "de nuevo", "otra vez",
    "desde el principio", "desde cero", "empeza de nuevo", "volve a empezar",
    "restart",
)


def _norm(t):
    t = unicodedata.normalize("NFD", t or "")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " " + t.lower().strip() + " "


_PAUSAR = (
    "pausa", "pausala", "pausalo", "pausar", "pausate", "pausa la musica",
    "pause", "parala un toque", "dejala en pausa",
)


PASO_VOLUMEN = 10

_VOLUMEN = ("volumen", "volumen al", "subi el volumen", "subí el volumen",
            "baja el volumen", "bajá el volumen", "poneme el volumen",
            "mas volumen", "más volumen", "menos volumen")


def es_volumen(texto, actual=None):
    """None si no pide volumen; si pide, el valor ABSOLUTO (0-100).

    Con numero ("volumen 60") usa ese. Sin numero ("subi el volumen") mueve un
    paso sobre `actual`, el ultimo valor que reporto el celu: si no, la frase
    caia al modelo, que contestaba cualquier cosa y el volumen no cambiaba.
    """
    import re
    t = _norm(texto)
    if not any(v in t for v in _VOLUMEN):
        return None
    m = re.search(r"(\d{1,3})", texto or "")
    if m:
        return max(0, min(100, int(m.group(1))))
    base = 80 if actual is None else int(actual)
    if re.search(r"\b(subi|subir|mas|alto|arriba)\b", t):
        return min(100, base + PASO_VOLUMEN)
    if re.search(r"\b(baja|bajar|menos|bajo|abajo)\b", t):
        return max(0, base - PASO_VOLUMEN)
    return None


def es_pausar(texto):
    """True si pide PAUSAR (distinto de silencio: se puede reanudar)."""
    t = _norm(texto)
    return any((" " + f + " ") in t or t.strip() == f for f in _PAUSAR)


def es_reanudar(texto):
    t = _norm(texto)
    return any((" " + f + " ") in t or t.strip() == f for f in _REANUDAR)


def es_reiniciar(texto):
    t = _norm(texto)
    return any((" " + f + " ") in t or t.strip() == f for f in _REINICIAR)


# --- los comandos que corre el celu ---
PAQUETE = "org.videolan.vlc"

CMD_PAUSAR = (
    'input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1; '
    'input keyevent 127 >/dev/null 2>&1'
)

# REANUDAR: TRES vias (la via oficial de Android primero) y todas con timeout.
# Antes era UN keyevent sin timeout: si no le llegaba a la app, Vera decia
# "sigo" y no sonaba nada.
CMD_REANUDAR = (
    'timeout 5 cmd media_session dispatch play >/dev/null 2>&1; '
    'timeout 4 am broadcast -a android.intent.action.MEDIA_BUTTON '
    '--es command 126 >/dev/null 2>&1; '
    'timeout 4 input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1; '
    'timeout 4 input keyevent 126 >/dev/null 2>&1'
)


def cmd_reiniciar(url):
    """Reiniciar = recargar la MISMA url desde cero (VLC no tiene 'seek 0' por intent).

    El force-stop garantiza que arranca limpio (si no, VLC agrega el archivo a
    la cola en vez de reemplazarlo).
    """
    if not url:
        return None
    return (f'am force-stop {PAQUETE} >/dev/null 2>&1; sleep 1; '
            f'am start -a android.intent.action.VIEW -d "{url}" -t "audio/*" '
            f'-n {PAQUETE}/.StartActivity')


if __name__ == "__main__":
    for f in ("reanuda la musica", "segui", "dale play", "reinicia el tema",
              "otra vez", "desde el principio", "poneme un blues"):
        print("  %-24s reanudar=%s reiniciar=%s"
              % (f, es_reanudar(f), es_reiniciar(f)))
