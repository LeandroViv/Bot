
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# Base del turno: desde que indice de ev.results arranca ESTE turno. Asi el texto
# no arrastra los turnos anteriores ni se duplica.
old = '''    let final="", interino="";
    for(let i=0;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) final += res[0].transcript + " ";
      else interino += res[0].transcript;
    }
    dichoAcum = final;'''
new = '''    let final="", interino="";
    for(let i=recBase;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) final += res[0].transcript + " ";
      else interino += res[0].transcript;
    }
    _nRes = ev.results.length;      // donde vamos (base del proximo turno)
    dichoAcum = final;'''
assert old in s, "no encontre el loop"
s=s.replace(old,new,1)

# Variables de base.
old2 = "let activoRec=false, silencioTimer=null, dichoAcum=\"\";"
new2 = ("let activoRec=false, silencioTimer=null, dichoAcum=\"\";\n"
        "let recBase=0, _nRes=0;    // desde que indice de resultados arranca el turno")
assert old2 in s, "no encontre las variables"
s=s.replace(old2,new2,1)

# Al cerrar el turno, la base pasa al final (el proximo turno arranca limpio).
old3 = '''function cerrarTurno(){
  if(cerrandoTurno) return;        // ya estoy cerrando este turno
  const txt=(dichoAcum||"").trim();
  dichoAcum="";'''
new3 = '''function cerrarTurno(){
  if(cerrandoTurno) return;        // ya estoy cerrando este turno
  const txt=(dichoAcum||"").trim();
  dichoAcum="";
  recBase=_nRes;                   // el proximo turno arranca desde aca'''
assert old3 in s, "no encontre cerrarTurno"
s=s.replace(old3,new3,1)

open(p,"w",encoding="utf-8").write(s)
print("base del turno")
