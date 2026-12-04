
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# Al TERMINAR de decir: guardo lo dicho y quedo sordo 2.5s (el eco llega tarde).
old = '''    const terminar=()=>{ if(terminado) return; terminado=true; decirFin=null; hablando=false; med.voz=(ahora()-t)/1000; medir(); res(); };'''
new = '''    const terminar=()=>{ if(terminado) return; terminado=true; decirFin=null; hablando=false; ultimaVera=txt; sordoHasta=Date.now()+2500; med.voz=(ahora()-t)/1000; medir(); res(); };'''
assert old in s, "no encontre terminar navegador"
s=s.replace(old,new,1)

old2 = '''  const terminar=()=>{
    if(terminado) return; terminado=true; decirFin=null;
    hablando=false; med.voz=(ahora()-t)/1000; medir(); res();
  };'''
new2 = '''  const terminar=()=>{
    if(terminado) return; terminado=true; decirFin=null;
    hablando=false; ultimaVera=txt; sordoHasta=Date.now()+2500;
    med.voz=(ahora()-t)/1000; medir(); res();
  };'''
assert old2 in s, "no encontre terminar piper"
s=s.replace(old2,new2,1)

# En callar() (barge-in): igual, quedo sordo un toque.
old3 = '''  if(oidoGPU) oidoGPU.seguir();   // reactivo el oido GPU (dejo de ignorar)'''
if old3 in s: s=s.replace(old3,"",1)

open(p,"w",encoding="utf-8").write(s)
print("sordera activada")
