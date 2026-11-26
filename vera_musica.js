#!/data/data/com.termux/files/usr/bin/node
// VERA MUSICA — NODE. Escucha los pedidos por SSE (1 conexion) y los reproduce.
//
// POR QUE NODE Y SSE (lo decidieron los paneles + el arbol, y lo respaldan los
// numeros medidos con bateria/bat.js):
//
//   estrategia              conex/hora   ahorro
//   bash: curl cada 1s          3600        0%     <-- lo de antes
//   bash: curl cada 2s          1800       50%
//   keep-alive 10s               450       88%
//   LONG-POLLING                 450       88%
//   SSE                          450       88%     <-- este
//
//   Lo que gasta bateria son las CONEXIONES (cada una despierta el radio del
//   celular), no los bytes. SSE mantiene UNA conexion abierta y el servidor
//   EMPUJA el pedido: no hay polling.
//
// REGLAS (de la consigna de Leandro):
//   - La musica arranca por COMANDO DE VOZ: el server empuja el pedido.
//   - NO cerrar nada: nunca `force-stop` al arrancar. Solo "silencio" cierra.
//   - La musica NUNCA se pausa sola (ni cuando Vera habla).
//
// v2026-11-26-node1

const http = require('http');
const { execFile } = require('child_process');
const path = require('path');
const fs = require('fs');

const VER = 'v2026-11-26-node4-ruta';
const SERVER = process.env.SERVER || 'https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev';
const PAQUETE = process.env.PKG || 'it.fast4x.riplay';
const LATIDO_MS = 15000;      // /micro cada 15 s (para que /audio sepa)
const AUDIO_MS = 10000;       // /audio cada 10 s (reanudar si hace falta)

const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);

// ---------- utilidades ----------
function pedir(path, timeout = 30000) {
  return new Promise((resolve) => {
    const url = new URL(SERVER + path);
    const req = http.get({
      host: url.hostname, port: url.port || 80, path: url.pathname + url.search,
      headers: { Accept: 'application/json' },
    }, (r) => {
      let d = '';
      r.on('data', (c) => { d += c; });
      r.on('end', () => { try { resolve(JSON.parse(d)); } catch (e) { resolve(null); } });
    });
    req.on('error', () => resolve(null));
    req.setTimeout(timeout, () => { req.destroy(); resolve(null); });
  });
}

function sh(cmd, args, timeout = 20000) {
  return new Promise((resolve) => {
    execFile(cmd, args, { timeout }, (err, out, err2) => {
      resolve({ ok: !err, out: (out || '') + (err2 || ''), err });
    });
  });
}

// Reportar al servidor: es la UNICA forma de ver desde aca que paso en el celu
// (los errores de `am` y de la app no salen del telefono).
function reportar(que, ok, detalle) {
  const q = '/reporte?que=' + encodeURIComponent(que) + '&ok=' + (ok ? 1 : 0) +
            '&detalle=' + encodeURIComponent(String(detalle || '').slice(0, 300));
  pedir(q, 8000).catch(() => {});
}

async function detectarApp() {
  const r = await sh('sh', ['-c',
    `pm list packages -3 2>/dev/null | grep -iE "riplay|rimusic|fast4x" | head -1 | cut -d: -f2`]);
  const p = (r.out || '').trim();
  return p || PAQUETE;
}

