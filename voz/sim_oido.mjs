// SIMULADOR del oido de Vera: corre el CODIGO REAL de voz/index.html con un
// reloj virtual y un modelo del SpeechRecognizer de Android (la APK).
import fs from 'fs';

const html = fs.readFileSync(new URL('./index.html', import.meta.url), 'utf8');
const SRC = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]).join('\n');
function extraer(firma){
  const i = SRC.indexOf(firma); if(i < 0) throw new Error('no encontre '+firma);
  let j = SRC.indexOf('{', i), d = 0;
  for(; j < SRC.length; j++){ if(SRC[j]==='{') d++; else if(SRC[j]==='}'){ d--; if(!d) break; } }
  return SRC.slice(i, j+1);
}
// variantes: reemplaza los numeros calibrados del codigo real
function variante(fuente, cfg){
  let s = fuente;
  if(cfg.rearmeMs != null) s = s.replace(/rearmarNativo\(\d+\)/g, `rearmarNativo(${cfg.rearmeMs})`);
  if(cfg.guardMs != null) s = s.replace(/< 120\)/g, `< ${cfg.guardMs})`);
  return s;
}

// ───────────────────────── reloj virtual ─────────────────────────
export function crearMundo(cfg){
  const BASE = 1796869000000;
  let NOW = 0, seq = 0;
  const timers = new Map();
  const errores = [];
  const setTimeout_ = (fn, ms) => { const id = ++seq; timers.set(id, {at: NOW + Math.max(0, ms|0), fn}); return id; };
  const clearTimeout_ = id => { timers.delete(id); };
  const setInterval_ = (fn, ms) => { const id = ++seq; timers.set(id, {at: NOW + Math.max(1,ms|0), fn, cada: Math.max(1,ms|0)}); return id; };
  const clearInterval_ = clearTimeout_;
  const FakeDate = { now: () => BASE + NOW };
  const perf = { now: () => NOW };
  async function avanzar(ms){
    const fin = NOW + ms;
    for(;;){
      let elegido = null;
      for(const [id,t] of timers){ if(t.at <= fin && (!elegido || t.at < elegido[1].at)) elegido = [id,t]; }
      if(!elegido) break;
      NOW = elegido[1].at;
      if(elegido[1].cada) elegido[1].at = NOW + elegido[1].cada; else timers.delete(elegido[0]);
      try{ elegido[1].fn(); }catch(e){ errores.push(String(e && e.message || e)); }
      for(let k=0;k<6;k++) await Promise.resolve();
    }
    NOW = fin;
  }
  const dormir = ms => new Promise(r => setTimeout_(r, ms));

  // ─────────────────── mundo: sonidos y reconocedor ───────────────────
  const sonidos = [];          // {de, a, quien:'vera'|'usuario', texto}
  const resultados = [];       // {t, texto, sesion}
  const turnos = [];           // lo que la PWA tomo como pedido del usuario
  const logPWA = [];
  let sesionSeq = 0;
  const sesiones = [];         // {id, abre, capDe, capA, parada}
  let sesionViva = null;

  function textoCapturado(s){
    const trozos = [];
    for(const x of sonidos){
      if(x.de >= s.capA || x.a <= s.capDe) continue;
      if((cfg.aecReal !== undefined ? cfg.aecReal : cfg.aec) && x.quien === 'vera') continue;   // el AEC cancela la voz de Vera
      const palabras = x.texto.split(/\s+/).filter(Boolean);
      const dur = (x.a - x.de) / Math.max(1, palabras.length);
      const desde = Math.max(x.de, s.capDe);
      const hasta = Math.min(x.a, s.capA);
      const palabrasOk = palabras.filter((_,k) => {
        const inicio = x.de + k*dur;
        return inicio >= desde && inicio < hasta;
      });
      if(palabrasOk.length) trozos.push(palabrasOk.join(' '));
    }
    return trozos.join(' ').trim();
  }

  const VeraOido = {
    aec(){ return !!(cfg.aecDice !== undefined ? cfg.aecDice : cfg.aec); },
    plataforma(){ return cfg.android ? 'android' : 'web'; },
    escuchar(){
      if(sesionViva && !sesionViva.parada){
        // Android: startListening sobre un reconocedor que ya escucha -> error 5/8
        errores.push('escuchar() con sesion viva');
        setTimeout_(()=>{ pwa.error('error_5'); }, cfg.retardoResultado);
        return;
      }
      const s = {id: ++sesionSeq, abre: NOW, capDe: NOW + cfg.latenciaArranque, capA: Infinity, parada: false, entregada: false};
      sesiones.push(s); sesionViva = s;
      logPWA.push(`${(NOW/1000).toFixed(2)}  [APK] escuchar() #${s.id}`);
    },
    parar(){
      const s = sesionViva; if(!s || s.parada) return;
      s.parada = true;
      s.capA = NOW + cfg.colaParar;      // deja de capturar un ratito despues
      logPWA.push(`${(NOW/1000).toFixed(2)}  [APK] parar() #${s.id}`);
    }
  };

  // entrega de resultados: cuando la sesion dejo de capturar y paso el retardo
  function bombearResultados(){
    // el reconocedor cierra solo cuando hay SILENCIO sostenido
    for(const s of sesiones){
      if(s.entregada || s.parada || s.capA !== Infinity) continue;
      let ultimo = -1;
      for(const x of sonidos){ if(x.a > s.capDe && x.a > ultimo) ultimo = x.a; }
      if(ultimo >= 0 && NOW - ultimo >= cfg.silencioMs){
        s.capA = ultimo + cfg.colaParar;
      }
    }
    for(const s of sesiones){
      if(s.entregada || s.capA === Infinity) continue;
      if(NOW < s.capA + cfg.retardoResultado) continue;
      s.entregada = true;
      if(sesionViva === s) sesionViva = null;
      const txt = textoCapturado(s);
      resultados.push({t: NOW, texto: txt, sesion: s.id});
      logPWA.push(`${(NOW/1000).toFixed(2)}  [APK] resultado #${s.id}: "${txt}"`);
      if(txt) pwa.resultado(txt); else pwa.error('error_7');
    }
  }

  // ───────────────────────── PWA (codigo real) ─────────────────────────
  const cuerpo = [
    'let activo=true, mudo=false, hablando=false, pensando=false, sordoHasta=0, pensandoDesde=0, _finStream=false, _pendAudio=0, _sesionViva=false, _ultimoEscucharMs=0, _hablaInicio=0, _durVozMs=0, _inicioVozMs=0; const PREARME_MS=0;',
    'let _vozFuentes=[], _vozFin=0, _srvHablandoHasta=0, _genVoz=0; const _genPend=[]; const vozCtx=ctxFake;',
    'let activoRec=false, _nativoArmando=false, _ultimoCierreMs=0, _ultimoArmado=0;',
    'let decirFin=null, vozActual=null, vozAudio=null, audio=null;',
    'let _musicaSonando=false, _interrumpido=false, _sonidoHuboVoz=false, _silencioSonidoMs=0, _nivelCuando=0, _nivelSonido=-2;',
    'const SR=undefined, ES_ANDROID=true, ES_WEBVIEW=true;',
    'const window={VeraOido};',
    'const document={addEventListener(){}};',
    'const $=()=>({}); const pintar=()=>{}; const pill=()=>{}; const chat=()=>{}; const medir=()=>{}; const med={};',
    'const log=(m)=>{ __log(m); };',
    'const ahora=()=>performance.now();',
    'function oidoNativoDisponible(){ return true; }',
    'function oidoNativoElegido(){ return true; }',
    'function oidoServidorElegido(){ return false; }',
    'function _oidoOn(){ return false; } function _oidoOff(){} function pararOido(){}',
    'function _bargeInParar(){} function _anotarDicho(){} function _anotarDichoUsuario(){}',
    'function _arrancarVigiaSonido(){}',
    'function _pedirVoz(txt){ return Promise.resolve({txt, duration: Math.max(0.8, txt.length*0.065)}); }',
    'function desbloquearVoz(){ return ctxFake; }',
    'function wavAAudioBuffer(c,b){ return b; }',
    'function wavAAudioBufferWrap(c,b){ return b; }',
    extraer('function _vozSonando('),
    extraer('function _sordo('),
    extraer('function callar('),
    extraer('function decir('),
    extraer('function decirPiper('),
    extraer('function _decirPiperEntera('),
    extraer('function _reproducirBuffer('),
    extraer('function _hablandoOn('),
    variante(extraer('function _hablandoOff('), cfg),
    extraer('function _oidoNativoOn('),
    extraer('function _oidoNativoOff('),
    extraer('function _prearmePosible('),
    extraer('function _vozSonandoEn('),
    extraer('function _colaEcoMs('),
    // el TICK del pre-arme es una sentencia suelta en la pagina: se copia tal cual
    SRC.slice(SRC.indexOf('setInterval(()=>{\n  try{\n    if(!activo || mudo || activoRec || _sesionViva'),
              SRC.indexOf('}, 100);', SRC.indexOf('setInterval(()=>{\n  try{\n    if(!activo || mudo || activoRec || _sesionViva'))+8),
    extraer('function rearmarNativo('),
    'window.veraOidoResultado = function(texto){',
    extraer('window.veraOidoResultado = function(').split('\n').slice(1).join('\n'),
    'window.veraOidoError = function(codigo){',
    extraer('window.veraOidoError = function(').split('\n').slice(1).join('\n'),
    // turno(): espeja las lineas relevantes del turno real
    `async function turno(texto){
       if(pensando) return;
       pensando=true; pensandoDesde=Date.now();
       __turno(texto);
       await __dormir(__cfg.llmMs);
       for(const frase of __respuestaDe(texto)){
         if(!hablando){ try{ _hablandoOn(); }catch(e){} }
         await decir(frase);
       }
       pensando=false;
       if(activo){
         if(oidoNativoElegido() && !mudo && !_interrumpido){ rearmarNativo(__cfg.rearmeMs!=null?__cfg.rearmeMs:150); }
       }
     }`,
    `async function saludar(txt){
       _finStream=true; _pendAudio=0;
       try{ await decir(txt); }finally{ _finStream=false; _hablandoOff(); sordoHasta=Date.now()+400; }
     }`,
    'return {get resultado(){return window.veraOidoResultado},get error(){return window.veraOidoError},get hablando(){return hablando},get pensando(){return pensando},get activoRec(){return activoRec},get _genVoz(){return _genVoz},get _genPend(){return _genPend},get _finStream(){return _finStream},get _pendAudio(){return _pendAudio},get _vozFin2(){return _vozFin},get sordoHasta(){return sordoHasta},get _vozFin(){return _vozFin},get _vozFuentes(){return _vozFuentes},set pensando(v){pensando=v},_hablandoOn,_hablandoOff,_prearmePosible,hablo(ts){ _hablaInicio=ts; },_reproducirBuffer,setFinStream(v){_finStream=v},setPendAudio(v){_pendAudio=v},_sordo,_vozSonando,_oidoNativoOn,_oidoNativoOff,rearmarNativo,decir,callar,turno,saludar};',
  ].join('\n');

  const ctxFake = {
    get currentTime(){ return NOW/1000; },
    state: 'running',
    resume(){},
    createBufferSource(){
      const src = {buffer:null, onended:null, connect(){}, start(t0){
        const de = Math.max(0, (t0||0))*1000;
        const dur = (src.buffer.duration)*1000;
        sonidos.push({de: NOW + de, a: NOW + de + dur, quien:'vera', texto: src.buffer.txt});
        setTimeout_(()=>{ if(src.onended) src.onended(); }, de + dur);
      }, stop(){}};
      return src;
    },
    destination:{}
  };

  // el cuerpo devuelve objetos; necesitamos la API: la rearmo con un return extra
  const fn2 = new Function('setTimeout','clearTimeout','setInterval','clearInterval','Date','performance',
    '__log','__turno','__dormir','__cfg','__respuestaDe','ctxFake','VeraOido',
    cuerpo.replace('return {get hablando','const API={get hablando') + '\nreturn API;');
  const pwa = fn2(setTimeout_, clearTimeout_, setInterval_, clearInterval_, FakeDate, perf,
    m => logPWA.push(`${(NOW/1000).toFixed(2)}  [PWA] ${m}`),
    t => { turnos.push({t: NOW, texto: t}); logPWA.push(`${(NOW/1000).toFixed(2)}  [TURNO] "${t}"`); },
    dormir, cfg,
    texto => cfg.respuesta(texto),
    ctxFake, VeraOido);

  // espera a que una promesa se resuelva MIENTRAS corre el reloj virtual
  async function esperar(p, msMax){
    let listo = false, err = null;
    Promise.resolve(p).then(()=>{ listo = true; }, e => { listo = true; err = e; });
    let t = 0; const tope = msMax || 60000;
    while(!listo && t < tope){ await avanzar(20); bombearResultados(); t += 20; }
    if(err) throw err;
    return listo;
  }
  return {NOW:()=>NOW, avanzar, dormir, esperar, VeraOido, bombearResultados, sonidos, resultados, turnos, logPWA, errores, pwa,
          hablarUsuario(texto, durMs){ sonidos.push({de: NOW, a: NOW + durMs, quien:'usuario', texto}); },
          get sesiones(){ return sesiones; }};
}


