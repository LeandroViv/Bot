
"""Test de DUPLICACION de texto: simulo los eventos REALES de Chrome."""
import json, subprocess, time, urllib.request, signal, sys
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9223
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
cdp("Page.enable"); cdp("Runtime.enable")
cdp("Page.navigate",{"url":URL}); time.sleep(6)

# Simulo la funcion _unirFinales + la linea de vivo() con los eventos tipicos de Chrome.
casos = [
 # [finales, interino, esperado_visible]
 [["hola che"], "como andas", "hola che como andas"],                       # normal
 [["hola che"], "hola che como andas", "hola che como andas"],              # Chrome RE-EMITE
 [["hola"], "hola che como", "hola che como"],                              # crecimiento
 [["estan"], "estan dando mal", "estan dando mal"],                         # crecimiento
 [["bueno", "te queria"], "contar algo", "bueno te queria contar algo"],    # dos finales
 [["hola che"], "", "hola che"],                                            # sin interino
];
print("=== _unirFinales + vivo (lo que se MUESTRA) ===")
todo_ok=True
for fin, inter, esperado in casos:
    finjs=json.dumps(fin); 
    visible = js(f"""(()=>{{
      const _fin={finjs}, _inter={json.dumps(inter)};
      const d = _unirFinales(_fin);
      return (d+" "+_inter).trim();
    }})()""")
    ok = (visible==esperado); todo_ok = todo_ok and ok
    print(f"{'OK  ' if ok else 'FALLA'} visible={visible!r}")
    if not ok: print(f"        esperado={esperado!r}")
print("\nTODOS OK:", todo_ok)
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
