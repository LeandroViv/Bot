
// Simulo COMO EMITE Android los eventos (el patron que te duplicaba) y verifico
// que _unirFinales da el texto correcto. Esto es el test real de la logica.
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

// CASO 1 (el tuyo): Android re-emite el MISMO final CRECIENDO.
const caso1 = ["estan","estan dando","estan dando mal","estan dando mal"];
console.log("caso1 ->", JSON.stringify(_unirFinales(caso1)));
console.log("  esperado: 'estan dando mal'");

// CASO 2: finales por palabra (normal).
const caso2 = ["hola","che","como","andas"];
console.log("caso2 ->", JSON.stringify(_unirFinales(caso2)));
console.log("  esperado: 'hola che como andas'");

// CASO 3: mezcla (crecimiento + palabras nuevas).
const caso3 = ["quiero","quiero un","quiero un cafe","gracias"];
console.log("caso3 ->", JSON.stringify(_unirFinales(caso3)));
console.log("  esperado: 'quiero un cafe gracias'");

// CASO 4: el navegador repite TODA la lista cada vez (idempotente).
const caso4 = ["buenas decime en que te puedo ayudar"];
console.log("caso4 (repetido 3x) ->", JSON.stringify(_unirFinales([...caso4,...caso4,...caso4])));
console.log("  esperado: 'buenas decime en que te puedo ayudar'");
