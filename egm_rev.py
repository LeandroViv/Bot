
import sys, os
sys.path.insert(0,"/workspace/tgbot")
for ln in open("/workspace/.env.voz"):
    if ln.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"]=ln.split("=",1)[1].strip().strip('"'); break
import egm
cod = '''function _unirFinales(partes){
  let out="";
  for(const raw of partes){
    const t=(raw||"").trim(); if(!t) continue;
    const lo=out.toLowerCase(), lt=t.toLowerCase();
    if(lo.endsWith(lt) || lo.includes(lt)) continue;
    if(lt.startsWith(lo.trim()) || lo.trim().startsWith(lt)) { out=t; continue; }
    out = out ? (out+" "+t) : t;
  }
  return out;
}
// onresult: recojo TODOS los finales de ev.results y los uno con _unirFinales.
// El interim (no final) me quedo con el ULTIMO.
'''
res = egm.dialogar(
  "CODIGO del oido (dedupe de finales de Web Speech en Android):\n"+cod,
  [("Ingeniero JS", "Busca bugs y casos que rompan el dedupe."),
   ("Especialista Web Speech", "Mira si el patron es correcto para la API."),
   ("Escéptico", "Mira que no rompa el caso normal ni pierda texto.")],
  que="codigo", max_rondas=2)
print("=== EGM REVISA EL FIX DEL OIDO ===")
for it in res.get("intervenciones",[])[:10]:
    print(" [%s] %s: %s" % (it["tipo"], it["goldfish"], it["texto"][:200]))
print()
print("CRITICAS VIVAS:")
for c in res.get("criticas",[])[:6]:
    print("  -", c[:200])
