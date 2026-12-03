
import json, urllib.request, urllib.error, time
def g(url, to=20):
    r=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/vnd.github+json'})
    t0=time.time()
    try:
        with urllib.request.urlopen(r,timeout=to) as resp:
            return resp.status, json.loads(resp.read()), time.time()-t0
    except urllib.error.HTTPError as e:
        return e.code, None, time.time()-t0
    except Exception as e:
        return None, None, time.time()-t0

print('=== apps Android de musica (GitHub, sin cuenta) ===')
for repo in ('KRTirtho/spotube','vfsfitvnm/ViMusic','z-huang/InnerTune',
             'fast4x/Metrolist','OuterTune/OuterTune','marlon-tucker/OuterTune'):
    st,d,t=g('https://api.github.com/repos/'+repo)
    if st==200:
        print('  %-28s %6d estrellas | %s' % (repo, d.get('stargazers_count',0),
              (d.get('description') or '')[:60]))
    else:
        print('  %-28s HTTP %s' % (repo, st))
