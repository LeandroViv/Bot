
import json, subprocess, time, urllib.request, websocket
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--remote-debugging-port=9335','--remote-allow-origins=*','--user-data-dir=/tmp/tm/prof3','about:blank'],
  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9335/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9335/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=30)
mid=[0]
def cmd(m, **p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":m,"params":p}))
    while True:
        r=json.loads(ws.recv())
        if r.get("id")==mid[0]: return r
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Page.navigate", url="http://127.0.0.1:18099/"); time.sleep(3)
def ev(e):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:200]}
    return r['result']['result'].get('value')
U="https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html?q=Aeropuerto%20Internacional%20Ministro%20Pistarini&plat=-34.816814&plon=-58.547423"
print("abro el panel con la URL real de la voz")
ev("_mapaOfrecer(%r, 'Aeropuerto Internacional Ministro Pistarini')" % U)
time.sleep(4)
print("URL de la PWA (no debe cambiar):", ev("location.href"))
print("panel montado:", ev("!!document.getElementById('panelMapa')"))
print("iframe src:", ev("(document.querySelector('#panelMapa iframe')||{}).src"))
print("iframe cross-origin?:", ev("(()=>{try{document.querySelector('#panelMapa iframe').contentDocument;return false}catch(e){return true}})()"))
ws.close(); proc.terminate()
