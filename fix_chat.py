
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()

# Al empezar a llegar el stream, creo la burbuja de Vera y le voy AGREGANDO
# el texto (asi el chat muestra lo mismo que dice).
old = '''          if(d.delta){
            resp+=d.delta;
            if(primera){ med.cerebro=(ahora()-a)/1000; pintar("hablando","hablando…"); primera=false; }
            cola.push(d.delta);   // una frase/trozo listo -> a la cola de voz
            bombear();            // la dice YA, sin esperar el resto
          }'''
new = '''          if(d.delta){
            resp+=d.delta;
            if(primera){ med.cerebro=(ahora()-a)/1000; pintar("hablando","hablando…"); primera=false; }
            chat("ag", d.delta);  // lo MUESTRO en el chat (burbuja propia)
            cola.push(d.delta);   // una frase/trozo listo -> a la cola de voz
            bombear();            // la dice YA, sin esperar el resto
          }'''
assert old in s, "no encontre el delta"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("chat: muestra los trozos")
