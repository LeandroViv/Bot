
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9234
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
casos=[
 [["bueno lo que yo te queria comentar es que las salsas son la boloñesa la fileto",
   "bueno lo que yo te queria comentar es que las salsas son la boloñesa la filetto la salsa"],
  "bueno lo que yo te queria comentar es que las salsas son la boloñesa la filetto la salsa"],
 [["hola che como andas","hola che como andas bien"],"hola che como andas bien"],
 [["quiero pedir una pizza","quiero pedir una pizza con muzza"],"quiero pedir una pizza con muzza"],
];
ok=True
for fin,esp in casos:
    r=js(f"_unirFinales({json.dumps(fin)})")
    bien=(r==esp); ok=ok and bien
    print(f"{'OK  ' if bien else 'FALLA'} -> ...{r[-60:]!r}")
    if not bien: print(f"      esp ...{esp[-60:]!r}")
print("\nTODOS OK:", ok)
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
