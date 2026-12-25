"""Bot de Telegram que TE LLAMA con Vera (mensaje + boton a la Mini App).

Como funciona:
1. El bot te manda un MENSAJE NORMAL (sin adjunto): suena la notificacion de
   Telegram, como cualquier mensaje.
2. En el mensaje va el boton "Atender" que abre la Mini App de voz.
3. Tocas Atender -> se abre la Mini App -> Vera te saluda y arranca la charla
   (audio automatico y microfono, sin tocar play).

NOTA: el SONIDO de la notificacion lo maneja Telegram, no el bot. Para que ese
chat suene con un ringtone, se cambia en Telegram: Ajustes -> Notificaciones ->
el chat de Vera -> tono personalizado.
"""

import os
from telegram import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup,
                      MenuButtonCommands, MenuButtonWebApp, Update, WebAppInfo)
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
MINIAPP_URL = os.environ.get("MINIAPP_URL", "").strip()
# RING de LLAMADA: el que suena en la Mini App cuando Vera te llama.
RINGTONE = os.environ.get("RINGTONE_PATH", "/workspace/voz/ringtone.ogg")
# TONO de MENSAJE: el aviso suave para el chat comun de Telegram (comando /tono).
TONO = os.environ.get("TONO_PATH", "/workspace/voz/tono.ogg")
CHAT_FILE = os.environ.get("CHAT_FILE", "/workspace/tgbot/chat_id.txt")
# Si este proceso corre con el token del bot de MENSAJES, el chat se guarda en
# otro archivo (asi los dos chats no se pisan).
CHAT_MSG_FILE = "/workspace/tgbot/chat_id_msg.txt"


def _es_bot_mensaje():
    """True si este proceso es el bot de mensajes (no el de llamada).

    Compara el token con el que corre ESTE proceso (env) contra el token del
    bot de mensajes (archivo). Si son iguales, soy el de mensajes.
    """
    import bots as B
    return bool(B.token_actual()) and B.token_actual() == B.token_mensaje()


def _url_llamada():
    """La Mini App que arranca y saluda al entrar."""
    sep = "&" if "?" in MINIAPP_URL else "?"
    return f"{MINIAPP_URL}{sep}saluda=1"


def _url_apk():
    """La APK de Vera, servida por el PROPIO server (no depende de GitHub)."""
    if not MINIAPP_URL:
        return ""
    return MINIAPP_URL.split("?")[0].rstrip("/") + "/vera.apk"


def _url_puente_menu():
    """URL de la pagina-PUENTE `/llamar` (para el BOTON DE MENU).

    El boton de menu SIEMPRE abre en el WEBVIEW de Telegram (no admite `url`), y
    ahi el permiso de microfono se RE-PIDE por un bug del cliente Android
    (TelegramMessenger/Telegram-Android#1947). Para esquivarlo, el boton de menu
    abre `/llamar`: una pagina que, en cuanto entra, dispara
    `Telegram.WebApp.openLink(...)` -> salta al NAVEGADOR EXTERNO (Chrome), que
    SI recuerda el permiso (se pide una sola vez).
    """
    if not MINIAPP_URL:
        return ""
    u = MINIAPP_URL.split("?")[0]
    return u.rstrip("/") + "/llamar"


def _teclado():
    # `url` (NO `web_app`): abre en CHROME (Custom Tabs), que RECUERDA el permiso
    # de microfono. El `web_app` abre en el webview de Telegram, que lo re-pide.
    # El boton va a `/llamar`, que abre LA APK de Vera (la del oido nativo): si
    # apuntara a la PWA a secas, se quedaria en Chrome, sin `VeraOido`.
    fila = [InlineKeyboardButton("\U0001F4DE Atender llamada de Vera",
                                 url=_url_puente_menu() or _url_llamada())]
    botones = [fila]
    # SIN LA APK NO HAY OIDO NATIVO: se ofrece instalarla al lado.
    if _url_apk():
        botones.append([InlineKeyboardButton("\u2B07\uFE0F Instalar la app de Vera",
                                             url=_url_apk())])
    return InlineKeyboardMarkup(botones)


TEXTO = (
    "\U0001F4DE *Vera te está llamando…*\n\n"
    "Tocá *Atender* y te saluda por voz. Una vez en la llamada hablás y te "
    "contesta sola — no hace falta tocar play ni el micrófono.\n\n"
    "_Para escuchar sin gritar, usá la app de Vera (el botón Instalar). "
    "En Chrome el micrófono pide hablar fuerte._"
)


async def _mandar_llamada(update: Update):
    """Manda el mensaje de llamada + el boton Atender."""
    await update.message.reply_text(TEXTO, parse_mode="Markdown", reply_markup=_teclado())


async def _mandar_llamada_con_ring(update: Update):
    """Manda el ringtone (para 'Anadir a los sonidos') + el boton Atender."""
    try:
        if os.path.isfile(RINGTONE):
            with open(RINGTONE, "rb") as f:
                await update.message.reply_audio(
                    audio=f, title="Ring de Vera", performer="Vera",
                    caption=TEXTO, parse_mode="Markdown", reply_markup=_teclado())
            return
    except Exception as exc:  # noqa: BLE001
        print(f"no pude mandar el ringtone: {exc!r}")
    await _mandar_llamada(update)


