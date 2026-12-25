
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = "const $=id=>document.getElementById(id);"
new = '''const $=id=>document.getElementById(id);
// MINI APP: desactivo el deslizamiento vertical (si no, mantener apretado el
// boton de hablar puede cerrar la Mini App) y expandir a pantalla completa.
try{
  if(window.Telegram && Telegram.WebApp){
    Telegram.WebApp.ready();
    Telegram.WebApp.expand();
    if(Telegram.WebApp.disableVerticalSwipes) Telegram.WebApp.disableVerticalSwipes();
  }
}catch(e){}'''
assert old in s, "no encontre"
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("ok")
