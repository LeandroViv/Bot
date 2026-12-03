
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  if(SR){
    // PERMISO UNA VEZ: pedimos el micro UNA vez (dentro del gesto), lo SOLTAMOS
    // enseguida (no lo dejamos tomado) y marcamos el sitio como autorizado. Con
    // el permiso concedido a nivel SITIO, los rec.start() del reconocimiento ya
    // NO vuelven a pedirlo. (Si ya estaba autorizado, no hace nada.)
    await _calentarPermiso();
    armarRec();
    _oidoOn();
    return;
  }'''
new = '''  if(SR){
    // COMO LA AGENDA (que NO re-pide permiso): arrancamos el reconocimiento del
    // navegador y NADA MAS. NO llamamos getUserMedia (eso disparaba el permiso
    // por turno en Chrome Android).
    armarRec();
    _oidoOn();
    return;
  }'''
assert old in s, "no encontre arrancarMicro"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("sin _calentarPermiso")
