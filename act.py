
import urllib.request, re
def raw(u):
    r=urllib.request.Request(u, headers={'User-Agent':'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(r,timeout=25) as resp:
            return resp.read().decode('utf-8','replace')
    except Exception:
        return ''
t = raw('https://raw.githubusercontent.com/z-huang/InnerTune/main/app/src/main/AndroidManifest.xml')
print('=== InnerTune: activities con MAIN ===')
for m in re.finditer(r'<activity[^>]*android:name=\"([^\"]+)\"[^>]*>(.*?)</activity>', t, re.S):
    nombre, cuerpo = m.group(1), m.group(2)
    if 'android.intent.action.MAIN' in cuerpo:
        print('  ', nombre)
        if 'MEDIA_PLAY_FROM_SEARCH' in cuerpo: print('     ^^^ acepta MEDIA_PLAY_FROM_SEARCH')
