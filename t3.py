
import json, subprocess, time, urllib.request, websocket, threading
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9902','--remote-allow-origins=*',
  '--user-data-dir=/tmp/gt/p3','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9902/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9902/json'))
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
    if 'exceptionDetails' in d: return 'EXC:'+str(d['exceptionDetails'])[:300]
    return (d.get('result') or {}).get('value')
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Emulation.setDeviceMetricsOverride", width=420, height=900, deviceScaleFactor=2, mobile=True)
cmd("Browser.grantPermissions", permissions=["geolocation"], origin="http://127.0.0.1:12001")
cmd("Emulation.setGeolocationOverride", latitude=40.416775, longitude=-3.703790, accuracy=10)
cmd("Page.navigate", url="http://127.0.0.1:12001/mapa.html?q=Barajas&olat=40.416775&olon=-3.703790&dlat=40.495227&dlon=-3.573373")
time.sleep(14)
print("=== BOTONES DEL PANEL ===")
print("  minimizado?", ev("_navMin"))
print("  botones:", ev("[...document.querySelectorAll('#info button')].map(b=>b.id)"))
print("  alto:", ev("Math.round(document.getElementById('info').getBoundingClientRect().height)"))
print()
print("=== toco A+ ===")
r = ev("(()=>{try{document.getElementById('navMas').click();return 'ok esc='+_panelEsc}catch(e){return 'ERROR: '+e.message}})()")
print("  ", r)
time.sleep(0.5)
print("  alto ahora:", ev("Math.round(document.getElementById('info').getBoundingClientRect().height)"))
print("  fontSize:", ev("document.getElementById('info').style.fontSize"))
print()
print("=== toco A+ otra vez y A- ===")
print("  ", ev("(()=>{try{document.getElementById('navMas').click();document.getElementById('navMenos').click();return 'ok esc='+_panelEsc}catch(e){return 'ERROR: '+e.message}})()"))
print()
print("=== EXPANDIR (▲) ===")
print("  ", ev("(()=>{try{document.getElementById('navAbrir').click();return 'ok min='+_navMin}catch(e){return 'ERROR: '+e.message}})()"))
time.sleep(0.5)
print("  botones expandido:", ev("[...document.querySelectorAll('#info button')].map(b=>b.id)"))
print("  alto expandido:", ev("Math.round(document.getElementById('info').getBoundingClientRect().height)"))
print()
print("=== A+ en EXPANDIDO ===")
print("  ", ev("(()=>{try{document.getElementById('navMas').click();return 'ok esc='+_panelEsc}catch(e){return 'ERROR: '+e.message}})()"))
ws.close(); proc.terminate()
