
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
anchor = "function armarRec(){"
helper = '''// Une los finales SIN duplicar. Android re-emite el mismo final CRECIENDO
// ("estan" -> "estan dando" -> "estan dando mal"): si el nuevo EMPIEZA con lo
// que ya tenia, lo REEMPLAZA (crecimiento); si ya esta, lo saltea. Idempotente.
function _unirFinales(partes){
  let out="";
  for(const raw of partes){
    const t=(raw||"").trim(); if(!t) continue;
    const lo=out.toLowerCase(), lt=t.toLowerCase();
    if(lo.endsWith(lt) || lo.includes(lt)) continue;
    if(lt.startsWith(lo.trim()) || lo.trim().startsWith(lt)) { out=t; continue; }
    out = out ? (out+" "+t) : t;
  }
  return out;
}

function armarRec(){'''
assert anchor in s, "no encontre armarRec"
s=s.replace(anchor,helper,1)
old = '''  r.onresult=(ev)=>{
    // Mientras Vera habla, el micro la escucha a ELLA (eco). Se ignora.
    if(hablando){ dichoAcum=""; return; }
    let interino="";
    for(let i=ev.resultIndex;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) dichoAcum += res[0].transcript + " ";
      else interino = res[0].transcript;   // el interim repite todo: el ULTIMO
    }'''
new = '''  r.onresult=(ev)=>{
    // Mientras Vera habla, el micro la escucha a ELLA (eco). Se ignora.
    if(hablando || pensando){ return; }
    // RECONSTRUYO desde TODA la lista (IDEMPOTENTE): aunque Android re-emita los
    // mismos finales, el resultado es siempre el mismo -> no se duplica.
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
open(p,"w",encoding="utf-8").write(s)
print("idempotente + dedupe por crecimiento")
