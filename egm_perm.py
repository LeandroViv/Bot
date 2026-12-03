
import sys, os
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
problema = """PROBLEMA: en Chrome Android, la charla de voz (Web Speech API,
SpeechRecognition) me PIDE PERMISO DE MICROFONO A CADA RATO / CADA TURNO.
El codigo tiene ONCE lugares que llaman rec.start():
- arrancarMicro: rec.start() (dentro del gesto)
- _bargeInVolumenOpcional: navigator.mediaDevices.getUserMedia (solo escritorio)
- onend: setTimeout(()=> rec.start(), 250)   <-- rearma solo
- cerrarTurno: si no activoRec -> rec.start()
- turno() finally: setTimeout(()=> rec.start(), 500)
- watchdog: rec.start()
- onend del oido del servidor, y otros.
El reconocimiento es continuous=true, interimResults=true. Se rearma en onend.
PREGUNTA: por que Chrome Android re-pide permiso y como se evita SIN perder el
oido ni el streaming? Que patron es el correcto?"""
res = egm.criticar_idea(problema, cuantos=3)
print("=== EGM: PERMISO DE MIC QUE SE REPITE ===")
for c in res.get("criticas", [])[:8]:
    print(" -", c.get("goldfish"), ":", c.get("critica")[:240])
print()
print("CONSENSO:", (res.get("consenso") or {}).get("conclusion","")[:450])
