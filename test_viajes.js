
const { execFileSync } = require('child_process');
const CWD = '/workspace/project/46f8fa06c9da45968718351458471c11/tgbot';
const ciudades = ["madrid","barcelona","cordoba","buenos aires","lima","montevideo","santiago","mexico"];
const hoteles = ["buscame un hotel barato en {c}","donde me conviene dormir en {c}","hay hostels economicos en {c}","necesito alojamiento cerca del centro de {c}","que hotel me recomendas en {c}"];
const rutas = ["cuanto tardo del aeropuerto de {c} al centro","como voy del aeropuerto de {c} al hotel","que me conviene tomar desde el aeropuerto de {c}","cuanto demoro en auto del aeropuerto de {c} hasta el centro","cuanto sale el uber del aeropuerto de {c}"];
const precios = ["cuanto cuesta comer en {c}","que presupuesto necesito para {c}","es caro viajar a {c}"];
const turismo = ["que puedo visitar en {c}","que me conviene hacer en {c} en dos dias","que lugares no me puedo perder en {c}"];
const casos = [];
for (const c of ciudades){
  for (const t of [...hoteles,...rutas,...precios,...turismo]){
    const tipo = (t.includes("hotel")||t.includes("dormir")||t.includes("hostel")||t.includes("alojamiento")) ? "hotel"
      : (t.includes("aeropuerto")||t.includes("uber")) ? "ruta"
      : (t.includes("cuesta")||t.includes("presupuesto")||t.includes("caro")) ? "precio" : "turismo";
    casos.push({texto:t.replace(/{c}/g,c), ciudad:c, tipo});
  }
}
console.log(`Casos: ${casos.length}\n`);
const lote = casos.map((c,i)=>`${i}\t${c.texto}`).join('\n');
const py = `
import sys, json, mapas
casos=[l.split('\\t',1) for l in sys.stdin.read().strip().split('\\n')]
out=[]
for i,t in casos:
    d={"i":int(i)}
    d["detecta"]=bool(mapas.parece_consulta_mapa(t) or mapas.parece_consulta_hotel(t) or mapas.parece_consulta_precio(t))
    d["ciudad"]=mapas.ciudad_del_texto(t)
    try:
        p=mapas.pistas(t)
        d["datos"]=bool(p); d["chars"]=len(p or "")
    except Exception as e:
        d["error"]=repr(e)[:100]
    out.append(d)
print(json.dumps(out))
`;
const input = lote;
let r;
try {
  r = execFileSync('python3',['-c',py],{encoding:'utf8',timeout:900000,cwd:CWD,input});
} catch(e){ console.log('ERROR:', (e.stderr||e.message).slice(0,400)); process.exit(1); }
const res = JSON.parse(r.trim().split('\n').pop());
let det=0, dat=0, err=0;
const porTipo={}, fallos=[];
for (const d of res){
  const c=casos[d.i];
  porTipo[c.tipo]=porTipo[c.tipo]||{n:0,det:0,dat:0};
  porTipo[c.tipo].n++;
  if(d.detecta){det++;porTipo[c.tipo].det++;}
  if(d.datos){dat++;porTipo[c.tipo].dat++;}
  if(d.error){err++;fallos.push([c.texto,d.error]);}
}
console.log("=== POR TIPO ===");
for(const [t,v] of Object.entries(porTipo)){
  console.log(`  ${t.padEnd(8)} ${String(v.n).padStart(3)} casos | detecta ${(100*v.det/v.n).toFixed(0)}% | con datos ${(100*v.dat/v.n).toFixed(0)}%`);
}
console.log(`\nTOTAL ${casos.length} | detecta ${det} (${(100*det/casos.length).toFixed(0)}%) | con datos ${dat} (${(100*dat/casos.length).toFixed(0)}%) | errores ${err}`);
if(fallos.length){console.log(`\nFALLOS (${fallos.length}):`);fallos.slice(0,10).forEach(([t,m])=>console.log(`  "${t}" -> ${m}`));}
