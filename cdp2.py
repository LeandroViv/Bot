
import json, subprocess, time, urllib.request, websocket, sys
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--remote-debugging-port=9334','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tm/prof2','about:blank'],
  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try:
        json.load(urllib.request.urlopen('http://127.0.0.1:9334/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9334/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=30)
mid=[0]
def cmd(method, **p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":method,"params":p}))
    while True:
        m=json.loads(ws.recv())
        if m.get("id")==mid[0]: return m
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Page.navigate", url="http://127.0.0.1:18099/"); time.sleep(3)
def ev(e, a=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=a)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC': str(r['result']['exceptionDetails'])[:300]}
    return r['result']['result'].get('value')

ev("_mapaOfrecer('/mapa.html?q=ezeiza','ezeiza')"); time.sleep(1.5)
print("botones y textos:", ev("[...document.querySelectorAll('#panelMapa button')].map(b=>b.textContent)"))
print("click cierra:", ev("(()=>{const bs=[...document.querySelectorAll('#panelMapa button')]; const x=bs[bs.length-1]; x.click(); return !!document.getElementById('panelMapa');})()"))
print("panel tras click:", ev("!!document.getElementById('panelMapa')"))
# drag test
ev("_mapaOfrecer('/mapa.html?q=ezeiza','ezeiza')"); time.sleep(1)
print("pos inicial:", ev("(()=>{const r=document.getElementById('panelMapa').getBoundingClientRect(); return [Math.round(r.left),Math.round(r.top)];})()"))
cmd("Input.dispatchMouseEvent", type="mousePressed", x=60, y=ev("Math.round(document.getElementById('panelMapa').getBoundingClientRect().top)+14"), button="left", clickCount=1)
cmd("Input.dispatchMouseEvent", type="mouseMoved", x=90, y=ev("Math.round(document.getElementById('panelMapa').getBoundingClientRect().top)+70"), button="left")
cmd("Input.dispatchMouseEvent", type="mouseReleased", x=90, y=ev("Math.round(document.getElementById('panelMapa').getBoundingClientRect().top)+70"), button="left", clickCount=1)
time.sleep(0.5)
print("pos tras arrastre:", ev("(()=>{const r=document.getElementById('panelMapa').getBoundingClientRect(); return [Math.round(r.left),Math.round(r.top)];})()"))
print("URL:", ev("location.href"))
ws.close(); proc.terminate()
