
import json, subprocess, time, urllib.request, websocket
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9400','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tc/prof','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9400/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9400/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=60)
mid=[0]; reqs={}; fallos=[]
def cmd(m,**p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":m,"params":p}))
    while True:
        r=json.loads(ws.recv())
        me=r.get("method")
        if me=="Network.requestWillBeSent":
            reqs[r["params"]["requestId"]]={"url":r["params"]["request"]["url"],"t":time.time(),"done":None}
        elif me=="Network.loadingFinished":
            if r["params"]["requestId"] in reqs: reqs[r["params"]["requestId"]]["done"]=time.time()
        elif me=="Network.loadingFailed":
            fallos.append((r["params"].get("errorText"), reqs.get(r["params"]["requestId"],{}).get("url","?")))
        if r.get("id")==mid[0]: return r
cmd("Page.enable"); cmd("Runtime.enable"); cmd("Network.enable")
U=("https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"
   "?q=Aeropuerto%20Internacional%20Ministro%20Pistarini&plat=-34.816814&plon=-58.547423")
cmd("Page.navigate", url=U)
time.sleep(20)
def ev(e):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:300]}
    return r['result']['result'].get('value')
print("=== estado de la pagina ===")
print("  titulo:", ev("document.title"))
print("  L (Leaflet) cargado?:", ev("typeof L"))
print("  tiles en el DOM:", ev("document.querySelectorAll('img.leaflet-tile').length"))
print("  tiles CARGADOS:", ev("[...document.querySelectorAll('img.leaflet-tile')].filter(i=>i.complete&&i.naturalWidth>0).length"))
print("  marcadores:", ev("document.querySelectorAll('.leaflet-marker-icon,.leaflet-interactive').length"))
print("  #info texto:", str(ev("(document.getElementById('info')||{}).textContent"))[:120])
print("  #info visible:", ev("(document.getElementById('info')||{}).style.display"))
print()
print("=== pedidos que NO terminaron ===")
pend=[v for v in reqs.values() if v["done"] is None]
print("  pendientes:", len(pend))
for v in pend[:10]: print("   ", v["url"][:110])
print()
print("=== fallos ===")
for e,u in fallos[:10]: print("   ", e, "|", u[:100])
print()
lent=sorted([v for v in reqs.values() if v["done"]], key=lambda v: -(v["done"]-v["t"]))[:6]
print("=== los 6 mas lentos ===")
for v in lent: print("   %.2fs  %s" % (v["done"]-v["t"], v["url"][:100]))
ws.close(); proc.terminate()
