
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''    if(hablando){ dichoAcum=""; return; }
    let interino="";
    for(let i=ev.resultIndex;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) dichoAcum += res[0].transcript + " ";
      else interino += res[0].transcript;
    }'''
new = '''    if(hablando || pensando){ return; }
    // RECONSTRUYO desde TODA la lista con _unirFinales (IDEMPOTENTE): aunque
    // Android re-emita los mismos finales, el texto NO se multiplica.
    const finales=[];
    let interino="";
    for(let i=0;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) finales.push(res[0].transcript);
      else interino = res[0].transcript;
    }
    dichoAcum = _unirFinales(finales);'''
assert old in s, "no encontre onresult"
s=s.replace(old,new,1)
old2 = '''  r.onend=()=>{
    activoRec=false;
    // El navegador corta solo cada tanto: lo rearmo mientras siga la llamada.
    if(activo && !pensando){ setTimeout(()=>{ try{ rec.start(); activoRec=true; }catch(e){} }, 250); }
  };'''
new2 = '''  r.onend=()=>{
    activoRec=false;
    // Rearmo AL TOQUE, en el MISMO tick del evento (un start() desde un timer NO
    // es gesto -> Chrome Android pide permiso; directo en el evento, no).
    if(activo && !pensando && !hablando){ _oidoOn(); }
  };'''
assert old2 in s, "no encontre onend"
s=s.replace(old2,new2,1)
old3 = '''      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }
      else if(SR){ setTimeout(()=>{ if(activo && !pensando) _oidoOn(); }, 400); }'''
new3 = '''      if(usandoServidor){ try{ empezarGrabacion(); }catch(e){} }
      else if(SR && !activoRec){ _oidoOn(); }'''
assert old3 in s, "no encontre el finally"
s=s.replace(old3,new3,1)
open(p,"w",encoding="utf-8").write(s)
print("dedup + rearme directo")
