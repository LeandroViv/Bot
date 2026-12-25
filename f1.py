
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
L=open(p,encoding="utf-8").read().split("\n")
# Reemplazo el bloque del permiso (lineas ~476-489) por el arranque sincronico.
# Busco los indices por contenido.
ini=None; fin=None
for i,l in enumerate(L):
    if "PERMISO UNA SOLA VEZ" in l: ini=i
    if ini is not None and "if(hayMicro) _bargeInVolumen()" in l: fin=i
print("ini",ini,"fin",fin)
print("\n".join(L[ini:fin+3]))
