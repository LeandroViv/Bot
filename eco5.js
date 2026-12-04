
// Uso las funciones REALES extraidas del index.html
const fs=require('fs');
const html=fs.readFileSync('/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html','utf8');
const bloques=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
// el bloque que tiene las funciones de eco
const src=bloques.find(b=>b.includes('function _esEco'));
// saco solo las funciones que necesito, sin ejecutar el resto (que toca el DOM)
const nombres=['_normTxt','_ecoEdit','_ecoSimilar','_pEco','_coberturaEco',
               '_sacarEcoInicial','_esEco','_recienteVoz','_loDijoElUsuario',
               '_ecoEsUsuario','_soloPalabrasDichas','_anotarDicho','_anotarDichoUsuario'];
let code='';
for(const n of nombres){
  const re=new RegExp('function '+n+'\\\\s*\\\\([^)]*\\\\)\\\\s*\\\\{[\\\\s\\\\S]*?\\\\n\\\\}','m');
  const m=src.match(re);
  if(m) code+=m[0]+'\n'; else console.log('NO ENCONTRE',n);
}
// estado y constantes
code = `
const ECO_VENTANA_MS=6000;
let _dichoReciente="", _dichoMarca=0, _dichoUsuario="", _dichoUsuarioTs=0, _ecoIgnorados=0;
function log(m){}
` + code + `
module.exports={_anotarDicho,_esEco,_sacarEcoInicial,_normTxt};
`;
fs.writeFileSync('/tmp/ecofn.js',code);
const {_anotarDicho,_esEco,_sacarEcoInicial,_normTxt}=require('/tmp/ecofn.js');

// CASO REAL: Vera saluda, el ASR devuelve el eco, y despues el usuario habla.
_anotarDicho("Hola, cómo estás hoy viernes.");
console.log('Vera dijo: "Hola, cómo estás hoy viernes."\\n');

const trozos=[
  "hola cómo estás hoy viernes",      // eco puro del saludo
  "acá andamos",                       // eco/ruido
  "me escuchaste",                     // pedido real del usuario
];
console.log('--- CON EL ARREGLO (limpio ANTES de acumular) ---');
let acum="";
for(const t of trozos){
  let x=t;
  const s=_sacarEcoInicial(x);
  if(s && s!==x){ x=s; console.log(`  "${t}" -> recorto -> "${x}"`); }
  if(_esEco(x)){ console.log(`  "${t}" -> DESCARTADO (eco)`); continue; }
  acum=(acum+" "+x).trim();
  console.log(`  "${t}" -> ENTRA (acum="${acum}")`);
}
console.log('\\nRESULTADO: turno del usuario =', JSON.stringify(acum));
console.log(acum.includes('hola') ? 'MAL: el eco quedo pegado' : 'OK: sin eco');
