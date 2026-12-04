
import json, urllib.request, urllib.error, time
def g(url, to=25):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read()[:300], time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200], time.time()-t0
    except Exception as e:
        return None, repr(e)[:120], time.time()-t0

print('=== 1) Pyodide existe y se puede cargar? ===')
st,b,t=g('https://cdn.jsdelivr.net/pyodide/v0.26.2/full/pyodide.js')
print(f'  pyodide.js HTTP {st} | {t:.1f}s | {str(b)[:80]}')

print()
print('=== 2) yt-dlp esta empaquetado para Pyodide? ===')
st,b,t=g('https://pypi.org/pypi/yt-dlp/json')
print(f'  pypi yt-dlp HTTP {st} | {t:.1f}s')

print()
print('=== 3) CLAVE: YouTube manda CORS a un origen ajeno? ===')
# esto es lo que rompe todo: si no hay Access-Control-Allow-Origin,
# el navegador NO deja leer la respuesta
st,b,t=g('https://www.youtube.com/youtubei/v1/player?key=AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8')
print(f'  youtubei HTTP {st}')
