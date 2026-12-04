
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
# arrancarMicro: SOLO Web Speech. Saco la opcion "servidor" y el getUserMedia.
old = '''  const _os = ($('oidosel')||{}).value || "auto";
  if(_os === "servidor"){ await arrancarMicroServidor(); return; }
  if(_os === "navegador" && SR){ _oidoOn(); return; }
  // AUTO: la MINI APP de Telegram (webview) maneja el permiso DISTINTO que Chrome
  // (lo pide por la app de Telegram y lo re-pide). Ahi conviene el oido del
  // SERVIDOR: pide el micro UNA vez y listo. En Chrome normal, Web Speech.
  if(_os === "auto"){
    if(SR){
      // PERMISO UNA VEZ: en el webview de Telegram el Web Speech RE-PIDE permiso
      // en cada start(). La unica forma: dejar UNA sesion de micro ABIERTA (el
      // origen queda autorizado). Pido el micro UNA vez y lo MANTENGO abierto;
      // el Web Speech usa el mismo permiso.
      try{
        if(!streamPerm){
          streamPerm = await navigator.mediaDevices.getUserMedia({audio:{
            echoCancellation:true, noiseSuppression:true, autoGainControl:true}});
        }
        pill($('pOido'),$('pOidoT'),"micro ok","ok");
      }catch(e){
        log("sin micro: "+e.message);
        pill($('pOido'),$('pOidoT'),"micro bloqueado","err");
      }
      _oidoOn();
      return;
    }
  }
  await arrancarMicroServidor();'''
new = '''  // OIDO = SOLO Web Speech (el del navegador). Sin Whisper ni servidor.
  if(SR){ _oidoOn(); return; }
  pintar("","este navegador no tiene oído (Web Speech)","err");'''
assert old in s, "no encontre arrancarMicro"
s=s.replace(old,new,1)
# Saco las llamadas a empezarGrabacion del finally y watchdog.
s=s.replace("      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }\n","",1)
s=s.replace("      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }\n","",1)
s=s.replace("      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }","",1)
s=s.replace("      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} } }","}",1)
open(p,"w",encoding="utf-8").write(s)
print("arrancarMicro solo Web Speech")
