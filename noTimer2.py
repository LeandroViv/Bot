
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''  if(txt && !pensando) turno(txt);
  else if(activo){ _oidoOn(); }
}'''
new = '''  if(txt && !pensando) turno(txt);
  // Si no hay texto, NO rearmo (viene del timer de silencio -> sin gesto ->
  // Chrome Android pediria permiso). El reconocimiento sigue vivo igual.
}'''
assert old in s, "no encontre cerrarTurno"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("cerrarTurno: sin rearme")
