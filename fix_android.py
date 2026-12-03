
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

old = '''async function arrancarMicro(){
  // LA DIFERENCIA CON LA AGENDA (que en el celular SI anda): la agenda NUNCA
  // pide getUserMedia; solo usa el reconocimiento del navegador, que maneja su
  // PROPIO permiso de micro. La charla pedia getUserMedia y ESO es lo que se
  // bloqueaba en el telefono (y encima tumbaba el reconocimiento). Asi que en
  // el camino normal NO pedimos el micro: arrancamos el oido, como la agenda.
  if(SR){
    armarRec();
    try{ rec.start(); activoRec=true; }
    catch(e){ log("no pude arrancar el oido del navegador: "+e.message); rec=null; }
    if(activoRec){
      // Barge-in por volumen: solo en ESCRITORIO. En el celular NO pedimos el
      // micro (es justo lo que rompia todo). El oido sigue andando igual.
      if(!ES_ANDROID && !ES_WEBVIEW) _bargeInVolumenOpcional();
      return;
    }
  }
  // Sin soporte (o no arranco) -> oido del SERVIDOR (Whisper), que si necesita el micro.
  await arrancarMicroServidor();
}'''

new = '''async function arrancarMicro(){
  // PERMISO UNA SOLA VEZ: al arrancar la llamada (dentro del gesto) pedimos el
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
  await arrancarMicroServidor();
}'''
assert old in s, "no encontre arrancarMicro"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("arrancarMicro: permiso una vez + Android por servidor")
