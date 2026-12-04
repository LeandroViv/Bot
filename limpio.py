
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
s=s.replace('  r.onstart=()=>{ recBase=0; _nRes=0; pill($(\'pOido\'),$(\'pOidoT\'),"oído navegador","ok"); };',
            '  r.onstart=()=>{ dichoAcum=""; pill($(\'pOido\'),$(\'pOidoT\'),"oído navegador","ok"); };',1)
s=s.replace('\nlet recBase=0, _nRes=0;    // desde que indice de resultados arranca el turno','',1)
s=s.replace('  recBase=_nRes;                   // el proximo turno arranca desde aca\n','',1)
s=s.replace('  recBase=_nRes;\n','',1)
open(p,"w",encoding="utf-8").write(s)
print("limpio")
