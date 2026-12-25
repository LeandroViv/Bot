
import json, urllib.request, urllib.error, time
def g(url, to=20, hdr=None):
    h={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36'}
    if hdr: h.update(hdr)
    r=urllib.request.Request(url,headers=h)
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), resp.headers, time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200], e.headers, time.time()-t0
    except Exception as e:
        return None, repr(e)[:120], {}, time.time()-t0

print('=== VOXTRONA ===')
for u in ('https://voxtrona.com','https://www.voxtrona.com','https://api.voxtrona.com'):
    st,b,h,t=g(u)
    extra=''
    if h.get('cf-mitigated'): extra=' [CAPTCHA]'
    print(f'  {u:32s} HTTP {st} {extra} | {str(b)[:90]}')

print()
print('=== AUDIOMACK ===')
for u in ('https://audiomack.com','https://api.audiomack.com/v1/search?q=bb+king',
          'https://audiomack.com/search/bb%20king'):
    st,b,h,t=g(u)
    extra=''
    if h.get('cf-mitigated'): extra=' [CAPTCHA]'
    print(f'  {u[:52]:54s} HTTP {st} {extra} | {len(b)} bytes')
