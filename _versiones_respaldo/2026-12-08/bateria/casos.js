
// BATERIA DE 1000 SITUACIONES HIPOTETICAS para el arranque de musica en RiPlay.
// Cada caso es {nombre, comando, modo, salida_am, dumpsys, archivos, espera}.
// El runner simula Termux+Android y corre la LOGICA REAL del script.

function fy(seed) {           // PRNG reproducible
  let s = seed;
  return () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; };
}

// --- generadores de cada dimension del problema ---
const MODOS = ['mpv', 'riplayurl', 'riplaybuscar', 'riplay', 'strawberry'];

const IDS = [
  // catalogo (canal del artista)
  { id: 'xVxCtt3s_1M', canal: 'B.B. King', dur: 228, tipo: 'catalogo' },
  { id: 'Cr8K88UcO0s', canal: 'Bad Bunny', dur: 222, tipo: 'catalogo' },
  { id: 'BIBpeA1szPM', canal: 'Michael Jackson', dur: 358, tipo: 'catalogo' },
  { id: 'SgXSomPE_FY', canal: 'RHINO', dur: 666, tipo: 'sello' },
  // usuario (el problema)
  { id: 'oica5jG7FpU', canal: 'Nicolas Reboux', dur: 329, tipo: 'usuario' },
  { id: '0gsIlnSFhDM', canal: 'THE REFLEX', dur: 362, tipo: 'usuario' },
  { id: '-pJS2krClCg', canal: 'melkummeth', dur: 784, tipo: 'usuario' },
  // muertos
  { id: 'hDhAGmfTIEM', canal: '', dur: 0, tipo: 'muerto' },
  { id: 'jfTvIA7_12M', canal: '', dur: 0, tipo: 'muerto' },
];

const SALIDAS_AM = [
  { k: 'ok', txt: 'Starting: Intent { act=android.intent.action.VIEW }', desc: 'abrio' },
  { k: 'ya-abierta', txt: 'Warning: Activity not started, its current task has been brought to the front', desc: 'ya estaba' },
  { k: 'no-match', txt: 'Error: Activity not started, unable to resolve Intent', desc: 'no matchea (mimeType)' },
  { k: 'sin-permiso', txt: 'Error: Permission Denial: not allowed to start activity', desc: 'sin overlay' },
  { k: 'cuelga', txt: '', desc: 'am se cuelga' },
];

const DUMPSYS = [
  { k: 'playing', v: 'state=PlaybackState {state=3, position=1000, speed=1.0}' },
  { k: 'pausado', v: 'state=PlaybackState {state=2, position=0, speed=1.0}' },
  { k: 'buffering', v: 'state=PlaybackState {state=6, position=0, speed=1.0}' },
  { k: 'sin-dato', v: '' },
  { k: 'otra-app', v: 'state=PlaybackState {state=3, position=0, speed=1.0}' },
];

const CONSULTAS = [
  'thrill is gone de bb king', 'the thrill is fine de bb king',
  'srilis gone de bb king', 'titi me pregunto de bad bunny',
  'thriller de michael jackson', 'poneme un blues', 'silencio',
  'poneme rock', 'la cucaracha', '', 'a', 'zzzzzzzzzzzzzzz',
  'thrill is gone', 'bb king', 'poneme el tema de ayer',
];

const ARCHIVOS = [
  { k: 'm4a', ext: 'm4a', size: 4200000 },
  { k: 'webm', ext: 'webm', size: 3800000 },
  { k: 'opus', ext: 'opus', size: 3600000 },
  { k: 'falta', ext: null, size: 0 },
  { k: 'vacio', ext: 'm4a', size: 0 },
];

function generar(n = 1000) {
  const rnd = fy(20261127);
  const casos = [];
  for (let i = 0; i < n; i++) {
    const id = IDS[Math.floor(rnd() * IDS.length)];
    const am = SALIDAS_AM[Math.floor(rnd() * SALIDAS_AM.length)];
    const ds = DUMPSYS[Math.floor(rnd() * DUMPSYS.length)];
    const arch = ARCHIVOS[Math.floor(rnd() * ARCHIVOS.length)];
    const consulta = CONSULTAS[Math.floor(rnd() * CONSULTAS.length)];
    const modo = MODOS[Math.floor(rnd() * MODOS.length)];
    casos.push({
      i, nombre: `caso-${i}`,
      modo, consulta, id, am, dumpsys: ds, archivo: arch,
      x11: rnd() < 0.5,            // hay servidor grafico
      strawberry: rnd() < 0.5,     // esta instalado
      mpv: rnd() < 0.7,            // esta instalado
      ytdlp: rnd() < 0.8,
    });
  }
  return casos;
}

module.exports = { generar, MODOS, IDS, SALIDAS_AM, DUMPSYS, CONSULTAS, ARCHIVOS };
