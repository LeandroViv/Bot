
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['Android app ignore audio focus keep playing other app music',
          'mpv android ignore audio focus setting',
          'Android media player that does not request audio focus']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1200])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
