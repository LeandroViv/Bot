
import urllib.request, re
u='https://raw.githubusercontent.com/OuterTune/OuterTune/main/app/src/main/AndroidManifest.xml'
r=urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0'})
t=urllib.request.urlopen(r,timeout=25).read().decode('utf-8','replace')
# mostrar los bloques de intent-filter con MEDIA_PLAY_FROM_SEARCH
bloques = re.findall(r'<intent-filter[^>]*>.*?</intent-filter>', t, re.S)
for b in bloques:
    if 'MEDIA_PLAY_FROM_SEARCH' in b or 'MUSIC_PLAYER' in b:
        print(b.strip()[:600]); print('-'*60)
print()
print('=== package name ===')
m = re.search(r'package=\"([^\"]+)\"', t)
print('  ', m.group(1) if m else '?')
