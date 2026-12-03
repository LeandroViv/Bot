
import json, subprocess, time, urllib.request, websocket, threading
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9410','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tb/prof','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9410/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9410/json'))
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
    while time.time()-t0<40:
        with lk:
            for e in evs:
                if e.get("id")==n: return e
        time.sleep(0.02)
    return {}
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Emulation.setDeviceMetricsOverride", width=420, height=900, deviceScaleFactor=2, mobile=True)
cmd("Page.navigate", url="http://127.0.0.1:18120/"); time.sleep(3)
def ev(e,aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:220]}
    return r['result']['result'].get('value')
def tocar(sel):
    b=ev("(()=>{const e=document.querySelector(%r); if(!e) return null; const r=e.getBoundingClientRect(); return [Math.round(r.left+r.width/2),Math.round(r.top+r.height/2)];})()" % sel)
    if not isinstance(b,list): return None
    x,y=b
    cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
    cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
    return b
# simular que el servidor tiene un mapa pendiente
ev("window._mapaPend=null; _mapaAviso('https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html?q=barajas&plat=40.495227&plon=-3.573373','barajas')")
time.sleep(1)
print("1) aviso aparece:", ev("!!document.getElementById('avisoMapaBtn')"))
print("   NO se abrio el panel solo:", ev("!document.getElementById('panelMapa')"))
print("   texto:", ev("(document.getElementById('avisoMapaBtn')||{}).textContent"))
print("2) toco 'Ver mapa' ->", tocar("#avisoMapaBtn button:nth-of-type(1)"))
time.sleep(5)
print("   panel abierto:", ev("!!document.getElementById('panelMapa')"))
print("   aviso se fue:", ev("!document.getElementById('avisoMapaBtn')"))
print("   URL no cambio:", ev("location.href"))
print("   aviso de carga:", ev("(()=>{const p=document.getElementById('panelMapa'); if(!p) return null; const d=[...p.children].find(c=>c.textContent&&c.textContent.includes('Cargando')); return d?d.textContent:'(ya cargo)'})()"))
ws.close(); proc.terminate()
