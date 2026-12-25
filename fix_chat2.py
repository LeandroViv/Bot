
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
# Una SOLA burbuja que se va llenando (mejor que una por trozo).
old = '''            chat("ag", d.delta);  // lo MUESTRO en el chat (burbuja propia)
            cola.push(d.delta);   // una frase/trozo listo -> a la cola de voz
            bombear();            // la dice YA, sin esperar el resto'''
new = '''            // Muestro el texto en UNA burbuja que se va llenando.
            if(primeraBurbuja){ chat("ag", ""); primeraBurbuja=false; }
            const _ult=$('chat').lastElementChild;
            if(_ult) _ult.appendChild(document.createTextNode(d.delta));
            $('chat').scrollTop=1e6;
            cola.push(d.delta);   // una frase/trozo listo -> a la cola de voz
            bombear();            // la dice YA, sin esperar el resto'''
assert old in s, "no encontre el chat delta"
s=s.replace(old,new,1)
# Declaro primeraBurbuja junto a primera.
old2 = '''    let primera=true;
    const cola=[];        // frases a decir'''
new2 = '''    let primera=true, primeraBurbuja=true;
    const cola=[];        // frases a decir'''
assert old2 in s, "no encontre primera"
s=s.replace(old2,new2,1)
open(p,"w",encoding="utf-8").write(s)
print("chat: una burbuja que se llena")
