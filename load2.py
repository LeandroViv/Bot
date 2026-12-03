
import json, subprocess, time, urllib.request, websocket, threading
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9401','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tc/prof2','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9401/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9401/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=60)
mid=[0]; eventos=[]; lock=threading.Lock()
# lector en segundo plano: drena TODOS los eventos (si no, los tiempos mienten)
def lector():
    while True:
        try: m=json.loads(ws.recv())
        except Exception: return
        with lock: eventos.append(m)
threading.Thread(target=lector, daemon=True).start()
def cmd(m,**p):
    with lock: n=mid[0]=mid[0]+1
    ws.send(json.dumps({"id":n,"method":m,"params":p}))
    t0=time.time()
    while time.time()-t0<60:
        with lock:
            for e in eventos:
                if e.get("id")==n: return e
        time.sleep(0.02)
    return {}
cmd("Page.enable"); cmd("Runtime.enable"); cmd("Network.enable")
t0=time.time()
U=("https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"
   "?q=Aeropuerto%20Internacional%20Ministro%20Pistarini&plat=-34.816814&plon=-58.547423")
cmd("Page.navigate", url=U)
# esperar load
cargado=None
while time.time()-t0<45:
    with lock:
        for e in eventos:
            if e.get("method")=="Page.loadEventFired": cargado=time.time()-t0; break
    if cargado: break
    time.sleep(0.05)
print("Page.load en: %.2fs" % (cargado if cargado else -1))
def ev(e):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:200]}
    return r['result']['result'].get('value')
for seg in (1,3,8,15):
    time.sleep(max(0, seg-(time.time()-t0)))
    print("  t=%2ds  info=%r  tiles=%s/%s" % (seg,
        str(ev("(document.getElementById('info')||{}).textContent"))[:60],
        ev("[...document.querySelectorAll('img.leaflet-tile')].filter(i=>i.complete&&i.naturalWidth>0).length"),
        ev("document.querySelectorAll('img.leaflet-tile').length")))
# tiempos reales de cada pedido
with lock: ev_list=list(eventos)
req={}
for e in ev_list:
    p=e.get("params") or {}
    if e.get("method")=="Network.requestWillBeSent":
        req[p["requestId"]]={"u":p["request"]["url"],"t":p.get("timestamp")}
    elif e.get("method")=="Network.loadingFinished" and p["requestId"] in req:
        req[p["requestId"]]["f"]=p.get("timestamp")
print("\npedidos sin terminar:", sum(1 for v in req.values() if "f" not in v))
print("los mas lentos:")
for v in sorted([x for x in req.values() if "f" in x], key=lambda x:-(x["f"]-x["t"]))[:5]:
    print("   %.2fs  %s" % (v["f"]-v["t"], v["u"][:95]))
ws.close(); proc.terminate()
