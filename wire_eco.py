
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# Cuando Vera EMPIEZA a hablar -> mudo el oido GPU (para no escucharse).
# Cuando TERMINA (o la corto) -> lo reactivo.
old = '''      u.onstart=()=>{ hablando=true; pintar("hablando","hablando…"); };'''
new = '''      u.onstart=()=>{ hablando=true; if(oidoGPU) oidoGPU.callar(); pintar("hablando","hablando…"); };'''
assert old in s, "no encontre u.onstart"
s=s.replace(old,new,1)

old2 = '''    const terminar=()=>{ if(terminado) return; terminado=true; decirFin=null; hablando=false; med.voz=(ahora()-t)/1000; medir(); res(); };'''
new2 = '''    const terminar=()=>{ if(terminado) return; terminado=true; decirFin=null; hablando=false; if(oidoGPU) oidoGPU.seguir(); med.voz=(ahora()-t)/1000; medir(); res(); };'''
assert old2 in s, "no encontre terminar navegador"
s=s.replace(old2,new2,1)

old3 = '''  const terminar=()=>{
    if(terminado) return; terminado=true; decirFin=null;
    hablando=false; med.voz=(ahora()-t)/1000; medir(); res();
  };'''
new3 = '''  const terminar=()=>{
    if(terminado) return; terminado=true; decirFin=null;
    hablando=false; if(oidoGPU) oidoGPU.seguir(); med.voz=(ahora()-t)/1000; medir(); res();
  };'''
assert old3 in s, "no encontre terminar piper"
s=s.replace(old3,new3,1)

# En el arranque de la voz (Web Audio / audio), tambien mudo.
old4 = '''            hablando=true; pintar("hablando","hablando…");
            src.start(0);'''
new4 = '''            hablando=true; if(oidoGPU) oidoGPU.callar(); pintar("hablando","hablando…");
            src.start(0);'''
assert old4 in s, "no encontre el src.start"
s=s.replace(old4,new4,1)

old5 = '''        a.onplay=()=>{ hablando=true; pintar("hablando","hablando…"); };'''
new5 = '''        a.onplay=()=>{ hablando=true; if(oidoGPU) oidoGPU.callar(); pintar("hablando","hablando…"); };'''
assert old5 in s, "no encontre a.onplay"
s=s.replace(old5,new5,1)

# Y en callar() global (barge-in), reactivo el oido.
old6 = '''  if(decirFin){ const _f=decirFin; decirFin=null; try{ _f(); }catch(e){} }'''
new6 = '''  if(decirFin){ const _f=decirFin; decirFin=null; try{ _f(); }catch(e){} }
  if(oidoGPU) oidoGPU.seguir();   // reactivo el oido GPU (dejo de ignorar)'''
assert old6 in s, "no encontre el decirFin"
s=s.replace(old6,new6,1)

open(p,"w",encoding="utf-8").write(s)
print("eco GPU enganchado")
