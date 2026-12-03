
import urllib.request, re
def raw(repo, path, rama='main'):
    u='https://raw.githubusercontent.com/%s/%s/%s' % (repo, rama, path)
    r=urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(r,timeout=25) as resp:
            return resp.read().decode('utf-8','replace')
    except Exception as e:
        return ''

print('=== OuterTune: AndroidManifest ===')
for rama in ('main','master'):
    for p in ('app/src/main/AndroidManifest.xml','androidApp/src/main/AndroidManifest.xml'):
        t = raw('OuterTune/OuterTune', p, rama)
        if t:
            print('  encontrado:', p, '(%d bytes)' % len(t))
            # buscar intent-filters y actions
            for m in re.findall(r'<action android:name=\"([^\"]+)\"', t)[:15]:
                print('    action:', m)
            for m in re.findall(r'android:scheme=\"([^\"]+)\"', t)[:10]:
                print('    scheme:', m)
            break
    if t: break
