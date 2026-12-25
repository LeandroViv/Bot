
import sys, os
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
p = """CASO: charla de voz en la MINI APP de Telegram (webview Android).
CODIGO ACTUAL (oido del navegador, Web Speech):
- arrancarMicro(): si hay SR -> _oidoOn(). NO llama getUserMedia.
- _oidoOn(): if(!rec) armarRec(); rec.start(). Candado activoRec.
- armarRec(): crea SR NUEVO, continuous=true, interimResults=true. onresult:
  reconstruye con _unirFinales; silencioTimer=setTimeout(cerrarTurno,1400).
  onend: activoRec=false; rec=null.
- cerrarTurno(): si hay texto -> turno(txt). Si NO hay texto, NO rearma.
DOS PROBLEMAS:
1) PERMISO: sigue pidiendo permiso de microfono (por turno?).
2) ECO: se escucha a si misma / repite.
El onend hace rec=null SIN rearmar. Y cerrarTurno no rearma si no hay texto.
PREGUNTA: por que pide permiso y por que hay eco? Como se arregla manteniendo
el oido del navegador (Web Speech)?"""
res = egm.criticar_idea(p, cuantos=3)
print("=== EGM: PERMISO + ECO EN EL OIDO DEL NAVEGADOR ===")
for c in res.get("criticas", [])[:8]:
    print(" -", c.get("goldfish"), ":", c.get("critica")[:230])
print()
print("CONSENSO:", (res.get("consenso") or {}).get("conclusion","")[:400])
