
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  const _os = ($('oidosel')||{}).value || "auto";
  if(_os === "servidor"){ await arrancarMicroServidor(); return; }
  if(_os === "navegador" && SR){ _oidoOn(); return; }'''
new = '''  // SOLO Web Speech: sin Whisper, sin servidor, sin getUserMedia.
  if(SR){ _oidoOn(); return; }
  pintar("","este navegador no tiene oido (Web Speech)","err");
  return;
  // eslint-disable-next-line no-unreachable
  const _os = ($('oidosel')||{}).value || "auto";
  if(_os === "servidor"){ await arrancarMicroServidor(); return; }
  if(_os === "navegador" && SR){ _oidoOn(); return; }'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("ok")
