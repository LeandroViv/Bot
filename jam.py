
\"\"\"Jamendo: musica LIBRE con API publica. Probar busqueda y audio.\"\"\"
import urllib.request, json, time
def g(url, to=25):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, resp.read(), time.time()-t0
    except Exception as e:
        return None, repr(e)[:120], time.time()-t0

# la clave de test publica de Jamendo
K='b6747d9f'
print('=== 1) buscar ===')
u=('https://api.jamendo.com/v3.0/tracks/?client_id=%s&format=json&limit=5'
   '&search=blues&audioformat=mp32' % K)
st,b,t=g(u)
print('  HTTP',st,'|',t,'s')
if st==200:
    d=json.loads(b)
    res=d.get('results',[])
    print('  resultados:',len(res))
    for x in res[:4]:
        print('    %-30s %-20s %ss' % ((x.get('name') or '')[:28],
              (x.get('artist_name') or '')[:18], x.get('duration')))
    if res:
        au=res[0].get('audio')
        print('  audio url:', str(au)[:80])
