
import json, subprocess, time, urllib.request, websocket, threading
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9420','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tz/prof','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9420/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9420/json'))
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
cmd("Page.navigate", url="http://127.0.0.1:18130/"); time.sleep(4)
def ev(e,aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:250]}
    return r['result']['result'].get('value')
print("sw activo?:", ev("!!navigator.serviceWorker.controller"))
print("estado del sw:", ev("navigator.serviceWorker.controller ? navigator.serviceWorker.controller.state : 'sin controller'"))
# abrir el panel con el iframe real
ev("_mapaBoton('/mapa.html?q=barajas&plat=40.495227&plon=-3.573373','barajas')")
time.sleep(12)
print("iframe src:", ev("(document.querySelector('#panelMapa iframe')||{}).src"))
print("cartel:", ev("(()=>{const p=document.getElementById('panelMapa'); if(!p) return null; const d=[...p.children].find(c=>/Cargando|tardando/.test(c.textContent||'')); return d?d.textContent:'(cargo bien)'})()"))
ws.close(); proc.terminate()
