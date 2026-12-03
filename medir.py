
import time, os, sys
sys.path.insert(0,"/workspace/voz")
os.environ.setdefault("WHISPER_LOCAL","small")
from faster_whisper import WhisperModel
w = open("/workspace/voz/respuesta.wav","rb").read()
import io, wave, numpy as np
with wave.open(io.BytesIO(w)) as ww:
    sr=ww.getframerate()
    pcm=np.frombuffer(ww.readframes(ww.getnframes()),dtype=np.int16)
audio=pcm.astype(np.float32)/32768.0
if sr!=16000:
    idx=(np.arange(int(len(audio)*16000/sr))*sr/16000).astype(int); audio=audio[idx]
# audio de ~3s (una frase)
trozo=audio[:16000*3]
for nombre in ("tiny","base","small"):
    try:
        t0=time.time(); m=WhisperModel(nombre,device="cpu",compute_type="int8"); tl=time.time()-t0
        t0=time.time()
        segs,_=m.transcribe(trozo,language="es",beam_size=1,vad_filter=True)
        txt=" ".join(x.text for x in segs).strip()
        print("%-6s carga %.1fs | transcribe %.2fs | %s" % (nombre, tl, time.time()-t0, txt[:70]))
        del m
    except Exception as e:
        print(nombre, "fallo", repr(e)[:60])
