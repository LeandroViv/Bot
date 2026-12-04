
import subprocess
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
ok = subprocess.run(["git","-C","/workspace/project/46f8fa06c9da45968718351458471c11",
                     "show","ed76ed9:voz/index.html"], capture_output=True, text=True).stdout
i0=ok.index("function armarRec(){"); j0=ok.index("\nfunction cerrarTurno(){", i0)
f_armar = ok[i0:j0]
s=open(p,encoding="utf-8").read()
i=s.index("function armarRec(){"); j=s.index("\nfunction cerrarTurno(){", i)
s = s[:i] + f_armar.rstrip() + s[j:]
open(p,"w",encoding="utf-8").write(s)
print("armarRec restaurado")
