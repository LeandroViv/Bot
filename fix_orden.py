
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

old = '''  // PERMISO UNA SOLA VEZ: al arrancar la llamada (dentro del gesto) pedimos el
  // microfono. Se guarda en streamPerm y se reusa para TODO: nunca se vuelve a
  // pedir. Si no lo dan, igual seguimos (no trabamos la llamada).
  let hayMicro = false;
  try{
    if(!streamPerm){
      streamPerm = await navigator.mediaDevices.getUserMedia({audio:{
        echoCancellation:true, noiseSuppression:true, autoGainControl:true}});
    }
    hayMicro = !!streamPerm;
    pill($('pOido'),$('pOidoT'),"micro ok","ok");
  }catch(e){
    log("sin micro: "+e.message);
    pill($('pOido'),$('pOidoT'),"micro bloqueado","err");
  }

  // OIDO = WEB SPEECH API (el del navegador): instantaneo, no baja modelo, no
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

new = '''  // CLAVE (lo que hace la agenda, que en el celu SI anda): el reconocimiento
  // del navegador tiene que arrancar PRIMERO y SINCRONICO, DENTRO del gesto
  // (tocar Hablar/Atender). Si antes haces `await getUserMedia(...)`, el gesto se
  // "gasta" y Android RECHAZA el rec.start() -> no escucha ni escribe.
  if(SR){
    armarRec();
    try{ rec.start(); activoRec=true; }
    catch(e){ log("oido navegador fallo: "+e.message); rec=null; }
    if(activoRec){
      _pedirMicroLuego();       // el micro se pide DESPUES (para el barge-in)
      return;
    }
  }
  // Si el navegador NO tiene Web Speech -> oido del SERVIDOR (Whisper), que SI
  // necesita el micro (y ahi si lo pedimos con await).
  await arrancarMicroServidor();'''
assert old in s, "no encontre arrancarMicro"
s=s.replace(old,new,1)

# Nueva funcion: pide el micro DESPUES de arrancar el reconocimiento (no bloquea
# ni gasta el gesto). Solo sirve para el barge-in por volumen.
anchor = '''// Barge-in por VOLUMEN: el micro persistente mira la energia.'''
nueva = '''// Pide el micro DESPUES de arrancar el reconocimiento (no gasta el gesto).
// Sirve solo para el barge-in por volumen; si lo niegan, no pasa nada.
async function _pedirMicroLuego(){
  try{
    if(!streamPerm){
      streamPerm = await navigator.mediaDevices.getUserMedia({audio:{
        echoCancellation:true, noiseSuppression:true, autoGainControl:true}});
    }
    pill($('pOido'),$('pOidoT'),"oído navegador","ok");
    if(streamPerm) _bargeInVolumen();
  }catch(e){
    log("sin micro para barge-in: "+e.message);
  }
}

// Barge-in por VOLUMEN: el micro persistente mira la energia.'''
assert anchor in s, "no encontre el anchor"
s=s.replace(anchor,nueva,1)

open(p,"w",encoding="utf-8").write(s)
print("orden corregido: rec.start sincronico primero")
