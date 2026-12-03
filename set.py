
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
ini = s.index("  r.onresult=(ev)=>{")
fin = s.index("  r.onerror=(e)=>{")
bloque = '''  r.onresult=(ev)=>{
    // ECO: mientras Vera habla/piensa (o recien termino) ignoro (micro oye a Vera).
    if(hablando || pensando || Date.now() < sordoHasta){ return; }
    // A PRUEBA DE BALAS: recorro TODOS los resultados y anoto cada FINAL una sola
    // vez (por indice). Android a veces repite el mismo final -> sin el Set se
    // duplicaba ("bueno bueno bueno..."). El INTERIM se REPITE entero -> me quedo
    // con el ULTIMO.
    let interino="";
    for(let i=0;i<ev.results.length;i++){
      const res=ev.results[i];
      if(res.isFinal){
        if(!finales.has(i)){ finales.add(i); dichoAcum += res[0].transcript + " "; }
      } else {
        interino = res[0].transcript;
      }
    }
    const texto=(dichoAcum+" "+interino).trim();
    if(!texto) return;
    if(ultimaVera && texto.split(/\\s+/).filter(Boolean).length<=8
       && _ecoDeVera(texto.toLowerCase(), ultimaVera)){ return; }
    vivo(texto);
    if(cerrandoTurno) return;
    if(silencioTimer) clearTimeout(silencioTimer);
    silencioTimer = setTimeout(cerrarTurno, 1400);
  };
'''
s = s[:ini] + bloque + s[fin:]
# Variable del Set + reset al (re)arrancar.
s=s.replace('let activoRec=false, silencioTimer=null, dichoAcum="";',
            'let activoRec=false, silencioTimer=null, dichoAcum="";\nlet finales=new Set();   // indices de finales YA contados (anti-duplicado)',1)
s=s.replace('  r.onstart=()=>{ dichoAcum=""; pill($(\'pOido\'),$(\'pOidoT\'),"oído navegador","ok"); };',
            '  r.onstart=()=>{ dichoAcum=""; finales=new Set(); pill($(\'pOido\'),$(\'pOidoT\'),"oído navegador","ok"); };',1)
open(p,"w",encoding="utf-8").write(s)
print("Set anti-duplicado")
