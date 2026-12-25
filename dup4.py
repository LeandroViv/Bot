
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  if(silencioTimer){ clearTimeout(silencioTimer); silencioTimer=null; }
  dichoAcum="";
  vivoFin();
}'''
new = '''  if(silencioTimer){ clearTimeout(silencioTimer); silencioTimer=null; }
  dichoAcum="";
  recBase=_nRes;
  vivoFin();
}'''
assert old in s, "no encontre pararOido"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("pararOido resetea base")
