
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['Spotube android app como funciona spotify sin premium',
          'Spotube API youtube source music android open source',
          'ViMusic InnerTune android youtube music open source']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1400])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
