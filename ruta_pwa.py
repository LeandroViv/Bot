
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/servidor.py"
s=open(p,encoding="utf-8").read()
old = '''        elif ruta == "/perillas":'''
new = '''        elif ruta in ("/manifest.json", "/sw.js", "/icono.png"):
            # PWA: manifest + service worker + icono -> la pagina es INSTALABLE
            # ("Agregar a inicio") y el permiso de microfono se recuerda por ORIGEN.
            _tipos = {".json": "application/manifest+json",
                      ".js": "text/javascript; charset=utf-8",
                      ".png": "image/png"}
            _ext = os.path.splitext(ruta)[1]
            try:
                with open(os.path.join(AQUI, ruta.lstrip("/")), "rb") as f:
                    self._enviar(200, f.read(), _tipos.get(_ext, "application/octet-stream"))
            except OSError:
                self._enviar(404, json.dumps({"error": "no encontre " + ruta}))
        elif ruta == "/perillas":'''
assert old in s, "no encontre perillas"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("rutas PWA agregadas")
