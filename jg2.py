
\"\"\"Jango: buscar info en la web sobre su API y como sacar el audio.\"\"\"
import sys
sys.path.insert(0,'/workspace/tgbot')
import cerebro
for c in ['jango.com api public developers music stream',
          'jango music player mp3 url stream format',
          'jango.com blocked cloudflare bypass api']:
    print('='*70); print('Q:',c)
    try: print(cerebro.buscar_web(c)[:1200])
    except Exception as e: print('ERR',repr(e)[:80])
    print()
