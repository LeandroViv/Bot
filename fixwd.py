
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''    log("watchdog: libero un turno trabado ("+(ms/1000).toFixed(0)+"s)");
    pensando=false; callar();
    if(activo){ pintar("escuchando","te escucho…");
 }
  }
}, 5000);'''
new = '''    log("watchdog: libero un turno trabado ("+(ms/1000).toFixed(0)+"s)");
    pensando=false; callar();
    if(activo){ pintar("escuchando","te escucho…"); _oidoOn(); }
  }
}, 5000);'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("watchdog ok")
