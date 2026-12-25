
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

old = '''    let interino="";
    for(let i=ev.resultIndex;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) dichoAcum += res[0].transcript + " ";
      else interino += res[0].transcript;
    }'''
new = '''    // RECONSTRUYO desde TODA la lista (no acumulo): el navegador RE-EMITE
    // resultados finales -> si acumulara, el texto se duplicaria ("Bueno bueno
    // Bueno Bueno a..."). Asi queda siempre limpio.
    let final="", interino="";
    for(let i=0;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) final += res[0].transcript + " ";
      else interino += res[0].transcript;
    }
    dichoAcum = final;'''
assert old in s, "no encontre el loop de onresult"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("onresult: reconstruir (no duplicar)")
