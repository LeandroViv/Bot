
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''// ---------------- BOTONES ----------------
$('principal').onclick=async()=>{
  if(!activo){ await iniciarLlamada(true); }
  else{ terminarLlamada(); }
};'''
new = '''// ---------------- BOTONES ----------------
$('principal').onclick=async()=>{
  if(!activo){ await iniciarLlamada(true); }
  else{ terminarLlamada(); }
};

// PUSH-TO-TALK: mantener APRETADO -> habla; SOLTAR -> manda. CLAVE: el
// rec.start() sale DENTRO del gesto (el toque) -> el webview de Telegram NO
// vuelve a pedir permiso (un start() automatico si lo pide).
let _ptt=false;
function _pttArrancar(e){
  if(e){ e.preventDefault(); }
  if(!activo || _ptt || !SR) return;
  _ptt=true;
  try{ callar(); }catch(err){}
  _oidoOn();
  pintar("escuchando","hablá… (soltá para mandar)");
  $('principal').classList.add('rojo');
}
function _pttSoltar(e){
  if(e){ e.preventDefault(); }
  if(!_ptt) return;
  _ptt=false;
  $('principal').classList.remove('rojo');
  cerrarTurno();
}
{
  const b=$('principal');
  b.addEventListener('pointerdown', _pttArrancar);
  b.addEventListener('pointerup', _pttSoltar);
  b.addEventListener('pointercancel', _pttSoltar);
  b.addEventListener('pointerleave', _pttSoltar);
}'''
assert old in s, "no encontre los botones"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("push-to-talk")
