
\"\"\"Compara HLS vs HTTP: mismo audio? y mide la calidad de la FUENTE.\"\"\"
import subprocess, sys, os, av, numpy as np

TID='124095426'
url='https://api.soundcloud.com/tracks/soundcloud%%3Atracks%%3A%s' % TID

for fmt, nom in (('hls_mp3_0_0','hls'), ('http_mp3_0_0','http')):
    out='/tmp/scq_%s' % nom
    for e in ('mp3','m4a'): 
        if os.path.exists(out+'.'+e): os.remove(out+'.'+e)
    r=subprocess.run([sys.executable,'-m','yt_dlp','-f',fmt,'-o',out+'.%(ext)s',url],
                     capture_output=True,text=True,timeout=240)
    f=None
    for e in ('mp3','m4a'):
        if os.path.exists(out+'.'+e): f=out+'.'+e; break
    if not f:
        print('  %s: NO BAJO' % nom); continue
    c=av.open(f); x=[]
    for fr in c.decode(audio=0):
        a=fr.to_ndarray()
        if a.ndim>1: a=a.mean(axis=0)
        x.append(a.astype(np.float32)); rate=fr.sample_rate
    c.close()
    x=np.concatenate(x)
    # energia en agudos: si esta cortado, casi no hay arriba de 15kHz
    seg=x[:rate*10]
    esp=np.abs(np.fft.rfft(seg)); fr_=np.fft.rfftfreq(len(seg),1/rate)
    tot=esp.sum()+1e-9
    a15=esp[fr_>15000].sum()/tot*100
    a10=esp[fr_>10000].sum()/tot*100
    print('  %-5s %6.1f KB | %.1fs | >10kHz %.2f%% | >15kHz %.3f%%' %
          (nom, os.path.getsize(f)/1024, len(x)/rate, a10, a15))
