
import json, subprocess, time, urllib.request, websocket, threading, base64, zlib, struct
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9430','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tz/prof2','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9430/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9430/json'))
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
    while time.time()-t0<60:
        with lk:
            for e in evs:
                if e.get("id")==n: return e
        time.sleep(0.02)
    return {}
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Emulation.setDeviceMetricsOverride", width=420, height=900, deviceScaleFactor=2, mobile=True)
cmd("Page.navigate", url="http://127.0.0.1:18130/"); time.sleep(4)
def ev(e,aw=False):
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
print("1) sw activo:", ev("!!navigator.serviceWorker.controller"))
ev("_mapaAviso('/mapa.html?q=barajas%20al%20centro%20de%20Madrid&olat=40.495227&olon=-3.573373&dlat=40.416782&dlon=-3.703507','barajas al centro de Madrid')")
time.sleep(1)
print("2) aviso (no se abre solo):", ev("!!document.getElementById('avisoMapaBtn')"), "| panel:", ev("!!document.getElementById('panelMapa')"))
print("3) toco Ver mapa ->", tocar("#avisoMapaBtn button:nth-of-type(1)"))
time.sleep(10)
print("4) panel abierto:", ev("!!document.getElementById('panelMapa')"))
print("   tamano:", ev("(()=>{const p=document.getElementById('panelMapa'); if(!p)return null; const r=p.getBoundingClientRect(); return Math.round(r.width)+'x'+Math.round(r.height)})()"))
print("   cartel:", ev("(()=>{const p=document.getElementById('panelMapa'); if(!p)return 'SIN PANEL'; const d=[...p.children].find(c=>/Cargando|tardando/.test(c.textContent||'')); return d?d.textContent:'(cargo: cartel fuera)'})()"))
print("   URL:", ev("location.href"))
shot=cmd("Page.captureScreenshot", format="png")
open('/tmp/tz/final.png','wb').write(base64.b64decode(shot['result']['data']))
ws.close(); proc.terminate()
