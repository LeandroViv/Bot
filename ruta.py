
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  if(ES_WEBVIEW || ES_ANDROID){ await arrancarMicroServidor(); return; }'''
new = '''  // SOLO el WEBVIEW de Telegram (que re-pide permiso por el bug del cliente)
  // cae al oido del servidor. En CHROME (incluido Android) va Web Speech: es
  // INSTANTANEO y muestra el texto EN VIVO (interimResults).
  if(ES_WEBVIEW){ await arrancarMicroServidor(); return; }'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("ok")
