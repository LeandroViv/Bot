
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''function _unirFinales(partes){
  let out="";
  for(const raw of partes){
    const t=(raw||"").trim(); if(!t) continue;
    const lo=out.toLowerCase(), lt=t.toLowerCase();
    if(lo.endsWith(lt) || lo.includes(lt)) continue;
    if(lt.startsWith(lo.trim()) || lo.trim().startsWith(lt)) { out=t; continue; }
    out = out ? (out+" "+t) : t;
  }
  return out;
}'''
new = '''function _unirFinales(partes){
  // Comparo por PALABRAS (no por substring: el EGM aviso que includes() es
  // demasiado permisivo y fusiona cosas que no van).
  const pal=s=>s.toLowerCase().replace(/[^a-z0-9áéíóúñ ]/g," ").split(/\\s+/).filter(Boolean);
  let out=[];
  for(const raw of partes){
    const t=(raw||"").trim(); if(!t) continue;
    const a=pal(t);
    if(!a.length) continue;
    // Si "t" CONTIENE lo que ya tengo (crecimiento), reemplazo.
    const ojo=out.join(" ");
    if(a.join(" ").startsWith(ojo) && ojo){ out=a; continue; }
    // Si ya lo tengo entero (o al reves), salteo.
    if(out.length>=a.length && a.every((w,i)=>out[i]===w)) continue;
    // Si no, agrego solo las palabras NUEVAS.
    let j=0; while(j<a.length && j<out.length && a[j]===out[j]) j++;
    out=out.concat(a.slice(j));
  }
  return out.join(" ").trim();
}'''
assert old in s, "no encontre _unirFinales"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("dedupe por palabras")
