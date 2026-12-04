
import json, subprocess, time, urllib.request, websocket, base64
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9360','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tp/prof4','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9360/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9360/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=40)
mid=[0]
def cmd(m,**p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":m,"params":p}))
    while True:
        r=json.loads(ws.recv())
        if r.get("id")==mid[0]: return r
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Emulation.setDeviceMetricsOverride", width=420, height=900, deviceScaleFactor=2, mobile=True)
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

U="https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html?q=barajas&plat=40.495227&plon=-3.573373"
ev("_mapaOfrecer(%r,'barajas')" % U); time.sleep(3)
def geo():
    return ev("(()=>{const p=document.getElementById('panelMapa'); if(!p) return null; const r=p.getBoundingClientRect(); return {w:Math.round(r.width),h:Math.round(r.height),grande:p.dataset.grande||''};})()")
print("1) inicial:", geo())
print("   botones:", ev("[...document.querySelectorAll('#panelMapa button')].map(b=>b.textContent)"))
print("2) toco AMPLIAR ⤢ ->", tocar("#panelMapa button:nth-of-type(1)")); time.sleep(2)
print("   estado:", geo())
print("   panel sigue?:", ev("!!document.getElementById('panelMapa')"))
print("3) toco ACHICAR ⤡ ->", tocar("#panelMapa button:nth-of-type(1)")); time.sleep(1.5)
print("   estado:", geo())
print("4) toco IMAGEN EN IMAGEN ⧉ ->", tocar("#panelMapa button:nth-of-type(2)")); time.sleep(4)
print("   PiP real?:", ev("!!document.pictureInPictureElement"), "| docPiP:", ev("!!window.documentPictureInPicture.window"))
print("   panel sigue?:", ev("!!document.getElementById('panelMapa')"))
print("   URL:", ev("location.href"))
shot=cmd("Page.captureScreenshot", format="png")
open('/tmp/tp/fix.png','wb').write(base64.b64decode(shot['result']['data']))
ws.close(); proc.terminate()
