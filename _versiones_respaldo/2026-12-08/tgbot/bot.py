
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

import asyncio
import json
import os
import urllib.parse
import urllib.request

from telegram import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup,
                      MenuButtonCommands, MenuButtonWebApp, Update, WebAppInfo)
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
MINIAPP_URL = os.environ.get("MINIAPP_URL", "").strip()
VOZ = MINIAPP_URL.rstrip("/")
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
    """La Mini App con el ring activado."""
    sep = "&" if "?" in MINIAPP_URL else "?"
    return f"{MINIAPP_URL}{sep}ring=1"


def _teclado():
    # OJO: boton `url` (no `web_app`). El webview de Telegram en Android
    # RE-PIDE el permiso de microfono en cada turno (bug del cliente); con
    # `url` la PWA se abre en el navegador/Chrome y el permiso se recuerda.
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("\U0001F4DE Atender llamada de Vera (abre la PWA)",
                             url=_url_llamada())]])


TEXTO = (
    "\U0001F4DE *Vera te está llamando…*\n\n"
    "Tocá *Atender* y te saluda por voz. Una vez en la llamada hablás y te "
    "contesta sola — no hace falta tocar play ni el micrófono."
)


async def _mandar_llamada(update: Update):
    """Manda el mensaje de llamada + el boton Atender."""
    await update.message.reply_text(TEXTO, parse_mode="Markdown", reply_markup=_teclado())


async def _mandar_llamada_con_ring(update: Update):
    """Manda el ringtone (para 'Anadir a los sonidos') + el boton Atender."""
    try:
        if is_valid_audio(RINGTONE):
            with open(RINGTONE, "rb") as f:
                await update.message.reply_audio(
                    audio=f, title="Ring de Vera", performer="Vera",
                    caption=TEXTO, parse_mode="Markdown", reply_markup=_teclado())
            return
    except Exception as exc:  # noqa: BLE001
        print(f"no pude mandar el ringtone: {exc!r}")
    await _mandar_llamada(update)


def is_valid_audio(file_path):
    """True si el audio existe, es ogg/mp3 y pesa menos de 500 KB."""
    if not os.path.isfile(file_path):
        return False
    if not file_path.lower().endswith(('.ogg', '.mp3')):
        return False
    return os.path.getsize(file_path) <= 500 * 1024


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


