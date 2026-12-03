
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  medRec.ondataavailable=e=>{ if(e.data.size) trozos.push(e.data); };
  medRec.onstop=()=>{ procesarTurno(); };
  try{ medRec.start(250); }catch(e){ try{ medRec.start(); }catch(e2){ log("no pude grabar: "+e2.message); } }
}'''
new = '''  medRec.ondataavailable=e=>{ if(e.data.size) trozos.push(e.data); };
  medRec.onstop=()=>{ procesarTurno(); };
  try{ medRec.start(250); }catch(e){ try{ medRec.start(); }catch(e2){ log("no pude grabar: "+e2.message); } }
  _enVivoArrancar();
}

// TRANSCRIPCION EN VIVO: cada ~1.2s mando TODO lo grabado a /oido_parcial
// (Whisper rapido, sin auditoria) y muestro el texto mientras hablas.
let _vivoTimer=null, _vivoBusy=false;
function _enVivoArrancar(){ _enVivoParar(); _vivoTimer=setInterval(_enVivoPaso, 1200); }
function _enVivoParar(){ if(_vivoTimer){ clearInterval(_vivoTimer); _vivoTimer=null; } }
async function _enVivoPaso(){
  if(_vivoBusy || !trozos.length || hablando || pensando) return;
  _vivoBusy=true;
  try{
    const blob=new Blob(trozos,{type:'audio/webm'});
    const r=await fetch('/oido_parcial',{method:'POST',
      headers:{'Content-Type':'audio/webm'},body:blob});
    const d=await r.json();
    const txt=(d.texto||'').trim();
    if(txt){ vivo(txt); }
  }catch(e){}
  _vivoBusy=false;
}'''
assert old in s, "no encontre empezarGrabacion"
s=s.replace(old,new,1)
old2 = '''function cortarGrabacion(){
  if(medRec && medRec.state==="recording"){ try{ medRec.stop(); }catch(e){} }
}'''
new2 = '''function cortarGrabacion(){
  _enVivoParar();
  if(medRec && medRec.state==="recording"){ try{ medRec.stop(); }catch(e){} }
}'''
assert old2 in s, "no encontre cortarGrabacion"
s=s.replace(old2,new2,1)
open(p,"w",encoding="utf-8").write(s)
print("transcripcion en vivo")
