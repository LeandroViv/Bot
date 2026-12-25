
import json, urllib.request, urllib.error, time
def g(url, to=25, hdr=None):
    h={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36'}
    if hdr: h.update(hdr)
    r=urllib.request.Request(url,headers=h)
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), resp.headers, time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300], e.headers, time.time()-t0
    except Exception as e:
        return None, repr(e)[:150], {}, time.time()-t0

print('=== 1) Jango responde? ===')
for u in ('https://www.jango.com','https://jango.com/artist/bb-king'):
    st,b,h,t=g(u)
    print(f'  {u:40s} HTTP {st} | {len(b)} bytes | {t:.1f}s')

print()
print('=== 2) tiene API? (los endpoints conocidos) ===')
for u in ('https://www.jango.com/artist/bb-king?station=1',
          'https://api.jango.com/v1/artists/search?q=bb+king',
          'https://www.jango.com/music/BB+King'):
    st,b,h,t=g(u)
    print(f'  {u[:60]:62s} HTTP {st} | {t:.1f}s')