def _guardar_chat(chat):
    """Guarda el chat_id para poder escribirle despues.

    Si este proceso es el bot de MENSAJES, guarda en chat_id_msg.txt; si es el
    de LLAMADA, en chat_id.txt. Asi los dos chats no se pisan.
    """
    ruta = CHAT_MSG_FILE if _es_bot_mensaje() else CHAT_FILE
    try:
        with open(ruta, "w") as f:
            f.write(str(chat.id))
        print(f"chat guardado: {chat.id} ({chat.first_name or chat.username}) -> {ruta}")
    except OSError as exc:
        print(f"no pude guardar el chat: {exc!r}")


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _guardar_chat(update.effective_chat)
    await _mandar_llamada(update)


async def cmd_llamar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _guardar_chat(update.effective_chat)
    await _mandar_llamada(update)


async def cmd_llamame(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/llamame -> mensaje de llamada CON el ringtone adjunto."""
    _guardar_chat(update.effective_chat)
    await _mandar_llamada_con_ring(update)


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/id -> dice tu chat_id (util para mandarte mensajes)."""
    _guardar_chat(update.effective_chat)
    await update.message.reply_text(f"Tu chat_id es: `{update.effective_chat.id}`",
                                    parse_mode="Markdown")


async def cmd_tono(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/tono -> manda el TONO DE MENSAJE para ponerlo como sonido del chat.

    Es DISTINTO del ring de llamada: este es el aviso suave que suena cuando
    Vera te manda un mensaje comun (no cuando te llama).

    Telegram (2026) deja AGREGAR un audio corto como sonido de notificacion:
    se toca el audio y se elige "Anadir a los sonidos". El bot no puede
    asignarlo por API, pero si entregar el archivo listo (<=5s, <=300KB).
    """
    texto = (
        "\U0001F4AC *Tono de mensaje de Vera*\n\n"
        "Es el aviso suave, distinto del ring de llamada.\n\n"
        "1. Tocá el audio de arriba y elegí *Añadir a los sonidos* "
        "(Telegram lo guarda como tono de notificación).\n"
        "2. En el chat de Vera: tocá el nombre -> *Notificaciones* -> *Sonido* -> "
        "elegí *Tono de mensaje de Vera*.\n\n"
        "Desde ahí, cada vez que Vera te escriba, suena ese aviso."
    )
    try:
        if os.path.isfile(TONO):
            with open(TONO, "rb") as f:
                await update.message.reply_audio(
                    audio=f, title="Tono de mensaje de Vera", performer="Vera",
                    caption=texto, parse_mode="Markdown")
            return
    except Exception as exc:  # noqa: BLE001
        print(f"no pude mandar el tono: {exc!r}")
    await update.message.reply_text(texto, parse_mode="Markdown")


async def cmd_ring(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/ring -> manda el RING DE LLAMADA (el que suena en la Mini App)."""
    texto = (
        "\U0001F514 *Ring de llamada de Vera*\n\n"
        "Es el que suena cuando Vera te LLAMA (dentro de la Mini App).\n\n"
        "1. Tocá el audio de arriba y elegí *Añadir a los sonidos*.\n"
        "2. En el chat de Vera: nombre -> *Notificaciones* -> *Sonido* -> "
        "elegí *Ring de llamada de Vera*.\n\n"
        "Así distinguís una llamada de un mensaje por el sonido."
    )
    try:
        if os.path.isfile(RINGTONE):
            with open(RINGTONE, "rb") as f:
                await update.message.reply_audio(
                    audio=f, title="Ring de llamada de Vera", performer="Vera",
                    caption=texto, parse_mode="Markdown")
            return
    except Exception as exc:  # noqa: BLE001
        print(f"no pude mandar el ring: {exc!r}")
    await update.message.reply_text(texto, parse_mode="Markdown")


async def cmd_tonos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/tonos -> manda LOS DOS tonos juntos (ring de llamada + tono de mensaje)."""
    await update.message.reply_text(
        "\U0001F514\U0001F4AC *Los dos tonos de Vera*\n\n"
        "Te mando los dos para que los guardes y distingas llamada de mensaje.")
    await cmd_ring(update, context)
    await cmd_tono(update, context)


async def cmd_config(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/config <token> -> guarda el token del SEGUNDO bot (el de mensajes).

    Para que suene distinto una llamada de un mensaje hacen falta dos chats, y
    cada chat es de un bot. El bot de LLAMADA (este) manda el ring; el de
    MENSAJE manda los avisos con el sonido normal.
    """
    import bots as B
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2:
        estado = ("configurado" if B.hay_bot_mensaje() else "no configurado")
        await update.message.reply_text(
            f"Bot de mensajes: *{estado}*.\n\n"
            "Para configurarlo: creá OTRO bot en @BotFather, y mandame:\n"
            "`/config <token del bot de mensajes>`\n\n"
            "Después escribile una vez a ese bot y mandale `/id` para guardar su chat.",
            parse_mode="Markdown")
        return
    token = partes[1].strip()
    if ":" not in token or len(token) < 30:
        await update.message.reply_text("Eso no parece un token, che. Copialo completo de @BotFather.")
        return
    # Borro el mensaje que trae el token (que no quede en el chat).
    try:
        await update.message.delete()
    except Exception:  # noqa: BLE001
        pass
    try:
        with open("/workspace/tgbot/token_msg.txt", "w") as f:
            f.write(token)
        os.chmod("/workspace/tgbot/token_msg.txt", 0o600)
    except OSError as exc:
        await update.message.reply_text(f"No pude guardar el token: {exc!r}")
        return
    # Verifico que el token sirva y saco el nombre del bot.
    try:
        d = B._post(token, "getMe", {})
        nombre = (d.get("result") or {}).get("username", "?")
        await update.message.reply_text(
            f"Listo: bot de mensajes = @{nombre}.\n\n"
            f"Ahora escribile a @{nombre} una vez y mandale `/id` "
            "para que guarde tu chat de mensajes.")
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"Guardé el token pero no anduvo: {exc!r}")


async def cmd_criticar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/criticar <idea> -> un panel de Goldfish te critica la IDEA (no a Vera).

    El sistema arma criticos segun el tema (plata, salud, legal...) y te marca
    los supuestos flojos, riesgos y preguntas sin contestar.
    """
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 15:
        await update.message.reply_text(
            "Contame tu idea (2-3 lineas) y te la critico duro:\n"
            "`/criticar quiero hacer una app que...`", parse_mode="Markdown")
        return
    idea = partes[1].strip()
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        import egm
        r = egm.criticar_idea(idea)
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"No pude criticarla: {exc!r}")
        return
    if r.get("error"):
        await update.message.reply_text(r["error"])
        return
    txt = egm.render_dialogo({"panel": r.get("panel", []),
                              "intervenciones": r.get("dialogo", [])}, "texto")
    if r.get("consenso"):
        txt += "\n\n" + egm.render_consenso(r["consenso"], "texto")
    if r.get("preguntas"):
        txt += "\n\n\U0001F4AC *Preguntas que tu idea no responde:*\n"
        txt += "\n".join(f"– {p}" for p in r["preguntas"])
    await update.message.reply_text(txt[:3900], parse_mode="Markdown")


async def cmd_automejora(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/automejora -> los goldfish LEEN LOS LOGS y proponen (jcode) el fix.
    Con `aplicar` (arg) ademas APLICA el fix si pasa la verificacion."""
    aplicar = any(a in ("aplicar", "si", "dale") for a in (context.args or []))
    await update.message.reply_text(
        "\U0001F527 Leyendo los logs y armando el panel…"
        + (" (voy a APLICAR el fix)" if aplicar else ""))
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import automejora as _am
        r = _am.correr(aplicar_fix=aplicar)
        await update.message.reply_text(_am.render(r)[:3900])
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"Fallo, che: {exc}")


