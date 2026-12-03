
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9226
p=subprocess.Popen([CHROME,"--headless=new",f"--remote-debugging-port={PORT}","--no-sandbox","--disable-gpu","--disable-dev-shm-usage","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
time.sleep(4)
tabs=json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json").read())
wsurl=[t for t in tabs if t.get("type")=="page"][0]["webSocketDebuggerUrl"]
wsx=ws.connect(wsurl,max_size=None,legacy=True)
_id=[0]
def cdp(m,pr=None):
    _id[0]+=1; mid=_id[0]; wsx.send(json.dumps({"id":mid,"method":m,"params":pr or {}}))
    while True:
        x=json.loads(wsx.recv())
        if x.get("id")==mid: return x.get("result",{})
def js(e): return cdp("Runtime.evaluate",{"expression":e,"returnByValue":True}).get("result",{}).get("value")
cdp("Page.enable"); cdp("Runtime.enable"); cdp("Page.navigate",{"url":URL}); time.sleep(6)
F="la energía hidráulica en el sentido de que bueno te brinda más"
casos=[
 [[F,F,F,F,F], F],                                   # la MISMA frase 5 veces (el caso real)
 [[F,"mejor que la eólica",F,F], F+" mejor que la eólica"],  # con algo en el medio
 [["hola che","hola che","como andas"],"hola che como andas"],
 [[F,F],F],
];
ok=True
for fin,esp in casos:
    r=js(f"_unirFinales({json.dumps(fin)})")
    bien=(r==esp); ok=ok and bien
    print(f"{'OK  ' if bien else 'FALLA'} {len(fin)} finales -> {r[:90]!r}")
    if not bien: print(f"      esperado {esp[:90]!r}")
print("\nTODOS OK:", ok)
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
