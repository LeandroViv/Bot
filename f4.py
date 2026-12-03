
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
anchor = "// Barge-in por VOLUMEN: el micro persistente mira la energia."
nueva = '''// Pide el micro DESPUES de arrancar el reconocimiento (no gasta el gesto del
// toque). Sirve solo para el barge-in por volumen; si lo niegan, no pasa nada.
async function _pedirMicroLuego(){
  try{
    if(!streamPerm){
      streamPerm = await navigator.mediaDevices.getUserMedia({audio:{
        echoCancellation:true, noiseSuppression:true, autoGainControl:true}});
    }
    pill($('pOido'),$('pOidoT'),"oído navegador","ok");
    if(streamPerm) _bargeInVolumen();
  }catch(e){ log("sin micro para barge-in: "+e.message); }
}

'''
assert anchor in s, "no encontre el anchor"
s=s.replace(anchor, nueva+anchor, 1)
open(p,"w",encoding="utf-8").write(s)
print("_pedirMicroLuego agregada")
