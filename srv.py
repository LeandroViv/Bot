
import json, socket, os, threading, time
p = "/tmp/pt/s.sock"
try: os.unlink(p)
except OSError: pass
s = socket.socket(socket.AF_UNIX); s.bind(p); s.listen(5)
def atender(c):
    f = c.makefile("rwb")
    while True:
        l = f.readline()
        if not l: break
        d = json.loads(l)
        prop = d["command"][1]
        val = {"time-pos": 83.4, "duration": 296.0, "pause": False}[prop]
        f.write(json.dumps({"request_id": d.get("request_id"), "data": val}).encode()+b"\n"); f.flush()
    c.close()
t0=time.time()
while time.time()-t0 < 12:
    try:
        c,_ = s.accept(); threading.Thread(target=atender,args=(c,),daemon=True).start()
    except OSError: break