async def cmd_guardian(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/guardian -> escanea el repo por SECRETOS (goldfish verifican real/falso)."""
    await update.message.reply_text("\U0001F6E1 Revisando el repo por secretos…")
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import guardian as _g
        r = _g.revisar("/workspace")
        await update.message.reply_text(_g.render(r)[:3900])
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"Fallo, che: {exc}")


async def cmd_github(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/github [repos|buscar <x>|leer <repo> <archivo>|commits <repo>]"""
    args = context.args or []
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import github as _gh
        if not _gh.hay_token():
            await update.message.reply_text("No tengo el token de GitHub, che.")
            return
        if not args or args[0] in ("repos", "mis"):
            rs = _gh.repos(10)
            txt = "Tus repos:\n" + "\n".join(
                f"- {r['full_name']} ({r['lang']}, {r['updated']})" for r in rs)
        elif args[0] in ("buscar", "busca") and len(args) > 1:
            hits = _gh.buscar_codigo(" ".join(args[1:]), n=8)
            txt = "Encontre:\n" + "\n".join(
                f"- {h['repo']}/{h['archivo']}" for h in hits) if hits else "nada"
        elif args[0] == "leer" and len(args) > 2:
            t, err = _gh.leer(args[1], " ".join(args[2:]))
            txt = t[:3500] if t else f"error: {err}"
        elif args[0] == "commits" and len(args) > 1:
            cs = _gh.commits(args[1], 6)
            txt = "\n".join(f"- {c['sha']} {c['fecha']} {c['msg']}" for c in cs)
        else:
            txt = ("Uso: /github repos | /github buscar <texto> | "
                   "/github leer <repo> <archivo> | /github commits <repo>")
        await update.message.reply_text(txt[:3900])
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"Fallo, che: {exc}")


async def cmd_leyes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/leyes <tema> -> descubre leyes matematicas (jcode verifica con codigo)."""
    tema = " ".join(context.args or []).strip()
    if not tema:
        await update.message.reply_text(
            "Decime el tema, che. Ej: /leyes numeros primos")
        return
    await update.message.reply_text("\U0001F9EE Buscando leyes (jcode escribe y corre el test)...")
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import leyes as _ly
        r = _ly.descubrir(tema, n_paneles=2, n_equipo=3)
        await update.message.reply_text(_ly.render(r)[:3900])
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"Fallo, che: {exc}")


async def cmd_swarm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/swarm <pedido> -> N paneles de goldfish EN PARALELO, que se critican."""
    pedido = " ".join(context.args or []).strip()
    if not pedido:
        await update.message.reply_text(
            "Decime el pedido, che. Ej: /swarm mejora el oido de la voz")
        return
    await update.message.reply_text("\U0001F41F Armando el swarm (varios paneles en paralelo)...")
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import swarm as _swm
        r = _swm.swarm(pedido, n=3)
        await update.message.reply_text(_swm.render(r)[:3900])
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"Swarm fallo, che: {exc}")


