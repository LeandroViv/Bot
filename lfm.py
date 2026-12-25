
import json, urllib.request, urllib.error, time
def g(url, to=20):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:250], time.time()-t0
    except Exception as e:
        return None, repr(e)[:120], time.time()-t0

K='b25b959554ed76058ac220b7b2e0a026'  # clave publica de ejemplo de last.fm
print('=== 1) last.fm API: track.getInfo ===')
u=f'https://ws.audioscrobbler.com/2.0/?method=track.getInfo&api_key={K}&artist=bb%20king&track=the%20thrill%20is%20gone&format=json'
st,b,t=g(u)
print(f'  HTTP {st} | {t:.1f}s | {str(b)[:280]}')

print()
print('=== 2) tiene AUDIO? (busco url/stream) ===')
try:
    d=json.loads(b)
    tr=d.get('track',{})
    print('  claves:', list(tr.keys()))
except Exception: pass
