
"""El bot TE LLAMA: manda el RING + el boton Atender.

Uso:  python3 /workspace/tgbot/llamar.py [chat_id]
El audio (ringtone) es para que suene/tengas el tono; el boton abre la Mini App
que suena el ring y te saluda.
"""
import json, os, sys, urllib.parse, urllib.request

sys.path.insert(0, "/workspace/tgbot")
import bots as B

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")  # sin default: el token no va en el codigo
def _miniapp():
    """La URL de la PWA: entorno -> .env.voz -> la del sandbox actual.

    Antes tenia un default HARDCODEADO de un sandbox muerto (aswrhciktrzuaris),
    asi que la llamada abria una pagina que no existia.
    """
    url = os.environ.get("MINIAPP_URL", "").strip()
    if url:
        return url
    for ruta in (os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env.voz"),
                 "/workspace/.env.voz"):
        try:
            for ln in open(ruta, encoding="utf-8"):
                ln = ln.strip()
                if ln.startswith("export "):
                    ln = ln[7:]
                if ln.startswith("MINIAPP_URL="):
                    v = ln.split("=", 1)[1].strip().strip("'\"")
                    if v:
                        return v
        except OSError:
            continue
    return "https://work-2-hnpniskyspmekcyb.prod-runtime.all-hands.dev/"


MINIAPP = _miniapp()
CHAT_FILE = "/workspace/tgbot/chat_id.txt"
RINGTONE = "/workspace/voz/ringtone.mp3"


def _chat_id():
    # El chat de LLAMADA (el que tiene el ring asignado). Ver bots.py.
    c = B.chat_llamada(sys.argv[1:])
    if c:
        return c
    raise SystemExit("No se tu chat_id. Pasalo: python3 llamar.py <chat_id>")


def _teclado(motivo=None):
    # OJO: la PWA saluda con `ring=1` (no `saluda=1`). Con el parametro
    # equivocado el boton abria la app pero NO te saludaba.
    base = MINIAPP if MINIAPP.endswith("/") else MINIAPP + "/"
    sep = "&" if "?" in base else "?"
    url = f"{base}{sep}ring=1"
    if motivo:
        url += "&motivo=" + urllib.parse.quote(motivo[:200])
    # `url` (no `web_app`): abre la PWA en el navegador y el permiso de
    # microfono queda recordado. El webview de Telegram lo re-pide cada turno.
    return {"inline_keyboard": [[
        {"text": "\U0001F4DE Atender llamada de Vera (abre la PWA)",
         "url": url}]]}


def _post(metodo, campos, archivos=None):
    # La LLAMADA va por el bot de llamada (su chat tiene el RING asignado).
    token = B.token_llamada() or TOKEN
    if archivos:
        lim = "----voz" + os.urandom(8).hex()
        partes = []
        for k, v in campos.items():
            partes.append(f'--{lim}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (nombre, datos) in archivos.items():
            partes.append(f'--{lim}\r\nContent-Disposition: form-data; name="{k}"; filename="{nombre}"\r\nContent-Type: audio/mpeg\r\n\r\n'.encode())
            partes.append(datos)
            partes.append(b"\r\n")
        partes.append(f"--{lim}--\r\n".encode())
        cuerpo = b"".join(partes)
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{metodo}", data=cuerpo,
                                     headers={"Content-Type": f"multipart/form-data; boundary={lim}"})
    else:
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{metodo}",
                                     data=urllib.parse.urlencode(campos).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def llamar(chat=None, motivo=None, seco=False):
    """Manda la llamada. Con `seco=True` NO manda nada: solo reporta.

    Ademas de la llamada (ring + boton), manda un AVISO de texto por el bot de
    MENSAJES (si esta configurado). Asi los DOS bots te escriben: el de llamada
    con el ring, el de mensajes con el texto.
    """
    chat = chat or _chat_id()
    if motivo:
        texto = (f"\U0001F4DE *Vera te está llamando…*\n\n_{motivo}_\n\n"
                 "Tocá *Atender* y te saluda por voz.")
    else:
        texto = "\U0001F4DE *Vera te está llamando…*\n\nTocá *Atender* y te saluda por voz."
    if seco:
        print(f"[SECO] llamaria a {chat} con motivo: {str(motivo or texto)[:100]}")
        return True
    # OJO: el bot de MENSAJES es SOLO para mensajes (pedido de Leandro). La
    # llamada sale unicamente por el bot de llamada (@lv_vibebot).
    # 1) el RING (audio) con el boton Atender
    if os.path.isfile(RINGTONE):
        d = _post("sendAudio", {
            "chat_id": chat, "title": "Ring de Vera", "performer": "Vera",
            "duration": "4", "caption": texto, "parse_mode": "Markdown",
            "reply_markup": json.dumps(_teclado())},
            {"audio": ("ringtone.mp3", open(RINGTONE, "rb").read())})
    else:
        # 2) sin archivo: mensaje con el boton
        d = _post("sendMessage", {
            "chat_id": chat, "text": texto, "parse_mode": "Markdown",
            "reply_markup": json.dumps(_teclado(motivo))})
    print("llamada enviada:", d.get("ok"), "->", chat)
    return d.get("ok")


if __name__ == "__main__":
    llamar()
