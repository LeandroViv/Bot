
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['VLC android intent pause play remote broadcast action org.videolan.vlc.remote',
          'VLC android remote control intent URI command',
          'VLC android http remote control interface port 8080']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1300])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
