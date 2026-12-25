
import json, urllib.request, urllib.error
def pedir(url, headers=None):
    h={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36'}
    if headers: h.update(headers)
    r=urllib.request.Request(url,headers=h)
    try:
        with urllib.request.urlopen(r,timeout=20) as resp:
            return resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers
    except Exception as e:
        return None, repr(e).encode(), {}

print('=== buscar un tema real en Spotify (pagina publica) ===')
st,b,h = pedir('https://open.spotify.com/search/bb%20king%20thrill%20is%20gone')
print('  HTTP', st, '| bytes', len(b))

print()
print('=== el campo previewUrl sigue existiendo? (API con token de prueba) ===')
print('  sin token no se puede. Probando el endpoint interno de la web:')
st,b,h = pedir('https://open.spotify.com/api/token')
print('  /api/token HTTP', st, '|', b[:120])

print()
print('=== y el embed de Spotify (que si es publico)? ===')
st,b,h = pedir('https://open.spotify.com/embed/track/6k4BF5UZ0QWzvWeZ62UgHm')
print('  embed HTTP', st, '| bytes', len(b))
print('  deja embeber?', h.get('x-frame-options') or 'SI (no lo bloquea)')