async def cmd_codigo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/codigo <sintoma> -> los Goldfish miran el CODIGO y dicen donde es rigido.

    Uso: /codigo dije este lunes y lo agendo el lunes anterior
    Con `fix` adelante lo aplica: /codigo fix dije este lunes y lo agendo mal
    """
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 10:
        await update.message.reply_text(
            "Contame que hizo mal el sistema y miro el codigo:\n"
            "`/codigo dije este lunes y lo agendo el lunes anterior`\n"
            "Con *fix* adelante lo arregla directo.", parse_mode="Markdown")
        return
    cuerpo = partes[1].strip()
    aplicar = cuerpo.lower().startswith("fix")
    if aplicar:
        cuerpo = cuerpo[3:].strip()
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import codigo as _cod
        if aplicar:
            r = _cod.corregir_codigo(cuerpo)
            txt = ("\U0001F6E0 " + str(r.get("texto", ""))) if r.get("aplicado") \
                else str(r.get("texto", ""))
            await update.message.reply_text(txt[:3900])
        else:
            r = _cod.revisar_codigo(cuerpo)
            if r.get("error"):
                await update.message.reply_text(r["error"]); return
            tipo = r.get("tipo", "")
            import egm as _egm
            txt = "\U0001F441 *Goldfish (codigo)* — archivos: " + \
                  ", ".join(r.get("archivos", [])) + "\n\n"
            txt += _egm.render_dialogo({"panel": r.get("goldfish", []),
                                        "intervenciones": r.get("dialogo", [])},
                                       "texto")
            txt += "\n\n\U0001F6E0 *Arreglo:*\n" + (r.get("arreglo") or "")[:900]
            if tipo == "obvio":
                txt += "\n\n_Es OBVIO: lo aplico con /codigo fix <sintoma>_"
            else:
                txt += "\n\n_Tiene opciones:_ " + "; ".join(r.get("opciones", []))
            await update.message.reply_text(txt[:3900], parse_mode="Markdown")
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"No pude: {exc!r}")


async def cmd_optimizar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/optimizar <objetivo> -> los Goldfish proponen como mejorar el codigo.

    Ej: /optimizar que la voz conteste mas rapido con el mismo modelo
    Con `si` adelante lo aplica: /optimizar si que la voz conteste mas rapido
    """
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 8:
        await update.message.reply_text(
            "Decime que querés mejorar:\n"
            "`/optimizar que la voz conteste mas rapido`\n"
            "Con *si* adelante lo aplica.", parse_mode="Markdown")
        return
    cuerpo = partes[1].strip()
    aplicar = cuerpo.lower().startswith("si ")
    if aplicar:
        cuerpo = cuerpo[3:].strip()
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import codigo as _cod
        # `directo`: si pide automodificarse, aplica solo (si es seguro).
        directo = aplicar or _cod.parece_automodificacion(cuerpo)
        r = _cod.optimizar_codigo(cuerpo, directo=directo)
        if r.get("error"):
            await update.message.reply_text(r["error"]); return
        if r.get("aplicado"):
            await update.message.reply_text(("\U0001F6E0 " + str(r.get("texto", "")))[:3900])
        else:
            txt = "\U0001F441 *Optimizacion propuesta*\nArchivos: " + \
                  ", ".join(r.get("archivos", [])) + "\n\n" + \
                  (r.get("propuesta") or r.get("texto") or "")[:2500] + \
                  "\n\n_(para aplicarlo: /optimizar si <objetivo>)_"
            await update.message.reply_text(txt[:3900], parse_mode="Markdown")
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"No pude: {exc!r}")


