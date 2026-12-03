
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  if(ES_WEBVIEW || ES_ANDROID){ await arrancarMicroServidor(); return; }
  // COMPU (Chrome, que RECUERDA el permiso): Web Speech (instantaneo).
  if(SR){ _oidoOn(); return; }
  await arrancarMicroServidor();'''
new = '''  // OIDO = Web Speech (el del NAVEGADOR) en todos. La pagina es PWA INSTALABLE:
  // el permiso se recuerda por ORIGEN (se pide UNA vez). Es INSTANTANEO.
  if(SR){ _oidoOn(); return; }
  await arrancarMicroServidor();'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("ok")
