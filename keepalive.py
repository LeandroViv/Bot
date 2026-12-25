
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  if(SR){
    // COMO LA AGENDA (que NO re-pide permiso): arrancamos el reconocimiento del
    // navegador y NADA MAS. NO llamamos getUserMedia (eso disparaba el permiso
    // por turno en Chrome Android).
    armarRec();
    _oidoOn();
    return;
  }'''
new = '''  if(SR){
    // PERMISO UNA VEZ: tomo el micro (dentro del gesto) y lo DEJO TOMADO. Con el
    // micro EN USO, Chrome Android no vuelve a pedir permiso en los start().
    await _tomarMicro();
    armarRec();
    _oidoOn();
    return;
  }'''
assert old in s, "no encontre arrancarMicro"
s=s.replace(old,new,1)
anchor = "// UNICO lugar que arranca el reconocimiento."
helper = '''// Toma el micro UNA vez (dentro del gesto) y lo DEJA TOMADO. Con el micro en
// uso, Chrome Android no vuelve a pedir permiso en cada start().
let _microTomado=null;
async function _tomarMicro(){
  if(_microTomado) return;
  try{
    _microTomado = await navigator.mediaDevices.getUserMedia({audio:{
      echoCancellation:true, noiseSuppression:true, autoGainControl:true}});
    pill($('pOido'),$('pOidoT'),"micro ok","ok");
  }catch(e){
    log("permiso micro: "+e.message);
    pill($('pOido'),$('pOidoT'),"micro bloqueado","err");
  }
}

// UNICO lugar que arranca el reconocimiento.'''
assert anchor in s, "no encontre el anchor"
s=s.replace(anchor,helper,1)
open(p,"w",encoding="utf-8").write(s)
print("micro tomado")
