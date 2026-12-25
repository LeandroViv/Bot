
import json, subprocess, time, urllib.request, websocket, threading, base64
proc=subprocess.Popen(['/usr/bin/chromium','--headless=new','--no-sandbox','--disable-gpu',
  '--window-size=420,900','--remote-debugging-port=9901','--remote-allow-origins=*',
  '--user-data-dir=/tmp/gt/p2','about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try: json.load(urllib.request.urlopen('http://127.0.0.1:9901/json/version')); break
    except Exception: time.sleep(0.5)
tabs=json.load(urllib.request.urlopen('http://127.0.0.1:9901/json'))
ws=websocket.create_connection([t for t in tabs if t['type']=='page'][0]['webSocketDebuggerUrl'], timeout=60)
mid=[0]; evs=[]; lk=threading.Lock()
def lec():
    while True:
        try: m=json.loads(ws.recv())
        except Exception: return
        with lk: evs.append(m)
threading.Thread(target=lec, daemon=True).start()
def cmd(m,**p):
    with lk: n=mid[0]=mid[0]+1
    ws.send(json.dumps({"id":n,"method":m,"params":p}))
    t0=time.time()
    while time.time()-t0<50:
        with lk:
            for e in evs:
                if e.get("id")==n: return e
        time.sleep(0.02)
    return {}
def ev(e,aw=False):
    r=cmd("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=aw)
    d=r.get('result') or {}
    if 'exceptionDetails' in d: return 'EXC:'+str(d['exceptionDetails'])[:150]
    return (d.get('result') or {}).get('value')
cmd("Page.enable"); cmd("Runtime.enable")
cmd("Emulation.setDeviceMetricsOverride", width=420, height=900, deviceScaleFactor=2, mobile=True)
cmd("Page.navigate", url="http://127.0.0.1:12001/mapa.html")
time.sleep(10)
# captura ANTES
s1=cmd("Page.captureScreenshot", format="png")
open('/tmp/gt/antes.png','wb').write(base64.b64decode(s1['result']['data']))
ev("_girar(45)"); time.sleep(2)
s2=cmd("Page.captureScreenshot", format="png")
open('/tmp/gt/despues.png','wb').write(base64.b64decode(s2['result']['data']))
print("capturas guardadas")
# Analizar: hay pixeles FUERA del area del mapa? (y<139 seria la barra)
import zlib, struct
def analizar(fn):
    d=open(fn,'rb').read()
    pos=8; idat=b''; w=h=ct=None
    while pos < len(d):
        ln=struct.unpack('>I', d[pos:pos+4])[0]; typ=d[pos+4:pos+8]; data=d[pos+8:pos+8+ln]
        if typ==b'IHDR': w,h,bd,ct=struct.unpack('>IIBB', data[:10])
        elif typ==b'IDAT': idat+=data
        pos += 12+ln
    raw=zlib.decompress(idat); ch={0:1,2:3,4:2,6:4}[ct]; stride=w*ch
    prev=bytearray(stride); rows=[]; i=0
    for y in range(h):
        f=raw[i]; i+=1; line=bytearray(raw[i:i+stride]); i+=stride
        if f==1:
            for x in range(ch,stride): line[x]=(line[x]+line[x-ch])&255
        elif f==2:
            for x in range(stride): line[x]=(line[x]+prev[x])&255
        elif f==3:
            for x in range(stride):
                a=line[x-ch] if x>=ch else 0
                line[x]=(line[x]+((a+prev[x])>>1))&255
        elif f==4:
            for x in range(stride):
                a=line[x-ch] if x>=ch else 0; b=prev[x]; c=prev[x-ch] if x>=ch else 0
                p=a+b-c; pa=abs(p-a); pb=abs(p-b); pc=abs(p-c)
                pr=a if (pa<=pb and pa<=pc) else (b if pb<=pc else c)
                line[x]=(line[x]+pr)&255
        rows.append(bytes(line)); prev=line
    def px(x,y):
        o=rows[y]; b=x*ch; return (o[b],o[b+1],o[b+2])
    return px, w, h
px,w,h = analizar('/tmp/gt/despues.png')
# El mapa va de y=278 (139*2) a 1800. Mirar si hay contenido OSCURO de mapa arriba
oscuro_barra = sum(1 for x in range(20,820,20) for y in range(0,270,20) if px(x,y) != (24,24,24))
print("pixeles NO-negros arriba de la barra (deberia ser ~0):", oscuro_barra)
# Y esquinas del area del mapa
esq = [px(5,285), px(835,285), px(5,1795), px(835,1795)]
print("esquinas del mapa:", esq)
print("esquinas negras (hueco)?:", sum(1 for c in esq if sum(c)<60))
