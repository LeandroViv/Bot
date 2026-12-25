
import json, subprocess, time, urllib.request, base64, socket, struct, os, sys

p = subprocess.Popen(['chromium','--headless','--no-sandbox','--disable-gpu',
  '--remote-debugging-port=9334','--autoplay-policy=no-user-gesture-required',
  '--user-data-dir=/tmp/foco/prof','about:blank'],
  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(5)
try:
    d = json.load(urllib.request.urlopen('http://127.0.0.1:9334/json/list', timeout=10))
    ws_url = [t for t in d if t.get('type')=='page'][0]['webSocketDebuggerUrl']
except Exception as e:
    print('ERR targets', e); p.terminate(); sys.exit(1)

# websocket minimo a mano (sin libreria)
from urllib.parse import urlparse
u = urlparse(ws_url)
s = socket.create_connection((u.hostname, u.port), timeout=20)
key = base64.b64encode(os.urandom(16)).decode()
s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\n"
           f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
time.sleep(1)
s.recv(4096)

def send(obj):
    data = json.dumps(obj).encode()
    mask = os.urandom(4)
    hdr = b'\x81'
    n = len(data)
    if n < 126: hdr += bytes([0x80 | n])
    elif n < 65536: hdr += bytes([0x80|126]) + struct.pack('>H', n)
    else: hdr += bytes([0x80|127]) + struct.pack('>Q', n)
    masked = bytes(b ^ mask[i%4] for i,b in enumerate(data))
    s.sendall(hdr + mask + masked)

send({"id":1,"method":"Network.enable"})
send({"id":2,"method":"Page.enable"})
time.sleep(0.5)
send({"id":3,"method":"Page.navigate","params":{"url":"https://soundbliz.com/track/920921897"}})

pedidos = []
t0 = time.time()
s.settimeout(1)
while time.time()-t0 < 18:
    try:
        d = s.recv(65536)
        if not d: break
        try:
            j = json.loads(d.split(b'\x81',1)[1][2:] if len(d)>3 else b'{}')
        except Exception:
            continue
        if j.get('method') == 'Network.requestWillBeSent':
            url = j['params']['request']['url']
            if any(k in url.lower() for k in ('.mp3','.m4a','.aac','.ogg','audio','stream','play')):
                pedidos.append(url)
    except socket.timeout:
        continue
    except Exception:
        continue

print('URLs de audio encontradas:', len(pedidos))
for x in pedidos[:12]: print('  ', x[:130])
p.terminate()
