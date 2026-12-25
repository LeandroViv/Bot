
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9229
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
# caso REALISTA: interinos que crecen limpio + un final ya consolidado
ev = """(()=>{
  const _fin=["bueno no estoy"];
  const interinos=["bueno no estoy pensando","bueno no estoy pensando en","bueno no estoy pensando en que"];
  const _int=interinos.slice();
  const _oigo=_fin.join(" ").trim();
  const _inter=(_int.length?_int[_int.length-1]:"").trim();
  const _todo=(_oigo+" "+_inter).trim();
  const display=_conInterino(_oigo,_inter);
  return {todo:_todo, display:display};
})()"""
r=js(ev)
print("final ya consolidado: ['bueno no estoy']")
print("interinos crecen    : pensando / pensando en / pensando en que")
print("  _todo (para eco)  :", repr(r['todo']))
print("  display (pantalla):", repr(r['display']))
ok = r['display']=="bueno no estoy pensando en que" and "bueno no estoy bueno no estoy" not in r['todo']
print("\nRESULTADO:", "OK (limpio, sin replica)" if ok else "REVISAR")
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
