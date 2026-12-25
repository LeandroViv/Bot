
// Pruebo SOLO la regla nueva, aislada, con los casos reales.
function norm(t){
  return (t||"").toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g,"")
    .replace(/[^a-z0-9ñ\s]/g," ")
    .split(/\s+/).filter(Boolean).join(" ");
}
function esEcoUnaPalabra(t, dichoReciente){
  const p = norm(t);
  if(!p) return false;
  const respuestas = ["si","no","dale","bueno","oka","ok","para","nada",
                      "listo","claro","obvio","segui","sigue","corta"];
  if(respuestas.includes(p)) return false;
  const d = norm(dichoReciente);
  if(d && d.split(" ").includes(p)) return true;
  return false;
}

const DICHO = "Buenas, te ayudo con lo que necesites hoy.";
const casos = [
  ["ayudo",   true,  "eco del saludo (TU CASO)"],
  ["buenas",  true,  "eco del saludo"],
  ["necesites",true, "eco del saludo"],
  ["si",      false, "respuesta corta del usuario"],
  ["no",      false, "respuesta corta"],
  ["dale",    false, "respuesta corta"],
  ["listo",   false, "respuesta corta"],
  ["musica",  false, "palabra que Vera NO dijo"],
  ["bb",      false, "palabra que Vera NO dijo"],
];
let ok=0, mal=0;
for(const [txt, esperado, nota] of casos){
  const r = esEcoUnaPalabra(txt, DICHO);
  const bien = (r===esperado);
  if(bien) ok++; else mal++;
  console.log((bien?"OK  ":"MAL ") + `"${txt}" -> eco=${r} (esperado ${esperado})  ${nota}`);
}
console.log(`\n${ok} bien, ${mal} mal`);
process.exit(mal?1:0);
