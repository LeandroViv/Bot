
p="/workspace/project/46f8fa06c9da45968718351458471c11/tgbot/bot.py"
s=open(p,encoding="utf-8").read()
old = '''    try:
        await app.bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="\\U0001F4DE Llamar",
                                         web_app=WebAppInfo(url=_url_llamada())))
        print("boton de menu configurado (llamada)")'''
new = '''    try:
        # OJO: el menu se deja en COMANDOS (no en Mini App). La Mini App (webview)
        # RE-PIDE el permiso de microfono por un bug del cliente Android de
        # Telegram (PR TelegramMessenger/Telegram-Android#1947, sin arreglar). La
        # LLAMADA va por el boton inline (`url`), que abre en CHROME: ahi el
        # permiso se recuerda y se pide UNA sola vez.
        await app.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
        print("boton de menu: comandos (la llamada va por el boton que abre en Chrome)")'''
assert old in s, "no encontre el menu"
s=s.replace(old,new,1)
s=s.replace("MenuButtonWebApp, Update, WebAppInfo)","MenuButtonCommands, Update, WebAppInfo)",1)
open(p,"w",encoding="utf-8").write(s)
print("menu -> comandos")
