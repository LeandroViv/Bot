
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
# Si lo reconocido es CASI TODO eco (o corto y coincide), lo descarto. Si es
# largo, probablemente tiene TU voz mezclada -> lo dejo (no te como el turno).
old = '''    // ECO 3: si lo reconocido es CASI lo que dijo Vera, es eco: lo descarto.
    const _nuevo=(dichoAcum+" "+interino).trim().toLowerCase();
    if(_nuevo && ultimaVera && _ecoDeVera(_nuevo, ultimaVera)){ dichoAcum=""; return; }'''
new = '''    // ECO 3: si lo reconocido es CASI TODO lo que dijo Vera, es eco -> descarto.
    // Si es LARGO, probablemente tiene TU voz mezclada -> lo dejo (no te corto).
    const _nuevo=(dichoAcum+" "+interino).trim().toLowerCase();
    if(_nuevo && ultimaVera){
      const _pal=_nuevo.split(/\\s+/).filter(Boolean).length;
      if(_pal<=8 && _ecoDeVera(_nuevo, ultimaVera)){ dichoAcum=""; return; }
    }'''
assert old in s, "no encontre eco3"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("eco3 afinado")
