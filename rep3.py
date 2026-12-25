
import json, subprocess, time, urllib.request, websocket
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9352','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tp/prof3','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9352/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9352/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=40)
mid=[0]
def cmd(m,**p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":m,"params":p}))
    while True:
        r=json.loads(ws.recv())
        if r.get("id")==mid[0]: return r
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Page.navigate", url="http://127.0.0.1:18110/"); time.sleep(3)
def ev(e, aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:300]}
    return r['result']['result'].get('value')
U="https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html?q=barajas&plat=40.495227&plon=-3.573373"
ev("_mapaOfrecer(%r,'barajas')" % U); time.sleep(2)
print("antes -> _pipDoc:", ev("!!_pipDoc"), "_pipVideo:", ev("!!_pipVideo"), "panel:", ev("!!document.getElementById('panelMapa')"))
box=ev("(()=>{const b=document.querySelector('#panelMapa button');const r=b.getBoundingClientRect();return [Math.round(r.left+r.width/2),Math.round(r.top+r.height/2)];})()")
x,y=box
cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
time.sleep(5)
print("despues -> _pipDoc:", ev("!!_pipDoc"), "_pipVideo:", ev("!!_pipVideo"))
print("despues -> pictureInPictureElement:", ev("!!document.pictureInPictureElement"))
print("despues -> panel:", ev("!!document.getElementById('panelMapa')"))
print("despues -> videos sueltos en el DOM:", ev("document.querySelectorAll('video').length"))
ws.close(); proc.terminate()
