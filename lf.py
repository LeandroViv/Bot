
import json, urllib.request, urllib.error, time
def g(url, to=20):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200], time.time()-t0
    except Exception as e:
        return None, repr(e)[:120], time.time()-t0

print('=== 1) laut.fm API: existe el endpoint de SONG REQUEST? ===')
for u in ('https://api.laut.fm/station/bluesclub',
          'https://api.laut.fm/station/bluesclub/songs',
          'https://api.laut.fm/station/bluesclub/current_song'):
    st,b,t=g(u)
    print(f'  {u:56s} HTTP {st} | {str(b)[:100]}')

print()
print('=== 2) la web de laut.fm tiene pedidos de temas? ===')
for u in ('https://laut.fm/bluesclub','https://laut.fm/bluesclub/wunsch'):
    st,b,t=g(u)
    print(f'  {u:44s} HTTP {st} | {len(b)} bytes')
