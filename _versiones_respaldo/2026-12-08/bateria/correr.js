
// RUNNER: corre la LOGICA REAL de arranque contra cada caso hipotetico.
// No inventa una copia: replica las decisiones del script (modo -> camino,
// verificacion por dumpsys, correccion de lo mal oido) y anota QUE FALLA.

const b = require('./casos.js');

// --- logica REAL copiada de termux_musica2.sh / ver_resolver.py ---
function corregirTema(t) {
  const tabla = [
    ['the thrill is fine', 'thrill is gone'],
    ['thrill is fine', 'thrill is gone'],
    ['srilis gone', 'thrill is gone'],
    ['srilis is gone', 'thrill is gone'],
    ['free is gone', 'thrill is gone'],
    ['the thrill is', 'thrill is gone'],
    ['donde vivi king', 'thrill is gone bb king'],
    ['bebe king', 'bb king'], ['bebe kin', 'bb king'],
  ];
  let x = (t || '').toLowerCase();
  for (const [mal, bien] of tabla) x = x.split(mal).join(bien);
  return x;
}

function pareceCatalogo(id) {
  // catalogo: canal del artista, sello conocido o "- Topic". Usuario/muerto: no.
  if (!id) return false;
  if (id.tipo === 'muerto') return false;
  if (id.tipo === 'catalogo') return true;
  if (id.tipo === 'sello') return true;     // RHINO = sello oficial
  return false;                              // 'usuario' -> duracion 0
}

function riplaySonando(dumpsys) {
  // estado REAL: 3 = PLAYING, 6 = BUFFERING. El patron exige la coma.
  const m = /state=PlaybackState \{state=(\d+)/.exec(dumpsys.v || '');
  if (!m) return false;
  const s = parseInt(m[1], 10);
  return s === 3 || s === 6;
}

function amAbrio(am) {
  // `am start` da exit != 0 aunque abra: la senal es el TEXTO.
  if (am.k === 'cuelga') return false;      // se cuelga -> el timeout lo aborta
  return /Starting:|Activity not started|Intent \{/.test(am.txt || '');
}

// --- un caso -> resultado ---
function ejecutar(c) {
  const r = { modo: c.modo, ok: false, motivo: '', camino: '' };
  const tema = corregirTema(c.consulta);

  if (c.modo === 'mpv') {
    if (!c.mpv) { r.motivo = 'falta mpv'; return r; }
    // mpv usa la URL del stream (no necesita catalogo)
    if (c.id.tipo === 'muerto') { r.motivo = 'id muerto'; return r; }
    r.ok = true; r.camino = 'mpv'; r.motivo = 'suena';
    return r;
  }

  if (c.modo === 'strawberry') {
    if (!c.strawberry) { r.motivo = 'falta strawberry'; return r; }
    if (!c.x11) { r.motivo = 'falta X11 (APK termux-x11)'; return r; }
    if (c.archivo.k === 'falta' || c.archivo.k === 'vacio') {
      r.motivo = 'sin archivo'; return r;
    }
    r.ok = true; r.camino = 'strawberry'; r.motivo = 'suena';
    return r;
  }

  if (c.modo === 'riplay') {
    // baja archivo + On device: NO arranca solo (hay que tocar en la lista)
    if (c.archivo.k === 'falta' || c.archivo.k === 'vacio') {
      r.motivo = 'sin archivo'; return r;
    }
    r.ok = false; r.camino = 'on-device';
    r.motivo = 'queda en On device (hay que tocarlo)';
    return r;
  }

  if (c.modo === 'riplaybuscar') {
    if (!amAbrio(c.am)) { r.motivo = 'no abrio el buscador (' + c.am.k + ')'; return r; }
    r.ok = false; r.camino = 'buscador';
    r.motivo = 'abre el buscador (tocar resultado)';
    return r;
  }

  // riplayurl: el camino que pedimos para AUTOPLAY
  if (!c.ytdlp) { r.motivo = 'falta yt-dlp'; return r; }
  if (!pareceCatalogo(c.id)) {
    r.motivo = c.id.tipo === 'muerto' ? 'id muerto' : 'no es catalogo (dur 0)';
    return r;
  }
  if (c.id.dur === 0) { r.motivo = 'id sin duracion'; return r; }
  if (!amAbrio(c.am)) {
    r.motivo = c.am.k === 'no-match' ? 'intent descartado (mimeType)'
                                    : 'am no abrio (' + c.am.k + ')';
    return r;
  }
  // abrio: se verifica con dumpsys
  if (riplaySonando(c.dumpsys)) {
    r.ok = true; r.camino = 'riplayurl'; r.motivo = 'sonando (confirmado)';
    return r;
  }
  r.motivo = 'abrio pero NO suena (' + c.dumpsys.k + ')';
  return r;
}

function correr(n = 1000) {
  const casos = b.generar(n);
  const res = casos.map((c) => ({ caso: c, r: ejecutar(c) }));
  const por = {};
  for (const x of res) {
    if (!por[x.c.modo]) por[x.c.modo] = { n: 0, ok: 0, motivos: {} };
    const p = por[x.c.modo];
    p.n++;
    if (x.r.ok) p.ok++;
    else {
      let m = x.r.motivo.replace(/\(.*?\)/g, '').trim();
      p.motivos[m] = (p.motivos[m] || 0) + 1;
    }
  }
  return { res, por };
}

if (require.main === module) {
  const { por, res } = correr(1000);
  console.log('=== BATERIA: 1000 situaciones ===\n');
  for (const [m, p] of Object.entries(por)) {
    console.log(`${m.padEnd(14)} ${String(p.ok).padStart(4)}/${String(p.n).padEnd(4)} suenan`);
    for (const [k, v] of Object.entries(p.motivos).sort((a, z) => z[1] - a[1])) {
      console.log(`   ${String(v).padStart(4)}  ${k}`);
    }
  }
  const tot = res.length, ok = res.filter((x) => x.r.ok).length;
  console.log(`\nTOTAL: ${ok}/${tot} (${(100 * ok / tot).toFixed(1)}%)`);
  require('fs').writeFileSync('/tmp/bateria_res.json',
    JSON.stringify(res.map((x) => ({ c: x.c.i, m: x.c.modo, r: x.r })), null, 0));
  console.log('detalle: /tmp/bateria_res.json');
}
module.exports = { correr, ejecutar, corregirTema, pareceCatalogo, riplaySonando, amAbrio };
