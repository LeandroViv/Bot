
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  r.onend=()=>{
    activoRec=false;
    // Chrome Android corta el reconocimiento solo cada tanto. Lo REARMO (es
    // seguro: el stream vive -> NO re-pide permiso).
    if(activo && !pensando && !hablando){ setTimeout(()=>{ _oidoOn(); }, 300); }
  };'''
new = '''  r.onend=()=>{
    activoRec=false;
    // Chrome Android corta el reconocimiento solo cada tanto. Lo REARMO AL TOQUE
    // (sin setTimeout: un start() desde un timer NO es gesto -> pide permiso).
    if(activo && !pensando && !hablando){ _oidoOn(); }
  };'''
assert old in s, "no encontre onend"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("rearme directo")
