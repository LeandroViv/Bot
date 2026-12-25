
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  // SOLO Web Speech. PERMISO UNA VEZ: dejo UNA sesion de micro ABIERTA pero
  // SILENCIADA (track.enabled=false, NO stop()): asi el permiso del origen queda
  // CONCEDIDO y el Web Speech NO vuelve a pedirlo en cada push (Google).
  await _permisoVivo();
  if(SR){ _oidoOn(); return; }
  pintar("","este navegador no tiene oido (Web Speech)","err");
  return;
  // eslint-disable-next-line no-unreachable
  const _os = ($('oidosel')||{}).value || "auto";
  if(_os === "servidor"){ await arrancarMicroServidor(); return; }
  if(_os === "navegador" && SR){ _oidoOn(); return; }
  // AUTO: la MINI APP de Telegram (webview) maneja el permiso DISTINTO que Chrome
  // (lo pide por la app de Telegram y lo re-pide). Ahi conviene el oido del
  // SERVIDOR: pide el micro UNA vez y listo. En Chrome normal, Web Speech.
  if(_os === "auto"){
    // OIDO DE LA MINI APP = Web Speech (el del webview), instantaneo.
    // Para que NO re-pida permiso: pido el micro UNA vez (queda autorizado el
    // origen) y lo DEJO TOMADO mientras dura la charla.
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
  await arrancarMicroServidor();
}'''
new = '''  // MINI APP (webview de Telegram): oido del SERVIDOR (Whisper 'base' = 0.67s,
  // tan rapido como el navegador pero SIN pedir permiso en cada turno).
  if(ES_WEBVIEW || ES_ANDROID){ await arrancarMicroServidor(); return; }
  // COMPU (Chrome, que RECUERDA el permiso): Web Speech (instantaneo).
  if(SR){ _oidoOn(); return; }
  await arrancarMicroServidor();
}'''
assert old in s, "no encontre el bloque"
s=s.replace(old,new,1)
# Saco _permisoVivo (ya no se usa).
i=s.find("// PERMISO UNA VEZ (Google): pido el micro UNA vez")
j=s.find("// UNICO lugar que arranca el reconocimiento.", i)
if i>0 and j>i:
    s=s[:i]+s[j:]; print("borrada _permisoVivo")
open(p,"w",encoding="utf-8").write(s)
print("miniapp -> servidor, compu -> webspeech")