# ---------------- charla y equipos (via servidor de voz) ----------------
def _post_voz(ruta, datos, timeout=180):
    pedido = urllib.request.Request(
        VOZ + ruta, data=json.dumps(datos).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _get_voz(ruta, timeout=180):
    with urllib.request.urlopen(VOZ + ruta, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


async def al_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cualquier mensaje de texto va al cerebro de Vera (con todos los equipos)."""
    texto = (update.message.text or "").strip()
    if not texto:
        return
    _guardar_chat(update.effective_chat)
    await update.message.chat.send_action("typing")
    try:
        d = await asyncio.to_thread(_post_voz, "/api/chat",
                                    {"texto": texto, "quien": "telegram"})
        await update.message.reply_text((d.get("texto") or "(sin respuesta)")[:4000])
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("No pude hablar con Vera: %r" % (exc,))


async def _seguir_convocatoria(update, cid):
    for _ in range(36):
        await asyncio.sleep(5)
        try:
            d = await asyncio.to_thread(_get_voz, "/convocar?id=" + cid, 30)
        except Exception:  # noqa: BLE001
            continue
        if d.get("estado") == "listo":
            r = d.get("resultado") or {}
            await update.message.reply_text(
                ((("[verificado] " if r.get("verificado") else "") +
                  (r.get("respuesta") or "")) or "(sin respuesta)")[:4000])
            return
        if d.get("estado") == "error":
            await update.message.reply_text("No pude resolverlo: %s"
                                            % (d.get("resultado", {}).get("error")
                                               or d.get("error") or "error"))
            return
    await update.message.reply_text("Sigue pensando; consultame /convocar de nuevo.")


async def cmd_convocar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pedido = " ".join(context.args).strip()
    if not pedido:
        await update.message.reply_text(
            "Uso: /convocar <problema, consejo, código o tema>")
        return
    _guardar_chat(update.effective_chat)
    await update.message.chat.send_action("typing")
    try:
        d = await asyncio.to_thread(_post_voz, "/convocar", {"pedido": pedido})
        cid = d.get("id")
        if not cid:
            await update.message.reply_text("No pude convocar al equipo.")
            return
        await update.message.reply_text("Convoque al equipo. Te aviso cuando termine.")
        asyncio.create_task(_seguir_convocatoria(update, cid))
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("No pude convocar: %r" % (exc,))


async def cmd_mirofish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tema = " ".join(context.args).strip()
    if not tema:
        await update.message.reply_text("Uso: /mirofish <tema o pregunta>")
        return
    _guardar_chat(update.effective_chat)
    try:
        d = await asyncio.to_thread(_post_voz, "/mirofish",
                                    {"tema": tema, "n": 6, "rondas": 2})
        await update.message.reply_text(
            "Listo: %s\n%s/mirofish" % (d.get("texto") or tema, VOZ))
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("MiroFish no pudo arrancar: %r" % (exc,))


async def cmd_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tema = " ".join(context.args).strip()
    if not tema:
        await update.message.reply_text("Uso: /panel <tema>")
        return
    await cmd_convocar_tipo(update, tema, "consejo")


async def cmd_arbol(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tema = " ".join(context.args).strip()
    if not tema:
        await update.message.reply_text("Uso: /arbol <tema>")
        return
    await cmd_convocar_tipo(update, tema, "general")


async def cmd_convocar_tipo(update, pedido, tipo):
    _guardar_chat(update.effective_chat)
    try:
        d = await asyncio.to_thread(_post_voz, "/convocar",
                                    {"pedido": pedido, "tipo": tipo})
        cid = d.get("id")
        await update.message.reply_text("Convoque al equipo (%s)." % tipo)
        if cid:
            asyncio.create_task(_seguir_convocatoria(update, cid))
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("No pude convocar: %r" % (exc,))


async def cmd_politica(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ /politica [tema] -> estado o abre una sesion legislativa.
        /politica sistema <nombre> -> reforma politica.
    """
    args = context.args or []
    _guardar_chat(update.effective_chat)
    try:
        if args and args[0].lower() in ("elecciones", "eleccion"):
            cargo = args[1] if len(args) > 1 else "parlamento"
            tema = " ".join(args[2:]) or None
            d = await asyncio.to_thread(_post_voz, "/politica",
                                        {"elecciones": True, "cargo": cargo,
                                         "tema": tema})
            await update.message.reply_text((d.get("texto") or "elecciones hechas")[:4000])
            return
        if args and args[0].lower() in ("ronda", "avanzar"):
            d = await asyncio.to_thread(_post_voz, "/politica",
                                        {"ronda": True,
                                         "tema": " ".join(args[1:]) or None})
            await update.message.reply_text((d.get("texto") or "ronda hecha")[:4000])
            return
        if args and args[0].lower() in ("sistema", "reforma"):
            if len(args) < 2:
                await update.message.reply_text(
                    "Uso: /politica sistema republica_parlamentaria | "
                    "monarquia_absoluta | monarquia_constitucional | "
                    "republica_presidencialista | consejo_goldfish")
                return
            d = await asyncio.to_thread(_post_voz, "/politica",
                                        {"sistema": args[1],
                                         "decreto": len(args) > 2 and
                                         args[2].lower() == "decreto"})
            await update.message.reply_text(
                ("Sistema cambiado a %s" % d.get("a")) if d.get("ok")
                else ("No se pudo: %s" % d.get("motivo", d)))
            return
        if args:
            d = await asyncio.to_thread(_post_voz, "/politica",
                                        {"texto": " ".join(args)})
            await update.message.reply_text((d.get("texto") or "sesion hecha")[:4000])
            return
        d = await asyncio.to_thread(_get_voz, "/politica", 30)
        flujo = d.get("flujo") or {}
        await update.message.reply_text(
            "🏛 %s\nArticulos: %s (%s fundamentales, %s leyes)\n"
            "Flujo: verificar=%s dos_equipos=%s web=%s rondas=%s"
            % (d.get("titulo"), d.get("articulos"), d.get("fundamentales"),
               d.get("leyes"), flujo.get("verificar"), flujo.get("dos_equipos"),
               flujo.get("web"), flujo.get("rondas")))
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("No pude con la politica: %r" % (exc,))


async def cmd_conducta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ /conducta [agregar|evaluar] <texto> -> tus cosas y reglas. """
    args = context.args or []
    try:
        if args and args[0].lower() == "evaluar":
            d = await asyncio.to_thread(_post_voz, "/conducta",
                                        {"evaluar": " ".join(args[1:])})
            await update.message.reply_text(
                ("Choques: %s\nConsejos: %s" % (d.get("choques"),
                                                 d.get("consejos")))[:4000])
            return
        if args:
            texto = " ".join(args)
            categoria = "proyecto"
            if texto.lower().startswith(("meta ", "restriccion ", "preferencia ",
                                         "tema ")):
                categoria, texto = texto.split(" ", 1)
                categoria = categoria.lower()
            d = await asyncio.to_thread(_post_voz, "/conducta",
                                        {"texto": texto, "categoria": categoria})
            await update.message.reply_text("Anotado en tus cosas: %s" %
                                            (d.get("elemento", {}).get("texto")))
            return
        d = await asyncio.to_thread(_get_voz, "/conducta", 30)
        estado = d.get("estado") or {}
        await update.message.reply_text(
            "Conducta: %s elementos, %s reglas. Prioridades: %s"
            % (estado.get("total"), estado.get("reglas"),
               estado.get("prioridades")))
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("No pude con tu conducta: %r" % (exc,))


async def cmd_relato(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ /relato -> la cronica politica en texto. """
    try:
        d = await asyncio.to_thread(_get_voz, "/politica?relato=1", 30)
        texto = (d.get("relato") or "(sin relato)")[:4000]
        await update.message.reply_text(texto)
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("No pude leer el relato: %r" % (exc,))


async def cmd_acervo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        d = await asyncio.to_thread(_get_voz, "/acervo", 30)
        estado = d.get("estado") or {}
        tipos = ", ".join("%s=%s" % kv for kv in (estado.get("por_tipo") or {}).items())
        await update.message.reply_text("Acervo: %s piezas (%s)"
                                        % (estado.get("total", 0), tipos or "vacío"))
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text("No pude leer el acervo: %r" % (exc,))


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
        # El menu va en COMANDOS (no en Mini App): el webview de Telegram
        # re-pide el microfono. La llamada va por el boton inline `url`.
        await app.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
        print("boton de menu: comandos (la llamada abre la PWA en el navegador)")
        await app.bot.set_my_commands([
            BotCommand("llamar", "Atender la llamada (abre en tu navegador)"),
            BotCommand("critica", "Critica mutua: te critico y me contestas"),
            BotCommand("cerrar", "Cerrar la critica y ver el consenso"),
            BotCommand("universidad", "Universidad de los Goldfish (on/off)"),
            BotCommand("estudiar", "Que los Goldfish estudien un tema"),
            BotCommand("mundo", "Mundo simulado de Goldfish (nuevo/turno/ver)"),
            BotCommand("resumen", "Resumen del mundo (narrativo/grafico)"),
            BotCommand("debate", "Pensadores reales debaten un tema"),
            BotCommand("depurar", "Depurar reglas causales flojas"),
            BotCommand("criticar", "Criticar una idea (una sola vez)"),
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
    app.add_handler(CommandHandler("tono", cmd_tono))
    app.add_handler(CommandHandler("ring", cmd_ring))
    app.add_handler(CommandHandler("convocar", cmd_convocar))
    app.add_handler(CommandHandler("mirofish", cmd_mirofish))
    app.add_handler(CommandHandler("panel", cmd_panel))
    app.add_handler(CommandHandler("arbol", cmd_arbol))
    app.add_handler(CommandHandler("acervo", cmd_acervo))
    app.add_handler(CommandHandler("politica", cmd_politica))
    app.add_handler(CommandHandler("relato", cmd_relato))
    app.add_handler(CommandHandler("conducta", cmd_conducta))
    from telegram.ext import MessageHandler, filters
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, al_texto))
    app.add_error_handler(al_error)
    print(f"bot arriba. Llamada -> {_url_llamada()}")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
