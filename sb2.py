
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['Soundbliz music streaming','Soundbliz app radio','Soundbliz']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1200])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
