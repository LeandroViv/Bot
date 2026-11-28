"""mpv-android: el comando correcto para que REPRODUZCA (no que pregunte).

Verificado leyendo el codigo de mpv-android:

1. `-n is.xyz.mpv/.MainActivity` abre el SELECTOR de archivos, no el
   reproductor. La activity que reproduce es `MPVActivity`.
2. La forma que usa la doc oficial es con `-p` (paquete) + `-t audio/*`:
       am start -a android.intent.action.VIEW -d "URL" -t audio/* -p is.xyz.mpv
3. TRAMPA: la URL de googlevideo NO tiene extension. Sin `-t audio/*` el
   filtro por pathPattern no matchea y no abre NADA ("mpv sin enterarse").

Este modulo arma ese comando. Se usa desde musica.py y desde el script del celu.
"""

PAQUETE = "org.videolan.vlc"


def comando_mpv(url, mime="audio/*"):
    """Comando de Termux para que VLC reproduzca `url` de una.

    VLC con `-n org.videolan.vlc/.StartActivity` abre el reproductor y
    reproduce solo (no hay que tocar play).
    """
    return (f'am start -a android.intent.action.VIEW '
            f'-d "{url}" -n {PAQUETE}/.StartActivity')


def comando_parar(url_silencio):
    """Parar = cargar el MP3 de silencio con el MISMO intent.

    Desde Termux NO se puede matar otra app (FORCE_STOP_PACKAGES es
    signature|privileged, KILL_BACKGROUND_PROCESSES no esta declarado y el
    receiver de mpv es exported=false). La unica via que anda: reemplazar el
    tema por un MP3 de silencio.
    """
    return comando_mpv(url_silencio)


if __name__ == "__main__":
    print(comando_mpv("https://www.youtube.com/watch?v=XXXX"))
    print(comando_parar("https://ejemplo/mudo.mp3"))
