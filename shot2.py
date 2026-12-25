
import json, subprocess, time, urllib.request, websocket, base64, zlib, struct
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9370','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tp/prof7','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9370/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9370/json'))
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
def ev(e,aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:200]}
    return r['result']['result'].get('value')
U=("https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"
   "?q=barajas%20al%20centro%20de%20Madrid&olat=40.495227&olon=-3.573373&dlat=40.416782&dlon=-3.703507")
ev("_mapaOfrecer(%r,'barajas al centro de Madrid')" % U); time.sleep(8)
# ampliar
b=ev("(()=>{const e=document.querySelector('#panelMapa button');const r=e.getBoundingClientRect();return [Math.round(r.left+r.width/2),Math.round(r.top+r.height/2)];})()")
x,y=b
cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
time.sleep(6)
print("estado:", ev("(()=>{const p=document.getElementById('panelMapa');const r=p.getBoundingClientRect();return {w:Math.round(r.width),h:Math.round(r.height),grande:p.dataset.grande};})()"))
print("URL:", ev("location.href"))
shot=cmd("Page.captureScreenshot", format="png")
open('/tmp/tp/grande.png','wb').write(base64.b64decode(shot['result']['data']))
d=open('/tmp/tp/grande.png','rb').read()
w,h=struct.unpack('>II', d[16:24]); print("PNG:", w,'x',h, len(d),"bytes")
ws.close(); proc.terminate()
