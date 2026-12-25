
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/servidor.py"
s=open(p,encoding="utf-8").read()
anchor = '''        if ruta == "/oido":'''
nuevo = '''        if ruta == "/oido_parcial":
            # TRANSCRIPCION SIMULTANEA: el celu manda el audio GRABADO HASTA
            # AHORA y le devuelvo el texto al toque (sin auditoria ni perfil,
            # para que sea rapido). Asi el texto se ve MIENTRAS habla.
            try:
                largo = int(self.headers.get("Content-Length") or 0)
                wav = self.rfile.read(largo)
            except (ValueError, OSError):
                wav = b""
            txt = ""
            try:
                txt = transcribir_local(wav) or ""
            except Exception as exc:  # noqa: BLE001
                log(f"parcial fallo: {exc!r}")
            self._enviar(200, json.dumps({"texto": txt}, ensure_ascii=False))
            return
        if ruta == "/oido":'''
assert anchor in s, "no encontre /oido"
s=s.replace(anchor,nuevo,1)
open(p,"w",encoding="utf-8").write(s)
print("endpoint /oido_parcial")
