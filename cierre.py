
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''    if(_ultimoTxt && _ultimoCambio && (Date.now()-_ultimoCambio) > 450){'''
new = '''    // CIERRE POR TEXTO: tiene que ser MAYOR que lo que tarda el parcial (~1s con
    // Whisper en CPU). Si es menor, cierra ANTES de que llegue el proximo parcial
    // -> no se ve el texto en vivo. 2.2s = seguro.
    if(_ultimoTxt && _ultimoCambio && (Date.now()-_ultimoCambio) > 2200){'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("cierre 2.2s")
