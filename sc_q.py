
\"\"\"Que formatos ofrece SoundCloud REALMENTE? El relay convierte a MP3 128k,
pero capaz la fuente es mejor.\"\"\"
import subprocess, sys, json
for tid, quien in (('124095426','BB King Live'), ('84137057','shen23')):
    url = 'https://api.soundcloud.com/tracks/soundcloud%%3Atracks%%3A%s' % tid
    print('='*60)
    print(quien, tid)
    r = subprocess.run([sys.executable,'-m','yt_dlp','-F',url],
                       capture_output=True, text=True, timeout=120)
    for ln in (r.stdout or '').splitlines():
        if any(k in ln for k in ('mp3','m4a','opus','ID','audio','aac')):
            print('  ', ln.strip()[:110])
