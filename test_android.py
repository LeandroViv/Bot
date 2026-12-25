
import json, subprocess, time, urllib.request, signal
import websockets.sync.client as ws
CHROME="/usr/lib/chromium/chromium"; URL="https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/"; PORT=9232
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
cdp("Page.enable"); cdp("Runtime.enable")
# INYECTO SR falso ANTES de cargar
setup="""
window.__falso={rec:null,ev:[]};
class SRF{
 constructor(){window.__falso.rec=this;this.onstart=this.onresult=this.onend=this.onerror=null;}
 start(){if(this.onstart)this.onstart();}
 stop(){if(this.onend)this.onend();}
 abort(){if(this.onend)this.onend();}
 emit(res){ if(this.onresult) this.onresult(res); }
}
window.webkitSpeechRecognition=SRF; window.SpeechRecognition=SRF;
"""
cdp("Page.addScriptToEvaluateOnNewDocument",{"source":setup})
cdp("Page.navigate",{"url":URL}); time.sleep(7)
js("arrancarMicro(); 'ok'"); time.sleep(1)
print("SR listo:", js("!!window.__falso.rec"))
# SIMULO el patron de ANDROID: eventos con finales que CRECEN (cada uno mas largo)
def emit(finales, interino=""):
    return js(f"""(()=>{{
      const res=[];
      {''.join(f"res.push({{0:{{transcript:{json.dumps(f)}}},isFinal:true}});" for f in finales)}
      {f"res.push({{0:{{transcript:{json.dumps(interino)}}},isFinal:false}});" if interino else ""}
      window.__falso.rec.emit({{results:res, resultIndex:0}});
      return document.getElementById('chat').children.length;
    }})()""")
n1=emit(["bueno lo que estaba pensando es que las renovables son mejores"])
time.sleep(0.2)
n2=emit(["bueno lo que estaba pensando es que las renovables son mejores","y por eso yo las emplearia"])
time.sleep(0.2)
n3=emit(["bueno lo que estaba pensando es que las renovables son mejores","y por eso yo las emplearia","en lugar de lo que es la"])
time.sleep(0.3)
print("=== burbujas en el chat tras 3 eventos que CRECEN ===")
print("burbujas:", js("document.getElementById('chat').children.length"))
print("dichoAcum:", repr(js("dichoAcum")[:120]))
print("burbuja viva:", repr(js("(vivoTxt?vivoTxt.textContent:'(sin viva)')")[:120]))
wsx.close(); p.send_signal(signal.SIGTERM); p.kill()
