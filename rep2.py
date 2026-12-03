
import json, subprocess, time, urllib.request, websocket
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9351','--remote-allow-origins=*',
  '--user-data-dir=/tmp/tp/prof2','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9351/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9351/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=40)
mid=[0]
def cmd(m,**p):
    mid[0]+=1; ws.send(json.dumps({"id":mid[0],"method":m,"params":p}))
    while True:
        r=json.loads(ws.recv())
        if r.get("id")==mid[0]: return r
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Page.navigate", url="http://127.0.0.1:18110/"); time.sleep(3)
def ev(e, aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    if 'exceptionDetails' in r.get('result',{}): return {'EXC':str(r['result']['exceptionDetails'])[:400]}
    return r['result']['result'].get('value')
U="https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html?q=barajas&plat=40.495227&plon=-3.573373"
ev("_mapaOfrecer(%r,'barajas')" % U); time.sleep(2)
# llamar _mapaPiP a mano (sin gesto) y ver que pasa en cada via
print("docPiP ->", ev("(async()=>{try{const w=await window.documentPictureInPicture.requestWindow({width:400,height:600});return 'OK window='+!!w}catch(e){return 'FALLA: '+e.name+' '+e.message}})()", aw=True))
print("videoPiP ->", ev("(async()=>{try{const cv=document.createElement('canvas');cv.width=10;cv.height=10;cv.getContext('2d').fillRect(0,0,5,5);const v=document.createElement('video');v.muted=true;v.playsInline=true;v.autoplay=true;v.style.cssText='position:fixed;left:-9999px;width:2px;height:2px';document.body.appendChild(v);const s=cv.captureStream(1);v.srcObject=s;await v.play().catch(()=>{});await v.requestPictureInPicture();return 'OK pip='+!!document.pictureInPictureElement}catch(e){return 'FALLA: '+e.name+' '+e.message}})()", aw=True))
ws.close(); proc.terminate()
