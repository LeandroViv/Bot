
import urllib.request, re
def raw(repo, path, rama):
    u='https://raw.githubusercontent.com/%s/%s/%s' % (repo, rama, path)
    r=urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(r,timeout=25) as resp:
            return resp.read().decode('utf-8','replace')
    except Exception:
        return ''
for rama in ('main','master','dev'):
    for p in ('app/src/main/AndroidManifest.xml','androidApp/src/main/AndroidManifest.xml','composeApp/src/androidMain/AndroidManifest.xml'):
        t = raw('OuterTune/OuterTune', p, rama)
        if t:
            print('OK:', rama, p, len(t), 'bytes')
            bloques = re.findall(r'<intent-filter[^>]*>.*?</intent-filter>', t, re.S)
            for b in bloques:
                if 'MEDIA_PLAY_FROM_SEARCH' in b:
                    print(b.strip()[:700]); print('-'*60)
            m = re.search(r'package=\"([^\"]+)\"', t)
            print('package:', m.group(1) if m else '?')
            raise SystemExit
