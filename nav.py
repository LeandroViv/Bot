
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  // ANDROID / WEBVIEW: oido del SERVIDOR (MediaRecorder -> Whisper). Pide el
  // micro UNA sola vez (dentro del gesto) y NO se muere (no usa el
  // SpeechRecognition del navegador, que en Android se corta y re-pide permiso).
  if((ES_ANDROID || ES_WEBVIEW) || !SR){
    await arrancarMicroServidor();
    return;
  }
  // ESCRITORIO: reconocimiento del navegador (instantaneo).
  if(SR){
    armarRec();
    _oidoOn();
    return;
  }
  await arrancarMicroServidor();'''
new = '''  // OIDO = el del NAVEGADOR (Web Speech), en TODOS los dispositivos. Es el que
  // andaba: transcribe EN VIVO (interimResults) sin modelo ni servidor. NO pide
  // el micro aparte: el reconocimiento maneja su propio permiso.
  if(SR){
    armarRec();
    _oidoOn();
    return;
  }
  // SOLO si el navegador NO tiene Web Speech -> oido del servidor (Whisper).
  await arrancarMicroServidor();'''
assert old in s, "no encontre el bloque"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("oido del navegador en todos")
