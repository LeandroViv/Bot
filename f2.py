
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
L=open(p,encoding="utf-8").read().split("\n")
# Bloque nuevo: rec.start() SINCRONICO primero (dentro del gesto), micro despues.
nuevo = [
'  // CLAVE (lo que hace la agenda, que en el celu SI anda): el reconocimiento',
'  // del navegador tiene que arrancar PRIMERO y SINCRONICO, DENTRO del gesto',
'  // (tocar Hablar/Atender). Si antes haces await getUserMedia, el gesto se',
'  // "gasta" y Android RECHAZA el rec.start -> no escucha ni escribe.',
'  if(SR){',
'    armarRec();',
'    try{ rec.start(); activoRec=true; }',
'    catch(e){ log("oido navegador fallo: "+e.message); rec=null; }',
'    if(activoRec){',
'      _pedirMicroLuego();     // el micro se pide DESPUES (para el barge-in)',
'      return;',
'    }',
'  }',
]
# Reemplazo las lineas 476..(fin del if SR, o sea 499) por el nuevo bloque.
# El bloque viejo termina en la linea con "return;" + "}" (el if(activoRec)).
fin=None
for i in range(476, 505):
    if "if(activoRec){" in L[i]: fin=i+2  # incluye return; y }
print("reemplazo 476..%d" % fin)
L2 = L[:476] + nuevo + L[fin+1:]
open(p,"w",encoding="utf-8").write("\n".join(L2))
print("hecho")
