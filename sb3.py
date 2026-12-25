
import urllib.request, urllib.error, time
def g(url, to=20):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36'})
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), resp.headers, time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300], e.headers, time.time()-t0
    except Exception as e:
        return None, repr(e)[:150], {}, time.time()-t0

print('=== dominios posibles de Soundbliz ===')
for u in ('https://soundbliz.com','https://www.soundbliz.com','https://soundbliz.app',
          'https://soundbliz.net','https://soundbliz.es'):
    st,b,h,t=g(u)
    extra=''
    if h.get('cf-mitigated'): extra=' [CLOUDFLARE CHALLENGE]'
    if st==200: extra=' OK '+str(len(b))+' bytes'
    print(f'  {u:32s} HTTP {st}{extra}')
