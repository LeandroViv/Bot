
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  r.onend=()=>{
    activoRec=false;
    // El navegador corta solo cada tanto. Lo rearmo SOLO si sigue la llamada y es
    // TU turno (no mientras Vera habla/piensa). Un solo lugar lo arranca.
    if(activo && !pensando && !hablando){ setTimeout(()=>{ _oidoOn(); }, 300); }
  };'''
new = '''  r.onend=()=>{
    activoRec=false;
    // COMO LA AGENDA: NO rearmo aca. Rearmar en onend es lo que hacia que Chrome
    // Android RE-PIDA permiso (cada rec.start() = permiso nuevo). Se vuelve a
    // arrancar SOLO al empezar TU turno, en un unico lugar.
  };'''
assert old in s, "no encontre onend"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("onend: sin rearme")
