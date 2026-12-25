
function _unirFinales(partes){
  const pal=s=>s.toLowerCase().replace(/[^a-z0-9áéíóúñ ]/g," ").split(/\s+/).filter(Boolean);
  let out=[];
  for(const raw of partes){
    const t=(raw||"").trim(); if(!t) continue;
    const a=pal(t); if(!a.length) continue;
    const ojo=out.join(" ");
    if(a.join(" ").startsWith(ojo) && ojo){ out=a; continue; }
    if(out.length>=a.length && a.every((w,i)=>out[i]===w)) continue;
    let j=0; while(j<a.length && j<out.length && a[j]===out[j]) j++;
    out=out.concat(a.slice(j));
  }
  return out.join(" ").trim();
}
const casos=[
 [["estan","estan dando","estan dando mal","estan dando mal"],"estan dando mal"],
 [["hola","che","como","andas"],"hola che como andas"],
 [["quiero","quiero un","quiero un cafe","gracias"],"quiero un cafe gracias"],
 [["buenas decime en que te puedo ayudar","buenas decime en que te puedo ayudar"],"buenas decime en que te puedo ayudar"],
 [["el gato","el gato negro"],"el gato negro"],
 [["no","no me","no me gusta"],"no me gusta"],
];
let ok=0;
for(const [entrada,esp] of casos){
  const got=_unirFinales(entrada);
  const m=(got===esp)?"OK ":"MAL";
  if(got===esp) ok++;
  console.log(m, JSON.stringify(got), got===esp?"":("(esp "+JSON.stringify(esp)+")"));
}
console.log(ok+"/"+casos.length);
