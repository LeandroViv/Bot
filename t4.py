
import json, subprocess, time, urllib.request, websocket, threading, base64
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9903','--remote-allow-origins=*',
  '--user-data-dir=/tmp/gt/p4','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9903/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9903/json'))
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
print("=== 1) BOTON DE TRANSPORTE ===")
print("  existe:", ev("!!document.getElementById('busBtn')"))
ev("_yo={lat:-34.6037,lon:-58.3816,nombre:'Congreso'}")
ev("(async()=>{await verTransporte(); return 1})()", aw=True)
time.sleep(3)
print("  panel:", str(ev("document.getElementById('info').textContent"))[:150])
print("  marcadores de parada:", ev("document.querySelectorAll('path.leaflet-interactive').length"))
print()
print("=== 2) GIRO: el mapa NO se sale del marco ===")
print("  body scroll antes:", ev("document.documentElement.scrollHeight"), "vs", ev("window.innerHeight"))
ev("_girar(45)"); time.sleep(1.5)
print("  transform:", ev("document.getElementById('giroCapa').style.transform"))
print("  #map overflow:", ev("getComputedStyle(document.getElementById('map')).overflow"))
print("  #map contain:", ev("getComputedStyle(document.getElementById('map')).contain"))
print("  body scroll despues:", ev("document.documentElement.scrollHeight"), "vs", ev("window.innerHeight"))
print("  body scrolleable?:", ev("document.documentElement.scrollHeight > window.innerHeight"))
print()
print("=== 3) REDIMENSIONAR en minimizado ===")
ev("_navMin=true; _navPintarPanel()"); time.sleep(0.5)
print("  escala antes:", ev("_panelEsc"))
print("  transform antes:", ev("document.getElementById('info').style.transform || '(sin escala)'"))
ev("document.getElementById('navMas').click()"); time.sleep(0.5)
ev("document.getElementById('navMas').click()"); time.sleep(0.5)
print("  escala despues A+ x2:", ev("_panelEsc"))
print("  transform ahora:", ev("document.getElementById('info').style.transform"))
print("  ancho cambió?:", ev("Math.round(document.getElementById('info').getBoundingClientRect().width)"))
ws.close(); proc.terminate()
