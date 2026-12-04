
// Reproduzco _pEco tal cual esta en el codigo
const ECO_VENTANA_MS=6000;
let _dichoReciente="", _dichoMarca=Date.now();
function _normTxt(t){
  return (t||"").toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g,"")
    .replace(/[^a-z0-9ñ\s]/g," ").split(/\s+/).filter(Boolean).join(" ");
}
function _ecoEdit(a,b){const m=a.length,n=b.length;if(Math.abs(m-n)>2)return 99;let prev=[];for(let j=0;j<=n;j++)prev.push(j);for(let i=1;i<=m;i++){const cur=[i];for(let j=1;j<=n;j++){cur[j]=Math.min(prev[j]+1,cur[j-1]+1,prev[j-1]+(a[i-1]===b[j-1]?0:1));}prev=cur;}return prev[n];}
function _ecoSimilar(a,b){if(a===b)return true;if(a.length<4||b.length<4)return false;const mx=Math.max(a.length,b.length);return _ecoEdit(a,b)<=(mx>=7?2:1);}
function _pEco(t){
  const n=_normTxt(t); if(!n) return 0;
  if(Date.now()-_dichoMarca > ECO_VENTANA_MS) return 0;
  const w=n.split(" ").filter(Boolean); if(!w.length) return 0;
  const dicho=_normTxt(_dichoReciente);
  const exacto = w.length >= 3 && dicho.indexOf(n) >= 0;
  const dichas=dicho.split(" ").filter(x=>x.length>3);
  const mias=[...new Set(w.filter(x=>x.length>3))];
  const prop = mias.length ? (mias.filter(x=>dichas.some(d=>_ecoSimilar(x,d))).length / mias.length) : 0;
  const conf = w.length<=1 ? 0.25 : (w.length===2 ? 0.7 : 1.0);
  return Math.min(1, exacto ? Math.max(0.85, prop) : prop * conf);
}

// Caso real: Vera dice algo, el ASR del eco transcribe 5 palabras deformadas
const casos = [
  ["Buenas, te ayudo con lo que necesites hoy.", "ayudo con lo que necesites", "eco del saludo"],
  ["Listo, silencio.", "listo silencio", "eco de la confirmacion"],
  ["Te lo encolo, pero no me confirmo que arranque.", "te lo encolo pero no me confirmo", "eco del encolado"],
];
for(const [dicho, oido, nota] of casos){
  _dichoReciente = _normTxt(dicho);
  _dichoMarca = Date.now();
  const p = _pEco(oido);
  console.log(`pEco=${p.toFixed(2)}  umbral 0.62 -> ${p>0.62?"ECO (se filtra)":"NO ECO (INTERRUMPE!)"}   ${nota}`);
  console.log(`   Vera: "${dicho}"`);
  console.log(`   oido: "${oido}"\n`);
}
