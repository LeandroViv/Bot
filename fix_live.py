
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''          if(d.delta){
            resp+=d.delta;
            if(primera){ med.cerebro=(ahora()-a)/1000; pintar("hablando","hablando…"); primera=false; }
            cola.push(d.delta);   // una frase/trozo listo -> a la cola de voz
            bombear();            // la dice YA, sin esperar el resto
          }'''
new = '''          if(d.delta){
            resp+=d.delta;
            if(primera){ med.cerebro=(ahora()-a)/1000; pintar("hablando","hablando…"); primera=false; }
            if(primeraBurbuja){ chat("ag", ""); primeraBurbuja=false; }
            const _ult=$('chat').lastElementChild;
            if(_ult) _ult.appendChild(document.createTextNode(d.delta));
            $('chat').scrollTop=1e6;
            cola.push(d.delta);
            bombear();
          }'''
assert old in s, "no encontre el delta"
s=s.replace(old,new,1)
old2 = '''    let primera=true;
    const cola=[];        // frases a decir'''
new2 = '''    let primera=true, primeraBurbuja=true;
    const cola=[];        // frases a decir'''
assert old2 in s, "no encontre primera"
s=s.replace(old2,new2,1)
s=s.replace("_vivoTimer=setInterval(_enVivoPaso, 1200);","_vivoTimer=setInterval(_enVivoPaso, 600);",1)
open(p,"w",encoding="utf-8").write(s)
print("muestra el stream + parcial 600ms")
