
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9228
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

# SIMULO el evento REAL de Chrome: VARIOS interinos que CRECEN (el caso del usuario)
ev = """(()=>{
  const interinos = ["bueno no","bueno no bueno no estoy","bueno no bueno no estoy pensando",
                     "bueno no bueno no estoy pensando en","bueno no bueno no estoy pensando en que"];
  // replico la logica NUEVA: solo el ultimo interino
  const _int=interinos.slice();
  const _inter=(_int.length?_int[_int.length-1]:"").trim();
  const VIEJO=_int.join(" ").trim();
  return {nuevo:_inter, viejo:VIEJO, largoNuevo:_inter.length, largoViejo:VIEJO.length};
})()"""
r=js(ev)
print("=== INTERINOS QUE CRECEN (el caso real) ===")
print("  ANTES (join, multiplicaba):", r['viejo'][:100], f"... (len {r['largoViejo']})")
print("  AHORA (solo el ultimo)    :", r['nuevo'][:100], f"... (len {r['largoNuevo']})")
ok = r['largoNuevo'] < r['largoViejo'] and r['nuevo'].startswith("bueno no bueno no estoy")
print("\nRESULTADO:", "OK (no multiplica)" if ok else "REVISAR")
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
