
import json, subprocess, time, urllib.request, websocket
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9362','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tp/prof6','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9362/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9362/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=40)
mid=[0]; logs=[]
def cmd(m,**p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":m,"params":p}))
    while True:
        r=json.loads(ws.recv())
        if r.get("method")=="Runtime.consoleAPICalled":
            a=r["params"].get("args") or []
            if a and isinstance(a[0],dict): logs.append(str(a[0].get("value"))[:120])
        if r.get("id")==mid[0]: return r
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Page.navigate", url="http://127.0.0.1:18110/"); time.sleep(3)
def ev(e, aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:250]}
    return r['result']['result'].get('value')
def tocar(sel):
    b=ev("(()=>{const e=document.querySelector(%r); if(!e) return null; const r=e.getBoundingClientRect(); return [Math.round(r.left+r.width/2),Math.round(r.top+r.height/2)];})()" % sel)
    if not isinstance(b,list): return None
    x,y=b
    cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
    cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
    return b
# SIMULAR ANDROID: sin Document PiP
ev("Object.defineProperty(window,'documentPictureInPicture',{value:undefined,configurable:true}); 1")
print("docPiP disponible:", ev("!!window.documentPictureInPicture"))
U="https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html?q=barajas&plat=40.495227&plon=-3.573373"
ev("_mapaOfrecer(%r,'barajas')" % U); time.sleep(3)
print("panel:", ev("!!document.getElementById('panelMapa')"))
print("toco ⧉ ->", tocar("#panelMapa button:nth-of-type(2)")); time.sleep(6)
print("PiP real?:", ev("!!document.pictureInPictureElement"))
print("panel sigue?:", ev("!!document.getElementById('panelMapa')"))
print("--- log de la pagina ---")
for l in logs[-8:]: print("  ", l)
ws.close(); proc.terminate()
