
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# 1) Cargo el modulo de oido WebGPU antes del script principal.
old = '''const ES_ANDROID = /Android/i.test(navigator.userAgent);'''
new = '''const ES_ANDROID = /Android/i.test(navigator.userAgent);
// OIDO POR WEBGPU: si el navegador tiene WebGPU, Whisper corre en la GPU local
// (mucho mas confiable que Web Speech, que en Android se corta y transcribe mal).
let oidoGPU=null, usarGPU=false;
(async ()=>{
  try{
    if(navigator.gpu && window.OidoGPU){
      oidoGPU=window.OidoGPU.nuevo();
      usarGPU=true;
      log("oido WebGPU disponible");
    }
  }catch(e){ log("sin WebGPU: "+e.message); }
})();'''
assert old in s, "no encontre ES_ANDROID"
s=s.replace(old,new,1)

# 2) En arrancarMicro, si hay WebGPU lo uso (carga + empezar con callback).
old2 = '''  // ANDROID/WEBVIEW: oido del SERVIDOR (Whisper). Es ESTABLE; el reconocimiento
  // del navegador en Android se corta solo y re-pide permiso (eso era lo "raro").
  if((ES_ANDROID || ES_WEBVIEW) && hayMicro){
    await arrancarMicroServidor();
    return;
  }'''
new2 = '''  // WEBGPU: Whisper en la GPU del navegador (lo mas confiable). Si el celu tiene
  // WebGPU, va por aca y listo (no se corta ni re-pide permiso).
  if(usarGPU && hayMicro){
    try{
      if(!oidoGPU.listo){
        pintar("pensando","cargando oido…","warn");
        await oidoGPU.cargar();
      }
      await oidoGPU.empezar(txt=>{ if(txt && !pensando) turno(txt); });
      pill($('pOido'),$('pOidoT'),"oido GPU","ok");
      pintar("escuchando","te escucho…");
      return;
    }catch(e){ log("oido GPU fallo: "+e.message); usarGPU=false; }
  }
  // ANDROID/WEBVIEW: oido del SERVIDOR (Whisper). Es ESTABLE; el reconocimiento
  // del navegador en Android se corta solo y re-pide permiso (eso era lo "raro").
  if((ES_ANDROID || ES_WEBVIEW) && hayMicro){
    await arrancarMicroServidor();
    return;
  }'''
assert old2 in s, "no encontre el bloque android"
s=s.replace(old2,new2,1)
open(p,"w",encoding="utf-8").write(s)
print("oido GPU enganchado")