// ═══════════════════════════ ESCENARIOS ═══════════════════════════
function cfg(extra){
  return Object.assign({llmMs:1200, silencioMs:1500, latenciaArranque:180, colaParar:150,
    retardoResultado:250, aec:false, saludo:['Hola, ¿qué tal?'],
    respuesta:()=>['Me llegó cortado, así que no sé qué querés preguntar.','Completame la frase y te contesto.']}, extra);
}
async function avanzar(m, ms){ const fin=m.NOW()+ms; while(m.NOW()<fin){ await m.avanzar(20); m.bombearResultados(); } }
const norm = s => (s||'').toLowerCase().replace(/[^a-záéíóúñ0-9 ]/g,' ').split(/\s+/).filter(w=>w.length>3);
function esEco(texto, veraLoDicho){
  const p = norm(texto), v = norm(veraLoDicho);
  if(!p.length) return false;
  return p.filter(w => v.includes(w)).length / p.length >= 0.6;
}
let fallas = 0;
const ok = (c, m) => { console.log((c?'  OK   ':'  FALLA')+' · '+m); if(!c) fallas++; };

async function palabrasPerdidas(c){
  const m = crearMundo(c);
  m.pwa._oidoNativoOn();
  await m.esperar(m.pwa.saludar(c.saludo.join(' ')));
  const frase = 'Che que clase de cosa es esto';
  m.hablarUsuario(frase, frase.split(/\s+/).length*350);
  await avanzar(m, 9000);
  const t = m.turnos[0] ? m.turnos[0].texto : '';
  return {t, perdidas: frase.split(/\s+/).length - (t?t.split(/\s+/).length:0)};
}

