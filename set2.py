
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
# onstart NO debe borrar el texto (si el reconocimiento se reinicia a mitad,
# perderiamos lo dicho). Solo reseteo el Set (los indices vuelven a 0).
s=s.replace('  r.onstart=()=>{ dichoAcum=""; finales=new Set(); pill($(\'pOido\'),$(\'pOidoT\'),"oído navegador","ok"); };',
            '  r.onstart=()=>{ finales=new Set(); pill($(\'pOido\'),$(\'pOidoT\'),"oído navegador","ok"); };',1)
open(p,"w",encoding="utf-8").write(s)
print("onstart no borra texto")
