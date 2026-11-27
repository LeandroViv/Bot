// RUNNER: corre la LOGICA REAL de arranque contra cada caso hipotetico.
const b = require('./casos.js');

function corregirTema(t) {
  const tabla = [
    ['the thrill is fine', 'thrill is gone'],
    ['thrill is fine', 'thrill is gone'],
    ['srilis gone', 'thrill is gone'],
    ['srilis is gone', 'thrill is gone'],
    ['free is gone', 'thrill is gone'],
    ['the thrill is', 'thrill is gone'],
    ['donde vivi king', 'thrill is gone bb king'],
    ['bebe king', 'bb king'], ['bebe kin', 'bb king']
  ];
  let x = (t || '').toLowerCase();
  for (const par of tabla) x = x.split(par[0]).join(par[1]);
  return x;
}

function pareceCatalogo(id) {
  if (!id) return false;
  if (id.tipo === 'muerto') return false;
  if (id.tipo === 'catalogo') return true;
  if (id.tipo === 'sello') return true;
  return false;
}

function riplaySonando(d) {
  const m = /state=PlaybackState \{state=(\d+)/.exec((d && d.v) || '');
  if (!m) return false;
  const s = parseInt(m[1], 10);
  return s === 3 || s === 6;
}

function amAbrio(am) {
  if (!am || am.k === 'cuelga') return false;
  return /Starting:|Activity not started|Intent \{/.test(am.txt || '');
}

function ejecutar(c) {
  const r = { modo: c.modo, ok: false, motivo: '', camino: '' };

  if (c.modo === 'mpv') {
    if (!c.mpv) { r.motivo = 'falta mpv'; return r; }
    if (c.id.tipo === 'muerto') { r.motivo = 'id muerto'; return r; }
    r.ok = true; r.camino = 'mpv'; r.motivo = 'suena';
    return r;
  }

  if (c.modo === 'strawberry') {
    if (!c.strawberry) { r.motivo = 'falta strawberry'; return r; }
    if (!c.x11) { r.motivo = 'falta X11 (APK termux-x11)'; return r; }
    if (c.archivo.k === 'falta' || c.archivo.k === 'vacio') { r.motivo = 'sin archivo'; return r; }
    r.ok = true; r.camino = 'strawberry'; r.motivo = 'suena';
    return r;
  }

  if (c.modo === 'riplay') {
    if (c.archivo.k === 'falta' || c.archivo.k === 'vacio') { r.motivo = 'sin archivo'; return r; }
    r.camino = 'on-device';
    r.motivo = 'queda en On device (hay que tocarlo)';
    return r;
  }

  if (c.modo === 'riplaybuscar') {
    if (!amAbrio(c.am)) { r.motivo = 'no abrio el buscador (' + c.am.k + ')'; return r; }
    r.camino = 'buscador';
    r.motivo = 'abre el buscador (tocar resultado)';
    return r;
  }

  // riplayurl
  if (!c.ytdlp) { r.motivo = 'falta yt-dlp'; return r; }
  if (!pareceCatalogo(c.id)) {
    r.motivo = (c.id.tipo === 'muerto') ? 'id muerto' : 'no es catalogo (dur 0)';
    return r;
  }
  if (!c.id.dur) { r.motivo = 'id sin duracion'; return r; }
  if (!amAbrio(c.am)) {
    r.motivo = (c.am.k === 'no-match') ? 'intent descartado (mimeType)'
                                      : 'am no abrio (' + c.am.k + ')';
    return r;
  }
  if (riplaySonando(c.dumpsys)) {
    r.ok = true; r.camino = 'riplayurl'; r.motivo = 'sonando (confirmado)';
    return r;
  }
  r.motivo = 'abrio pero NO suena (' + c.dumpsys.k + ')';
  return r;
}

function correr(n) {
  n = n || 1000;
  const casos = b.generar(n);
  const res = casos.map(function (c) { return { caso: c, r: ejecutar(c) }; });
  const por = {};
  res.forEach(function (x) {
    const m = x.caso.modo;
    if (!por[m]) por[m] = { n: 0, ok: 0, motivos: {} };
    por[m].n++;
    if (x.r.ok) { por[m].ok++; }
    else {
      const k = x.r.motivo.replace(/\(.*?\)/g, '').trim();
      por[m].motivos[k] = (por[m].motivos[k] || 0) + 1;
    }
  });
  return { res: res, por: por };
}

function informe(n) {
  const out = correr(n || 1000);
  const lineas = ['=== BATERIA: ' + (n || 1000) + ' situaciones ===', ''];
  Object.keys(out.por).forEach(function (m) {
    const p = out.por[m];
    lineas.push(m.padEnd(14) + ' ' + String(p.ok).padStart(4) + '/' +
                String(p.n).padEnd(4) + ' suenan');
    Object.keys(p.motivos).sort(function (a, z) { return p.motivos[z] - p.motivos[a]; })
      .forEach(function (k) {
        lineas.push('   ' + String(p.motivos[k]).padStart(4) + '  ' + k);
      });
  });
  const tot = out.res.length;
  const ok = out.res.filter(function (x) { return x.r.ok; }).length;
  lineas.push('');
  lineas.push('TOTAL: ' + ok + '/' + tot + ' (' + (100 * ok / tot).toFixed(1) + '%)');
  return { texto: lineas.join('\n'), out: out };
}

module.exports = { correr: correr, informe: informe, ejecutar: ejecutar,
                   corregirTema: corregirTema, pareceCatalogo: pareceCatalogo,
                   riplaySonando: riplaySonando, amAbrio: amAbrio };

if (require.main === module) {
  const r = informe(1000);
  console.log(r.texto);
  require('fs').writeFileSync('/tmp/bateria_res.json', JSON.stringify(
    r.out.res.map(function (x) {
      return { i: x.caso.i, modo: x.caso.modo, id: x.caso.id.id,
               tipo: x.caso.id.tipo, am: x.caso.am.k,
               dumpsys: x.caso.dumpsys.k, ok: x.r.ok, motivo: x.r.motivo };
    })));
  console.log('\ndetalle: /tmp/bateria_res.json');
}
