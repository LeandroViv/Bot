
import json, urllib.request
def g(url, to=25):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return json.loads(resp.read())
    except Exception:
        return None

print('=== 1) Buscar en el codigo: intents / MediaSession / deep links ===')
for repo in ('OuterTune/OuterTune','KRTirtho/spotube'):
    q = urllib.parse.quote('repo:%s intent OR MediaSession OR \"deep link\" OR mediacontroller' % repo)
    d = g('https://api.github.com/search/code?q='+q)
    print('  %-24s %s' % (repo, ('%d resultados' % d.get('total_count')) if d else 'sin datos'))
