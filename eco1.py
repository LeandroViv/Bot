
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# 1) Variable de sordera + ultimo texto de Vera (para detectar eco).
old = "let activo=false, mudo=false, hablando=false, pensando=false;"
new = ("let activo=false, mudo=false, hablando=false, pensando=false;\n"
       "let sordoHasta=0;          // el micro ignora el audio hasta este momento\n"
       "let ultimaVera=\"\";         // lo ultimo que dijo Vera (para detectar eco)")
assert old in s, "no encontre las variables"
s=s.replace(old,new,1)

# 2) onresult: ignorar si esta sordo (eco que llega con retraso) o si el texto
#    reconocido es casi lo mismo que acaba de decir Vera.
old2 = '''  r.onresult=(ev)=>{
    // Mientras Vera habla, el micro la escucha a ELLA (eco). Se ignora.
    if(hablando){ dichoAcum=""; return; }
    let interino="";
    for(let i=ev.resultIndex;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) dichoAcum += res[0].transcript + " ";
      else interino += res[0].transcript;
    }'''
new2 = '''  r.onresult=(ev)=>{
    // ECO 1: mientras Vera habla (o piensa) el micro la escucha a ELLA. Se ignora.
    // ECO 2: el reconocimiento llega con RETRASO -> su voz entra un toque DESPUES
    // de que termina. Por eso ademas quedo "sordo" unos segundos tras hablar.
    if(hablando || pensando || Date.now() < sordoHasta){ dichoAcum=""; return; }
    let interino="";
    for(let i=ev.resultIndex;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal) dichoAcum += res[0].transcript + " ";
      else interino += res[0].transcript;
    }
    // ECO 3: si lo reconocido es CASI lo que dijo Vera, es eco: lo descarto.
    const _nuevo=(dichoAcum+" "+interino).trim().toLowerCase();
    if(_nuevo && ultimaVera && _ecoDeVera(_nuevo, ultimaVera)){ dichoAcum=""; return; }'''
assert old2 in s, "no encontre el onresult"
s=s.replace(old2,new2,1)

# 3) Helper _ecoDeVera (parecido alto = eco).
anchor = "function cerrarTurno(){"
nuevo = '''// TRUE si lo que se reconocio es CASI lo mismo que dijo Vera (eco).
function _ecoDeVera(reconocido, dicho){
  const a=(reconocido||"").toLowerCase().replace(/[^a-z0-9áéíóúñ ]/g," ").split(/\\s+/).filter(Boolean);
  const b=(dicho||"").toLowerCase().replace(/[^a-z0-9áéíóúñ ]/g," ").split(/\\s+/).filter(Boolean);
  if(a.length<3 || b.length<3) return false;
  let iguales=0; const setB=new Set(b);
  for(const w of a){ if(setB.has(w)) iguales++; }
  return iguales/Math.max(a.length,1) >= 0.6;   // 60%+ de las palabras coinciden
}

function cerrarTurno(){'''
assert anchor in s, "no encontre cerrarTurno"
s=s.replace(anchor,nuevo,1)

open(p,"w",encoding="utf-8").write(s)
print("eco: sordera + deteccion")
