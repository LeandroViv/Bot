
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9225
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
def js(e):
    return cdp("Runtime.evaluate",{"expression":e,"returnByValue":True}).get("result",{}).get("value")
cdp("Page.enable"); cdp("Runtime.enable"); cdp("Page.navigate",{"url":URL}); time.sleep(6)
print("=== 1) _conInterino (REPLICA) ===")
casos=[["no esta","esta bien","no esta bien"],["no esta","esta bien gracias","no esta bien gracias"],
 ["hola che","como andas","hola che como andas"],["","hola","hola"],["bueno","","bueno"],
 ["te quiero","te quiero decir algo","te quiero decir algo"]]
ok=True
for fin,inter,esp in casos:
    r=js(f"_conInterino({json.dumps(fin)}, {json.dumps(inter)})")
    bien=(r==esp); ok=ok and bien
    print(f"{'OK  ' if bien else 'FALLA'} {fin!r}+{inter!r} -> {r!r}"+("" if bien else f" (esp {esp!r})"))
print("\n=== 2) BARGE-IN con TIME-GATING ===")
js("hablando=true; pensando=false; _interrumpido=false; _dichoReciente=''; _dichoMarca=0; _anotarDicho('Dale con eso me alcanza dejame ver ahora'); 'ok'")
js("_vozFin=(vozCtx?vozCtx.currentTime:0)+5; 'ok'")
f="(()=>{{const _todo={t};const _w=_normTxt(_todo).split(' ').filter(Boolean);const _ep=_vozSonando();const _mp=_ep?5:4;const _pe=_pEco(_todo);return {{sonando:_ep,pal:_w.length,min:_mp,pEco:+_pe.toFixed(2),interrumpiria:(_w.length>=_mp&&_pe<0.45)}}}})()"
eco=js(f.format(t=json.dumps("con eso me alcanza dejame")))
usr=js(f.format(t=json.dumps("che para un segundo que te quiero decir algo")))
print("  eco mientras suena  :", eco)
print("  usuario mientras suena:", usr)
print("\nRESULTADO:", "OK" if (ok and not eco.get("interrumpiria") and usr.get("interrumpiria")) else "REVISAR")
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
