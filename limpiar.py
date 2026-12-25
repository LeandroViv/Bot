
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''// Barge-in por volumen OPCIONAL (escritorio). Pide el micro en SEGUNDO PLANO,
// sin await y SIN marcar error: si el navegador lo concede, mira la energia y
// corta a Vera cuando hablas encima; si no, no pasa nada (el oido sigue).
function _bargeInVolumenOpcional(){
  if(!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
  navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,
      noiseSuppression:true,autoGainControl:true}})
    .then(st=>{ streamPerm=st; _bargeInVolumen(); })
    .catch(()=>{ /* silencioso: sin barge-in por volumen, pero el oido anda */ });
}

'''
assert old in s, "no encontre la funcion huerfana"
s=s.replace(old,"",1)
open(p,"w",encoding="utf-8").write(s)
print("huerfana limpiada")
