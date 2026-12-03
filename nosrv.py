
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  if(SR){
    armarRec();
    _oidoOn();
    if(activoRec){
      // Barge-in por volumen: solo en ESCRITORIO. En el celular NO pedimos el
      // micro (es justo lo que rompia todo). El oido sigue andando igual.
      return;   // NO pedimos el micro aparte: el reconocimiento ya tiene el suyo
    }
  }
  // Sin soporte (o no arranco) -> oido del SERVIDOR (Whisper), que si necesita el micro.
  await arrancarMicroServidor();'''
new = '''  if(SR){
    armarRec();
    _oidoOn();
    // SIEMPRE volvemos si hay Web Speech. NUNCA caemos al oido del SERVIDOR (que
    // hace getUserMedia = PIDE PERMISO). Antes, si _oidoOn() no arrancaba (Vera
    // hablando/pensando), caia al servidor -> permiso cada vez. ESO era.
    return;
  }
  // SOLO si el navegador NO tiene Web Speech -> oido del servidor (Whisper).
  await arrancarMicroServidor();'''
assert old in s, "no encontre el bloque"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("android: nunca al servidor")
