
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  r.onend=()=>{
    activoRec=false;
    // COMO LA AGENDA: NO rearmo. Cada start() en el webview de Telegram vuelve a
    // PEDIR PERMISO. Con continuous=true el reconocimiento se mantiene; si el
    // navegador lo corta, se reanuda solo al empezar TU turno (gesto o fin de
    // Vera), no con un timer.
  };'''
new = '''  r.onend=()=>{
    activoRec=false;
    // REARMO EL MISMO objeto (NO lo recreo) para que el oido NUNCA se muera:
    // asi queda vivo toda la llamada, igual que en la compu. Como dejo el micro
    // ABIERTO (silenciado), el rearme NO re-pide permiso.
    if(activo && !pensando && !hablando){
      setTimeout(()=>{ try{ r.start(); activoRec=true; }catch(e){} }, 150);
    }
  };'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("ok")
