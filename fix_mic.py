
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# BUG 1: no re-arrancar el reconocimiento si YA esta activo (eso re-pide permiso).
old = '''      setTimeout(()=>{
        if(!activo || pensando) return;
        if(usandoServidor){
          // Android: volver a grabar (el oido del servidor).
          try{ empezarGrabacion(); }catch(e){}
        }else if(SR){
          try{ rec.start(); activoRec=true; }catch(e){}
        }
      }, 500);'''
new = '''      setTimeout(()=>{
        if(!activo || pensando) return;
        if(usandoServidor){
          // Android: volver a grabar (el oido del servidor).
          try{ empezarGrabacion(); }catch(e){}
        }else if(SR && !activoRec){
          // OJO: solo si NO esta escuchando. Un rec.start() sobre uno ya
          // arrancado hace que el navegador RE-PIDA permiso de microfono.
          try{ rec.start(); activoRec=true; }catch(e){}
        }
      }, 500);'''
assert old in s, "no encontre el finally"
s=s.replace(old,new,1)

# BUG 1b: el watchdog tambien re-arranca -> misma guarda.
old2 = '''    if(activo){ pintar("escuchando","te escucho…","");
      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }
      else if(SR){ try{ rec.start(); activoRec=true; }catch(e){} } }'''
new2 = '''    if(activo){ pintar("escuchando","te escucho…","");
      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }
      else if(SR && !activoRec){ try{ rec.start(); activoRec=true; }catch(e){} } }'''
assert old2 in s, "no encontre el watchdog"
s=s.replace(old2,new2,1)

# BUG 1c: onend rearma solo; si ya hay otro start en camino, evitar doble.
old3 = '''    if(activo && !pensando){ setTimeout(()=>{ try{ rec.start(); activoRec=true; }catch(e){} }, 250); }'''
new3 = '''    if(activo && !pensando && !activoRec){ setTimeout(()=>{ if(!activoRec){ try{ rec.start(); activoRec=true; }catch(e){} } }, 250); }'''
assert old3 in s, "no encontre el onend"
s=s.replace(old3,new3,1)

open(p,"w",encoding="utf-8").write(s)
print("mic: guardas puestas")
