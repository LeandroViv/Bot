
import urllib.request, json
def g(u,to=25):
    r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(r,timeout=to) as x: return x.status, x.read()
    except Exception as e: return None, repr(e)[:100].encode()

# probar sin search (populares) y con tags
pruebas = [
 ('populares', 'https://api.jamendo.com/v3.0/tracks/?client_id=b6747d9f&format=json&limit=3'),
 ('por tag',   'https://api.jamendo.com/v3.0/tracks/?client_id=b6747d9f&format=json&limit=3&tags=blues'),
 ('nombre',    'https://api.jamendo.com/v3.0/tracks/?client_id=b6747d9f&format=json&limit=3&namesearch=blues'),
 ('artist',    'https://api.jamendo.com/v3.0/tracks/?client_id=b6747d9f&format=json&limit=3&artist_name=blues'),
]
for nom,u in pruebas:
    st,b=g(u)
    try:
        d=json.loads(b); res=d.get('results',[])
        print('  %-12s HTTP %s | %d resultados | headers=%s' % (nom, st, len(res),
              (d.get('headers') or {}).get('status')))
        for x in res[:2]:
            print('       %-28s %ss' % ((x.get('name') or '')[:26], x.get('duration')))
    except Exception as e:
        print('  %-12s HTTP %s | no json: %s' % (nom, st, b[:80]))
