
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/oido_gpu.js"
s=open(p,encoding="utf-8").read()
old = '''    let buffers = [], grabando = false, silencio = 0, hayVoz = false, onTexto = null;
    let n = 0;'''
new = '''    let buffers = [], grabando = false, silencio = 0, hayVoz = false, onTexto = null;
    let mudo = false;      // true mientras VERA habla: se descarta el audio (eco)'''
assert old in s, "no encontre las variables"
s=s.replace(old,new,1)
old2 = '''      nodo.onaudioprocess = (e) => {
        if (!grabando) return;
        const d = e.inputBuffer.getChannelData(0);'''
new2 = '''      nodo.onaudioprocess = (e) => {
        if (!grabando) return;
        // ECO: mientras VERA habla, el micro la escucha a ELLA. Descarto el
        // audio y reseteo, para no transcribir la propia voz de Vera.
        if (mudo) { buffers = []; hayVoz = false; silencio = 0; return; }
        const d = e.inputBuffer.getChannelData(0);'''
assert old2 in s, "no encontre el onaudioprocess"
s=s.replace(old2,new2,1)
old3 = '''    return { cargar, empezar, parar, get listo(){ return !!pipe; } };'''
new3 = '''    function callar() { mudo = true; buffers = []; hayVoz = false; silencio = 0; }
    function seguir() { mudo = false; buffers = []; hayVoz = false; silencio = 0; }
    return { cargar, empezar, parar, callar, seguir, get listo(){ return !!pipe; } };'''
assert old3 in s, "no encontre el return"
s=s.replace(old3,new3,1)
open(p,"w",encoding="utf-8").write(s)
print("oido_gpu: guarda de eco")
