
import json, urllib.request, urllib.error, base64
def pedir(url, headers=None, data=None):
    h={'User-Agent':'Mozilla/5.0'}
    if headers: h.update(headers)
    r=urllib.request.Request(url,data=data,headers=h)
    try:
        with urllib.request.urlopen(r,timeout=20) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return None, repr(e).encode()

print('=== 1) API publica SIN token (deberia dar 401) ===')
st,b=pedir('https://api.spotify.com/v1/search?q=bb+king&type=track&limit=1')
print('  HTTP', st, '|', b[:160])

print()
print('=== 2) hay algo sin login? (preview de 30s) ===')
print('  Spotify ELIMINO los previews de 30s en 2024. Verificando:')
st,b=pedir('https://open.spotify.com/oembed?url=https://open.spotify.com/track/6k4BF5UZ0QWzvWeZ62UgHm')
print('  oembed HTTP', st, '|', b[:200])
