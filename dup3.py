
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
# Al ARRANCAR el reconocimiento, la lista de resultados vuelve a 0 -> base 0.
old = '''  r.onstart=()=>{ pill($('pOido'),$('pOidoT'),"oído navegador","ok"); };'''
new = '''  r.onstart=()=>{ recBase=0; _nRes=0; pill($('pOido'),$('pOidoT'),"oído navegador","ok"); };'''
assert old in s, "no encontre onstart"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("reset de base al arrancar")
