
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
L=open(p,encoding="utf-8").read().split("\n")
i=None; j=None
for k,l in enumerate(L):
    if l.startswith("// --- Oido por MediaRecorder"): i=k
    if i is not None and l.startswith("// ---------------- TURNO"): j=k; break
print("borro", i, "a", j)
L2 = L[:i] + L[j:]
open(p,"w",encoding="utf-8").write("\n".join(L2))
print("borrado")
