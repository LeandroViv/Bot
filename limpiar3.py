
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
L=open(p,encoding="utf-8").read().split("\n")
i=None; j=None
for k,l in enumerate(L):
    if l.strip().startswith("const _os ="): i=k
    if i is not None and l.strip()=="}" and k>i: j=k; break
nuevo = [
'  // OIDO = SOLO Web Speech (el del navegador). Sin Whisper ni servidor.',
'  if(SR){ _oidoOn(); return; }',
'  pintar("","este navegador no tiene oido (Web Speech)","err");',
'}',
]
L2 = L[:i] + nuevo + L[j+1:]
open(p,"w",encoding="utf-8").write("\n".join(L2))
print("reemplazado en linea", i)
