"""El bot TE LLAMA: manda el RING + el boton Atender.

Uso:  python3 /workspace/tgbot/llamar.py [chat_id]
El audio (ringtone) es para que suene/tengas el tono; el boton abre la Mini App
que suena el ring y te saluda.
"""
import json, os, sys, urllib.parse, urllib.request

sys.path.insert(0, "/workspace/tgbot")
import bots as B

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")  # sin default: el token no va en el codigo
_RID = os.environ.get("RUNTIME_ID", "").strip()
MINIAPP = os.environ.get(
    "MINIAPP_URL",
    ("https://work-2-%s.prod-runtime.all-hands.dev/" % _RID) if _RID
    else "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/")
CHAT_FILE = "/workspace/tgbot/chat_id.txt"
RINGTONE = "/workspace/voz/ringtone.mp3"


def _chat_id():
    # El chat de LLAMADA (el que tiene el ring asignado). Ver bots.py.
    c = B.chat_llamada(sys.argv[1:])
    if c:
        return c
    raise SystemExit("No se tu chat_id. Pasalo: python3 llamar.py <chat_id>")


def _guardar_motivo(motivo):
    """Guarda el motivo COMPLETO en un archivo y devuelve un id corto.

    El motivo viaja en la URL del boton de Telegram; meterlo entero limita el
    largo (antes se cortaba a 200 chars y "talaba" la frase). Con un id, la
    frase viaja sin tope por archivo y el server la lee al saludar.
    """
    import time, uuid
    ruta = "/workspace/.motivos_llamada.json"
    try:
        try:
            d = json.load(open(ruta, encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        ahora = time.time()
        d = {k: v for k, v in d.items()
             if ahora - float((v or {}).get("t") or 0) < 86400}
        mid = uuid.uuid4().hex[:12]
        d[mid] = {"motivo": motivo, "t": ahora}
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        return mid
    except OSError:
        return ""


def _teclado(motivo=None):
    # El boton abre `/llamar`, que a su vez abre LA APK de Vera (com.vera.app),
    # que es la unica con oido nativo (`VeraOido`). Si apuntara derecho a la PWA
    # se quedaria en Chrome, donde NO existe `VeraOido` y hay que gritar.
    base = MINIAPP.split("?")[0].rstrip("/")
    # El `saluda=1` lo agrega la pagina-puente: aca va solo el destino y el
    # motivo. Se codifica UNA sola vez (el puente lo decodifica al leerlo).
    destino = base
    if motivo:
        _mid = _guardar_motivo(motivo)
        if _mid:
            destino += "?motivo_id=" + _mid
        else:
            destino += "?motivo=" + urllib.parse.quote(motivo)
    puente = (base + "/llamar?destino=" + urllib.parse.quote(destino, safe="") +
              "&saliente=1")
    # `url` (NO `web_app`): abre en CHROME (recuerda el permiso de microfono).
    filas = [[{"text": "\U0001F4DE Atender llamada de Vera", "url": puente}]]
    filas.append([{"text": "\u2B07\uFE0F Instalar la app de Vera",
                   "url": base + "/vera.apk"}])
    return {"inline_keyboard": filas}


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


def _celu_esta(segundos=None):
    """True si el CELU dio senales de vida hace poco (latido). Ver presencia.py."""
    try:
        sys.path.insert(0, "/workspace/tgbot")
        import presencia as _pre
        return _pre.esta(segundos)
    except Exception:  # noqa: BLE001
        return True     # si no puedo saberlo, no bloqueo la llamada


def llamar(chat=None, motivo=None, seco=False, exigir_celu=False):
    """Manda la llamada. Con `seco=True` NO manda nada: solo reporta.

    Ademas de la llamada (ring + boton), manda un AVISO de texto por el bot de
    MENSAJES (si esta configurado). Asi los DOS bots te escriben: el de llamada
    con el ring, el de mensajes con el texto.

    PRESENCIA: si `exigir_celu` (o el entorno LLAMAR_EXIGIR_CELU=1) y el celu NO
    dio senales (latido viejo), NO se llama al vacio: se manda SOLO el aviso de
    texto y se devuelve False. Sirve para no llamarte cuando el celu esta apagado
    o te lo olvidaste (ej: en el Uber).
    """
    chat = chat or _chat_id()
    import os as _os
    if exigir_celu or _os.environ.get("LLAMAR_EXIGIR_CELU") == "1":
        if not _celu_esta():
            try:
                import presencia as _pre
                _e = _pre.estado()
                _edad = _e.get("edad_seg")
                _cuando = (f"hace {_edad//60} min" if _edad else "nunca")
                aviso = (f"\U0001F4F5 No te llamo porque tu celu no da senales "
                         f"(ultimo latido: {_cuando})." +
                         (f"\n\n{motivo}" if motivo else ""))
                if B.hay_bot_mensaje():
                    B.escribir(aviso)
                print(f"[presencia] celu ausente ({_cuando}): mando solo el texto")
            except Exception as exc:  # noqa: BLE001
                print(f"  [presencia] {exc!r}")
            return False
    # 30/12: si el motivo es una CONSIGNA se genera el CONTENIDO antes de llamar.
    try:
        import llamar_contenido as _lc
        if motivo and _lc.es_consigna(motivo):
            motivo = _lc.contenido_de(motivo) or motivo
    except Exception as _elc:
        print("  [llamar] contenido: %r" % (_elc,))
    if motivo:
        texto = (f"\U0001F4DE *Vera te está llamando…*\n\n_{motivo}_\n\n"
                 "Tocá *Atender* y te saluda por voz.")
    else:
        texto = "\U0001F4DE *Vera te está llamando…*\n\nTocá *Atender* y te saluda por voz."
    if seco:
        print(f"[SECO] llamaria a {chat} con motivo: {str(motivo or texto)[:100]}")
        return True
    # Aviso de TEXTO por el bot de MENSAJES (asi los dos bots te escriben).
    if B.hay_bot_mensaje():
        try:
            aviso = (f"\U0001F4DE Vera te llama: {motivo}" if motivo
                     else "\U0001F4DE Vera te está llamando.")
            B.escribir(aviso)
        except Exception as exc:  # noqa: BLE001
            print(f"  [aviso mensaje] fallo: {exc!r}")
    # 1) el RING (audio) con el boton Atender
    if os.path.isfile(RINGTONE):
        d = _post("sendAudio", {
            "chat_id": chat, "title": "Ring de Vera", "performer": "Vera",
            "duration": "4", "caption": texto, "parse_mode": "Markdown",
            "reply_markup": json.dumps(_teclado(motivo))},
            {"audio": ("ringtone.mp3", open(RINGTONE, "rb").read())})
    else:
        # 2) sin archivo: mensaje con el boton
        d = _post("sendMessage", {
            "chat_id": chat, "text": texto, "parse_mode": "Markdown",
            "reply_markup": json.dumps(_teclado(motivo))})
    print("llamada enviada:", d.get("ok"), "->", chat)
    # Registro la llamada en el DIARIO COMPARTIDO: asi el cerebro sabe que te
    # llamo (y con que motivo) aunque la charla siga en la Mini App.
    try:
        import sys as _sys
        _sys.path.insert(0, "/workspace/tgbot")
        import cerebro as _C
        _C.registrar_turno("[llamada de Vera]", motivo or "Vera te llamo", canal="llamada")
    except Exception as exc:  # noqa: BLE001
        print(f"  [diario llamada] {exc!r}")
    return d.get("ok")


if __name__ == "__main__":
    llamar()
