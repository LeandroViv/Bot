
import json, urllib.request
def g(url, to=25):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return None

print('=== issues recientes de OuterTune sobre 403 ===')
for repo in ('OuterTune/OuterTune','z-huang/InnerTune','KRTirtho/spotube'):
    d = g('https://api.github.com/repos/%s/issues?state=all&per_page=20&sort=updated' % repo)
    if not d: print(' ',repo,'sin datos'); continue
    hits=[i for i in d if any(k in (i.get('title') or '').lower()
          for k in ('403','error','not playing','broken','forbidden','sign'))]
    print('  %-22s %d issues, %d relevantes' % (repo, len(d), len(hits)))
    for i in hits[:4]:
        print('     [%s] %s' % (i.get('state'), (i.get('title') or '')[:70]))
