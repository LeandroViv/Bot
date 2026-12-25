
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''function _pttArrancar(e){
  if(e){ e.preventDefault(); }
  if(!activo || _ptt || !SR) return;
  _ptt=true;
  try{ callar(); }catch(err){}
  _oidoOn();
  pintar("escuchando","hablá… (soltá para mandar)");
  $('principal').classList.add('rojo');
}'''
new = '''function _pttArrancar(e){
  if(e){ e.preventDefault(); }
  if(!activo || _ptt || !SR) return;
  _ptt=true;
  try{ callar(); }catch(err){}
  dichoAcum="";
  // SOLO arranco si NO esta andando (como la compu: arranca 1 vez). Si ya esta
  // activo, NO hago start() (cada start() en el webview = permiso).
  if(!activoRec){ _oidoOn(); }
  pintar("escuchando","hablá… (soltá para mandar)");
  $('principal').classList.add('rojo');
}'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("ok")
