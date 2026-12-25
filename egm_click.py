
import sys, os
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
p = """PROBLEMA: charla de voz en Android (Chrome/webview). El permiso de microfono se
pide repetido. El usuario pregunta: "hay manera de hacer un AUTOCLICK del permiso?"
(que la pagina acepte el dialogo de permiso sola).
PREGUNTA: 1) Se puede, desde JavaScript de la pagina, hacer click o aceptar el
dialogo de permiso de microfono del navegador/SO? 2) Que alternativas REALES hay
para que el permiso se conceda UNA vez (pre-autorizar el sitio, config, flags)?
3) Es el dialogo de permiso parte del DOM de la pagina o es UI nativa?"""
res = egm.criticar_idea(p, cuantos=3)
print("=== EGM: AUTOCLICK DEL PERMISO ===")
for c in res.get("criticas", [])[:8]:
    print(" -", c.get("goldfish"), ":", c.get("critica")[:230])
print()
print("CONSENSO:", (res.get("consenso") or {}).get("conclusion","")[:420])
