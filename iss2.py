
import json, urllib.request
def g(url, to=30):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return None

d = g('https://api.github.com/repos/OuterTune/OuterTune/issues?state=all&per_page=30&sort=updated')
for i in (d or []):
    t = (i.get('title') or '')
    if 'MEGATHREAD' in t.upper() or 'Playback Error' in t:
        print('='*70)
        print('TITULO:', t)
        print('estado:', i.get('state'), '| comentarios:', i.get('comments'))
        print('actualizado:', (i.get('updated_at') or '')[:10])
        body = (i.get('body') or '')[:900]
        print('CUERPO:', body.replace('\n\n','\n'))
        print()
