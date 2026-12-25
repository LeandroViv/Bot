
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''      // Respiro: que el eco de Vera se apague antes de volver a escuchar.
      setTimeout(()=>{
        if(!activo || pensando) return;
        if(usandoServidor){
          // Android: volver a grabar (el oido del servidor).
          try{ empezarGrabacion(); }catch(e){}
        }else if(SR){
          _oidoOn();
        }
      }, 500);'''
new = '''      // NO rearmo desde un timer: un rec.start() SIN gesto del usuario hace que
      // Chrome Android PIDA PERMISO de nuevo. El reconocimiento sigue vivo (no lo
      // paramos), asi que no hace falta rearmarlo.
      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }'''
assert old in s, "no encontre el finally"
s=s.replace(old,new,1)
old2 = '''    if(activo){ pintar("escuchando","te escucho…","");
      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }
      else if(SR){ _oidoOn(); } }'''
new2 = '''    if(activo){ pintar("escuchando","te escucho…");
      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} } }'''
assert old2 in s, "no encontre el watchdog"
s=s.replace(old2,new2,1)
open(p,"w",encoding="utf-8").write(s)
print("sin rearme por timer")
