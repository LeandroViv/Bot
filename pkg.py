
import urllib.request, re, json
def raw(u):
    r=urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(r,timeout=25) as resp:
            return resp.read().decode('utf-8','replace')
    except Exception:
        return ''

print('=== package de cada app (build.gradle) ===')
apps = [
 ('OuterTune/OuterTune', ['app/build.gradle.kts','app/build.gradle','build.gradle.kts']),
 ('z-huang/InnerTune', ['app/build.gradle.kts','app/build.gradle']),
 ('KRTirtho/spotube', ['android/app/build.gradle','android/app/build.gradle.kts']),
]
for repo, paths in apps:
    for rama in ('main','master'):
        hallado = False
        for p in paths:
            t = raw('https://raw.githubusercontent.com/%s/%s/%s' % (repo, rama, p))
            if not t: continue
            m = re.search(r'applicationId\s*=?\s*[\"\\']([^\"\\']+)', t)
            ns = re.search(r'namespace\s*=?\s*[\"\\']([^\"\\']+)', t)
            print('  %-22s applicationId=%s namespace=%s' % (
                repo, m.group(1) if m else '?', ns.group(1) if ns else '?'))
            hallado = True
            break
        if hallado: break
