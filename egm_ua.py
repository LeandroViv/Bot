
import sys, os
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
p = """PROBLEMA: charla de voz en Android. En Android el permiso de microfono se pide
repetido; en COMPU (Chrome desktop) el permiso se RECUERDA y es un avion.
IDEA DEL USUARIO: "simular que el sistema cree que es compu" (spoofear el
User-Agent para que el navegador/pagina lo trate como desktop).
PREGUNTA: sirve spoofear el User-Agent (navigator.userAgent / platform) para que
el navegador Android trate el permiso de microfono como Chrome desktop (que lo
recuerda)? O el permiso es a nivel de SO/navegador y el UA no cambia nada?
Hay alguna tecnica real (no hardcodear) para que el permiso se conceda UNA vez
en Android?"""
res = egm.criticar_idea(p, cuantos=3)
print("=== EGM: SPOOFEAR UA PARA EL PERMISO ===")
for c in res.get("criticas", [])[:8]:
    print(" -", c.get("goldfish"), ":", c.get("critica")[:240])
print()
print("CONSENSO:", (res.get("consenso") or {}).get("conclusion","")[:450])
