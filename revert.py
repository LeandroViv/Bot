
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  // SOLO el WEBVIEW de Telegram (que re-pide permiso por el bug del cliente)
  // cae al oido del servidor. En CHROME (incluido Android) va Web Speech: es
  // INSTANTANEO y muestra el texto EN VIVO (interimResults).
  if(ES_WEBVIEW){ await arrancarMicroServidor(); return; }'''
new = '''  // ANDROID (Chrome o webview): oido del SERVIDOR -> NO re-pide permiso (era el
  // unico camino que andaba bien). OJO: NO mandar Android a Web Speech: ahi
  // Chrome vuelve a pedir permiso (por eso se saco).
  if(ES_WEBVIEW || ES_ANDROID){ await arrancarMicroServidor(); return; }'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("revertido")
