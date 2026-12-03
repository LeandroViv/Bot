
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
# Reemplazo los rec.start() sueltos por _oidoOn() (un solo lugar, sin re-pedir).
reps = [
 ('''    if(activo && !pensando && !activoRec){ setTimeout(()=>{ if(!activoRec){ try{ rec.start(); activoRec=true; }catch(e){} } }, 250); }''',
  '''    if(activo && !pensando){ setTimeout(()=>{ _oidoOn(); }, 250); }'''),
 ('''  else if(activo && !activoRec){ try{ rec.start(); activoRec=true; }catch(e){} }''',
  '''  else if(activo){ _oidoOn(); }'''),
 ('''        }else if(SR && !activoRec){
          // OJO: solo si NO esta escuchando. Un rec.start() sobre uno ya
          // arrancado hace que el navegador RE-PIDA permiso de microfono.
          try{ rec.start(); activoRec=true; }catch(e){}
        }''',
  '''        }else if(SR){ _oidoOn(); }'''),
 ('''      else if(SR && !activoRec){ try{ rec.start(); activoRec=true; }catch(e){} } }''',
  '''      else if(SR){ _oidoOn(); } }'''),
 ('''  else if(SR){ try{ rec.start(); activoRec=true; }catch(e){} }''',
  '''  else if(SR){ _oidoOn(); }'''),
]
for a,b in reps:
    if a in s:
        s=s.replace(a,b,1); print("ok:", a.strip()[:40])
    else:
        print("NO:", a.strip()[:40])
open(p,"w",encoding="utf-8").write(s)
