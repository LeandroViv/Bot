
import json, urllib.request, os, uuid, urllib.parse, time
key=os.environ['OPENHANDS_API_KEY']
SB="48TdJIi3TKxeH7PnRlvuAl"; AS="https://aswrhciktrzuaris.prod-runtime.all-hands.dev"
def gj(u):
    r=urllib.request.Request(u, headers={"Authorization":f"Bearer {key}","Accept":"application/json"})
    return json.load(urllib.request.urlopen(r, timeout=40))
sk=""
for i in range(25):
    try:
        d=gj("https://app.all-hands.dev/api/v1/app-conversations/search?limit=50")
        it=d.get('items',[]) if isinstance(d,dict) else d
        c=[x for x in it if x.get('sandbox_id')==SB]
        if c:
            f=gj(f"https://app.all-hands.dev/api/v1/app-conversations?ids={c[0]['id']}")
            f=f[0] if isinstance(f,list) else f
            sk=f.get('session_api_key') or ''
            if sk: break
    except Exception: pass
    time.sleep(8)
base='/workspace/project/46f8fa06c9da45968718351458471c11'
for local, remote in [(base+'/voz/oido_gpu.js','/workspace/voz/oido_gpu.js'),
                      (base+'/voz/index.html','/workspace/voz/index.html'),
                      (base+'/voz/servidor.py','/workspace/voz/servidor.py')]:
    data=open(local,'rb').read()
    for k in range(8):
        try:
            b='----oh'+uuid.uuid4().hex
            body=(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{os.path.basename(local)}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()+data+f'\r\n--{b}--\r\n'.encode()
            r=urllib.request.Request(AS+"/api/file/upload?path="+urllib.parse.quote(remote), data=body, headers={"X-Session-API-Key":sk,"Content-Type":f"multipart/form-data; boundary={b}"}, method="POST")
            urllib.request.urlopen(r, timeout=120); print(remote,"ok"); break
        except Exception as e: print("reint", str(e)[:40]); time.sleep(8)