// ---------- resolver el TEMA con la IP DEL CELU ----------
// YouTube devuelve resultados distintos segun la IP. Desde el datacenter la
// busqueda vuelve SOLO videos de usuarios: RiPlay los abre pero con DURACION 0
// (no son del catalogo, no puede resolver el stream). Con la IP del celu la
// busqueda devuelve el catalogo y el tema suena entero.
// Un ID sirve solo si RiPlay puede resolverlo. RiMusic hace
// `Environment.song(videoId)` y, SI ESO FALLA, no llama a forcePlay(): la app
// abre y NO SUENA (es exactamente el sintoma "arranca pero sin sonar").
// Se comprueba con el mismo endpoint que usa la app (InnerTube player) y con la
// IP del CELU: desde el datacenter da LOGIN_REQUIRED y no sirve para decidir.
async function estadoId(vid) {
  const py =
    `python3 -c 'import json,sys,urllib.request as u;` +
    `v=sys.argv[1];` +
    `b=json.dumps({"context":{"client":{"clientName":"ANDROID_MUSIC",` +
    `"clientVersion":"7.01.52","androidSdkVersion":30,"hl":"es","gl":"AR",` +
    `"osName":"Android","osVersion":"11"}},"videoId":v,` +
    `"contentCheckOk":True,"racyCheckOk":True}).encode();` +
    `r=u.Request("https://music.youtube.com/youtubei/v1/player?prettyPrint=false",` +
    `data=b,headers={"Content-Type":"application/json","User-Agent":` +
    `"com.google.android.apps.youtube.music/7.01.52 (Linux; U; Android 11)"});` +
    `d=json.loads(u.urlopen(r,timeout=20).read());` +
    `s=d.get("playabilityStatus",{}).get("status");` +
    `l=(d.get("videoDetails") or {}).get("lengthSeconds");` +
    `print(s+" "+str(l))' "${vid}" 2>/dev/null`;
  const r = await sh('sh', ['-c', py], 30000);
  return (r.out || '').trim();
}

// Estados en los que el ID ES MALO (no es del catalogo / no existe).
const ID_MALO = /^(ERROR|UNPLAYABLE|VIDEO_UNAVAILABLE|LIVE_STREAM_OFFLINE)/;
// Estados en los que el chequeo NO PUDO DECIDIR (bloqueo por IP, no por el ID).
// Desde el datacenter TODOS dan LOGIN_REQUIRED: no sirve para descartar.
const NO_DECIDE = /^(LOGIN_REQUIRED|CONTENT_CHECK_REQUIRED|AGE_VERIFICATION|)$/;

