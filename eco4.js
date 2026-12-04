
// Pruebo la REGLA NUEVA (_soloPalabrasDichas) con casos reales.
function norm(t){return (t||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/[^a-z0-9ñ\s]/g," ").split(/\s+/).filter(Boolean).join(" ");}
function edit(a,b){const m=a.length,n=b.length;if(Math.abs(m-n)>2)return 99;let p=[];for(let j=0;j<=n;j++)p.push(j);for(let i=1;i<=m;i++){const c=[i];for(let j=1;j<=n;j++)c[j]=Math.min(p[j]+1,c[j-1]+1,p[j-1]+(a[i-1]===b[j-1]?0:1));p=c;}return p[n];}
function similar(a,b){if(a===b)return true;if(a.length<4||b.length<4)return false;const mx=Math.max(a.length,b.length);return edit(a,b)<=(mx>=7?2:1);}
function soloPalabrasDichas(t, dichoReciente){
  const n=norm(t); if(!n) return false;
  const w=[...new Set(n.split(" ").filter(x=>x.length>3))];
  if(!w.length) return false;
  const d=norm(dichoReciente); if(!d) return false;
  const dW=d.split(" ").filter(Boolean);
  return w.every(x=>dW.some(y=>similar(x,y)));
}

// Vera acaba de decir esto (frase LARGA, >6s: la ventana ya vencio)
const DICHO = "Te lo encolo, pero no me confirmo que arranque. Mira la pantalla de Termux.";
const casos = [
  // [texto oido, esperadoEco, nota]
  ["te lo encolo pero no me confirmo", true,  "eco literal del medio"],
  ["mira la pantalla de termux",       true,  "eco del final (ventana vencida)"],
  ["no me confirmo que arranque",      true,  "eco del final"],
  ["encolo confirmo arranque",         true,  "eco deformado/reordenado"],
  // INTERRUPCIONES LEGITIMAS: no se tienen que filtrar
  ["poneme silencio",                  false, "pedido real del usuario"],
  ["para la musica",                   false, "pedido real"],
  ["poneme the thrill is gone",        false, "pedido real con tema"],
  ["no",                               false, "respuesta corta"],
];
let ok=0, mal=0;
for(const [txt, esp, nota] of casos){
  const r = soloPalabrasDichas(txt, DICHO);
  const bien = (r===esp);
  bien?ok++:mal++;
  console.log((bien?"OK  ":"MAL ") + `"${txt}" -> eco=${r} (esperado ${esp})   ${nota}`);
}
console.log(`\n${ok} bien, ${mal} mal`);
