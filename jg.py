
\"\"\"Jango: el bloqueo era Cloudflare (cf-mitigated: challenge).
Probar: hay endpoints de API que NO pasan por el challenge?\"\"\"
import urllib.request, urllib.error, json, time
UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
def g(url, to=20, hdr=None):
    h={'User-Agent':UA,'Accept':'application/json, text/plain, */*',
       'Accept-Language':'en-US,en;q=0.9'}
    if hdr: h.update(hdr)
    r=urllib.request.Request(url,headers=h)
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), resp.headers, time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200], e.headers, time.time()-t0
    except Exception as e:
        return None, repr(e)[:100], {}, time.time()-t0

print('=== endpoints de API de jango (no la web) ===')
for u in ('https://api.jango.com/',
          'https://www.jango.com/api/',
          'https://jango.com/api/v1/',
          'https://api.jango.com/v1/artists/search?q=bb+king',
          'https://www.jango.com/json/search?q=bb+king'):
    st,b,h,t=g(u)
    cf = ' [CF]' if h.get('cf-mitigated') else ''
    print('  %-52s %s%s %s' % (u[:50], st, cf, str(b)[:60]))
