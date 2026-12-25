
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
s=s.replace("sordoHasta=Date.now()+2500;","sordoHasta=Date.now()+700;")
open(p,"w",encoding="utf-8").write(s)
print("ventana corta")
