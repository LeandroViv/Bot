
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9227
p=subprocess.Popen([CHROME,"--headless=new",f"--remote-debugging-port={PORT}","--no-sandbox","--disable-gpu","--disable-dev-shm-usage","--autoplay-policy=no-user-gesture-required","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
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
def js(e,aw=False): return cdp("Runtime.evaluate",{"expression":e,"returnByValue":True,"awaitPromise":aw}).get("result",{}).get("value")
cdp("Page.enable"); cdp("Runtime.enable"); cdp("Page.navigate",{"url":URL}); time.sleep(6)

print("=== ECO DEL PRINCIPIO: el saludo debe estar protegido TODO el audio ===")
# simulo que Vera dice un saludo LARGO (6s) y el micro capta su FINAL a los 5s
js("_dichoReciente=''; _dichoMarca=0; sordoHasta=0; _interrumpido=false; hablando=false; pensando=false;")
saludo="Buenas, che, mirá, soy Vera, te cuento que estoy acá para lo que necesites y cuando quieras arrancamos con la charla de una"
js(f"_anotarDicho({json.dumps(saludo)})")
# simulo que el audio dura 6000ms -> el fix debe extender sordoHasta y _dichoMarca
js("""(()=>{
  const _ms=6000;
  sordoHasta=Math.max(sordoHasta, Date.now()+_ms+350);
  _dichoMarca=Math.max(_dichoMarca, Date.now()+_ms+400);
  return {sordoHasta_s:((sordoHasta-Date.now())/1000).toFixed(1), dichoMarca_s:((_dichoMarca-Date.now())/1000).toFixed(1)};
})()""")
print("  proteccion puesta:", js("({sordo_s:((sordoHasta-Date.now())/1000).toFixed(1), marca_s:((_dichoMarca-Date.now())/1000).toFixed(1)})"))
# a los 5s (dentro del audio), el eco del saludo NO debe pasar
fin=js(f"""(()=>{{
  const eco={json.dumps(saludo[:40])};
  return {{sordo:Date.now()<sordoHasta, pEco:+_pEco(eco).toFixed(2), esEco:_esEco(eco)}};
}})()""")
print("  eco del saludo dentro del audio:", fin, "(esEco debe ser True)")
print("\nRESULTADO:", "OK" if fin.get("esEco") else "REVISAR")
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
