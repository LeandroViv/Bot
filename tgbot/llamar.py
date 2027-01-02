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
# OGG/OPUS (01/01): Telegram solo acepta sonidos de notificacion en .ogg con
# codec OPUS (<=5 s, <=300 KB). El .mp3 no se puede guardar como sonido del
# chat: por eso "el ringtone fallaba".
RINGTONE = "/workspace/voz/ringtone_op.ogg"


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
    """SIN boton propio (01/01): atiende el BOTON AZUL de Telegram.

    Leandro: *"me refiero al boton azul de telegram; sacale ese que agregaste y
    que el azul atienda y llame"*. El menu del chat (`setChatMenuButton`) queda
    como Mini App "Llamar / Atender": al tocarlo abre la app y Vera saluda.
    """
    return None


def _menu_llamar(base=None, motivo=None):
    """BOTON AZUL del chat = "Llamar / Atender", CON EL MOTIVO ADENTRO.

    Leandro: *"cuando toco el boton quiero que el agente me diga el mismo
    mensaje que aparece escrito"*. Se guarda el motivo y se pasa como
    `motivo_id` en el destino: al abrir, `/saludo?motivo_id=` devuelve ESE
    texto, asi Vera dice lo mismo que esta escrito.
    """
    try:
        b = (base or MINIAPP).split("?")[0].rstrip("/")
        # EL BOTON AZUL VA AL PUENTE, NO A LA CHARLA (01/01): asi salta a la
        # APK (intent) y NO pide permiso de microfono. Apuntando a "/" abre la
        # Mini App, que pide mic: eso era lo que Leandro no queria.
        _destino_app = b
        if motivo:
            _mid2 = _guardar_motivo(motivo)
            _destino_app = (b + "?motivo_id=" + _mid2) if _mid2 else (
                b + "?motivo=" + urllib.parse.quote(motivo))
        _dest = urllib.parse.quote(_destino_app, safe="")
        menu = {"type": "web_app", "text": "Llamar / Atender",
                "web_app": {"url": b + "/llamar?saliente=1&destino=" + _dest}}
        # EN LOS DOS BOTS (01/01): Leandro usa el de LLAMADAS (@lv_vibebot =
        # "leandrobot") y tambien el de MENSAJES; el boton azul tiene que
        # hacer lo mismo en los dos, si no parece que "no se implemento".
        _hechos = []
        import bots as _bb
        for _tk in (_bb.token_llamada(), _bb.token_mensaje()):
            if not _tk:
                continue
            try:
                import urllib.request as _ur2, urllib.parse as _up2
                _q = _up2.urlencode({"chat_id": _chat_id(),
                                     "menu_button": json.dumps(menu)})
                _ur2.urlopen("https://api.telegram.org/bot" + _tk +
                             "/setChatMenuButton?" + _q, timeout=20).read()
                _hechos.append("ok")
            except Exception as _em:
                print("  [llamar] menu azul (%s): %r" % (_tk[:8], _em))
        print("  [llamar] boton azul en", len(_hechos), "bot(s):",
              menu["web_app"]["url"][:80])
        return bool(_hechos)
    except Exception as exc:  # noqa: BLE001
        print("  [llamar] menu azul fallo: %r" % (exc,))
        return False


def _teclado_viejo(motivo=None):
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
    # SIN LINK (01/01): nada de botones ni URLs. Abris la app y te saluda.
    if motivo:
        texto = (f"\U0001F4DE *Vera te está llamando…*\n\n_{motivo}_\n\n"
                 "Abrí la app de Vera y te saluda por voz.")
    else:
        texto = ("\U0001F4DE *Vera te está llamando…*\n\n"
                 "Abrí la app de Vera y te saluda por voz.")
    if seco:
        print(f"[SECO] llamaria a {chat} con motivo: {str(motivo or texto)[:100]}")
        return True
    # SIN AVISO (01/01): Leandro: *"el aviso de que me esta llamando es
    # redundante con que abra; alcanza"*. Ya no se manda el mensaje: la app
    # se abre sola y habla. Para volver atras: LLAMAR_AVISO=1.
    if _os.environ.get("LLAMAR_AVISO", "0") == "1" and B.hay_bot_mensaje():
        try:
            aviso = (f"\U0001F4DE Vera te llama: {motivo}" if motivo
                     else "\U0001F4DE Vera te está llamando.")
            B.escribir(aviso)
        except Exception as exc:  # noqa: BLE001
            print(f"  [aviso mensaje] fallo: {exc!r}")
    if _os.environ.get("LLAMAR_AVISO", "0") != "1":
        # SOLO la marca (sin ring ni mensaje): la app se abre sola.
        try:
            import json as _js2, time as _t2
            with open("/workspace/.llamada_pendiente.json", "w",
                      encoding="utf-8") as _f:
                _js2.dump({"ts": _t2.time(), "motivo": (motivo or "")[:300]},
                          _f, ensure_ascii=False)
            print("llamada marcada (sin aviso):", (motivo or "")[:60])
        except OSError as _el2:
            print("  [llamar] no pude marcar: %r" % (_el2,))
        try:
            _menu_llamar(MINIAPP, motivo)
        except Exception:
            pass
        return True
    # 1) el RING (audio) con el boton Atender
    if os.path.isfile(RINGTONE):
        _campos = {"chat_id": chat, "title": "Ring de Vera", "performer": "Vera",
                   "duration": "4", "caption": texto, "parse_mode": "Markdown"}
        _tec = _teclado(motivo)
        if _tec:
            _campos["reply_markup"] = json.dumps(_tec)
        d = _post("sendAudio", _campos,
                  {"audio": ("ringtone.ogg", open(RINGTONE, "rb").read())})
    else:
        # 2) sin archivo: mensaje con el boton
        _campos = {"chat_id": chat, "text": texto, "parse_mode": "Markdown"}
        _tec = _teclado(motivo)
        if _tec:
            _campos["reply_markup"] = json.dumps(_tec)
        d = _post("sendMessage", _campos)
    print("llamada enviada:", d.get("ok"), "->", chat)
    # EL BOTON AZUL ES EL QUE ATIENDE (01/01): se reconfigura en cada llamada
    # (el host del sandbox cambia).
    try:
        _menu_llamar(MINIAPP, motivo)
    except Exception:
        pass
    # AVISO PARA LA APK (01/01): deja la llamada marcada para que el celu
    # la vea en /llamada_pendiente y ABRA la app sola (sin link).
    if d.get("ok"):
        try:
            import json as _js, time as _t
            with open("/workspace/.llamada_pendiente.json", "w",
                      encoding="utf-8") as _f:
                _js.dump({"ts": _t.time(),
                          "motivo": (motivo or "")[:300]}, _f,
                         ensure_ascii=False)
        except OSError as _el:
            print("  [llamar] no pude marcar la llamada: %r" % (_el,))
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
