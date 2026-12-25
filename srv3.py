
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''      if(medRec && medRec.state==="recording"){ try{ medRec.onstop=null; medRec.stop(); }catch(e){} trozos=[]; }
      hayVoz=false; silencioDesde=0;'''
new = '''      if(medRec && medRec.state==="recording"){ try{ medRec.onstop=null; medRec.stop(); }catch(e){} }
      medRec=null; trozos=[];
      hayVoz=false; silencioDesde=0;'''
assert old in s
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("medRec=null")
