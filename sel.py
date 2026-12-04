
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''<div class="fila" style="display:flex;gap:8px;justify-content:center;font-size:12px;color:#8b93a1;flex-wrap:wrap"><label>voz <select id="vozsel"'''
new = '''<div class="fila" style="display:flex;gap:8px;justify-content:center;font-size:12px;color:#8b93a1;flex-wrap:wrap"><label>oído <select id="oidosel" style="background:#161a21;color:#eef1f6;border:1px solid #2a3140;border-radius:8px;padding:6px 8px"><option value="auto">auto</option><option value="navegador">navegador (en vivo)</option><option value="servidor">servidor (Whisper)</option></select></label><label>voz <select id="vozsel"'''
assert old in s, "no encontre el selector"
s=s.replace(old,new,1)
old2 = '''  if(SR){
    armarRec();
    _oidoOn();
    return;
  }
  // SOLO si el navegador NO tiene Web Speech -> oido del servidor (Whisper).
  await arrancarMicroServidor();'''
new2 = '''  const _os = ($('oidosel')||{}).value || "auto";
  if(_os === "servidor"){ await arrancarMicroServidor(); return; }
  if(_os === "navegador" && SR){ armarRec(); _oidoOn(); return; }
  if(SR){ armarRec(); _oidoOn(); return; }
  await arrancarMicroServidor();'''
assert old2 in s, "no encontre arrancarMicro"
s=s.replace(old2,new2,1)
open(p,"w",encoding="utf-8").write(s)
print("selector de oido")
