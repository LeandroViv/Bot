
import json, subprocess, time, urllib.request, websocket
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9350','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tp/prof','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9350/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9350/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=40)
mid=[0]; logs=[]
def cmd(m,**p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":m,"params":p}))
    while True:
        r=json.loads(ws.recv())
        if r.get("method")=="Runtime.consoleAPICalled":
            logs.append(str(r["params"].get("args"))[:160])
        if r.get("id")==mid[0]: return r
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Emulation.setDeviceMetricsOverride", width=420, height=900, deviceScaleFactor=2, mobile=True)
cmd("Page.navigate", url="http://127.0.0.1:18110/"); time.sleep(3)
def ev(e, aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:250]}
    return r['result']['result'].get('value')
U=("https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"
   "?q=barajas&plat=40.495227&plon=-3.573373")
ev("_mapaOfrecer(%r,'barajas')" % U); time.sleep(3)
print("panel antes:", ev("!!document.getElementById('panelMapa')"))
print("soporta docPiP:", ev("!!window.documentPictureInPicture"))
print("soporta videoPiP:", ev("document.pictureInPictureEnabled"))
# tocar el boton ⤢ COMO UN USUARIO REAL (mouse events, no .click())
box=ev("(()=>{const b=document.querySelector('#panelMapa button');const r=b.getBoundingClientRect();return [Math.round(r.left+r.width/2),Math.round(r.top+r.height/2)];})()")
print("centro boton:", box)
if isinstance(box,list):
    x,y=box
    cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
    cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
time.sleep(4)
print("panel DESPUES:", ev("!!document.getElementById('panelMapa')"))
print("videoPiP activo:", ev("!!document.pictureInPictureElement"))
print("URL:", ev("location.href"))
print("--- consola ---")
for l in logs[-12:]: print("  ",l)
ws.close(); proc.terminate()
