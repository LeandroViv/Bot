
import json, urllib.request, urllib.error, time
def g(url, to=25):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300], time.time()-t0
    except Exception as e:
        return None, repr(e)[:150], time.time()-t0

H='https://api.piped.private.coffee'
print('=== 1) buscar ===')
st,b,t=g(H+'/search?q=bb+king+the+thrill+is+gone&filter=music_songs')
j=json.loads(b) if st==200 else {}
items=j.get('items',[])
print(f'  HTTP {st} | {len(items)} items | {t:.1f}s')
vid=None
for it in items[:3]:
    u=it.get('url','')
    print(f'    {it.get(\"title\",\"\")[:45]:47s} {it.get(\"duration\")}s  {u}')
    if not vid and u.startswith('/watch?v='): vid=u.split('=')[1]
print()
if vid:
    print(f'=== 2) streams del video {vid} ===')
    st,b,t=g(H+'/streams/'+vid)
    print(f'  HTTP {st} | {t:.1f}s')
    if st==200:
        d=json.loads(b)
        au=d.get('audioStreams',[])
        print(f'  audioStreams: {len(au)}')
        for a in au[:4]:
            print(f'    {a.get(\"mimeType\",\"\")[:30]:32s} {a.get(\"bitrate\")} | {str(a.get(\"url\",\"\"))[:60]}')
        if au:
            print()
            print('=== 3) BAJAR el audio ===')
            u=au[0].get('url')
            st2,b2,t2=g(u,40)
            print(f'  HTTP {st2} | {len(b2) if isinstance(b2,bytes) else 0} bytes | {t2:.1f}s')
