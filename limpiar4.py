
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
s=s.replace("      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }\n","",1)
s=s.replace("      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }\n","",1)
s=s.replace("      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }","",1)
open(p,"w",encoding="utf-8").write(s)
print("refs limpiadas")
