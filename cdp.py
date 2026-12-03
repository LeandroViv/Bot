
import json, subprocess, time, urllib.request, websocket, os, signal, sys

CH='/usr/bin/chromium'
proc=subprocess.Popen([CH,'--headless=new','--no-sandbox','--disable-gpu',
  '--remote-debugging-port=9333','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tm/prof','about:blank'],
  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try:
        v=json.load(urllib.request.urlopen('http://127.0.0.1:9333/json/version'))
        break
    except Exception: time.sleep(0.5)
else:
    print("no arranco chromium"); sys.exit(1)

tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9333/json'))
wsurl=[t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl']
ws=websocket.create_connection(wsurl, timeout=30)
mid=[0]
def cmd(method, **params):
    mid[0]+=1
    ws.send(json.dumps({"id":mid[0],"method":method,"params":params}))
    while True:
        m=json.loads(ws.recv())
        if m.get("id")==mid[0]:
            return m

cmd("Page.enable"); cmd("Runtime.enable")
cmd("Page.navigate", url="http://127.0.0.1:18099/")
time.sleep(3)

def ev(expr, awaitp=False):
    r=cmd("Runtime.evaluate", expression=expr, returnByValue=True,
          awaitPromise=awaitp)
    if 'exceptionDetails' in r.get('result',{}):
        return {'__exc': str(r['result']['exceptionDetails'])[:400]}
    return r['result']['result'].get('value')

print("URL inicial:", ev("location.href"))
print("window.open usado?:", ev("String(window.open).count if 0 else 0"))
# 1) el timer path: _mapaOfrecer sin gesto
ev("_mapaOfrecer('/mapa.html?q=aeropuerto+de+ezeiza&plat=-34.82&plon=-58.53','aeropuerto de ezeiza')")
time.sleep(2)
print("URL despues:", ev("location.href"))
print("panel existe:", ev("!!document.getElementById('panelMapa')"))
print("iframe src:", ev("(document.querySelector('#panelMapa iframe')||{}).src"))
print("boton PiP:", ev("!!document.querySelector('#panelMapa button[title=\"Imagen en imagen\"]')"))
print("botones:", ev("document.querySelectorAll('#panelMapa button').length"))
# 2) probar que el boton PiP no rompe ni rehace el panel
ev("document.querySelector('#panelMapa button[title=\"Imagen en imagen\"]').click()")
time.sleep(2)
print("URL tras PiP:", ev("location.href"))
print("panel tras PiP:", ev("!!document.getElementById('panelMapa')"))
# 3) cerrar
ev("document.querySelector('#panelMapa button:last-of-type').click()")
time.sleep(1)
print("panel cerrado:", ev("!!document.getElementById('panelMapa')"))
ws.close(); proc.terminate()
