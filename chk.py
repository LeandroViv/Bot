
import json, subprocess, time, urllib.request, socket, base64, os, struct
proc = subprocess.Popen(["chromium","--headless=new","--no-sandbox","--disable-gpu",
    "--remote-debugging-port=9344","--remote-allow-origins=*","--window-size=420,900",
    "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(7)
t=[x for x in json.load(urllib.request.urlopen("http://127.0.0.1:9344/json")) if x["type"]=="page"][0]
ws=socket.create_connection(("127.0.0.1",9344))
key=base64.b64encode(os.urandom(16)).decode()
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9344\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
         % (t["webSocketDebuggerUrl"].split("9344")[1], key)).encode())
ws.recv(4096)
_id=[0]
def cmd(m,p=None,to=90):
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
cmd("Runtime.enable"); time.sleep(1)
def ev(js):
    r=cmd("Runtime.evaluate",{"expression":js,"awaitPromise":True,"returnByValue":True})
    return r["result"]["result"].get("value")
print(ev("""(async()=>{
  const r = await fetch('/transporte?lat=-34.6037&lon=-58.3816&texto=Congreso&dlat=-34.6098&dlon=-58.3925');
  const d = await r.json();
  return JSON.stringify({
    directas: (d.lineas_directas||[]).map(x=>x.linea),
    recs: (d.recorridos||[]).map(x=>({l:x.linea, pts:(x.puntos||[]).length})),
  });
})()"""))
proc.terminate()
