
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['Spotify API preview_url removed 2024 deprecated 30 second previews',
          'Spotify free account play full song API limitation',
          'Spotify web play requires premium account']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1200])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
