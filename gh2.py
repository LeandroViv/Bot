
import json, urllib.request, urllib.error
def g(url, to=20):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return json.loads(resp.read())
    except Exception:
        return None

for repo in ('KRTirtho/spotube','OuterTune/OuterTune','z-huang/InnerTune','vfsfitvnm/ViMusic'):
    d = g('https://api.github.com/repos/'+repo)
    rel = g('https://api.github.com/repos/%s/releases/latest' % repo)
    if not d: continue
    print('%-26s' % repo)
    print('   actualizado: %s | abierto: %s | archivado: %s'
          % ((d.get('pushed_at') or '')[:10], not d.get('archived'), d.get('archived')))
    if rel and rel.get('tag_name'):
        apk = [a['name'] for a in (rel.get('assets') or []) if a['name'].endswith('.apk')]
        print('   ultima version: %s | APKs: %s' % (rel['tag_name'], apk[:3] or 'sin apk'))
    else:
        print('   sin releases')
