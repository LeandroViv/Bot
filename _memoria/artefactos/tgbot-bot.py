"""Bot de Telegram que abre la Mini App de voz.

En el chat normal de Telegram SIEMPRE hay que tocar play. Pero una Mini App (una
pagina web que corre DENTRO de Telegram) si puede reproducir audio sola y usar el
microfono. El bot pone un boton que abre la Mini App; adentro la charla es
continua: hablas y te contesta, sin tocar nada.
"""

import os
from telegram import (InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp,
                      Update, WebAppInfo)
from telegram.ext import Application, CommandHandler, ContextTypes

TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
MINIAPP_URL = os.environ.get("MINIAPP_URL", "").strip()

TEXTO = (
    "*Charla por voz con Vera*\n\n"
    "Tocá el botón y se abre la charla. Una vez adentro hablás y te contesta "
    "sola — no hace falta tocar play ni el micrófono."
)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    teclado = InlineKeyboardMarkup([[
        InlineKeyboardButton("Hablar con Vera", web_app=WebAppInfo(url=MINIAPP_URL))
    ]])
    await update.message.reply_text(TEXTO, parse_mode="Markdown", reply_markup=teclado)


async def al_arrancar(app: Application):
    """Pone el boton del menu (async: hay que esperarlo)."""
    try:
        await app.bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Hablar", web_app=WebAppInfo(url=MINIAPP_URL)))
        print("boton de menu configurado")
    except Exception as exc:  # noqa: BLE001
        print(f"no pude poner el boton de menu: {exc!r}")


async def al_error(update, context):
    """Un conflicto de getUpdates no debe matar el bot."""
    print(f"error (sigo): {context.error!r}")


def main():
    if not TOKEN or not MINIAPP_URL:
        raise SystemExit("Faltan TELEGRAM_TOKEN o MINIAPP_URL.")
    app = Application.builder().token(TOKEN).post_init(al_arrancar).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("voz", cmd_start))
    app.add_error_handler(al_error)
    print(f"bot arriba. Mini App -> {MINIAPP_URL}")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
