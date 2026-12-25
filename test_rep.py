
"""Test del algoritmo de union con el caso REAL que se replico."""
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9224
p=subprocess.Popen([CHROME,"--headless=new",f"--remote-debugging-port={PORT}","--no-sandbox",
   "--disable-gpu","--disable-dev-shm-usage","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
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
def js(e,aw=False):
    return cdp("Runtime.evaluate",{"expression":e,"returnByValue":True,"awaitPromise":aw}).get("result",{}).get("value")
cdp("Page.enable"); cdp("Runtime.enable"); cdp("Page.navigate",{"url":URL}); time.sleep(6)

casos = [
 # [finales que emite Chrome, esperado]
 [["no esta", "esta bien", "esta bien gracias"], "no esta bien gracias"],
 [["no", "esta bien", "gracias"], "no esta bien gracias"],
 [["hola che"], "hola che"],
 [["bueno"], "bueno"],
 [["no esta esta bien"], "no esta esta bien"],
 [["te quiero", "decir algo"], "te quiero decir algo"],
 [["che"], "che"],
];
print("=== _unirFinales con los finales REALES de Chrome ===")
ok=True
for fin, esperado in casos:
    r = js(f"_unirFinales({json.dumps(fin)})")
    bien = (r==esperado); ok = ok and bien
    print(f"{'OK  ' if bien else 'FALLA'} {fin} -> {r!r}" + ("" if bien else f"  (esperado {esperado!r})"))
print("\nTODOS OK:", ok)
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