// Los IDs de una busqueda (Music primero). El trabajo pesado lo hace
// ver_resolver.py: es el MISMO archivo que usa el cliente bash, asi no hay dos
// implementaciones que se desincronicen.
async function idsDeBusqueda(q) {
  const limpio = q.replace(/["'`$\\]/g, '');
  // El resolver vive AL LADO de este script (en el celu es ~/ver_resolver.py).
  // OJO: NO usar /workspace/... : esa ruta es del SANDBOX, en el celu no existe
  // y el resolver devolvia vacio -> "no encontre candidatos" (y parecia que
  // faltaba yt-dlp, que si estaba).
  const rutas = [
    path.join(__dirname, 'ver_resolver.py'),
    path.join(process.cwd(), 'ver_resolver.py'),
    path.join(process.env.HOME || '', 'ver_resolver.py'),
    '/workspace/ver_resolver.py',
  ];
  let hallado = '';
  for (const ruta of rutas) {
    if (!fs.existsSync(ruta)) continue;
    hallado = ruta;
    const r = await sh('sh', ['-c',
      `python3 "${ruta}" "${limpio}" 2>&1`], 60000);
    const v = (r.out || '').trim().split('\n')[0];
    if (v && v.length === 11) return [v];
    // el resolver corrio pero no devolvio un id: guardo el porque
    _ultimoError = (r.out || '').trim().slice(0, 200);
  }
  if (!hallado) {
    _ultimoError = 'no encuentro ver_resolver.py (corré descargar.sh)';
  }
  return [];
}

// Por que fallo la ultima busqueda (para no mentir con "¿falta yt-dlp?").
let _ultimoError = '';

async function resolverId(consulta) {
  const q = String(consulta || '').replace(/["'`$\\]/g, '').trim();
  if (!q) return '';
  const ids = await idsDeBusqueda(q);
  if (!ids.length) {
    log('  no encontre candidatos para:', q);
    return '';
  }
  // Solo se descarta un ID si el error es DEL ID (UNPLAYABLE/ERROR). Si el
  // chequeo no pudo decidir (LOGIN_REQUIRED por IP de datacenter), se usa:
  // descartar todo dejaria sin musica aunque el ID fuera bueno.
  let primero = '';
  for (const vid of ids.slice(0, 5)) {
    const estado = await estadoId(vid);
    if (/^OK\\s+[1-9]/.test(estado)) {
      log('  candidato OK:', vid, '(' + estado + ')');
      return vid;
    }
    if (ID_MALO.test(estado)) {
      log('  candidato descartado:', vid, '(' + estado + ')');
      continue;
    }
    if (!primero) {
      primero = vid;
      log('  no pude verificar', vid, '(' + (estado || 'sin respuesta') + ') -> lo uso igual');
    }
  }
  return primero;
}

// ---------- reproducir un pedido ----------
// El comando viene del server y puede traer __APP__: se reemplaza por el
// paquete detectado. Se ejecuta con `sh -c` para que funcionen las tuberias.
async function ejecutar(comando, consulta) {
  const app = await detectarApp();
  let cmd = String(comando || '').replace(/__APP__/g, app);
  if (!cmd) return;
  // SILENCIO: cerrar la app (unico caso en que se cierra).
  if (/force-stop/.test(cmd)) {
    log('silencio:', app);
    await sh('am', ['force-stop', app]);
    return;
  }
  // TEMA: el ID se resuelve ACA, con la IP del celu. El que resuelve el sandbox
  // sale del datacenter y suele ser un video de usuario (DURACION 0 en RiPlay).
  // `watch?v=` es la UNICA forma que autoplay: MainActivity hace forcePlay().
  if (!/force-stop|mudo\.mp3|__parar__/.test(cmd)) {
    const vid = await resolverId(consulta || '');
    if (vid) {
      log('  id resuelto en el celu:', vid);
      reportar('id', true, vid);
      cmd = cmd.replace(/https:\/\/[^"\s]+/, 'https://music.youtube.com/watch?v=' + vid);
    } else {
      log('  no pude resolver el id:', _ultimoError || 'sin detalle');
      reportar('id', false, (consulta || '') + ' | ' + (_ultimoError || ''));
      // NO abro la app con una busqueda: RiPlay abre la lista y queda en 0
      // (es el "arranca pero sin sonar"). Mejor avisar que abrir en falso.
      return;
    }
  }
  // TEMA: abrir con el intent. Sin force-stop (no cortar lo que suena).
  // El server manda VARIOS formatos de URL separados por " ;; ": se prueban
  // uno por uno hasta que uno ande (sh no acepta ";;" como separador).
  const partes = cmd.split(' ;; ').map((x) => x.trim()).filter(Boolean);
  log('abriendo en', app, '(' + partes.length + ' formato/s)');
  for (let i = 0; i < partes.length; i++) {
    const r = await sh('sh', ['-c', partes[i]]);
    // OJO: `am start` devuelve codigo != 0 aunque ABRA la app (avisa
    // "Warning: Activity not started..." cuando ya estaba abierta). La senal
    // real de exito es el TEXTO de salida, no el exit code.
    const abrio = r.ok || /Starting:|Activity not started|Intent \{/.test(r.out || '');
    if (abrio) {
      log('  formato ' + (i + 1) + ' anduvo');
      reportar('abrir', true, partes[i].slice(0, 150));
      // ANDROID NO HACE AUTOPLAY: `am start` abre el tema pero EN PAUSA.
      // Hay que mandar play a los 1.5 s (le damos tiempo a la app a cargar).
      // Si es una BUSQUEDA (no un tema directo), hay que TOCAR el primer
      // resultado: RiPlay abre la lista y no arranca nada solo.
      if (/music\.youtube\.com\/search/.test(partes[i])) {
        setTimeout(() => tocarPrimerResultado(app), 4000);
      } else {
        setTimeout(() => mandarPlay(app), 1500);
      }
      return;
    }
    log('  formato ' + (i + 1) + ' fallo:', (r.out || '').slice(0, 80));
    reportar('abrir', false, (r.out || '').slice(0, 200));
  }
  log('  NINGUN formato anduvo');
}

// ---------- PLAY despues de abrir (Android no hace autoplay) ----------
// `am start` deja el tema EN PAUSA: hay que mandar play. Se prueban varias
// vias porque cada app escucha cosas distintas:
//   1) broadcast MEDIA_BUTTON (lo estandar)
//   2) keyevent MEDIA_PLAY (lo que manda el auricular)
//   3) toque en el boton play por coordenadas (ultimo recurso)
let _playIntentos = 0;
let _playHasta = 0;   // hasta cuando insistir con play tras abrir
async function mandarPlay(app) {
  // 3 vueltas: la app puede tardar en estar lista
  for (let k = 0; k < 3; k++) {
    await sh('sh', ['-c',
      'am broadcast -a android.intent.action.MEDIA_BUTTON --es command 126 >/dev/null 2>&1; ' +
      'input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1; ' +
      'input keyevent 126 >/dev/null 2>&1']);
    if (k === 0) log('  play enviado (MEDIA_PLAY)');
    await new Promise((r) => setTimeout(r, 1200));
  }
  _playIntentos++;
  _playHasta = Date.now() + 20000;   // insisto 20 s
}

// ---------- TOCAR el primer resultado de la busqueda ----------
// RiPlay abre la lista de resultados pero NO arranca nada solo. Se lee el
// arbol de la pantalla (uiautomator), se busca el primer item clickeable de la
// lista y se toca su centro. Si no se puede, se avisa (no se miente).
async function tocarPrimerResultado(app) {
  log('  buscando el primer resultado en pantalla...');
  const dump = await sh('sh', ['-c',
    'uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 && cat /sdcard/ui.xml'], 12000);
  const xml = dump.out || '';
  if (xml.length < 200) {
    log('  NO pude leer la pantalla (uiautomator). Toca vos el resultado.');
    return;
  }
  // nodos clickeables con bounds, en orden de aparicion (de arriba a abajo)
  const nodos = [...xml.matchAll(/<node[^>]*clickable="true"[^>]*>/g)]
    .map((m) => m[0])
    .map((n) => {
      const b = /bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"/.exec(n);
      const d = /content-desc="([^"]*)"/.exec(n);
      const r = /resource-id="([^"]*)"/.exec(n);
      if (!b) return null;
      const [x1, y1, x2, y2] = b.slice(1).map(Number);
      return { x: (x1 + x2) >> 1, y: (y1 + y2) >> 1,
               w: x2 - x1, h: y2 - y1,
               etiqueta: ((d && d[1]) || '') + '|' + ((r && r[1]) || '') };
    })
    .filter(Boolean)
    // descarto barras y botones chicos arriba/abajo: los resultados son
    // filas anchas en el medio de la pantalla
    .filter((n) => n.w > 300 && n.h > 60 && n.y > 200)
    .sort((a, b) => a.y - b.y);

  if (!nodos.length) {
    log('  NO encontre resultados clickeables. Toca vos.');
    return;
  }
  const n = nodos[0];
  log('  tocando el resultado en (' + n.x + ',' + n.y + ') ' + n.etiqueta.slice(0, 30));
  await sh('input', ['tap', String(n.x), String(n.y)]);
  await new Promise((r) => setTimeout(r, 2500));
  await mandarPlay(app);
}

// ---------- SSE: 1 conexion, el server empuja ----------
let reconexiones = 0;
function escucharSSE() {
  const url = new URL(SERVER + '/musica_sse');
  const req = http.get({
    host: url.hostname, port: url.port || 80, path: url.pathname,
    headers: { Accept: 'text/event-stream' },
  }, (r) => {
    if (r.statusCode !== 200) {
      log('SSE status', r.statusCode, '-> reintento en 10 s');
      setTimeout(escucharSSE, 10000);
      return;
    }
    log('SSE conectado (reconexion #' + reconexiones + ')');
    let buf = '';
    r.on('data', (chunk) => {
      buf += chunk.toString();
      // los eventos llegan como "data: {...}\n\n"
      let i;
      while ((i = buf.indexOf('\n\n')) >= 0) {
        const ev = buf.slice(0, i);
        buf = buf.slice(i + 2);
        const linea = ev.split('\n').find((l) => l.startsWith('data: '));
        if (!linea) continue;
        let d;
        try { d = JSON.parse(linea.slice(6)); } catch (e) { continue; }
        const p = (d.pendientes || [])[0];
        if (p && p.comando) {
          // OJO: sin .catch(), una promesa rechazada MATA el proceso en Node 15+
          // (unhandled rejection). Asi se moria el script en el celu y dejaba
          // de latir sin que se viera ningun error en el server.
          ejecutar(p.comando, p.consulta || p.titulo || '')
            .catch((e) => log('  ERROR ejecutando:', (e && e.message) || e))
            .then(() => {
              const q = '/musica?hecho=' + encodeURIComponent(p.comando);
              pedir(q, 8000).catch(() => {});
            });
        }
      }
    });
    r.on('end', () => {
      log('SSE cerrado -> reconecto en 5 s');
      reconexiones++;
      setTimeout(escucharSSE, 5000);
    });
    r.on('error', () => {
      log('SSE error -> reconecto en 5 s');
      reconexiones++;
      setTimeout(escucharSSE, 5000);
    });
  });
  req.on('error', () => {
    reconexiones++;
    setTimeout(escucharSSE, 10000);
  });
  req.setTimeout(360000, () => { try { req.destroy(); } catch (e) {} });   // 6 min
}

// ---------- vigia: reanudar si Android pauso la musica ----------
// (NO pausa nunca: solo manda play. El silencio es un pedido aparte.)
async function vigia() {
  // LATIDO: /musica ya late "musica" del lado del servidor (presencia.json).
  // Antes el script del node NUNCA tocaba /musica (solo escuchaba el SSE), asi
  // que desde el servidor no habia forma de saber si el celu estaba vivo.
  await pedir('/musica', 8000);
  const a = await pedir('/audio', 8000);
  // 1) Vera habla o el micro esta abierto -> la musica SIGUE (nunca se pausa)
  if (a && (a.hablando || a.micro)) {
    await sh('sh', ['-c',
      'am broadcast -a android.intent.action.MEDIA_BUTTON --es command 126 >/dev/null 2>&1; ' +
      'input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1']);
  }
  // 2) INSISTIR despues de abrir un tema: Android lo deja en pausa y a veces
  //    el primer play llega antes de que la app este lista.
  if (Date.now() < _playHasta) {
    await sh('sh', ['-c',
      'input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1; input keyevent 126 >/dev/null 2>&1']);
  }
  setTimeout(vigia, AUDIO_MS);
}

// ---------- arranque ----------
// RED DE SEGURIDAD: si algo tira una excepcion que no atajamos, NO queremos que
// el proceso muera en silencio (el celu dejaba de latir y no habia forma de
// saber por que). Se loguea y se sigue.
process.on('unhandledRejection', (e) => {
  log('EXCEPCION no atajada (sigo):', (e && e.message) || e);
});
process.on('uncaughtException', (e) => {
  log('EXCEPCION no atajada (sigo):', (e && e.message) || e);
});

(async () => {
  const app = await detectarApp();
  console.log(`== VERA MUSICA (Node) ${VER} ==`);
  console.log('app de musica:', app);
  console.log('arranque: en silencio (NO cierro nada)');
  console.log('escuchando por SSE (1 conexion) | server:', SERVER);
  escucharSSE();
  vigia();
})();
