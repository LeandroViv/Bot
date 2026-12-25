
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''$('principal').onclick=async()=>{
  if(!activo){ await iniciarLlamada(true); }
  else{ terminarLlamada(); }
};'''
new = '''$('principal').onclick=async()=>{
  // El click SOLO inicia la llamada. Cuando esta activa, manda el push-to-talk
  // (mantener apretado); para cortar esta el boton "cortar".
  if(!activo){ await iniciarLlamada(true); }
};'''
assert old in s, "no encontre el onclick"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("onclick solo inicia")
