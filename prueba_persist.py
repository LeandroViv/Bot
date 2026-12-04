
import json, subprocess, time, urllib.request, socket, base64, os, struct
proc = subprocess.Popen(
    ["chromium","--headless=new","--no-sandbox","--disable-gpu",
     "--remote-debugging-port=9334","--remote-allow-origins=*",
     "--window-size=420,900",
     "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(6)
t=[x for x in json.load(urllib.request.urlopen("http://127.0.0.1:9334/json")) if x["type"]=="page"][0]
ws=socket.create_connection(("127.0.0.1",9334))
key=base64.b64encode(os.urandom(16)).decode()
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9334\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
         % (t["webSocketDebuggerUrl"].split("9334")[1], key)).encode())
ws.recv(4096)
_id=[0]
def cmd(m,p=None):
    _id[0]+=1
    b=json.dumps({"id":_id[0],"method":m,"params":p or {}}).encode()
    hdr=bytearray([0x81]); n=len(b)
    if n<126: hdr.append(0x80|n)
    else: hdr+=bytes([0x80|126])+struct.pack(">H",n)
    mk=os.urandom(4); hdr+=mk
    ws.send(bytes(hdr)+bytes(bytearray(c^mk[i%4] for i,c in enumerate(b))))
    while True:
        h=ws.recv(2); ln=h[1]&0x7f
        if ln==126: ln=struct.unpack(">H",ws.recv(2))[0]
        elif ln==127: ln=struct.unpack(">Q",ws.recv(8))[0]
        d=b""
        while len(d)<ln: d+=ws.recv(ln-len(d))
        r=json.loads(d)
        if r.get("id")==_id[0]: return r
cmd("Runtime.enable"); time.sleep(1)

def ev(js):
    r=cmd("Runtime.evaluate",{"expression":js,"awaitPromise":True,"returnByValue":True})
    return r["result"]["result"].get("value")

# 1) Abrir transporte y arrastrar arriba a la izquierda.
print("1)", ev("""(async()=>{_yo={lat:-34.6037,lon:-58.3816,nombre:'O'};
document.getElementById('q').value='Aeroparque';
await verTransporte('Aeroparque');
const a=document.getElementById('asaFlotante'),r=a.getBoundingClientRect();
const mk=(t,x,y)=>new PointerEvent(t,{clientX:x,clientY:y,bubbles:true,cancelable:true,pointerId:1,isPrimary:true});
a.dispatchEvent(mk('pointerdown',r.left+30,r.top+8));
a.dispatchEvent(mk('pointermove',60,80));
a.dispatchEvent(mk('pointerup',60,80));
await new Promise(z=>setTimeout(z,200));
const e=document.getElementById('info'),rr=e.getBoundingClientRect();
return 'top='+Math.round(rr.top)+' guardado='+localStorage.getItem('vera_panel_nav');})()"""))

# 2) Recargar y ver si respeta la posicion.
ev("location.reload()"); time.sleep(6)
print("2) tras recargar:", ev("""(()=>{const e=document.getElementById('info');
const r=e.getBoundingClientRect();
return 'top='+Math.round(r.top)+' (guardado '+localStorage.getItem('vera_panel_nav')+')';})()"""))

# 3) Que el panel de NAVEGACION siga con su tope (no quede sin max-height).
print("3) nav:", ev("""(async()=>{_yo={lat:-34.6037,lon:-58.3816,nombre:'O'};
await navegar('Aeroparque');
const e=document.getElementById('info');
return 'altoPropio='+(e.dataset.altoPropio||'ninguno')+' maxHeight='+(e.style.maxHeight||'libre')+' pasos='+_navPasos.length;})()"""))
proc.terminate()
