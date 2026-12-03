
import json, subprocess, time, urllib.request, socket, base64, os, struct
proc = subprocess.Popen(["chromium","--headless=new","--no-sandbox","--disable-gpu",
    "--remote-debugging-port=9361","--remote-allow-origins=*","--window-size=430,900",
    "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/musica.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(8)
t=[x for x in json.load(urllib.request.urlopen("http://127.0.0.1:9361/json")) if x["type"]=="page"][0]
ws=socket.create_connection(("127.0.0.1",9361))
key=base64.b64encode(os.urandom(16)).decode()
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9361\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
         % (t["webSocketDebuggerUrl"].split("9361")[1], key)).encode())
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
print("SONANDO:", ev("""JSON.stringify({sub:document.getElementById('sub').textContent, barra:document.querySelector('#barraProg i').style.width, boton:document.getElementById('pausa').textContent})"""))
ev("""fetch('/reporte?que=posicion&ok=1&detalle=83/296/1')""")
time.sleep(5)
print("PAUSADO:", ev("""JSON.stringify({sub:document.getElementById('sub').textContent, barra:document.querySelector('#barraProg i').style.width, boton:document.getElementById('pausa').textContent})"""))
shot = cmd("Page.captureScreenshot", {"format":"png"})
open('/tmp/app2.png','wb').write(base64.b64decode(shot["result"]["data"]))
print("captura:", os.path.getsize('/tmp/app2.png'))
proc.terminate()
