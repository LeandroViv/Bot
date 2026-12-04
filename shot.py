
import json, subprocess, time, urllib.request, socket, base64, os, struct
proc = subprocess.Popen(["chromium","--headless=new","--no-sandbox","--disable-gpu",
    "--remote-debugging-port=9352","--remote-allow-origins=*","--window-size=430,900",
    "--force-device-scale-factor=2",
    "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/musica.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(9)
t=[x for x in json.load(urllib.request.urlopen("http://127.0.0.1:9352/json")) if x["type"]=="page"][0]
ws=socket.create_connection(("127.0.0.1",9352))
key=base64.b64encode(os.urandom(16)).decode()
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9352\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
         % (t["webSocketDebuggerUrl"].split("9352")[1], key)).encode())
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
cmd("Runtime.enable"); time.sleep(5)
def ev(js):
    r=cmd("Runtime.evaluate",{"expression":js,"returnByValue":True})
    return r["result"]["result"].get("value")
# verificar miniaturas cargadas
print("minis cargadas:", ev("""JSON.stringify(Array.from(document.querySelectorAll('.fila .mini')).map(m=>m.tagName==='IMG'?m.naturalWidth:0))"""))
shot = cmd("Page.captureScreenshot", {"format":"png"})
open('/tmp/app.png','wb').write(base64.b64decode(shot["result"]["data"]))
print("captura:", os.path.getsize('/tmp/app.png'), "bytes")
proc.terminate()
