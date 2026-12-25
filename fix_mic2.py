
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''    if(activoRec){
      _pedirMicroLuego();     // el micro se pide DESPUES (para el barge-in)
      return;
    }'''
new = '''    if(activoRec){
      // OJO: en ANDROID NO pedimos el micro aparte. Solo uno puede usar el micro
      // a la vez: un getUserMedia le ROBA el micro al reconocimiento -> deja de
      // escuchar. (La agenda nunca lo pide, y por eso anda.) El barge-in por
      // volumen queda solo en escritorio.
      if(!ES_ANDROID && !ES_WEBVIEW) _pedirMicroLuego();
      return;
    }'''
assert old in s, "no encontre el bloque"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("android: sin getUserMedia aparte")
