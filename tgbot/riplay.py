"""RiPlay / RiMusic: abrir el tema en la app de musica del celu.

Por que esto es mejor que yt-dlp + VLC:
  - RiPlay reproduce YouTube Music DIRECTO (es un cliente de Music).
  - No hace falta resolver la URL firmada (que da 403 desde otra IP).
  - No hace falta yt-dlp en Termux ni pasar por VLC (que abria el video).

El intent es el mismo que usa el sistema cuando tocás un link de Music:
    am start -a android.intent.action.VIEW \
      -d "https://music.youtube.com/watch?v=<ID>" \
      -p <paquete de la app>

Paquetes conocidos:
  RiMusic  -> it.fast4x.rimusic
  RiPlay   -> se detecta con pm list packages (no lo se de memoria)
"""
import shlex

# Paquetes candidatos, en orden de preferencia. El script del celu verifica
# cual esta instalado y usa ese.
CANDIDATOS = ("it.fast4x.riplay", "com.riplay", "it.fast4x.rimusic")


def comando_riplay(video_id=None, url=None, buscar=None, paquete=None):
    """Comando para el CELU: abre el tema en RiPlay/RiMusic.

    Si no se sabe el paquete, el comando lo DETECTA en el celu con pm list
    packages (asi no hay que adivinar la version de la app).
    """
    # SIEMPRE music.youtube: RiPlay/RiMusic es cliente de YouTube MUSIC. Con
    # www.youtube.com lo trata como video comun (y eso era el bug: "video en
    # vez de audio").
    if video_id:
        url = "https://music.youtube.com/watch?v=%s" % video_id
    elif url and "youtube.com/watch" in url:
        import re as _re
        _m = _re.search(r"[?&]v=([A-Za-z0-9_-]{11})", url)
        if _m:
            url = "https://music.youtube.com/watch?v=%s" % _m.group(1)
    if not url and buscar:
        url = "https://music.youtube.com/search?q=%s" % buscar.replace(" ", "+")
    if not url:
        return None
    q = shlex.quote(url)
    if paquete:
        pk = shlex.quote(paquete)
        return f'am start -a android.intent.action.VIEW -d {q} -p {pk}'
    # __APP__ es un MARCADOR: el script del celu lo reemplaza por el paquete
    # que YA detecto al arrancar (con 4 vias: pm, pm -3, cmd package, intent).
    # Antes el comando traia su propia deteccion floja (solo `pm list packages`)
    # y fallaba aunque el script ya hubiera encontrado la app.
    return f'am start -a android.intent.action.VIEW -d {q} -p __APP__'


if __name__ == "__main__":
    print(comando_riplay(video_id="fpIIFWTR3WM"))


# FORMATOS de URL que se prueban en el celu, del mas probable al menos.
# RiPlay es un fork de RiMusic (cliente de YouTube Music). Si "URL valida"
# aparece, es que el esquema no le sirve: se prueban estos en orden.
FORMATOS = (
    "https://music.youtube.com/watch?v={id}",
    "https://www.youtube.com/watch?v={id}",
    "https://youtu.be/{id}",
    "vnd.youtube:{id}",
    "https://music.youtube.com/watch?v={id}&feature=share",
)


def comandos_por_formato(video_id, paquete="__APP__"):
    """Un comando por CADA formato, separados por ' ;; ' para probar en orden."""
    partes = []
    for f in FORMATOS:
        u = f.format(id=video_id)
        partes.append(
            f'am start -a android.intent.action.VIEW -d "{u}" -p {paquete}')
    return " ;; ".join(partes)
