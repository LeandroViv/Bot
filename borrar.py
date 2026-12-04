
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
i=s.find("// PERMISO UNA VEZ: pide el microfono")
j=s.find("// Barge-in por volumen OPCIONAL", i)
if i>0 and j>i:
    s=s[:i]+s[j:]; print("borrada _calentarPermiso")
i2=s.find("// Barge-in por volumen OPCIONAL")
j2=s.find("// Barge-in por VOLUMEN:", i2)
if i2>0 and j2>i2:
    s=s[:i2]+s[j2:]; print("borrada _bargeInVolumenOpcional")
open(p,"w",encoding="utf-8").write(s)
