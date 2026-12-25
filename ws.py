
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# Saco el bloque de WebGPU (no lo usamos mas: colgaba).
old_gpu = '''// OIDO POR WEBGPU: si el navegador tiene WebGPU, Whisper corre en la GPU local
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
})();
'''
assert old_gpu in s, "no encontre el bloque GPU"
s=s.replace(old_gpu,"",1)

# arrancarMicro: WEB SPEECH primero (como la agenda), en TODOS los dispositivos.
old = '''  // WEBGPU: Whisper en la GPU del navegador (lo mas confiable). Si el celu tiene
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
  }
  // ESCRITORIO: oido del navegador (instantaneo) + barge-in por volumen.
  if(SR){
    armarRec();
    try{ rec.start(); activoRec=true; }catch(e){ log("oido navegador fallo: "+e.message); rec=null; }
    if(activoRec){ _bargeInVolumen(); return; }
  }
  // Sin reconocimiento (o no arranco) -> oido del SERVIDOR.
  await arrancarMicroServidor();'''
new = '''  // OIDO = WEB SPEECH API (el del NAVEGADOR): instantaneo, no baja modelo, no
  // cuelga. Es el mismo que usa el dictado de la agenda (que anda en el celu).
  // Va PRIMERO en todos los dispositivos.
  if(SR){
    armarRec();
    try{ rec.start(); activoRec=true; }catch(e){ log("oido navegador fallo: "+e.message); rec=null; }
    if(activoRec){
      if(hayMicro) _bargeInVolumen();     // barge-in si tenemos el micro abierto
      return;
    }
  }
  // Si el navegador NO tiene Web Speech -> oido del SERVIDOR (Whisper).
  await arrancarMicroServidor();'''
assert old in s, "no encontre el bloque de arrancarMicro"
s=s.replace(old,new,1)

# Saco el <script> de oido_gpu.js (ya no se usa).
s=s.replace('<script src="/oido_gpu.js"></script>\n',"",1)

# Saco las llamadas a oidoGPU.callar()/seguir() (ya no existe el objeto).
s=s.replace(" if(oidoGPU) oidoGPU.callar();","")
s=s.replace(" if(oidoGPU) oidoGPU.seguir();","")
s=s.replace("  if(oidoGPU) oidoGPU.seguir();   // reactivo el oido GPU (dejo de ignorar)\n","")

open(p,"w",encoding="utf-8").write(s)
print("web speech como oido principal")
