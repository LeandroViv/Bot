
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9233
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
def js(e,aw=False): return cdp("Runtime.evaluate",{"expression":e,"returnByValue":True,"awaitPromise":aw}).get("result",{}).get("value")
cdp("Page.enable"); cdp("Runtime.enable"); cdp("Page.navigate",{"url":URL}); time.sleep(6)
# ESCENARIO REAL ANDROID: la misma frase CRECE y cerrarTurno se dispara VARIAS veces
print("=== cerrarTurno repetido con la frase CRECIENDO (bug Android) ===")
r=js("""(()=>{
  activo=true; pensando=false;
  _ultimoTurnoTexto=""; _ultimoTurnoTs=0;
  const _ch=document.getElementById('chat'); _ch.innerHTML="";
  const textos=[
    "bueno lo que estaba pensando es que las energias renovables son mejores",
    "bueno lo que estaba pensando es que las energias renovables son mejores en cuanto a eficiencia",
    "bueno lo que estaba pensando es que las energias renovables son mejores en cuanto a eficiencia de recursos y por eso yo las emplearia",
  ];
  for(const t of textos){ dichoAcum=t; cerrarTurno(); }
  // cuento burbujas "yo"
  const burbujas=[..._ch.children].filter(c=>c.classList.contains("yo"));
  return {n:burbujas.length, ultima:(burbujas[burbujas.length-1]?burbujas[burbujas.length-1].textContent.slice(0,120):"")};
})()""")
print("  burbujas 'Vos' creadas:", r['n'], "(debe ser 1)")
print("  ultima burbuja:", repr(r['ultima']))
print("\nRESULTADO:", "OK (1 sola burbuja)" if r['n']==1 else f"REVISAR ({r['n']} burbujas)")
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
