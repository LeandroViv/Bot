
// TEST: resiliencia ante topes (429). Simula fallos y verifica que COMPLETE.
const { execFileSync } = require('child_process');
const CWD = '/workspace/project/46f8fa06c9da45968718351458471c11/tgbot';
function py(c){ try { return execFileSync('python3',['-c',c],{encoding:'utf8',timeout:180000,cwd:CWD}); } catch(e){ return 'ERROR: '+(e.stderr||e.message).slice(0,300);} }

const pruebas = [
["con_reintentos: falla 2 veces y despues anda", `
import reintentar as r
n = {'c': 0}
def f():
    n['c'] += 1
    if n['c'] <= 2: raise Exception("429 Too Many Requests")
    return "OK-" + str(n['c'])
ok, res = r.con_reintentos(f, intentos=4, base=0.1)
print("ok=%s res=%s intentos=%d" % (ok, res, n['c']))
`],
["con_reintentos: falla SIEMPRE (no debe colgarse)", `
import time, reintentar as r
t0=time.time()
ok, res = r.con_reintentos(lambda: (_ for _ in ()).throw(Exception("429")), intentos=3, base=0.1)
print("ok=%s tiempo=%.1fs (no cuelga)" % (ok, time.time()-t0))
`],
["con_reintentos: error NO reintentable (corta rapido)", `
import time, reintentar as r
t0=time.time(); n={'c':0}
def f():
    n['c']+=1
    raise ValueError("dato invalido")
ok,res = r.con_reintentos(f, intentos=4, base=0.1)
print("ok=%s intentos=%d tiempo=%.2fs (corto rapido)" % (ok, n['c'], time.time()-t0))
`],
["dividir: 10 items en tandas de 3", `
import reintentar as r
print([len(x) for x in r.dividir(list(range(10)), 3)])
`],
["completar: 9 items, fallan 2 al principio y se recuperan", `
import reintentar as r
estado={'visto':{}}
def f(x):
    estado['visto'][x]=estado['visto'].get(x,0)+1
    if x in (3,7) and estado['visto'][x] == 1:
        raise Exception("429 rate limit")
    return x*10
res = r.completar(list(range(9)), f, tanda=3, pausa=0.05, intentos=3)
print("resultados:", res)
print("COMPLETO:", all(x is not None for x in res))
`],
["completar: 1 item imposible -> avisa y NO miente", `
import reintentar as r
def f(x):
    if x == 2: raise Exception("429 tope duro")
    return x
res = r.completar(list(range(5)), f, tanda=2, pausa=0.05, intentos=2)
print("resultados:", res)
print("aviso:", repr(r.estado_de_faltantes(res)))
`],
];

let ok=0, mal=0;
for (const [nombre, codigo] of pruebas){
  const out = py(codigo).trim();
  const fallo = out.startsWith('ERROR');
  fallo ? mal++ : ok++;
  console.log((fallo?'MAL ':'OK  ') + nombre);
  out.split('\n').forEach(l => console.log('      ' + l));
  console.log();
}
console.log(`${ok} bien, ${mal} mal`);
