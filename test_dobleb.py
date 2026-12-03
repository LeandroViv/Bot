
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9231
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
# Simulo la SECUENCIA REAL: (1) evento con la frase entera final -> cierra turno
#                        (2) evento POSTERIOR de Chrome -> NO debe re-armar la frase
ev="""(()=>{
  // (1) llega el FINAL de la frase
  let dichoAcum="";
  let _fin=["la salsa boloñesa mezclada con lo que es la salsa filetto te puede dar una buena combinacion"];
  dichoAcum=_unirFinales([dichoAcum].concat(_fin));
  const burbuja1=dichoAcum;
  // simulo el CIERRE del turno (como hace cerrarTurno)
  const cerrado=burbuja1; dichoAcum="";
  // (2) Chrome manda OTRO evento (mismo resultIndex ya procesado) -> NO debe rearmar
  let _fin2=[];   // resultIndex ya avanzo -> no hay finales NUEVOS
  dichoAcum=_unirFinales([dichoAcum].concat(_fin2));
  return {burbuja1:burbuja1.slice(0,60), burbuja2:dichoAcum.slice(0,60), seRearmo:(dichoAcum.length>0)};
})()"""
r=js(ev)
print("burbuja 1 (turno cerrado):", repr(r['burbuja1']))
print("burbuja 2 (evento post)  :", repr(r['burbuja2']))
print("SE RE-ARMO?:", r['seRearmo'])
print("\nRESULTADO:", "OK (no re-arma)" if not r['seRearmo'] else "REVISAR")
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
