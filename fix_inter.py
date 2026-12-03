
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''    let final="", interino="";
    for(let i=recBase;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) final += res[0].transcript + " ";
      else interino += res[0].transcript;
    }
    _nRes = ev.results.length;      // donde vamos (base del proximo turno)
    dichoAcum = final;'''
new = '''    let final="", interino="";
    for(let i=recBase;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) final += res[0].transcript + " ";
      else interino = res[0].transcript;   // el interim REPITE todo -> me quedo
    }                                       // con el ULTIMO (no los sumo)
    _nRes = ev.results.length;      // donde vamos (base del proximo turno)
    dichoAcum = final;'''
assert old in s, "no encontre el loop"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("interim: solo el ultimo")
