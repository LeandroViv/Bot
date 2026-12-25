
import json, subprocess, time, urllib.request, socket, base64, os, struct
proc = subprocess.Popen(["chromium","--headless=new","--no-sandbox","--disable-gpu",
    "--remote-debugging-port=9360","--remote-allow-origins=*","--window-size=430,900",
    "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/musica.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(8)
t=[x for x in json.load(urllib.request.urlopen("http://127.0.0.1:9360/json")) if x["type"]=="page"][0]
ws=socket.create_connection(("127.0.0.1",9360))
key=base64.b64encode(os.urandom(16)).decode()
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9360\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
         % (t["webSocketDebuggerUrl"].split("9360")[1], key)).encode())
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
cmd("Runtime.enable"); time.sleep(4)
def ev(js):
    r=cmd("Runtime.evaluate",{"expression":js,"returnByValue":True})
    return r["result"]["result"].get("value")
print("con PAUSA:", ev("""JSON.stringify({sub:document.getElementById('sub').textContent, boton:document.getElementById('pausa').textContent})"""))
# ahora reportar reanudado y esperar el refresco
ev("""fetch('/reporte?que=pausa&ok=1&detalle=reanudado%20(mpv%20socket)')""")
time.sleep(5)
print("tras reanudar:", ev("""JSON.stringify({sub:document.getElementById('sub').textContent, boton:document.getElementById('pausa').textContent})"""))
# y el control de silencio
print("control silencio:", ev("""(async()=>{const r=await fetch('/musica_control?accion=silencio');return await r.text();})()"""))
proc.terminate()
