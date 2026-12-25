
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
# ECO en el oido del servidor: mientras Vera habla/piensa, NO acumulo audio (sino
# se transcribe la voz de Vera). El `mirar` ya mira el volumen; el problema es que
# igual se graba. Corto la grabacion al empezar a hablar y la retomo al terminar.
old = '''  const mirar=()=>{
    if(!activo){ requestAnimationFrame(mirar); return; }
    analizador.getByteTimeDomainData(datos);
    let suma=0; for(let k=0;k<datos.length;k++){ const v=(datos[k]-128)/128; suma+=v*v; }
    const rms=Math.sqrt(suma/datos.length);
    const ahoraMs=performance.now();'''
new = '''  const mirar=()=>{
    if(!activo){ requestAnimationFrame(mirar); return; }
    // ECO: mientras Vera habla (o piensa), NO grabo (sino transcribo SU voz).
    if(hablando || pensando){
      if(medRec && medRec.state==="recording"){ try{ medRec.onstop=null; medRec.stop(); }catch(e){} trozos=[]; }
      hayVoz=false; silencioDesde=0;
      requestAnimationFrame(mirar); return;
    }
    // Si Vera termino y no estoy grabando, arranco de nuevo.
    if(activo && !medRec && streamMicro){ empezarGrabacion(); }
    analizador.getByteTimeDomainData(datos);
    let suma=0; for(let k=0;k<datos.length;k++){ const v=(datos[k]-128)/128; suma+=v*v; }
    const rms=Math.sqrt(suma/datos.length);
    const ahoraMs=performance.now();'''
assert old in s, "no encontre el mirar"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("eco del servidor guardado")
