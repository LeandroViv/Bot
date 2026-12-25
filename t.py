
import json, subprocess, time, urllib.request, websocket, threading, base64
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9900','--remote-allow-origins=*',
  '--user-data-dir=/tmp/gt/p','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9900/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9900/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=60)
mid=[0]; evs=[]; lk=threading.Lock()
def lec():
    while True:
        try: m=json.loads(ws.recv())
        except Exception: return
        with lk: evs.append(m)
threading.Thread(target=lec, daemon=True).start()
def cmd(m,**p):
    with lk: n=mid[0]=mid[0]+1
    ws.send(json.dumps({"id":n,"method":m,"params":p}))
    t0=time.time()
    while time.time()-t0<50:
        with lk:
            for e in evs:
                if e.get("id")==n: return e
        time.sleep(0.02)
    return {}
def ev(e,aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    d=r.get('result') or {}
    if 'exceptionDetails' in d: return 'EXC:'+str(d['exceptionDetails'])[:150]
    return (d.get('result') or {}).get('value')
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Emulation.setDeviceMetricsOverride", width=420, height=900, deviceScaleFactor=2, mobile=True)
cmd("Page.navigate", url="http://127.0.0.1:12001/mapa.html")
time.sleep(8)
print("=== ESTRUCTURA ===")
print("  #map overflow:", ev("getComputedStyle(document.getElementById('map')).overflow"))
print("  #giroCapa pos:", ev("(()=>{const s=getComputedStyle(document.getElementById('giroCapa'));return s.position+' inset:'+s.inset})()"))
print("  #giroCapa dentro de #map?:", ev("document.getElementById('map').contains(document.getElementById('giroCapa'))"))
print("  body scroll?", ev("document.documentElement.scrollHeight > window.innerHeight"))
print()
print("=== ANTES del giro ===")
print("  mapa rect:", ev("JSON.stringify(document.getElementById('map').getBoundingClientRect())"))
print("  giroCapa rect:", ev("JSON.stringify(document.getElementById('giroCapa').getBoundingClientRect())"))
ev("_girar(45)"); time.sleep(1.5)
print()
print("=== DESPUES de girar 45 ===")
print("  mapa rect:", ev("JSON.stringify(document.getElementById('map').getBoundingClientRect())"))
print("  giroCapa rect:", ev("JSON.stringify(document.getElementById('giroCapa').getBoundingClientRect())"))
print("  transform:", ev("document.getElementById('giroCapa').style.transform"))
print("  el body se movio?:", ev("document.documentElement.scrollTop + ',' + document.body.scrollTop"))
ws.close(); proc.terminate()
