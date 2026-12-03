
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/servidor.py"
s=open(p,encoding="utf-8").read()
old = '''        elif ruta == "/vivo":'''
new = '''        elif ruta in ("/oido_gpu.js", "/oido_gpu"):
            # El OIDO por WebGPU (Whisper en el navegador). Se sirve como JS.
            try:
                with open(os.path.join(AQUI, "oido_gpu.js"), "rb") as f:
                    self._enviar(200, f.read(), "text/javascript; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre oido_gpu.js")
        elif ruta == "/vivo":'''
assert old in s, "no encontre /vivo"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("ruta oido_gpu.js agregada")
