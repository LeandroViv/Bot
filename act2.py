
import urllib.request, re
def raw(u):
    r=urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(r,timeout=25) as resp:
            return resp.read().decode('utf-8','replace')
    except Exception:
        return ''
for repo,rama,p in (('z-huang/InnerTune','main','app/src/main/AndroidManifest.xml'),
                    ('OuterTune/OuterTune','main','app/src/main/AndroidManifest.xml')):
    t = raw('https://raw.githubusercontent.com/%s/%s/%s' % (repo,rama,p))
    print('===', repo, '(%d bytes)' % len(t))
    if not t: print('  vacio'); continue
    # todas las activities
    for m in re.finditer(r'android:name=\"(\\.?[A-Za-z0-9_.]+Activity)\"', t):
        print('   activity:', m.group(1))
