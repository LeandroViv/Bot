
import json, subprocess, time, urllib.request, socket, base64, os, struct
proc = subprocess.Popen(["chromium","--headless=new","--no-sandbox","--disable-gpu",
    "--remote-debugging-port=9341","--remote-allow-origins=*","--window-size=420,900",
    "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(7)
t=[x for x in json.load(urllib.request.urlopen("http://127.0.0.1:9341/json")) if x["type"]=="page"][0]
ws=socket.create_connection(("127.0.0.1",9341))
key=base64.b64encode(os.urandom(16)).decode()
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9341\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
         % (t["webSocketDebuggerUrl"].split("9341")[1], key)).encode())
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
cmd("Runtime.enable"); cmd("Input.enable"); time.sleep(1)
def ev(js):
    r=cmd("Runtime.evaluate",{"expression":js,"awaitPromise":True,"returnByValue":True})
    return r["result"]["result"].get("value")

print("giro inicial:", ev("_giro"))

# PINZA REAL: dos dedos que se separan Y giran 25 grados (lo que rompia)
def toque(tipo, pts):
    cmd("Input.dispatchTouchEvent", {"type": tipo, "touchPoints": pts})
toque("touchStart", [{"x":180,"y":400,"id":1},{"x":240,"y":400,"id":2}])
time.sleep(0.1)
for i in range(6):
    ang = i * 4   # 24 grados en total
    import math
    r = 40 + i*12
    a1 = math.radians(ang); a2 = math.radians(180+ang)
    toque("touchMove", [
      {"x":210+r*math.cos(a1),"y":400+r*math.sin(a1),"id":1},
      {"x":210+r*math.cos(a2),"y":400+r*math.sin(a2),"id":2}])
    time.sleep(0.05)
toque("touchEnd", [])
time.sleep(0.6)

print("giro despues de pinza:", ev("_giro"))
print("transform de #giroCapa:", ev("document.getElementById('giroCapa').style.transform || '(vacio)'"))
print("zoom del mapa:", ev("map.getZoom()"))
proc.terminate()
