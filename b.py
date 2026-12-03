
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['Android microphone recording pauses other app music audio focus capture',
          'Android MODE_IN_COMMUNICATION pauses music background recording',
          'Android record audio without pausing other apps music VOICE_RECOGNITION']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1300])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