async function caso(nombre, conf, guion){
  const m = crearMundo(conf);
  await guion(m);
  const vera = conf.respuesta().join(' ') + ' ' + conf.saludo.join(' ');
  const ecos = m.turnos.filter(t => esEco(t.texto, vera));
  console.log('\n=== ' + nombre);
  console.log('  turnos: ' + JSON.stringify(m.turnos.map(t=>t.texto)));
  ok(ecos.length === 0, 'la voz de Vera NO entra como pedido del usuario');
  return m;
}

async function main(){
  console.log('SIMULADOR DEL OIDO — corre el codigo real de voz/index.html con reloj virtual\n');

  console.log('== 1) PALABRAS PERDIDAS al arrancar la charla (usuario habla al terminar el saludo)');
  for(const [n,c] of [['sin AEC (sin pre-arme) ', {aec:false}],
                      ['AEC activo (pre-arme)  ', {aec:true}],
                      ['AEC miente (no cancela)', {aecDice:true, aecReal:false}]]){
    const r = await palabrasPerdidas(cfg(c));
    console.log(`  ${n} -> "${r.t}"  (palabras perdidas: ${r.perdidas})`);
    ok(r.perdidas <= 1, n.trim()+': se pierde a lo sumo la primera palabra');
  }

  await caso('2) micro abierto durante la respuesta (bucle error_5)', cfg({}), async m=>{
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    m.hablarUsuario('Che que clase de cosa es esto', 1800);
    await avanzar(m, 4000);
    try{ m.pwa._oidoNativoOn(); }catch(e){}
    await avanzar(m, 9000);
  });

  await caso('3) resultado atrasado de la sesion anterior', cfg({retardoResultado:2600}), async m=>{
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    m.hablarUsuario('Che que clase de cosa es esto', 1800);
    await avanzar(m, 12000);
  });

  await caso('4) usuario habla encima de la cola de Vera', cfg({}), async m=>{
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    m.hablarUsuario('Che que clase de cosa es esto', 1800);
    await avanzar(m, 3000);
    m.hablarUsuario('y despues que hago', 1200);
    await avanzar(m, 9000);
  });

  await caso('5) usuario contesta ni bien termina la respuesta', cfg({}), async m=>{
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    m.hablarUsuario('Che que clase de cosa es esto', 1800);
    await avanzar(m, 4600);
    m.hablarUsuario('y despues que hago', 1200);
    await avanzar(m, 9000);
  });


  await caso('6) alguien abre el micro MIENTRAS Vera habla (watchdog/vigia)', cfg({aec:true}), async m=>{
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    m.hablarUsuario('Che que clase de cosa es esto', 1800);
    await avanzar(m, 3600);          // Vera ya esta contestando
    // el peor caso: alguien (vigia/watchdog) llama a _oidoNativoOn en plena voz
    for(let k=0;k<12;k++){ try{ m.pwa._oidoNativoOn(); }catch(e){} await avanzar(m, 200); }
    await avanzar(m, 6000);
  });

  await caso('7) dos frases SIN hueco (gapless) con pre-arme', cfg({aec:true}), async m=>{
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    m.hablarUsuario('Che que clase de cosa es esto', 1800);
    await avanzar(m, 3000);
    m.pwa.setFinStream(true); m.pwa.setPendAudio(0);
    await m.pwa._reproducirBuffer({txt:'Me llegó cortado, así que no sé qué querés preguntar.', duration:3.5});
    await avanzar(m, 3600);          // hueco de red antes de la 2da frase
    await m.pwa._reproducirBuffer({txt:'Completame la frase y te contesto.', duration:3.0});
    await avanzar(m, 6000);
  });

  // ── 8) TALADO: cuantas palabras se pierden segun CUANDO arrancas a hablar ──
  console.log('\n== 8) TALADO: "bueno vamos a ver si es como me decis" arrancando a hablar');
  console.log('   (ms despues de que termina el saludo | palabras perdidas | eco)');
  const FRASE = 'bueno vamos a ver si es como me decis';
  async function talado(demoraMs, conf){
    const m = crearMundo(cfg(conf));
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    if(demoraMs) await avanzar(m, demoraMs);
    m.hablarUsuario(FRASE, FRASE.split(/\s+/).length*330);
    await avanzar(m, 9000);
    const t = (m.turnos[0]||{}).texto || '';
    const dichas = FRASE.split(/\s+/);
    const capt = t.split(/\s+/).filter(Boolean);
    // cuantas palabras del principio se perdieron: busco donde arranca lo capturado
    let perdidas = dichas.length;
    if(capt.length){
      const i = dichas.findIndex(w => w.toLowerCase() === capt[0].toLowerCase());
      perdidas = i >= 0 ? i : dichas.length;
    }
    return {t, perdidas};
  }
  for(const d of [0, 100, 250, 500, 1000, 2000]){
    const a = await talado(d, {aec:false});
    const b = await talado(d, {aec:true});
    console.log(`   ${String(d).padStart(4)} ms | ${a.perdidas} palabra(s) | ${b.perdidas} palabra(s)`);
    ok(a.perdidas <= 1 && b.perdidas <= 1, `se pierde a lo sumo la primera palabra (${d} ms)`);
  }

  await caso('9) la APK avisa que el habla arranco DURANTE la voz de Vera', cfg({}), async m=>{
    m.pwa._oidoNativoOn();
    await m.esperar(m.pwa.saludar('Hola, ¿qué tal?'));
    m.hablarUsuario('Che que clase de cosa es esto', 1800);
    await avanzar(m, 3600);              // Vera contestando
    // el reconocedor (mal abierto) avisa que empezo a hablar AHORA, con Vera sonando
    try{ m.pwa._oidoNativoOn(); }catch(e){}
    m.pwa.hablo(m.NOW() + 1796869000000);
    await avanzar(m, 6000);
  });
  console.log(fallas ? `\n${fallas} FALLA(S)` : '\nTODO OK');
  process.exit(fallas?1:0);
}
main();
