"""Dos bots, dos chats, dos sonidos.

POR QUE DOS BOTS
Telegram NO deja elegir el sonido de notificacion por API (solo existe
`disable_notification`, que silencia). El sonido es **uno por chat** y lo maneja
Telegram/Android. Entonces, para que suene DISTINTO una llamada de un mensaje,
la unica forma es tener DOS chats: uno para llamadas y otro para mensajes.

- Bot de LLAMADA  (TELEGRAM_TOKEN)      -> su chat tiene el RING asignado.
- Bot de MENSAJE  (TELEGRAM_TOKEN_MSG)  -> su chat tiene el aviso normal
                                           (o el sonido de Android por defecto).

Si todavia no creaste el segundo bot, todo cae al bot de llamada y sigue
funcionando como antes (no rompe nada).
"""
import json
import os
import urllib.parse
import urllib.request

BASE = "/workspace/tgbot"
CHAT_LLAMADA_FILE = os.path.join(BASE, "chat_id.txt")
CHAT_MENSAJE_FILE = os.path.join(BASE, "chat_id_msg.txt")


def _token_de_archivo(ruta):
    """Lee un token de un archivo (chmod 600). Asi no queda en el codigo."""
    try:
        with open(ruta) as f:
            return f.read().strip()
    except OSError:
        return ""


def token_llamada():
    """Token del bot de LLAMADA: SIEMPRE del archivo token.txt.

    OJO: NO se lee de la env `TELEGRAM_TOKEN`. Ese env es "el token con el que
    arranco ESTE proceso", que en el bot de mensajes es el de mensajes. Si lo
    usaramos aca, token_llamada() devolveria el de mensajes y los dos quedarian
    iguales (bug: hay_bot_mensaje() daba False y el 2do bot se creia el 1ro).
    """
    return _token_de_archivo(os.path.join(BASE, "token.txt"))


def token_mensaje():
    """El del segundo bot. Vacio si no esta configurado -> se usa el de llamada."""
    return _token_de_archivo(os.path.join(BASE, "token_msg.txt"))


def token_actual():
    """El token con el que corre ESTE proceso (de la env)."""
    return os.environ.get("TELEGRAM_TOKEN", "").strip()


def hay_bot_mensaje():
    """True si hay un segundo bot configurado (distinto del de llamada)."""
    t = token_mensaje()
    return bool(t) and t != token_llamada()


def _chat_id(archivo, argv=None):
    """chat_id de un archivo. Los flags (--loop 20) NO son chat_id (bug viejo)."""
    for arg in (argv if argv is not None else []):
        if arg.lstrip("-").isdigit() and len(arg.lstrip("-")) >= 8:
            return arg
    try:
        with open(archivo) as f:
            return f.read().strip()
    except OSError:
        return ""


def chat_llamada(argv=None):
    return _chat_id(CHAT_LLAMADA_FILE, argv)


def chat_mensaje(argv=None):
    """Chat del bot de mensajes. Si no hay segundo bot, usa el de llamada."""
    if not hay_bot_mensaje():
        return chat_llamada(argv)
    return _chat_id(CHAT_MENSAJE_FILE, argv) or chat_llamada(argv)


def _post(token, metodo, campos, archivos=None, tipo_audio="audio/mpeg"):
    if not token:
        raise RuntimeError("falta el token del bot")
    if archivos:
        lim = "----voz" + os.urandom(8).hex()
        partes = []
        for k, v in campos.items():
            partes.append(f'--{lim}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (nombre, datos) in archivos.items():
            partes.append(
                f'--{lim}\r\nContent-Disposition: form-data; name="{k}"; '
                f'filename="{nombre}"\r\nContent-Type: {tipo_audio}\r\n\r\n'.encode())
            partes.append(datos)
            partes.append(b"\r\n")
        partes.append(f"--{lim}--\r\n".encode())
        cuerpo = b"".join(partes)
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{metodo}",
                                     data=cuerpo,
                                     headers={"Content-Type": f"multipart/form-data; boundary={lim}"})
    else:
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{metodo}",
                                     data=urllib.parse.urlencode(campos).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def mandar_aviso(texto, chat=None, argv=None):
    """Manda un MENSAJE comun. Usa el bot de mensajes si esta; si no, el de llamada.

    En el chat del bot de mensajes suena el aviso normal (Android), no el ring.
    """
    chat = chat or chat_mensaje(argv)
    if not chat:
        raise SystemExit("No se el chat_id. Pasalo o guardalo en chat_id_msg.txt")
    tok = token_mensaje() if hay_bot_mensaje() else token_llamada()
    d = _post(tok, "sendMessage", {"chat_id": chat, "text": texto})
    print(f"aviso -> {chat} (bot {'mensaje' if hay_bot_mensaje() else 'llamada'}):",
          d.get("ok"))
    return d.get("ok")


def enviar_foto(ruta, caption="", chat=None, argv=None):
    """Manda una FOTO (PNG) por el bot de mensajes. Devuelve True/False."""
    chat = chat or chat_mensaje(argv)
    if not chat:
        return False
    tok = token_mensaje() if hay_bot_mensaje() else token_llamada()
    try:
        with open(ruta, "rb") as f:
            datos = f.read()
    except OSError:
        return False
    d = _post(tok, "sendPhoto",
              {"chat_id": chat, "caption": caption[:900], "parse_mode": "Markdown"},
              archivos={"photo": (os.path.basename(ruta), datos)},
              tipo_audio="image/png")
    print(f"foto -> {chat}:", d.get("ok"))
    return d.get("ok")
def enviar_documento(ruta, caption="", chat=None, argv=None):
    """Manda un DOCUMENTO (archivo .md/.txt) por el bot de mensajes."""
    chat = chat or chat_mensaje(argv)
    if not chat:
        return False
    tok = token_mensaje() if hay_bot_mensaje() else token_llamada()
    try:
        with open(ruta, "rb") as f:
            datos = f.read()
    except OSError:
        return False
    d = _post(tok, "sendDocument",
              {"chat_id": chat, "caption": caption[:900]},
              archivos={"document": (os.path.basename(ruta), datos)},
              tipo_audio="text/markdown")
    print(f"documento -> {chat}:", d.get("ok"))
    return d.get("ok")






def escribir(texto, chat=None, argv=None):
    """Escribe un mensaje proactivo por el bot de MENSAJES.

    Devuelve True/False. Si no hay bot de mensajes, usa el de llamada.
    """
    return mandar_aviso(texto, chat=chat, argv=argv)


def mandar_audio(ruta, titulo, performer, caption, chat, argv=None, reply_markup=None):
    """Manda un audio (tono/ring) a un chat."""
    tok = token_llamada()
    chat = chat or chat_llamada(argv)
    campos = {"chat_id": chat, "title": titulo, "performer": performer,
              "caption": caption, "parse_mode": "Markdown"}
    if reply_markup:
        campos["reply_markup"] = json.dumps(reply_markup)
    ext = os.path.splitext(ruta)[1].lower()
    tipo = "audio/ogg" if ext == ".ogg" else "audio/mpeg"
    with open(ruta, "rb") as f:
        return _post(tok, "sendAudio", campos,
                     {"audio": (os.path.basename(ruta), f.read())}, tipo_audio=tipo)


if __name__ == "__main__":
    print("bot de llamada:", "configurado" if token_llamada() else "FALTA")
    print("bot de mensaje:", "configurado" if hay_bot_mensaje() else "no (cae al de llamada)")
    print("chat llamada:", chat_llamada() or "(sin guardar)")
    print("chat mensaje:", chat_mensaje() or "(sin guardar)")
