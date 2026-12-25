
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  // SOLO Web Speech: sin Whisper, sin servidor, sin getUserMedia.
  if(SR){ _oidoOn(); return; }
  pintar("","este navegador no tiene oido (Web Speech)","err");
  return;'''
new = '''  // SOLO Web Speech. PERMISO UNA VEZ: dejo UNA sesion de micro ABIERTA pero
  // SILENCIADA (track.enabled=false, NO stop()): asi el permiso del origen queda
  // CONCEDIDO y el Web Speech NO vuelve a pedirlo en cada push (Google).
  await _permisoVivo();
  if(SR){ _oidoOn(); return; }
  pintar("","este navegador no tiene oido (Web Speech)","err");
  return;'''
assert old in s, "no encontre el cortocircuito"
s=s.replace(old,new,1)
# Funcion _permisoVivo: pide el micro UNA vez y lo deja silenciado (no lo suelta).
anchor = "// UNICO lugar que arranca el reconocimiento."
helper = '''// PERMISO UNA VEZ (Google): pido el micro UNA vez y lo dejo ABIERTO pero
// SILENCIADO (enabled=false). Asi NO libero el hardware ni el permiso -> el
// Web Speech no vuelve a pedir permiso en cada push. Nunca hago track.stop().
let _permStream=null;
async function _permisoVivo(){
  if(_permStream) return;
  try{
    _permStream = await navigator.mediaDevices.getUserMedia({audio:true});
    _permStream.getAudioTracks().forEach(t=>{ t.enabled=false; });  // silenciado
    pill($('pOido'),$('pOidoT'),"micro ok","ok");
  }catch(e){ log("permiso micro: "+e.message); }
}

// UNICO lugar que arranca el reconocimiento.'''
assert anchor in s, "no encontre el anchor"
s=s.replace(anchor,helper,1)
open(p,"w",encoding="utf-8").write(s)
print("permiso vivo silenciado")