async def cmd_critica(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/critica <idea o plan> -> abre una CRITICA MUTUA: el panel te critica, vos
    respondes y te contestan. Deci 'cerrar' para el CONSENSO."""
    import critica as _cr
    canal = "mensaje" if _es_bot_mensaje() else "llamada"
    clave = f"{canal}:{update.effective_chat.id}"
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 10:
        await update.message.reply_text(
            "Contame la idea o el plan y lo criticamos entre todos:\n"
            "`/critica quiero abrir un kiosco 24hs en el centro`\n\n"
            "Despues contestame: el panel te responde a VOS. Deci *cerrar* para "
            "el consenso.", parse_mode="Markdown")
        return
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        r = _cr.abrir(clave, partes[1].strip(), "texto")
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"No pude: {exc!r}")
        return
    if r.get("error"):
        await update.message.reply_text(r["error"])
        return
    await update.message.reply_text(
        (r["texto"] + "\n\n_Contestame y el panel te responde a vos. "
         "Deci *cerrar* cuando quieras el consenso._")[:3900], parse_mode="Markdown")


async def cmd_cerrar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/cerrar -> cierra la critica mutua y transmite el CONSENSO del panel."""
    import critica as _cr
    canal = "mensaje" if _es_bot_mensaje() else "llamada"
    clave = f"{canal}:{update.effective_chat.id}"
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    r = _cr.cerrar_txt(clave, "texto")
    if not r:
        await update.message.reply_text(
            "No hay ninguna critica abierta, che. Arranca con /critica <idea>.")
        return
    await update.message.reply_text(r["texto"][:3900], parse_mode="Markdown")


async def cmd_universidad(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/universidad [on|off] -> prende/apaga la universidad, o muestra que saben."""
    import universidad as _u
    partes = (update.message.text or "").split(maxsplit=1)
    arg = partes[1].strip().lower() if len(partes) > 1 else ""
    if arg in ("on", "activar", "prender", "activá", "activa"):
        _u.activar()
        await update.message.reply_text(
            "Universidad ACTIVADA. Los goldfish van a estudiar solos cada tanto. "
            "Pedime `/estudiar <tema>` para un tema puntual.")
        return
    if arg in ("off", "desactivar", "apagar", "apagá", "pausar"):
        _u.desactivar()
        await update.message.reply_text("Universidad PAUSADA.")
        return
    await update.message.reply_text(_u.resumen("texto")[:3900], parse_mode="Markdown")


async def cmd_estudiar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/estudiar <tema> -> los goldfish salen a aprender el tema y lo incorporan."""
    import universidad as _u
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 3:
        await update.message.reply_text(
            "Decime el tema y lo estudiamos:\n`/estudiar la historia del tango`")
        return
    tema = partes[1].strip()
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    r = _u.estudiar(tema)
    if not r.get("hechos"):
        await update.message.reply_text("No encontre material util, che.")
        return
    txt = f"\U0001F393 *Estudiamos: {r['tema']}*\n\n"
    txt += "\n".join(f"- {h}" for h in r["hechos"])
    txt += f"\n\n_(incorporados: {r.get('incorporados')})_"
    await update.message.reply_text(txt[:3900], parse_mode="Markdown")


async def cmd_mundo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/mundo [nuevo|turno|ver] -> simula paises/regimenes que evolucionan."""
    import mundo as _m
    partes = (update.message.text or "").split(maxsplit=1)
    arg = partes[1].strip().lower() if len(partes) > 1 else ""
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    if arg in ("nuevo", "crear", "reset", "reiniciar") or not _m.existe():
        _m.crear_mundo()
        await update.message.reply_text(_m.contar("texto")[:3900], parse_mode="Markdown")
        return
    if arg in ("turno", "avanzar", "pasa", "paso"):
        _m.paso()
        await update.message.reply_text(_m.contar("texto")[:3900], parse_mode="Markdown")
        return
    await update.message.reply_text(_m.contar("texto")[:3900], parse_mode="Markdown")


async def cmd_resumen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/resumen [narrativo|grafico] -> manda el resumen del mundo por Telegram."""
    import resumen as _res
    partes = (update.message.text or "").split(maxsplit=1)
    arg = partes[1].strip().lower() if len(partes) > 1 else ""
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="upload_photo")
    if "narrativ" in arg:
        await update.message.reply_text("🌍 " + _res.narrativo()[:3900])
        return
    if "grafic" in arg or "completo" in arg or "reporte" in arg:
        n = _res.enviar_paginas()
        await update.message.reply_text("🌍 " + _res.narrativo()[:3900])
        await update.message.reply_text(f"📊 Reporte enviado ({n} paginas).")
        return
    await update.message.reply_text("🌍 " + _res.narrativo()[:3900])
    try:
        _res.enviar("grafico")
    except Exception:  # noqa: BLE001
        pass


async def cmd_depurar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/depurar -> depura las reglas causales flojas del alimentador historico."""
    import historia as _h
    n = _h.depurar()
    await update.message.reply_text(f"Depuradas. Quedan {n} reglas causales validas.")


async def cmd_debate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/debate [escuela|disciplina] <tema> -> pensadores/disciplinas debaten.

    Guarda el debate como leccion. 'aprender <tema>' incorpora escuelas via web."""
    import pensadores as _pen
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 3:
        await update.message.reply_text(
            "Decime el tema y debaten:\n`/debate la inflacion`\n"
            "`/debate disciplina construir un puente`\n"
            "`/debate aprender filosofia de la ciencia`")
        return
    arg = partes[1].strip()
    low = arg.lower()
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    if low.startswith("aprender"):
        tema = arg[len("aprender"):].strip() or arg
        n = _pen.aprender(tema)
        await update.message.reply_text(
            (f"Incorpore {n} escuelas nuevas sobre {tema} desde la web." if n
             else "No encontre escuelas nuevas para incorporar."))
        return
    modo = "escuela"
    if low.startswith("disciplina"):
        modo = "disciplina"; arg = arg[len("disciplina"):].strip()
    elif low.startswith("escuela"):
        arg = arg[len("escuela"):].strip()
    arg = _pen._tema_limpio(arg) or arg
    r = _pen.debatir(arg, modo, None, "texto")
    if r.get("error"):
        await update.message.reply_text(r["error"]); return
    await update.message.reply_text(_pen.render(r, "texto")[:3900], parse_mode="Markdown")


async def cmd_equipo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/equipo <tema> [archivo] -> arma un EQUIPO con subdivisiones al vuelo.

    Si pasás una ruta de archivo, el equipo revisa ESE archivo (codigo/texto)."""
    import equipos as _eqp
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 3:
        await update.message.reply_text(
            "Decime el tema del equipo:\n`/equipo codigo`\n"
            "`/equipo abrir una cafeteria`\n"
            "`/equipo codigo /workspace/voz/servidor.py` (revisa ese archivo)")
        return
    arg = partes[1].strip()
    tema = arg
    archivo = None
    # ¿hay una ruta de archivo en el pedido?
    import re as _re
    m = _re.search(r"(/workspace/[\w./-]+\.\w+|\./[\w./-]+\.\w+)", arg)
    if m:
        archivo = m.group(1)
        tema = (arg.replace(archivo, "").strip() or "codigo")
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    mat = _eqp.material_concreto(arg, archivo)
    r = _eqp.revisar(tema, mat)
    if r.get("error"):
        await update.message.reply_text(r["error"]); return
    await update.message.reply_text(_eqp.render(r, "texto")[:3900], parse_mode="Markdown")


async def cmd_saga(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/saga -> narra la historia del mundo EN PROSA desde el principio."""
    import mundo as _m
    if not _m.existe():
        await update.message.reply_text("No hay mundo todavia. Deci 'activa el mundo'.")
        return
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    txt = _m.saga()
    if not txt:
        await update.message.reply_text("No pude armar la saga.")
        return
    await update.message.reply_text(txt[:3900])
    try:
        import bots as _b
        _b.enviar_documento(_m.SAGA_F, "\U0001F4DC Saga completa del mundo de los goldfish")
    except Exception:  # noqa: BLE001
        pass


async def cmd_congreso(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/congreso <tema> -> un congreso de goldfish: comisiones + conocimiento util."""
    import congreso as _c
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or len(partes[1].strip()) < 3:
        await update.message.reply_text(
            "Decime el tema del congreso:\n`/congreso la energia solar`")
        return
    tema = partes[1].strip()
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    r = _c.sesionar(tema)
    await update.message.reply_text(_c.render(r, "texto")[:3900], parse_mode="Markdown")


async def cmd_reglas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/reglas [ambito] -> las REGLAS vigentes (metodo de Popper)."""
    import popper as _pop
    partes = (update.message.text or "").split(maxsplit=1)
    amb = partes[1].strip() if len(partes) > 1 and partes[1].strip() else None
    await update.message.reply_text(_pop.listar(amb)[:3900] or "No hay reglas todavia.")


async def cmd_refutar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/refutar <regla> | <ejemplo> -> reformula la regla (conjeturas y refutaciones).

    Si un ejemplo contradice la regla, la regla se REFORMULA (no se tira).
    """
    import popper as _pop
    partes = (update.message.text or "").split(maxsplit=1)
    if len(partes) < 2 or "|" not in partes[1]:
        await update.message.reply_text(
            "Usalo asi:\n`/refutar <regla> | <ejemplo que la contradice>`")
        return
    regla, ejemplo = [x.strip() for x in partes[1].split("|", 1)]
    if not regla or not ejemplo:
        await update.message.reply_text("Me falta la regla o el ejemplo.")
        return
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    r = _pop.refutar("agente", regla, ejemplo, "pedido por Telegram")
    if not r:
        await update.message.reply_text("No pude reformular la regla, che.")
        return
    await update.message.reply_text(
        f"Regla reformulada (v{r.get('version')}):\n`{r.get('regla')}`\n\n"
        f"La contradijo: {ejemplo}")


async def cmd_soy_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/soy_msg -> (en el bot de MENSAJES) guarda tu chat para los avisos."""
    import bots as B
    chat = update.effective_chat.id
    try:
        with open("/workspace/tgbot/chat_id_msg.txt", "w") as f:
            f.write(str(chat))
        await update.message.reply_text(
            f"Chat de mensajes guardado: `{chat}`.\n\n"
            "Ahora asignale a ESTE chat el sonido de aviso (Ajustes -> "
            "Notificaciones -> este chat -> Sonido).", parse_mode="Markdown")
    except OSError as exc:
        await update.message.reply_text(f"No pude guardar: {exc!r}")


def _parece_secreto(texto):
    """True si el texto trae algo que NO debe ir al diario (tokens, /config).

    El diario se comparte entre canales y lo lee el modelo: un token ahi es un
    secreto filtrado. Se filtra ANTES de mandarlo al cerebro.
    """
    t = (texto or "").strip()
    if t.startswith("/config") or t.startswith("/"):
        return True
    import re
    # Token de bot: <digitos>:<30+ chars>
    if re.search(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b", t):
        return True
    return False


async def al_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mensaje de TEXTO: le contesta con el MISMO cerebro que la voz."""
    _guardar_chat(update.effective_chat)
    import charla
    texto = (update.message.text or "").strip()
    if not texto:
        return
    # Nunca mando comandos ni tokens al cerebro (no deben quedar en el diario).
    if _parece_secreto(texto):
        return
    canal = "mensaje" if _es_bot_mensaje() else "llamada"
    clave = f"{canal}:{update.effective_chat.id}"
    # CRITICA MUTUA (dialogo): abrir sesion, contestar al panel, o cerrar+consenso.
    try:
        import critica as _cr
        if _cr.activa(clave) and _cr.quiere_cerrar(texto):
            r = _cr.cerrar_txt(clave, "texto")
            if r:
                await update.message.reply_text(r["texto"][:3900], parse_mode="Markdown")
                return
        if _cr.parece_critica(texto):
            await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                               action="typing")
            r = _cr.abrir(clave, texto, "texto")
            if r.get("error"):
                await update.message.reply_text(r["error"])
                return
            await update.message.reply_text(
                (r["texto"] + "\n\n_Contestame y el panel te responde a vos. "
                 "Deci *cerrar* cuando quieras el consenso._")[:3900],
                parse_mode="Markdown")
            return
        if _cr.activa(clave):
            await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                               action="typing")
            r = _cr.responder_txt(clave, texto, "texto")
            if r:
                extra = "\n\n_Deci *cerrar* para ver el consenso._" if r.get("cerrar") else ""
                await update.message.reply_text((r["texto"] + extra)[:3900],
                                                parse_mode="Markdown")
                return
    except Exception:  # noqa: BLE001
        pass
    # MUSICA: si pide musica, lo ENCOLO (el celu lo saca por /musica) y aviso.
    try:
        import musica
        item = musica.encolar(texto)
        if item:
            await update.message.reply_text(
                f"\U0001F3B5 Te pongo {item['consulta']} en {item['servicio']}.")
            return
    except Exception:  # noqa: BLE001
        pass
    try:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action="typing")
    except Exception:  # noqa: BLE001
        pass
    resp = charla.responder(texto, canal=canal)
    await update.message.reply_text(resp or "No te entendi, che. Repetime.")


async def al_voz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mensaje de VOZ: saca el PERFIL de tu voz Y te contesta (mismo cerebro).

    El perfil (dB, ritmo, armonicos) sirve para que Vera copie tu cadencia.
    Despues transcribe con el oido compartido y responde como cualquier charla.
    """
    _guardar_chat(update.effective_chat)
    msg = update.message
    ogg = "/tmp/tg_voz.ogg"
    try:
        f = await msg.voice.get_file()
        await f.download_to_drive(ogg)
    except Exception as exc:  # noqa: BLE001
        print(f"  [voz tg] no pude bajar el audio: {exc!r}")
        await msg.reply_text("No pude bajar el audio, che.")
        return

    # 1) PERFIL de la voz (dB, ritmo, armonicos) -> aprende como hablas.
    #    OJO: el RITMO necesita el TEXTO, asi que guardo el WAV y analizo DESPUES
    #    de transcribir (asi TODAS las charlas de voz alimentan al imitador).
    _wav_perfil = None
    try:
        import sys as _sys
        _sys.path.insert(0, "/workspace/voz")
        import av as _av
        import numpy as np
        cont = _av.open(ogg)
        trozos, sr = [], None
        for fr in cont.decode(audio=0):
            sr = fr.sample_rate
            arr = fr.to_ndarray()
            if arr.ndim > 1:
                arr = arr.mean(axis=0)
            trozos.append(arr)
        cont.close()
        if trozos:
            a = np.concatenate(trozos)
            if np.abs(a).max() > 1.5:
                a = a / 32768.0
            _wav_perfil = "/tmp/tg_voz.wav"
            import wave as _w, io as _io
            buf = _io.BytesIO()
            with _w.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
                w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())
            open(_wav_perfil, "wb").write(buf.getvalue())
    except Exception as exc:  # noqa: BLE001
        print(f"  [voz tg] perfil wav: {exc!r}")

    # 2) Transcribir con el oido compartido y CONTESTAR (mismo cerebro que la voz).
    try:
        import charla
        texto = charla.transcribir(open(ogg, "rb").read())
    except Exception as exc:  # noqa: BLE001
        print(f"  [voz tg] oido: {exc!r}")
        texto = ""
    # 1b) Ahora SI: analizo el perfil con el TEXTO (para el ritmo pal/silaba).
    if _wav_perfil:
        try:
            import sys as _sys
            _sys.path.insert(0, "/workspace/voz")
            import perfil_voz as _pv
            _pv._guardar(_pv.analizar(_wav_perfil, texto=texto))
        except Exception as exc:  # noqa: BLE001
            print(f"  [voz tg] perfil: {exc!r}")
    if not texto:
        await msg.reply_text("No te entendi el audio, che. Probá de nuevo.")
        return
    canal = "mensaje" if _es_bot_mensaje() else "llamada"
    try:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id,
                                           action="typing")
    except Exception:  # noqa: BLE001
        pass
    resp = charla.responder(texto, canal=canal)
    await msg.reply_text(f"\U0001F3A4 _{texto}_\n\n{resp or 'No te entendi, che.'}",
                         parse_mode="Markdown")


async def al_documento(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Archivo que te mandan (ej: un APK): lo GUARDA en /workspace/recibidos.

    Sin este handler el archivo se DESCARTA en silencio (por eso un APK que se
    mando antes no aparecio en ningun lado). Ahora se baja a disco y se avisa.
    """
    _guardar_chat(update.effective_chat)
    msg = update.message
    doc = msg.document
    nombre = os.path.basename(doc.file_name or f"archivo_{doc.file_unique_id}")
    destino_dir = "/workspace/recibidos"
    try:
        os.makedirs(destino_dir, exist_ok=True)
        ruta = os.path.join(destino_dir, nombre)
        f = await context.bot.get_file(doc.file_id)
        await f.download_to_drive(ruta)
        kb = os.path.getsize(ruta) / 1024.0
        await msg.reply_text(
            f"\U0001F4C1 Guarde *{nombre}* ({kb:.0f} KB) en `{ruta}`.",
            parse_mode="Markdown")
    except Exception as exc:  # noqa: BLE001
        print(f"  [documento] no pude guardarlo: {exc!r}")
        await msg.reply_text(f"No pude guardar el archivo, che: {exc}")


async def al_arrancar(app: Application):
    """Configura el menu del bot.

    El bot de LLAMADA abre la Mini App (es su funcion). El de MENSAJE NO: solo
    charla por texto/voz, asi que le pone los comandos, no la llamada.
    """
    if _es_bot_mensaje():
        try:
            await app.bot.set_my_commands([
                BotCommand("start", "Empezar a charlar con Vera"),
                BotCommand("id", "Ver tu chat_id"),
                BotCommand("critica", "Critica mutua: te critico y me contestas"),
                BotCommand("cerrar", "Cerrar la critica y ver el consenso"),
                BotCommand("tono", "Tono de MENSAJE (aviso suave)"),
                BotCommand("tonos", "Los dos tonos"),
            ])
            print("bot de mensajes: comandos configurados")
        except Exception as exc:  # noqa: BLE001
            print(f"no pude poner los comandos: {exc!r}")
        return
    try:
        # El BOTON DE MENU abre la pagina-PUENTE `/llamar` DENTRO de Telegram; esa
        # pagina salta sola al NAVEGADOR EXTERNO (Chrome) con Telegram.WebApp.
        # openLink -> ahi el permiso de microfono se recuerda (se pide UNA vez).
        # Asi "Llamar" queda a UN toque, siempre en Chrome, sin el webview que
        # re-pide permiso (bug Telegram Android PR#1947).
        puente = _url_puente_menu()
        if puente:
            await app.bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(text="\U0001F4DE Llamar",
                                             web_app=WebAppInfo(url=puente)))
            print(f"boton de menu: puente -> {puente} (salta a Chrome)")
        else:
            await app.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
            print("boton de menu: comandos (falta MINIAPP_URL para la puente)")
        await app.bot.set_my_commands([
            BotCommand("llamar", "Atender la llamada (abre en tu navegador)"),
            BotCommand("critica", "Critica mutua: te critico y me contestas"),
            BotCommand("cerrar", "Cerrar la critica y ver el consenso"),
            BotCommand("universidad", "Universidad de los Goldfish (on/off)"),
            BotCommand("estudiar", "Que los Goldfish estudien un tema"),
            BotCommand("mundo", "Mundo simulado de Goldfish (nuevo/turno/ver)"),
            BotCommand("saga", "La saga del mundo en prosa (desde el principio)"),
            BotCommand("resumen", "Resumen del mundo (narrativo/grafico)"),
            BotCommand("debate", "Pensadores reales debaten un tema"),
            BotCommand("equipo", "Arma un equipo de goldfish con subdivisiones"),
            BotCommand("congreso", "Congreso de goldfish sobre un tema"),
            BotCommand("reglas", "Ver las reglas vigentes (metodo de Popper)"),
            BotCommand("refutar", "Reformular una regla con un ejemplo que la contradice"),
            BotCommand("depurar", "Depurar reglas causales flojas"),
            BotCommand("criticar", "Criticar una idea (una sola vez)"),
            BotCommand("automejora", "Los goldfish leen los logs y proponen el fix"),
            BotCommand("guardian", "Revisar el repo por secretos filtrados"),
            BotCommand("github", "Ver/buscar en tus repos de GitHub"),
            BotCommand("leyes", "Descubrir leyes matematicas (jcode las verifica)"),
            BotCommand("swarm", "N paneles de goldfish en paralelo (se critican)"),
            BotCommand("codigo", "Que los Goldfish miren el codigo"),
            BotCommand("optimizar", "Proponer una mejora"),
            BotCommand("id", "Ver tu chat_id"),
        ])
        print("comandos configurados (llamada)")
    except Exception as exc:  # noqa: BLE001
        print(f"no pude poner el boton/comandos: {exc!r}")


async def al_error(update, context):
    """Un conflicto de getUpdates no debe matar el bot."""
    print(f"error (sigo): {context.error!r}")


def main():
    if not TOKEN or not MINIAPP_URL:
        raise SystemExit("Faltan TELEGRAM_TOKEN o MINIAPP_URL.")
    app = Application.builder().token(TOKEN).post_init(al_arrancar).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("voz", cmd_start))
    app.add_handler(CommandHandler("llamar", cmd_llamar))
    app.add_handler(CommandHandler("llamame", cmd_llamame))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(MessageHandler(filters.VOICE, al_voz))
    app.add_handler(MessageHandler(filters.Document.ALL, al_documento))
    app.add_handler(CommandHandler("tono", cmd_tono))
    app.add_handler(CommandHandler("ring", cmd_ring))
    app.add_handler(CommandHandler("tonos", cmd_tonos))
    app.add_handler(CommandHandler("config", cmd_config))
    app.add_handler(CommandHandler("soy_msg", cmd_soy_msg))
    app.add_handler(CommandHandler("criticar", cmd_criticar))
    app.add_handler(CommandHandler("critica", cmd_critica))
    app.add_handler(CommandHandler("cerrar", cmd_cerrar))
    app.add_handler(CommandHandler("universidad", cmd_universidad))
    app.add_handler(CommandHandler("estudiar", cmd_estudiar))
    app.add_handler(CommandHandler("mundo", cmd_mundo))
    app.add_handler(CommandHandler("saga", cmd_saga))
    app.add_handler(CommandHandler("resumen", cmd_resumen))
    app.add_handler(CommandHandler("debate", cmd_debate))
    app.add_handler(CommandHandler("equipo", cmd_equipo))
    app.add_handler(CommandHandler("congreso", cmd_congreso))
    app.add_handler(CommandHandler("reglas", cmd_reglas))
    app.add_handler(CommandHandler("refutar", cmd_refutar))
    app.add_handler(CommandHandler("depurar", cmd_depurar))
    app.add_handler(CommandHandler("codigo", cmd_codigo))
    app.add_handler(CommandHandler("swarm", cmd_swarm))
    app.add_handler(CommandHandler("leyes", cmd_leyes))
    app.add_handler(CommandHandler("github", cmd_github))
    app.add_handler(CommandHandler("guardian", cmd_guardian))
    app.add_handler(CommandHandler("automejora", cmd_automejora))
    app.add_handler(CommandHandler("optimizar", cmd_optimizar))
    # Texto libre (NO comandos): le contesta con el mismo cerebro que la voz.
    # Va ULTIMO para no pisar los CommandHandler.
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, al_texto))
    app.add_error_handler(al_error)
    print(f"bot arriba. Llamada -> {_url_llamada()}")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
