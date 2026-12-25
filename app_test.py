
import json, subprocess, time, urllib.request, socket, base64, os, struct
proc = subprocess.Popen(["chromium","--headless=new","--no-sandbox","--disable-gpu",
    "--remote-debugging-port=9350","--remote-allow-origins=*","--window-size=430,900",
    "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/musica.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(8)
t=[x for x in json.load(urllib.request.urlopen("http://127.0.0.1:9350/json")) if x["type"]=="page"][0]
ws=socket.create_connection(("127.0.0.1",9350))
key=base64.b64encode(os.urandom(16)).decode()
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9350\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
         % (t["webSocketDebuggerUrl"].split("9350")[1], key)).encode())
ws.recv(4096)
_id=[0]
def cmd(m,p=None,to=60):
    _id[0]+=1
    b=json.dumps({"id":_id[0],"method":m,"params":p or {}}).encode()
    hdr=bytearray([0x81]); n=len(b)
    if n<126: hdr.append(0x80|n)
    else: hdr+=bytes([0x80|126])+struct.pack(">H",n)
    mk=os.urandom(4); hdr+=mk
    ws.send(bytes(hdr)+bytes(bytearray(c^mk[i%4] for i,c in enumerate(b))))
    ws.settimeout(to)
    while True:
        h=ws.recv(2); ln=h[1]&0x7f
        if ln==126: ln=struct.unpack(">H",ws.recv(2))[0]
        elif ln==127: ln=struct.unpack(">Q",ws.recv(8))[0]
        d=b""
        while len(d)<ln: d+=ws.recv(ln-len(d))
        r=json.loads(d)
        if r.get("id")==_id[0]: return r
cmd("Runtime.enable"); cmd("Network.enable"); time.sleep(2)
def ev(js,to=60):
    r=cmd("Runtime.evaluate",{"expression":js,"awaitPromise":True,"returnByValue":True},to)
    return r["result"]["result"].get("value")
# esperar a que actualice
time.sleep(4)
print(ev("""(()=>{
  const img=document.getElementById('img');
  return JSON.stringify({
    titulo: document.getElementById('titulo').textContent,
    sub: document.getElementById('sub').textContent,
    portadaCargada: img.classList.contains('on') && img.naturalWidth>0,
    anchoImg: img.naturalWidth,
    src: img.src.split('/').slice(-2).join('/'),
    fondoOn: document.getElementById('fondo').className,
    punto: document.getElementById('punto').className,
    filas: document.querySelectorAll('.fila').length,
    pausaHabilitada: !document.getElementById('pausa').disabled,
    altoPagina: document.body.scrollHeight,
    hayScroll: document.body.scrollHeight > window.innerHeight,
  });
})()"""))
proc.terminate()
