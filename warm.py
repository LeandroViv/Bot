
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

old = '''  const _os = ($('oidosel')||{}).value || "auto";
  if(_os === "servidor"){ await arrancarMicroServidor(); return; }
  if(_os === "navegador" && SR){ armarRec(); _oidoOn(); return; }
  if(SR){ armarRec(); _oidoOn(); return; }
  await arrancarMicroServidor();'''

new = '''  const _os = ($('oidosel')||{}).value || "auto";
  if(_os === "servidor"){ await arrancarMicroServidor(); return; }
  if(SR){
    // PERMISO UNA VEZ: pedimos el micro UNA vez (dentro del gesto), lo SOLTAMOS
    // enseguida (no lo dejamos tomado) y marcamos el sitio como autorizado. Con
    // el permiso concedido a nivel SITIO, los rec.start() del reconocimiento ya
    // NO vuelven a pedirlo. (Si ya estaba autorizado, no hace nada.)
    await _calentarPermiso();
    armarRec();
    _oidoOn();
    return;
  }
  await arrancarMicroServidor();'''
assert old in s, "no encontre arrancarMicro"
s=s.replace(old,new,1)

# Funcion: pide el micro una vez y lo suelta. Recuerda que ya se hizo.
anchor = "// Barge-in por volumen OPCIONAL (escritorio)."
helper = '''// PERMISO UNA VEZ: pide el microfono (dentro del gesto) y lo SUELTA al toque.
// Asi el sitio queda AUTORIZADO (permiso a nivel sitio) y el reconocimiento ya
// no vuelve a pedirlo. Se hace UNA sola vez por sesion.
let _permCalentado=false;
async function _calentarPermiso(){
  if(_permCalentado) return;
  _permCalentado=true;
  try{
    const st=await navigator.mediaDevices.getUserMedia({audio:true});
    // Lo suelto enseguida: el reconocimiento necesita el micro libre.
    st.getTracks().forEach(t=>{ try{ t.stop(); }catch(e){} });
    pill($('pOido'),$('pOidoT'),"micro ok","ok");
  }catch(e){
    log("permiso micro: "+e.message);
    pill($('pOido'),$('pOidoT'),"micro bloqueado","err");
  }
}

// Barge-in por volumen OPCIONAL (escritorio).'''
assert anchor in s, "no encontre el anchor"
s=s.replace(anchor,helper,1)
open(p,"w",encoding="utf-8").write(s)
print("calentar permiso")
