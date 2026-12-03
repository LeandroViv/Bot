
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''<title>Vera · llamada de voz</title>'''
new = '''<title>Vera · llamada de voz</title>
<meta name="theme-color" content="#f6b73c">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<link rel="manifest" href="/manifest.json">
<link rel="apple-touch-icon" href="/icono.png">
<link rel="icon" href="/icono.png">'''
assert old in s, "no encontre el title"
s=s.replace(old,new,1)
old2 = '''const $=id=>document.getElementById(id);'''
new2 = '''const $=id=>document.getElementById(id);
// PWA: registro el service worker -> la pagina queda INSTALABLE ("Agregar a
// inicio") y el permiso de microfono se recuerda por ORIGEN (una vez).
try{
  if("serviceWorker" in navigator){ navigator.serviceWorker.register("/sw.js").catch(()=>{}); }
}catch(e){}'''
assert old2 in s, "no encontre el dollar"
s=s.replace(old2,new2,1)
open(p,"w",encoding="utf-8").write(s)
print("manifest + sw en el HTML")
