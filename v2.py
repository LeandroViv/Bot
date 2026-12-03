
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['VLC http interface commands status.xml pl_pause in_play playlist',
          'vlc --extraintf http lua password command pl_pause']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1400])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
