"""VLC abre la PISTA DE AUDIO, no la pagina de YouTube.

Por que hay que resolverlo EN EL CELU:
  YouTube firma la URL de audio CON LA IP de quien la pide. Si la resuelve el
  sandbox, el celu recibe 403 al abrirla. Ya se probo con 5 clientes de yt-dlp
  desde el sandbox: todos 403. La unica que anda es la IP residencial del celu.

Entonces el reparto es:
  SERVIDOR -> decide QUE buscar (metadatos, da igual su IP) y manda el video_id
  CELU     -> corre `yt-dlp -g -f bestaudio <url>` y abre VLC con ESA url

El comando que se encola es un one-liner que hace eso en el celu. Asi VLC abre
la pista de audio directa (suena solo, sin cargar video ni la pagina).
"""
import shlex

PAQUETE = "org.videolan.vlc"


def comando_audio(video_id=None, url=None, buscar=None):
    """Comando para el CELU: resuelve el audio con SU IP y lo abre en VLC.

    Devuelve un string listo para `eval` en el script de Termux.
    """
    if not url and video_id:
        url = "https://www.youtube.com/watch?v=%s" % video_id
    if not url and buscar:
        url = "ytsearch1:%s" % buscar
    if not url:
        return None
    # yt-dlp -g devuelve la URL directa del stream de audio.
    # -f bestaudio: solo audio (no video).
    # La primera linea es la URL; se la paso a VLC con -n (activity que reproduce).
    q = shlex.quote(url)
    # En Termux el binario es `yt-dlp`; si no esta, se usa `python3 -m yt_dlp`.
    # (En el sandbox solo existe el modulo, y asi el mismo comando sirve en los dos.)
    return (
        'YT="yt-dlp"; command -v yt-dlp >/dev/null 2>&1 || YT="python3 -m yt_dlp"; '
        'AUDIO=$($YT -g -f "bestaudio[ext=m4a]/bestaudio" --no-warnings '
        f'{q} 2>/dev/null | head -1); '
        'if [ -n "$AUDIO" ]; then '
        f'am start -a android.intent.action.VIEW -d "$AUDIO" -t "audio/*" '
        f'-n {PAQUETE}/.StartActivity; '
        'else '
        # El else abria la PAGINA de YouTube (por eso "se abre video, era
        # audio"). Mejor NO abrir nada y avisar: VLC con la pagina muestra el
        # video, que es justo lo que no queremos.
        'echo "SIN-AUDIO"; '
        'fi'
    )


if __name__ == "__main__":
    print(comando_audio(video_id="ABC123"))
