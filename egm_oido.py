
import sys, os, json
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
problema = """PROBLEMA: en la charla de voz (Web Speech API del navegador, en Android) el
texto que se reconoce se DUPLICA ("bueno bueno bueno a bueno a ver...") y a veces
NO ESCUCHA nada. Lo que ANDABA: la version previa usaba
  for(i=ev.resultIndex; i<ev.results.length; i++){ if(isFinal) dichoAcum+=...; else interino+=...; }
y mostraba en vivo. Lo que ROMPI: agregue sordera (sordoHasta), deteccion de eco
(_ecoDeVera), Set de finales, recBase, y ahora no escucha o duplica.
El dictado de la AGENDA (mismo Web Speech) SI anda: un boton, onresult, escribe
el texto, sin eco ni sordera ni streaming.
PREGUNTA: como hago el oido de la charla que (a) NO duplique, (b) SI escuche,
(c) muestre el texto en vivo, sin inventar cosas raras?"""
res = egm.criticar_idea(problema, cuantos=3)
print("=== EGM SOBRE EL PROBLEMA DEL OIDO ===")
for c in res.get("criticas", [])[:8]:
    print(" -", c.get("goldfish"), ":", c.get("critica")[:230])
print()
print("CONSENSO:", (res.get("consenso") or {}).get("conclusion","")[:400])
