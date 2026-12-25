
import sys, os
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
p = """PROBLEMA: charla de voz por microfono en Android. El permiso de microfono se
re-pide. En la Mini App de Telegram (su webview) hay un bug conocido (PR
TelegramMessenger/Telegram-Android#1947): re-pide el permiso en cada
PermissionRequest de la misma sesion. En Chrome de escritorio el permiso se
RECUERDA y anda perfecto.
PREGUNTAS:
1) Que NAVEGADOR o WEBVIEW alternativo en Android RECUERDA el permiso de
microfono por origen (asi se pide UNA vez)? Firefox, Brave, Samsung Internet,
Kiwi, DuckDuckGo, Chrome Custom Tabs? Cuales SI y cuales NO.
2) Si el sitio se instala como PWA (manifest + service worker, "Agregar a inicio"),
el permiso de microfono se RECUERDA al abrirlo desde el icono (como una app)?
3) Alternativa: si el DOMINIO rota (el sandbox cambia de URL), se pierde el
permiso aunque el navegador lo recuerde. Es asi?"""
res = egm.criticar_idea(p, cuantos=3)
print("=== EGM: NAVEGADORES ALTERNATIVOS / PWA ===")
for c in res.get("criticas", [])[:8]:
    print(" -", c.get("goldfish"), ":", c.get("critica")[:250])
print()
print("CONSENSO:", (res.get("consenso") or {}).get("conclusion","")[:450])
