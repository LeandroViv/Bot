
old = '''    try{
      const r=await fetch("/texto",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({texto, historial:historial.slice(-8,-1)})});
      const d=await r.json();
      resp=(d.respuesta||"").trim();
    }catch(e){ log("cerebro fallo: "+e.message); }
    med.cerebro=(ahora()-a)/1000;

    if(!resp){ pintar("","no pude pensar, che","err"); return; }
    // ESCRIBE SOLA: la burbuja de Vera se llena MIENTRAS habla, a ritmo de voz.
    historial.push({role:"assistant",content:resp});
    medir();
    escribirTexto(resp, 2500 + resp.length * 62);

    // RED DE SEGURIDAD: aunque `decir()` se colgara por lo que sea (audio
    // raro, TTS que no dispara el fin), NO dejo el turno trabado: a lo sumo
    // espero el tiempo estimado + margen y sigo. Antes, un cuelgue aca dejaba
    // `pensando=true` para siempre y Vera no contestaba mas.
    const _tope = Math.min(90000, 6000 + resp.length * 140);
    await Promise.race([ decir(resp), new Promise(r=>setTimeout(r, _tope)) ]);
    callar();          // por si la carrera la gano el timeout: corto lo que suene
'''
new = '''    // STREAMING: pido la respuesta por TROZOS y la VOY DICIENDO a medida que
    // llega (pensar y decir juntos), en vez de esperar toda la respuesta.
    let primera=true;
    const cola=[];        // frases a decir
    let diciendo=false;
    async function bombear(){
      if(diciendo) return;
      diciendo=true;
      while(cola.length){
        const fr=cola.shift();
        try{ await decir(fr); }catch(e){}
      }
      diciendo=false;
    }
    try{
      const r=await fetch("/texto_stream",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({texto, historial:historial.slice(-8,-1)})});
      const lector=r.body.getReader();
      const dec=new TextDecoder();
      let buf="";
      while(true){
        const {done,value}=await lector.read();
        if(done) break;
        buf+=dec.decode(value,{stream:true});
        let idx;
        while((idx=buf.indexOf("\\n"))>=0){
          const linea=buf.slice(0,idx).trim(); buf=buf.slice(idx+1);
          if(!linea) continue;
          let d; try{ d=JSON.parse(linea); }catch(e){ continue; }
          if(d.delta){
            resp+=d.delta;
            if(primera){ med.cerebro=(ahora()-a)/1000; pintar("hablando","hablando…"); primera=false; }
            cola.push(d.delta);   // una frase/trozo listo -> a la cola de voz
            bombear();            // la dice YA, sin esperar el resto
          }
          if(d.fin){ resp=(d.respuesta||resp).trim(); }
        }
      }
    }catch(e){ log("stream fallo: "+e.message); }
    med.cerebro=med.cerebro||(ahora()-a)/1000;
    // Espero a que termine de decir lo que quedo en la cola.
    const _tope=Math.min(90000, 6000 + resp.length * 140);
    const _ini=ahora();
    while((diciendo||cola.length) && (ahora()-_ini)<_tope){ await new Promise(r=>setTimeout(r,60)); }
    callar();

    if(!resp){ pintar("","no pude pensar, che","err"); return; }
    historial.push({role:"assistant",content:resp});
    medir();
'''
s=open("/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html",encoding="utf-8").read()
assert old in s, "no encontre el bloque del fetch"
s=s.replace(old,new,1)
open("/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html","w",encoding="utf-8").write(s)
print("cliente: streaming enganchado")
