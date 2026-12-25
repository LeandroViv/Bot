
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# BUG: cerrarTurno se disparaba VARIAS veces (timer + rearmes) -> mandaba la
# misma frase repetida. Ahora: candado para que mande UNA sola vez por frase.
old = '''function cerrarTurno(){
  const txt=(dichoAcum||"").trim();
  dichoAcum="";
  vivoFin();          // saco la burbuja en vivo: el turno pone la definitiva
  if(txt && !pensando) turno(txt);
  else if(activo && !activoRec){ try{ rec.start(); activoRec=true; }catch(e){} }
}'''
new = '''let cerrandoTurno=false;
function cerrarTurno(){
  if(cerrandoTurno) return;        // ya estoy cerrando este turno
  const txt=(dichoAcum||"").trim();
  dichoAcum="";
  vivoFin();          // saco la burbuja en vivo: el turno pone la definitiva
  if(txt && !pensando){
    cerrandoTurno=true;
    try{ turno(txt); }finally{ cerrandoTurno=false; }
  }
  else if(activo && !activoRec){ try{ rec.start(); activoRec=true; }catch(e){} }
}'''
assert old in s, "no encontre cerrarTurno"
s=s.replace(old,new,1)

# Y en onresult, si ya estoy cerrando, no rearmo el timer (evita el disparo multiple).
old2 = '''    if(silencioTimer) clearTimeout(silencioTimer);
    silencioTimer = setTimeout(cerrarTurno, 1400);'''
new2 = '''    if(cerrandoTurno) return;   // no rearmo mientras cierro
    if(silencioTimer) clearTimeout(silencioTimer);
    silencioTimer = setTimeout(cerrarTurno, 1400);'''
assert old2 in s, "no encontre el timer"
s=s.replace(old2,new2,1)

open(p,"w",encoding="utf-8").write(s)
print("cerrarTurno: candado puesto")
