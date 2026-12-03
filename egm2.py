
import sys, os
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
p = """PROBLEMA: Chrome Android re-pide permiso de micro en la charla de voz.
DIFERENCIA CON LA AGENDA (que NO re-pide permiso):
- AGENDA: dictRec.start() UNA vez (al tocar el boton). onend SOLO apaga un flag
  (dictando=false). NO reinicia.  -> NO re-pide permiso.
- VOZ: el reconocimiento es continuous=true y en onend REARMA:
    r.onend=()=>{ activoRec=false; if(activo && !pensando && !hablando){
        setTimeout(()=>_oidoOn(), 300); } };
  -> cada rearme dispara rec.start() de nuevo -> Chrome re-pide permiso.
PREGUNTA: la agenda NO rearma y funciona (dictado continuo hasta que soltas).
Conviene que la VOZ tampoco rearme en onend (dejar que el continuous siga solo)?
o hay que rearmar de otra forma?"""
res = egm.criticar_idea(p, cuantos=3)
print("=== EGM: rearmar en onend si o no ===")
for c in res.get("criticas", [])[:7]:
    print(" -", c.get("goldfish"), ":", c.get("critica")[:240])
print()
print("CONSENSO:", (res.get("consenso") or {}).get("conclusion","")[:420])
