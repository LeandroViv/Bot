
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
L=open(p,encoding="utf-8").read().split("\n")
# Saco las dos llaves huerfanas que quedaron tras el reemplazo (lineas 490-491).
# Las identifico: van justo antes de "// Si el navegador NO tiene Web Speech".
out=[]
i=0
while i < len(L):
    l=L[i]
    if l.strip()=="}" and i+1<len(L) and L[i+1].strip()=="}" and i+2<len(L) and "Si el navegador NO tiene Web Speech" in L[i+2]:
        i+=2   # salteo las dos llaves
        continue
    out.append(l); i+=1
open(p,"w",encoding="utf-8").write("\n".join(out))
print("llaves huerfanas sacadas")
