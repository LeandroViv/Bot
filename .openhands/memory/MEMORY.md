# MEMORY — bot de voz "Vera" (proyecto de Leandro)

## ▓▓ RADIO (SUB/WAVE) — leer RADIO.md ▓▓
Hay una **radio continua con DJ de IA** (SUB/WAVE en Docker) publicada en
**work-1** (12000). Vera sigue en **work-2** (12001); la agenda se movio al
**12010 interno**. Todo el detalle operativo (plugins de musica, voz, LLM,
comandos y trampas) esta en **`RADIO.md`** en la raiz del proyecto.
Resumen: `docker` no arranca solo (usar `setsid dockerd`); el vigilante ya lo
levanta; fuentes `ccmixter` y `audius` (sin descargar) o `navidrome` (su musica);
voz `es_AR-daniela-high`; LLM = Ollama local `llama3.2:1b` en 172.18.0.1:11434.


## ▓▓ ESTADO AL 09/12 — LEER ESTO PRIMERO ▓▓
**Proyecto vivo**: `/workspace/project/46f8fa06c9da45968718351458471c11`
(symlinks: `/workspace/voz`, `/workspace/agenda`, `/workspace/tgbot`).
**Levantar todo**: `bash arrancar.sh` (~5 min, instala deps). Verificar:
`curl 127.0.0.1:12001/salud` y `:12000/salud` (los dos 200).
**Detalle del dia**: `.openhands/memory/2026-12-08.md` (813 lineas, todo el 08
y 09 de diciembre).

**10/12 — ECO POR FUENTE, ronda 3 (generacion + fin real)**: detalle en
`.openhands/memory/2026-12-10.md`. En `voz/index.html`: `_genVoz`/`_genRec`
(descarta el resultado de una escucha anterior a que Vera hable), `_sordo()`
ancorada a `_vozFuentes` (fin REAL del audio, no la estimacion), rearme del oido
nativo con reintento controlado y watchdog que respeta el motor NATIVO.

### REGLA DE ORO: LA APK NO SE RECOMPILA PARA CAMBIOS DE PWA/SERVIDOR
La APK es solo el WebView y recarga siempre (`LOAD_NO_CACHE` + cache-buster).
Cambios en `voz/index.html`, `agenda/mapa.html`, `tgbot/*.py` o `voz/servidor.py`
se aplican SOLOS. Recompilar la APK **solo** por cambios en `apk/` (Java o
manifiesto). El boton "Instalar la app de Vera" del bot entrega `/vera.apk`.

### QUE SE HIZO EL 08-09/12 (todo verificado en vivo)
1. **Union de todo**: 336 archivos que solo estaban en el respaldo se copiaron
   al vivo; 114 versiones que diferian quedaron en `_versiones_respaldo/`.
2. **Respaldo automatico REAL**: `respaldo.yml` en `main` (GitHub solo agenda
   los schedule de la rama default), elige el sandbox que TIENE el proyecto,
   y `GH_PAT` (no `GH_TOKEN`, que no existe). Guardian con **auto-disparo cada
   9 min** porque el `schedule` de GitHub corrio 3 veces en 24 h (11 h caido).
3. **Oido**: la APK usa `VOICE_COMMUNICATION` + `MODE_IN_COMMUNICATION` (AEC del
   sistema) y `recrearReconocedor()` ante error 11. El tic del micro se silencia
   con `STREAM_SYSTEM=0` mientras escucha.
4. **Eco**: `_esEcoEstricto` (85% de palabras identicas) reemplazo el filtro por
   palabras "similares" que borraba frases del usuario. `_sacarEcoInicial` exige
   5 palabras LITERALES. Cierre por SONIDO (`onRmsChanged` -> `veraOidoNivel`),
   2200 ms de silencio real.
5. **Intencion por IA**: `_intencion(texto)` en `voz/servidor.py` (viaje, mapa,
   musica, silencio, volumen, hora, agenda, estudiar, llamada, lugar,
   autocodigo, charla, pedido). Reemplaza las listas de triggers: *"sos un
   pelotudo"* -> charla (NO abre mapa). Las listas viejas son respaldo.
6. **Auditor de respuestas**: `_auditar_respuesta()` antes de contestar, en los
   DOS caminos del agente. Mapas -> contrasta con `mapas.tramo` (Atocha
   inventado se corrige); hora -> `_hora_ba()`; cualquier otro asunto -> la IA
   audita su propia salida.
7. **Mapas**: `LUGARES_FIJOS` (coordenadas exactas, ~45 de BA + ~25 de Madrid)
   aplicado en `geocodificar()` (la base de TODO). "Congreso" = de la Nacion;
   "Congreso de Tucuman" = Belgrano; "Avenida Congreso" = la calle.
8. **Dibujo del recorrido**: `gtfs_ba.recorrido` solo acepta shapes que pasen
   a <=150 m de las DOS paradas; `_geo_tramo` audita puntas (<=700 m) y largo
   (<=3x la recta). La 57 tenia el shape de otro ramal (pasaba a 4523 m) y
   dibujaba un rodeo por Villa Crespo.
9. **Transporte en el mapa**: `EN TRANSPORTE PUBLICO` con `gtfs_ba.lineas_directas`
   (2 s la 1ra, 0.00 s con cache). NO usar `pasos_viaje` para eso (34 s).
   "Abre a las 05:30" cuando la linea esta fuera de servicio.
10. **Mapa web**: centro CABA (era CORDOBA), panel de navegacion ABIERTO,
    campos Desde/Hasta con **autocompletado mientras escribis** (los dos),
    buscador acotado a la zona (Nominatim NO hace prefijos: se resuelve por
    prefijo contra `LUGARES_FIJOS`).
11. **GET y POST de `/mapa` usan la MISMA funcion** (`_datos_mapa`).
12. **APK + Telegram**: el boton Atender abre la APK (`com.vera.app`) por el
    filtro VIEW; la APK lee el link (`urlDeIntent`, `onNewIntent`).

### TRAMPAS QUE YA ME COSTARON TIEMPO (no repetir)
- **`tgbot/memoria/mapas.jsonl` es CACHE**: despues de tocar mapas/geocoding hay
  que purgar `dir:`, `transb:`, `gtfsdir:`, `pasos:`, `geo:`, `pts:`,
  `geocerca:`, `partiria:` o el servidor sigue devolviendo lo viejo.
- **Arreglar el endpoint NO alcanza**: hay que abrir `mapa.html` con Chromium
  (CDP), esperar ~15 s y leer `#info.innerText` + `map.getCenter()`.
  `curl` al endpoint miente sobre lo que el usuario ve.
- **`ast.parse` no alcanza**: al mover funciones grandes se pierden helpers y el
  `NameError` sale recien al ejecutar. Probar la LLAMADA.
- **`ciudad_de()` devuelve la CLAVE del GTFS** (`"ba"`), no un nombre de ciudad.
- **`_pedido_pesado`** decide si avisa "lo pienso": mapas tarda 8-15 s, asi que
  las marcas de mapa estan incluidas.
- **Nombrar el archivo de la conversacion**: los sandboxes se reciclan; el
  codigo vive en `/workspace/project/<id>` y se respalda en `vera-backup`.


## RESPALDO AUTOMATICO (08/12): como esta armado y por que
- **Dos capas**: `respaldo.sh` adentro del sandbox (cada 2 h) y el workflow
  `.github/workflows/respaldo.yml` en GitHub (cada 6 h, sin OpenHands).
- **`respaldo.yml` TIENE que estar en `main`**: GitHub solo agenda los `schedule`
  de la rama DEFAULT. Estuvo solo en `vera-backup` y el cron NUNCA corrio.
- El workflow **elige el sandbox que tiene el proyecto** (`voz/servidor.py`), no
  "el primero RUNNING" (hay 5 vivos). Probado: run `48186142869`.
- `vigilante.sh` tiene `flock` (se apilaba 4-5 copias). Relanza `respaldo.sh`.
- El log de respaldo va a `respaldo.log` del proyecto (no `/tmp`: se lo lleva el
  reciclado).
- **PROYECTO VIVO = `46f8fa06c9da45968718351458471c11`** y ahora tiene TODO:
  se le sumaron los 336 archivos que solo estaban en el respaldo (politica,
  convocar, conducta, cuantica, mirofish/, vibecoding, tests...). Las 114
  versiones que diferian quedaron en `_versiones_respaldo/2026-12-08/`.
- Detalle completo y trampas: `.openhands/memory/2026-12-08.md`.

## RESPALDO (04/12): lo que NO hay que volver a romper
- **El proyecto vivo es `46f8fa06...`** (original completo). `e2f10438...` es la
  reconstruccion del 30/11 y es PEOR, pero tiene los modulos del 03/12
  (`politica.py`, `convocar.py`, `conducta.py`, `cuantica.py`, `mirofish/`,
  `voz/mirofish.html`) que al vivo le faltan.
- **Las charlas se "borraban" por `podar_charlas.sh`**: `vigilante.sh` lo corria
  cada 5 min y hacia `rm` de los eventos viejos. DESACTIVADO (linea comentada);
  el script ahora exige `--si`. Los eventos SON la charla.
- **`guardar_github.sh` ya NO usa `--force`** (borraba el historial en cada
  push), **fusiona** (parte del arbol de la rama y encima el disco) y **resucita
  borrados** desde `${commit_que_borro}^`. Ver `.openhands/memory/2026-12-04.md`.
- **Token**: el `GITHUB_TOKEN` del entorno es `ghu_` = SOLO LECTURA. El que
  escribe es `GH_TOKEN` (`ghp_`) en `/workspace/.env.voz`.
- El helper de credenciales GLOBAL de OpenHands pisa el token de la URL: en el
  repo temporal hay que hacer `git config --local credential.helper ""`.
- Red de seguridad: `.github/workflows/respaldo.yml` (GitHub, cada 6 h, sin
  OpenHands). Si no hay sandbox vivo, avisa y NO toca el repo.
- `tools/traer_charlas.py` archiva las conversaciones a `charlas/` (nunca borra).

## SANDBOX ACTUAL (el de aswrhciktrzuaris MURIO)
- Runtime **`cggskukbpfpfmajs`**, repo en **`/workspace/project/46f8fa06c9da45968718351458471c11`**
  (NO en `/workspace`; solo hay symlinks de agenda/tgbot/voz).
  Agenda `https://work-1-cggskukbpfpfmajs...` / voz `https://work-2-cggskukbpfpfmajs...`
- Arrancar TODO: `bash <repo>/arrancar.sh` (recrea symlinks + instala deps).
  Voz sola: `bash <repo>/reinstalar/arrancar_voz_v3.sh`.
- **El que corre es el SUPERVISOR** (`supervisor_voz.sh`): para reiniciar de verdad,
  matar supervisor Y `voz/servidor.py`.
- **/salud, /perillas, /ajustes = WORK-2 (12001); agenda = WORK-1 (12000).**
- El sandbox SE PAUSA -> 502 "Bad Gateway". Un proceso de adentro NO lo despierta:
  hace falta el cron EXTERNO (`reinstalar/cron_ping.md`, `/ping` cada 5 min).

## REGLA DE ORO: NUNCA `/tmp` EN TERMUX
`/tmp` **NO EXISTE** en Termux -> `Permission denied` y el comando NI SE EJECUTA.
Usar `$HOME`, `$PREFIX/tmp`, `$TMPDIR`. Rompio 3 veces (mpv.log, socket de X11).
Toda llamada a Android (`monkey`, `am`, `input`, `dumpsys`, `termux-media-scan`,
`termux-open`) VA CON `timeout`: cualquiera se cuelga y traba el bucle ENTERO.
Y en scripts del CELU nunca hardcodear `/workspace/...` (ruta del sandbox):
usar `dirname "$0"` o `$HOME`.

## MUSICA: estado final y POR QUE
### Modos (`REPRODUCTOR=`, en `termux_musica2.sh`)
| valor | que hace |
|---|---|
| (sin flag) **mpv** | suena YA desde Termux. Proceso del sistema, sobrevive minimizar |
| `riplayurl` | busca y le pasa el LINK a RiPlay (autoplay real del intent) |
| `riplaybuscar` | abre el BUSCADOR de RiPlay con el texto (toca el resultado vos) |
| `riplay` | baja el archivo y aparece en RiPlay > On device |
| `strawberry` | GUI en Termux via termux-x11 (necesita la APK) |

NO hay plan B automatico: cada modo hace SOLO lo suyo.

### RIPLAY: lo verificado leyendo su codigo (RiMusic)
- `watch?v=<id>` -> `Environment.song()` + **`forcePlay()`** = AUTOPLAY real.
- La ruta `"search"` EXISTE en MainActivity pero el manifest **no declara
  `pathPrefix="/search"`** -> ese intent no matchea (abre con la lista vieja).
- `am start` **SIN `-t`**: el filtro `/watch` no declara mimeType; con `-t` el
  intent se DESCARTA (sintoma: "abre pero sigue la lista anterior").
- `MEDIA_PLAY_FROM_SEARCH` esta declarado pero el callback moderno no lo implementa.
- RiPlay **NO acepta archivos** (no declara `audio/*` ni `file://`): `termux-open`
  abre el selector y RiPlay no aparece. Es cliente de YouTube.
- **"sin duracion" / pantalla vacia = el ID NO es del catalogo** (video de usuario).

### Elegir el ID correcto (`ver_resolver.py`)
- `extract_flat` sobre MUSIC devuelve **canal=None**; el canal SI viene de
  `ytsearch` y, si falta, se pide metadata completa.
- Criterio: canal **== artista** > canal que contiene al artista > "- Topic".
  Se descartan canales de subidores (scrolling/lyrics/karaoke/remix/slowed).
- TRAMPA: `_norm("B.B. King")` -> `"b b  king"`. Colapsar espacios Y comparar
  **sin espacios** (`bbking` == `b.b. king`).
- La API de Music (`youtubei/v1/player`, ANDROID_MUSIC) da **LOGIN_REQUIRED** desde
  datacenter para TODO: ahi no sirve para decidir; en el celu (IP residencial) si.

### Descargar (`ver_bajar.py`)
El **CLI de yt-dlp se CUELGA en Termux**; la misma libreria por Python no.
Usar `format: "ba/b"` (no `[ext=m4a]`: no todos tienen m4a -> "Requested format
is not available"). Sin postprocesadores (ffmpeg = otro punto de falla).
Descarga en SEGUNDO PLANO con `timeout`; si el archivo no crece en 45 s, abortar.

## OIDO (voz)
- **DEFAULT = NAVEGADOR** (Web Speech), por pedido de Leandro. Necesita hablar
  fuerte y depende de los servidores de Google: en su celu tira
  `oido error: network` seguido. Boton `#oidoSens` cambia a **SENSIBLE** (Whisper
  del servidor), que anda al 10% de volumen.
- El Web Speech **NO tiene** control de sensibilidad: no se puede "sin gritar".
- **Push-to-talk**: la app arranca en "toca Hablar". `_autoArranque()` intenta
  abrir el micro solo (ya no exige `permissions=="granted"`); si Chrome exige
  gesto, el PRIMER arranque necesita un toque.
- **ECO**: comparar SIN ACENTOS (tabla explicita; `normalize("NFD")` deja residuos).
  `_sacarEcoInicial()` RECORTA el eco del comienzo y devuelve el resto; si queda
  <=2 palabras se DESCARTA (no se muestra como turno del usuario).
  `_loDijoElUsuario()` evita borrar un pedido que el usuario dijo primero.

## CEREBRO
- Key NVIDIA en `~/.config/vera/nvidia.env` (linea `export NVIDIA_API_KEY=nvapi-...`,
  chmod 600). **Sin la key el server dice `cerebro=NO` y cada turno tarda 20-35 s**
  (espera los timeouts). Con la key: **1.0 s**.
- LLM7 `mistral-Nemo-Instruct-2407` da **400** (ya no existe).
- Si no hay NVIDIA_KEY se va DIRECTO a Ollama (local, ~1.2 s).

## Reglas aprendidas (generales)
- En scripts de Termux: nunca `/tmp`, nunca `/workspace`, siempre `timeout`;
  si un daemon se lanza con `( ... ) &` (subshell), el estado se pasa por
  ARCHIVO (las variables del padre NO cruzan).
- No prometer en vano: si no se puede confirmar (dumpsys/estado real), decirlo.
- `dumpsys media_session` imprime `state=PlaybackState {state=3, ...}` (con coma):
  exigir `state=N` al final de linea NO matchea nunca.
- Al probar paginas con acentos: `python3 -m http.server` NO manda charset ->
  usar `<meta charset="utf-8">` o el navegador rompe y el test MIENTE.
- No frases sueltas como gatillos. Re-muestrear cambia el pitch.
- HTTP/1.1 para chunked. No cachear fallbacks (429). PNG a mano (sin PIL).
- Token del bot expuesto -> ROTAR (@BotFather).

## MUSIC ASSISTANT + BRIDGE DE RIPLAY (27/11, instalado y probado)
- RiPlay **FOSS** trae `riplay-bridge`: API `/api/v1` en el MISMO relay (8765,
  mismo token). Solo FOSS, y solo desde **v0.8.8-rc.2** (la 0.8.7 NO lo tiene).
- **BUG UPSTREAM**: el provider `riplay` 0.2.0 del catalogo NO trae
  `setup_flow.py` y MA 2.11 solo agrega providers por el setup flow -> el Add
  falla con `Configuration is invalid: bridge_host is required`.
  Solucion: `--dev-providers-dir` + `PYTHONDEVMODE=1` (sin esa variable no carga)
  y el provider con un `setup_flow.py` propio que llama
  `session.finish(vals, options=vals)` (el provider lee `config.values`, no
  `setup_data`). Meter el archivo en `/data/community_providers/` NO sirve: el
  gate compara el content_hash y reinstala.
- Instalador listo en **`riplay_ma/`** (compose + provider + `verificar.sh` +
  `GUIA.md`). APK buena servida en **`/riplay-foss.apk`** (rc.4).
- Probado de punta a punta con un bridge falso (`/health` usa camelCase
  `trackCount` etc.): libreria importada, player en `playing`, MA baja el audio
  del relay, Range/206 OK.

## LO QUE SE IMPLEMENTO EL 27/11 (todo verificado en vivo)
### MAPAS (`tgbot/mapas.py`) — gratis, sin API key
Nominatim (geocoding) + OSRM (rutas). `pistas()` inyecta origen/destino/km/min
al modelo. Funciones: `direccion` (calle+numero), `que_hay_en` (inversa),
`buscar_direcciones` (desambiguar), `ruta_entre_direcciones`, `tramo` (UNICA
fuente de verdad para la voz y el mapa), `puntos_ruta` (para dibujar),
`que_hacer` (web), `AEROPUERTOS` (barajas/ezeiza/el prat/... con su ciudad
REAL: sin eso "ezeiza" caia en un aeropuerto de Andalucia).
Endpoints: /mapa /quehacer /buscar /geo /direccion /inversa /direcciones
/ruta_dir /saber /estudiar /espontanea /pasos /mapa_pedido.

### MAPA WEBAPP (`agenda/mapa.html` -> /mapa.html)
Leaflet. Dibuja origen/destino y la RUTA real (200+ puntos). Acepta `?q=` y
coordenadas ya resueltas (&olat/&olon/&dlat/&dlon o &plat/&plon) para que el
mapa muestre EXACTAMENTE el viaje que Vera anuncio.
Se abre en **Imagen en Imagen** (Document PiP con iframe; si no hay, Video PiP
dibujando en canvas; si no, boton con la URL + "Copiar link").

### AGENTE GENERAL (`tgbot/agente_general.py`)
Su PROPIA conversacion (`8f2acca2ab424db1b2a1ba7ddb3a06dc`), NO la de trabajo.
`_encargo()` da **UN SOLO comando** (hotel->/buscar, visitar->/quehacer,
estudiar->/estudiar, direccion->/ruta_dir, traslado->/mapa, agenda->/eventos)
+ "PROHIBIDO explorar el repo" + NARRACION obligatoria + empieza con
"PEDIDO DEL USUARIO: ...". **TIENE PRIORIDAD** sobre las herramientas (mapa y
musica quedan de respaldo). Anti-colgue con `/interrupt` (margen +30 s) y
despierta con **`/run`** (no /resume: 404). `vigilar=False` en fuego-y-olvido.

### AUTO-EVALUACION DEL HARNESS (`tgbot/harness.py`)
`evaluar()` detecta DERIVA ("consulta en Google"), INCAPACIDAD ("no tengo
acceso a mapas"), PEDIR AL USUARIO lo que deberia resolver, y **INCOHERENCIA**
(pidio mapa y contesto de Termux). Si encorseta, reintenta con
`relajar_encargo()`.

### TOPES (`tgbot/reintentar.py`)
`con_reintentos` (backoff, solo 429/red), `dividir`, `por_tandas`, `completar`
(devuelve un resultado POR ITEM; avisa lo que falto). Cache: web 6 h
(`memoria/web_cache.jsonl`), rutas por coordenadas. `egm._llm_batch` hace 3
pasadas con pausa. La IA decide si abrir el mapa (`_ia_decide_mapa`, SI/NO).

### UNIVERSIDAD (`tgbot/universidad.py`)
Departamento **turismo** (5 profesores). `estudiar()` guarda por departamento;
`apuntes_para()` inyecta SOLO los del tema (dolar->economia, viaje->turismo).

### LLAMADA ESPONTANEA (`tgbot/llamada_espontanea.py`)
"estoy en X" -> guarda el lugar 24 h. Hilo cada 30 min busca en la web y LLAMA
por **Telegram** (NO necesita Termux). Guardas: anti-spam 2 h, max 3/dia,
silencio nocturno. `/espontanea?probar=1` prueba en seco.

### REGLAS QUE COSTARON TIEMPO
- TODO va en LOS DOS caminos: `pensar()` y `pensar_stream()`.
- **EL PROCESO VIEJO ENGAÑA**: si `pgrep -f voz/servidor.py` esta vacio, el 200
  lo da el PROXY con cache. Verificar PID + `readlink /proc/<pid>/cwd`.
  Tras reiniciar, esperar 15-20 s (TIME_WAIT: "Address already in use").
- El supervisor NO relanza al hijo si muere.
- `agenda/agente.key` CAMBIA cuando se recicla el sandbox -> 401.
- No borrar: invalidar renombrando a `.viejo`.

## PARA CONTINUAR
- **Diario completo 26/27-11: `.openhands/memory/2026-11-26.md`** (cada bug y
  como se midio). Indice viejo: `_memoria/ESTADO.md`, `_memoria/CONTINUAR.md`.
- Pendiente del usuario: probar los modos de musica en el celu y elegir uno.

## Modulos clave
egm (panel+dialogo+consenso), equipos, pensadores, universidad, mundo (saga),
historia, resumen (PNG+prosa), ajustes/perillas (GUI), perfil_voz (cadencia),
rioplatense (oido), congreso, popper (si un ejemplo contradice una regla, se
REFORMULA), swarm/goldfish (paneles), corregir_temas (lo mal oido: "the thrill
is FINE" / "srilis gone" -> "thrill is gone").

## GUI /perillas
ritmo, volumen, tono, timbre, formantes, vibrato, jitter, ADSR, ESPECTRO,
ONDA POR MUESTRA, PITCH POR TRAMO, ONDA POR ARMONICO, DIBUJAR LA ONDA,
IMITAR MI CADENCIA. Todo se aplica al AGENTE al Guardar.

## Comandos bot
/critica /cerrar /universidad /estudiar /mundo /saga /resumen /debate /equipo
/depurar /criticar /codigo /optimizar /id /congreso /reglas /refutar

## MAPA (27/11): UNA sola fuente de verdad
`tgbot/mapas.py::tramo(texto)` devuelve origen/destino/km/min y lo usan
`pistas()` (lo que dice Vera) y `/geo` (lo que dibuja el mapa). El link del
mapa lleva las coordenadas ya resueltas (`&olat&olon&dlat&dlon`).
TRAMPAS medidas: (1) `lugar_del_texto` devolvia la CIUDAD y no el hotel;
(2) Nominatim resuelve "ibis budget calle alcala" a Alcala de Henares (32 km)
porque el nombre trae "Alcala" -> `geocodificar_en()` prueba variantes y elige
la MAS CERCANA a la ciudad; (3) "hasta el hotel" generico geocodifica a
cualquier hotel -> `_GENERICOS_LUGAR` + `recordar_destino` (con lat/lon) para
"ese hotel"; (4) `_pide_ver_mapa` era lista de frases exactas -> ahora verbo +
sustantivo. Detalle: `.openhands/memory/2026-11-27.md`.

## ENDPOINTS QUE NO EXISTIAN (27/11, arreglados)
- `GET /diario?n=N` (voz): existia solo por POST -> el agente recibia 404 y
  contestaba sin memoria.
- `GET /api/lecturas` y `POST /api/plan_lectura` (agenda): el prompt de
  `agenda/agente.py` los manda usar y daban 404. Ahora hay `textos.json` +
  `POST /api/textos`; el plan parte cada texto en sesiones de <=180 min.

## MAPA EN LA PWA: PANEL, NO window.open (28/11, arreglado)
Leandro: *"cuando hago clic en mapa reemplaza pestana de agente; habiamos dicho
que abra imagen imagen"*.
**CAUSA**: el respaldo de PiP hacia `window.open(url, "_blank")`. En la PWA
INSTALADA (`display: standalone`) Android NO abre ventana nueva: navega la
MISMA pestana -> te saca de la llamada y del chat. Y las dos vias de PiP
fallaban siempre porque el pedido llega por `setInterval` y PiP **exige un
GESTO del usuario** (`NotAllowedError`). Resultado: SIEMPRE caia en el boton.
**ARREGLO** (`voz/index.html`): `_mapaBoton` ahora monta un **panel flotante**
dentro de la PWA (iframe de `/mapa.html` + barra arrastrable por pointer events
+ ⤢ Imagen en imagen + ✕). `_mapaPiP(url, consulta, manual)`: desde el timer
NO se rehace el panel (bucle); desde el boton ⤢ (toque real) se intenta PiP y
si falla queda el panel. **NUNCA navegar**: cero `window.open`/`location.href`.
**COMO SE PRUEBA**: chromium headless + CDP `Runtime.evaluate` llamando
`_mapaOfrecer(url,q)`; verificar que `location.href` NO cambia y que hay
`#panelMapa`. Para saber si el mapa DIBUJO (no un iframe vacio): capturar PNG
(`Page.captureScreenshot`) y contar colores distintos en la zona del mapa
(un iframe vacio da 1-2; el mapa real dio 394, con el verde (173,209,158) y el
beige (242,239,233) de OpenStreetMap).

## "ME APARECE SIN DATOS" = EL PENDIENTE NO SE MARCABA (28/11, arreglado)
Dos causas, las dos medidas:
1. **`pensar()` (chat/Telegram/agenda) llamaba al agente y volvia SIN dejar
   `_MAP_PEND`** -> la PWA no abria nada. `pensar_stream()` SI lo dejaba: por
   eso andaba por voz y no por texto. Ahora los DOS caminos lo dejan.
2. **`/mapa` sin coordenadas caia en `pistas()`**, que devuelve solo la
   cabecera "=== DATOS REALES DE MAPAS ===" sin el punto -> el mapa dibujaba
   "Sin datos". Ahora resuelve con `tramo()` y devuelve `PUNTO: ...` (un lugar)
   u `ORIGEN/DESTINO` (recorrido).
**3ra cosa**: la nota del encargo decia *"deci mostrame el mapa"* aunque el
usuario lo acabara de pedir -> Vera le pedia repetir. Ahora dice que el mapa YA
se esta abriendo.

## AGENTE: SE CAIA POR CONTEXTO LLENO, NO POR EL CEREBRO (28/11, arreglado)
Leandro: *"me parece que el cerebro caido, me falla en contestar"*.
**CAUSA REAL**: `LLMBadRequestError - context_length_exceeded`: 984.763 tokens
de entrada sobre un limite de 1.048.576. NVIDIA y `agente.key` estaban BIEN
(200). Cada pedido fallaba y se leia como cerebro caido.
**`/condense` NO SIRVE**: 409 *"No condenser configured"* (este agent-server no
tiene condensador).
**ARREGLO**: `tgbot/agente_conv.py` (nuevo) rota a una conversacion NUEVA en el
MISMO sandbox al pasar `AGENTE_TOPE_TOKENS` (600k, configurable). Estado en
`tgbot/memoria/agente_conv.json` (gitignoreado). Idempotente + TTL de 5 min
(`AGENTE_TTL_CHEQUEO`) para no sumarle latencia a cada turno (medido: 0.25s la
1ra, 0.000s despues). Enganchado en `pensar()`, `pensar_stream()`,
`agenda/agente.py` y `arrancar.sh`. `/salud` publica **`agente_conv`**.
**TRAMPA CARA**: `POST /api/v1/app-conversations` devuelve el id de una
**START-TASK**, no el de la conversacion. `?ids=<ese id>` devuelve `[null]` y
el agent-server contesta `{"error":"no existe"}`. La conversacion real esta en
`GET /api/v1/app-conversations/start-tasks/search` como `app_conversation_id`
(recien cuando termina el aprovisionamiento). El endpoint es
`start-tasks/search`, NO `start-tasks` (422).
**NUNCA volver a la conversacion original ante un error de red**: era volver a
la LLENA (el bug que esto vino a arreglar). Si `_meta()` falla, se usa la
guardada.

## "AL AMPLIAR EL MAPA DESAPARECE" (28/11, arreglado)
Leandro: *"cuando lo quiero ampliar me desaparece"*.
**CAUSA**: el boton ⤢ pedia Imagen en Imagen y despues borraba el panel con
`if(_pipDoc || _pipVideo)`. En Android `documentPictureInPicture` **no existe**,
asi que iba a Video PiP, que fallaba por DOS motivos y **igual borraba el panel**:
1. `_mapaVideoPiP` hacia `await fetch("/geo")` ANTES de `requestPictureInPicture`.
   **El gesto del usuario se CONSUME en el primer `await`** -> `NotAllowedError`.
   Regla: todo lo que necesite gesto va ANTES del primer await.
2. Nadie verificaba que el PiP hubiera quedado ABIERTO de verdad.
**ARREGLO** (`voz/index.html`):
- `_mapaPiP()` ahora **devuelve true/false** y verifica la realidad:
  Document PiP -> `documentPictureInPicture.window` existe y no esta `closed`;
  Video PiP -> `document.pictureInPictureElement` no es null.
- El panel **solo se retira si `_mapaPiP` devolvio true**. Si no, el mapa sigue.
- En `_mapaVideoPiP` el orden es: canvas + video + `requestPictureInPicture()`
  PRIMERO, y despues los datos/dibujo (con un cartel "Cargando el mapa...").
- **DOS botones separados**: ⤢ = AMPLIAR el panel aca mismo (52% <-> 100% de la
  pantalla, `p.dataset.grande`), que no puede fallar; ⧉ = Imagen en imagen.
  Antes un solo boton hacia las dos cosas y por eso "ampliar" dependia de PiP.
- `_mapaOfrecer` restaura el panel cuando `_mapaPiP` da false (si no, quedaba
  sin panel al reescribir la funcion; me paso y el test lo cazo).
**COMO SE PRUEBA** (chromium headless + CDP, con `Input.dispatchMouseEvent`,
NO `.click()`: `.click()` no da activacion de usuario y el test mentiria):
- ampliar: `getBoundingClientRect()` pasa de ~386x468 a 420x900 y el panel SIGUE.
- achicar: vuelve a 386x468.
- Android simulado: `Object.defineProperty(window,'documentPictureInPicture',
  {value:undefined})` -> ⧉ da `pictureInPictureElement != null` y recien ahi se
  va el panel.

## EL SANDBOX SE RECICLO (28/11 ~02:15): que se lleva y que sobrevive
Leandro: *"se cayo el server de voz"*. **No era el codigo**: el container arranco
de cero (PID 1 a las 02:15:52, `uptime` 14 min) y se llevo TODOS los procesos.
**COMO SE DISTINGUE** (no adivinar):
- `ps -o lstart= -p 1` -> hora de arranque del container. Si es reciente, fue
  reciclado; si no, es un crash de un proceso.
- Si cayeron TAMBIEN el supervisor y la agenda, es el sandbox, no el server.
- `/tmp` se vacia: `/tmp/voz.log` y `/tmp/arranque.log` NO EXISTEN. Eso lo
  confirma. (Los logs nuevos van ahi de nuevo.)
**QUE SOBREVIVE**: el repo, `.env.voz`, `agenda/agente.key` y `memoria/`.
**QUE HAY QUE REHACER**: `bash <repo>/arrancar.sh` (levanta ollama, agenda,
supervisor de voz, bot, vigilante, latido).
**LO QUE MAS ROMPE**: `agenda/agente.key` queda **401** (la session_api_key
cambia con el reciclado) -> el agente "no contesta". `renovar_key.sh` lo
arregla, PERO **`OPENHANDS_API_KEY` NO llega al script** en el arranque (el
entorno viene pelado y los procesos salen con `setsid ... &`), asi que salia
con "sin OPENHANDS_API_KEY: no renuevo" y el agente quedaba mudo.
**ARREGLO**: `arrancar.sh` y `renovar_key.sh` ahora BUSCAN el token en
`/workspace/.env.voz` y `~/.config/vera/openhands.env` antes de rendirse.
**RENOVAR A MANO** (si hace falta):
```
curl -s -H "Authorization: Bearer $OPENHANDS_API_KEY" \
 "https://app.all-hands.dev/api/v1/app-conversations?ids=<CONV>" \
 | python3 -c "import sys,json;d=json.load(sys.stdin);print(d[0]['session_api_key'])"
```
va a `agenda/agente.key` con `chmod 600`, y se verifica con
`X-Session-API-Key` -> 200.
**TRAMPA**: `pgrep -af "agenda/servidor.py"` da VACIO aunque este corriendo: el
proceso es `python3 servidor.py` lanzado desde `/workspace/agenda`. Buscar
`servidor.py` a secas o mirar el puerto.

## MAPA: AHORA SE ABRE CON UN BOTON, NO SOLO (28/11, pedido de Leandro)
Leandro: *"Revisa el mapa que me envio de queda en cargando prefiero tocar el
boton che"*.
**ANTES**: el timer (`setInterval` 3 s) abria el mapa solo -> en el celu
aparecia un panel en "Cargando el mapa..." tapando la llamada.
**AHORA** (`voz/index.html`): el timer SOLO deja un **aviso de una linea**
(`#avisoMapaBtn`: "🗺️ Mapa listo: <lugar>" + **Ver mapa** + ✕). El mapa se abre
recien al tocar. El `?hecho=1` se manda **cuando el usuario abre o descarta**,
no antes: asi el aviso sobrevive a recargar la pagina o volver del 2do plano.
**BENEFICIO EXTRA**: el toque es un GESTO REAL -> Imagen en Imagen funciona
siempre (desde el timer nunca podia). Verificado: en escritorio abre Document
PiP; con Document PiP tapado (Android simulado) abre Video PiP real.
**SI EL MAPA NO CARGA**: el panel muestra "Cargando el mapa…" y a los **12 s**
cambia a *"El mapa esta tardando. Tocá ⧉ para verlo aparte."* (antes quedaba
en "Cargando" para siempre y no se sabia si estaba lento o roto).
**MEDIDO**: `/mapa.html` y `/mapa` y `/geo` responden en **0.06 s** y el mapa
completo (Leaflet + 12 tiles) carga en **0.36 s** desde el sandbox. Si en el
celu tarda, es la red del celu, no el servidor.
**TRAMPA**: `document.pictureInPictureEnabled` es de SOLO LECTURA; para simular
Android hay que tapar `window.documentPictureInPicture` (con
`Object.defineProperty`) y probar el panel llamando `_mapaBoton` directo.

## MAPA: BOTON **Y** QUE SE VEA (28/11, segunda vuelta)
Leandro: *"Mismo problema che. Antes me mostraba el mapa directo para ampliarlo
incluso algo le tocaste che"* y despues *"Que sea con botón pero que se vea"*.
**LO QUE ESTABA MAL**: al pasar a boton puse `_mapaOfrecer(url, consulta)` en el
`onclick`, y esa funcion intenta **Imagen en Imagen PRIMERO**. En el celu eso
terminaba en el canvas dibujado en una ventanita chica (o en nada), **no en el
mapa real**. De ahi el "no se ve" y el "me desaparece".
**AHORA**: el boton **Ver mapa** llama DIRECTO a `_mapaBoton(url, consulta)` =
el panel con el **mapa de verdad** (Leaflet, movible, con zoom). Imagen en
Imagen sigue disponible pero como boton ⧉ aparte, adentro del panel.
**TAMANO**: el panel ya no es media pantalla: `left/right:2%`, `top/bottom:6%`
(medido: **403x792** en un celu de 420x900). ⤢ lo lleva a pantalla completa.
**VERIFICADO CON CAPTURA**: al tocar "Ver mapa" el panel mide 403x792, el cartel
de "Cargando" desaparece (o sea cargo) y el PNG tiene **1912 colores** con el
verde (173,209,158) y el beige (242,239,233) de OpenStreetMap = el mapa SE VE.
La URL de la PWA no cambia.
**REGLA**: para "que se vea", el camino por defecto es el PANEL (iframe real),
NUNCA PiP. PiP dibuja un canvas: sirve para flotar sobre otras apps, no para
"ver el mapa".

## UNIVERSIDAD: A PEDIDO, Y LA IA DECIDE (28/11)
Leandro, en tres correcciones seguidas:
1. *"Se comprende que la universidad en cualquier pedido que sea es aprender
   criticamente de la web los goldfish"*
2. *"Acordate que universidad tenia distintos departamentos como si se tratara
   de facultades"*
3. *"Eso lo tiene que detectar la ia"* + *"Estudiar es a pedido unicamente"*

**DISEÑO FINAL** (vale la pena no volver a moverlo):
- **Estudiar es A PEDIDO.** Yo habia puesto "en cualquier pedido" y estaba MAL:
  un saludo disparaba una busqueda web y Vera contestaba una leccion de ingles.
- **Dos niveles de deteccion**: piso barato sin gastar modelo
  (`parece_estudio`: verbo estudiar/aprender/investigar en cualquier posicion,
  o las palabras universidad/facultad/goldfish) y, si eso no alcanza,
  **`_ia_decide_estudio()`** le pregunta al modelo con clasificacion cerrada
  SI/NO (entiende "mandalos a la facultad a ver lo de las visas").
  Si no hay modelo -> NUNCA estudia por las dudas.
- **12 FACULTADES** (`DEPARTAMENTOS` en tgbot/universidad.py): turismo(5
  profes), economia, ingenieria, tecnologia, salud, derecho, arte, ciencias,
  historia, idiomas, gastronomia, general.
- **La facultad tambien la elige la IA**: `depto_de()` prueba claves y, si
  NINGUNA matchea, `_ia_depto()` con la lista CERRADA de facultades.
  **BUG MEDIDO**: "a donde ir desde madrid" y "visas" caian en `general` porque
  las claves de turismo no tenian ciudades, ni visa/pasaporte, ni "a donde ir".
  Se agregaron (y peso 3 para que turismo gane sobre economia por "precios").
- **Aprender CRITICAMENTE**: el prompt de `estudiar()` descarta material que
  habla de OTRA COSA (si el tema es viajar y el resultado habla de WiFi eduroam
  o desarrollo web, se ignora) y puede contestar "MATERIAL INSUFICIENTE".
  `estudiar_para_responder()` arma una respuesta en prosa (2-3 frases,
  rioplatense) y PROHIBE volcar titulos de paginas.
- **`_universidad_de_paso()`** corre ANTES del agente en `pensar()` y
  `pensar_stream()`. Antes la universidad era herramienta de
  `_usar_herramienta()`, que corre DESPUES: si el agente contestaba, el pedido
  nunca llegaba a estudiar.
- **BUG DE ACENTOS** (el mas caro): `_tema_de()` usaba un regex con conectores
  sin tilde -> con "cómo" (con acento, como lo dicta el oido) NO matcheaba,
  devolvia tema vacio y `estudiar(None)` **elegia un tema AL AZAR**. Ahora
  normaliza NFD sin diacriticos.
**VERIFICADO**: 15/15 en la tabla de ruteo; saludo/hora/musica NO estudian;
pedido explicito -> facultad de Turismo (5 profesores) y respuesta en prosa sin
titulos; y cuando el material no alcanza lo DICE en vez de inventar.

## AGENTE OPENHANDS PRIMERO + TODO AL CHAT (28/11, cierre)
Leandro, ya sin paciencia: *"Acabo de consultar a agente y nada che. Openhands
principio de cascada y que aparezca en chat me tenés harto inutil"*.

### 1) EL AGENTE ES EL PRIMER PASO (se saco la clasificacion)
Antes `_amerita_agente()` le preguntaba al MODELO si el pedido "ameritaba" el
agente. Esa clasificacion (lenta y muchas veces mal) hacia que consultas reales
NO llegaran al agente. Ahora: si no es tramite ni charla obvia, **va al agente**.
Orden final de `pensar()` / `pensar_stream()`:
silencio -> musica -> paneles a pedido -> **AGENTE** -> mapa -> resto.

### 2) TODO APARECE EN EL CHAT DEL AGENTE
**TRAMPA DURA**: el agent-server **solo acepta rol `user`** para publicar:
- rol `agent` -> **422**
- rol `assistant` -> **500** "Only user messages are allowed to be sent to the
  agent"
Por eso `agente_general.publicar()` manda UN mensaje de `user` con la pregunta Y
la respuesta ("[Vera (canal)] <pedido>\n\n -> Vera contesto: <respuesta>") y
`run: false` (publica sin disparar un turno con herramientas).
Se publica desde `/texto` y desde `/texto_stream`, salvo que el agente ya haya
publicado su turno (`_EXTRA.agente_publico`).

### 3) LATENCIA: LOS TRES PROVEEDORES DE NUBE ESTAN CAIDOS (medido 28/11)
| proveedor | error real |
|---|---|
| NVIDIA | **429** Too Many Requests (saturado) |
| LLM7 | **400** "model unavailable" / exige cuenta paga (`pro_access_required`) |
| OpenRouter | **410 Gone** (modelo dado de baja) |
Esperarlos costaba **~50 s por pedido** (un simple "hola" tardaba 51 s).
Arreglos:
- **OLLAMA LOCAL PRIMERO** (`OLLAMA_PRIMERO=1`): vive en el mismo sandbox.
- **MODELO CHICO PARA CLASIFICAR**: `qwen2.5:0.5b` contesta en **~110 ms**;
  `llama3.2:3b` tarda **~22 s** (medido). Se usa el chico para SI/NO y elegir
  facultad, el grande solo para redactar (`_llm(..., modelo=...)`).
- **CORTACIRCUITOS EN ARCHIVO**: `memoria/nvidia_tope.txt`. En memoria NO servia
  porque el server es multi-hilo y cada hilo tenia su propio `_TOPE_HASTA`; se
  volvian a gastar todos los 429 en cada pedido.
- **`_pedir_llm` LANZA la excepcion** en 429: NO devuelve `("__TOPE__", None)`
  como decia su docstring (mentia).
- **GUARDA UNICA DE LEYES** (`_pide_leyes`): habia TRES lugares llamando a
  `leyes.es_pedido` y solo uno tenia guarda. "me entendiste lo que te dije"
  disparaba un descubrimiento de leyes de **116 s**.
- **PANELES EN SEGUNDO PLANO**: armar el arbol con web + debate tardaba **270 s**
  y colgaba el turno. Ahora se avisa y el resultado se publica en el chat cuando
  termina.
**MEDIDO DESPUES**: saludos 1.0 s, "me entendiste" 1.0 s, musica/silencio 27 ms,
consulta real con busqueda web 9.2 s y aparece en el chat.

## ORDEN DEFINITIVO (28/11, correccion de Leandro): OPENHANDS ANTES DE NVIDIA
Leandro: *"Pelotudo antes de Nvidia va la ia de openhands che"* y *"el cerebro
inicial tiene que ser el mismo de openhands / la ia audite el harness"*.

**ORDEN FINAL de un turno** (`pensar()` y `pensar_stream()`):
  silencio -> musica -> autoprogramarse -> **AGENTE OPENHANDS** -> mapa ->
  herramientas -> paneles a pedido
La universidad NO va antes: yo la habia puesto adelante "para que estudie" y eso
rompia todo (estudiaba un tema al azar en 284 s). Ahora el agente recibe el
pedido y, si es de estudio, el mismo encargo lo manda a `POST /estudiar`.

**LA IA AUDITA EL HARNESS en CADA respuesta**: `_auditar(texto, respuesta)` ->
`harness.evaluar()` + `harness.anotar()`, llamada en `/texto` y en
`/texto_stream`. Antes solo se usaba dentro de `agente_general.resolver`, asi
que lo que contestaban las herramientas nunca se auditaba.

### Los 284 s de la llamada real: TRES causas encadenadas
1. **"que los goldfish estudien <TEMA>" estaba en `_ACTIVAR`** -> activaba el
   modo universidad y estudiaba **un tema AL AZAR** ("Economia sostenible en
   Argentina" ante un pedido de turismo). Se saco de `_ACTIVAR`.
2. **La cadena de estudio hacia 4-5 llamadas al modelo** (apunte + critico +
   reflexion + abstraccion + respuesta). Ahora `estudiar_para_responder()` pide
   TODO en UNA llamada (hechos con '#' + respuesta en prosa) y `estudiar()`
   acepta `rapido=True` para saltar la reflexion.
3. **El agente hacia `curl /estudiar` con `-m 240`** -> el propio agente se
   colgaba esperando. Ahora el endpoint tarda ~26-34 s.
**MEDIDO**: 284 s -> 26 s.

### PROVEEDORES (estado real 28/11)
- **NVIDIA: FUNCIONA** (~0.5 s). El 401 que vi fue porque `$NVIDIA_API_KEY` no
  estaba en MI shell; la clave del `.env.voz` da 200. Va PRIMERO.
- **Ollama local: ~19 s por llamada** (CPU del sandbox). Solo como respaldo
  (`OLLAMA_PRIMERO=0` por defecto; ponerlo primero convertia todo en ~40 s).
- LLM7: exige cuenta paga. OpenRouter: 410 Gone.
**VACIO** = si `_llm` no encuentra clave, cae a Ollama y tarda 19 s sin que se
note el motivo.

### OIDO: "network" EN LOOP = VERA SORDA (arreglado)
El log de la llamada tenia ~80 `oido error: network` seguidos: el reconocimiento
del navegador (Google) se cae y el codigo solo AVISABA (el comentario decia que
cambiaba al oido del servidor, pero nadie lo hacia). Ahora a los **5 fallos**
pasa solo al oido SENSIBLE (Whisper) y sigue escuchando.

## DEEPSEEK FREE DE OPENHANDS ES EL CEREBRO (28/11)
Leandro: *"Me refiero a que pongas al principio el DeepSeek free que me ofrece
openhands"*.

**EL AGENTE YA LO USA**: `openhands/deepseek-v4.1-flash`. Se confirma con
`GET /api/conversations/<id>` -> `stats.usage_to_metrics.agent.model_name`.
Como el agente es el PRIMER paso, DeepSeek ya es el cerebro del sistema.

**NO SE PUEDE LLAMAR AL MODELO DIRECTO** (probado a fondo): el proxy
`llm-proxy.app.all-hands.dev` **rechaza todo lo que no sale del agent-server**:
- `Authorization: Bearer <OPENHANDS_API_KEY>` -> 401 token_not_found_in_db
- la key `sk-...` de `/api/keys/llm/managed/current` (se pide con header
  `X-Session-API-Key`) -> **403 "Request rejected by proxy policy"**
- las dos juntas -> 403
- `X-Session-API-Key` sola -> 401 "No api key passed in"
Los modelos disponibles para esa key son solo `deepseek-v4-flash` y
`deepseek-v4.1-flash` (SIN el prefijo `openhands/`, que da 403 team_model_access).
**Consecuencia**: el unico camino al DeepSeek free es pedirselo AL AGENTE.
`tgbot/agente_llm.py` hace eso (POST con `run:true`, lee la respuesta por
timestamp, cache 1 h). Pero **usarlo para clasificar SATURA la cola del agente**:
se midieron cadenas de "turno interrumpido (se colgo)" y respuestas vacias.
Queda apagado por defecto (`OPENHANDS_LLM=0`); sirve cuando haya una SEGUNDA
conversacion dedicada para clasificar.

## ANTI-COLGUE DEL AGENTE: CORTABA ANTES DE CONTESTAR (28/11)
`_limite = espera + 30` con `espera=45` = 75 s, pero el agente tarda 25-45 s en
resolver CON herramientas y a veces mas: lo interrumpia justo antes de contestar
("turno interrumpido (se colgo)" -> respuesta vacia -> cascada). Ahora
`_limite = max(90, espera * 2)`.
**MEDIDO DESPUES**: saludo 9.3 s, tren 6.1 s, "que visitar en edimburgo" 9.2 s,
las tres con respuesta correcta.

## SEGUNDA CONVERSACION: EL CLASIFICADOR (28/11, armada)
Leandro: *"Si armalo che"* (que las clasificaciones vayan a DeepSeek).
- Conversacion dedicada: **`7bf4ef3c08c245b6acbe989cb7777aca`**, guardada en
  `memoria/agente_conv.json` bajo la clave **`clasificador`** (la principal
  sigue en `id`).
- `tgbot/agente_llm.py::_conv_clasificador()` la lee; `preguntar()` le manda el
  pedido a ESA conversacion, no a la que resuelve.
- **POR QUE DOS**: con una sola, clasificar saturaba la cola del agente que
  resuelve -> "turno interrumpido (se colgo)" en cadena y respuestas vacias.
- Medido: **3.2 s** por clasificacion (contra 7.3 s en la principal).
- Se activa con `OPENHANDS_LLM=1` (ahora por defecto). Medido despues:
  saludo 9.5 s, tren 9.1 s, "que visitar" 7.6 s, "me entendiste" 7.6 s.
- **TRAMPA al crear conversaciones**: `POST /app-conversations` devuelve el id
  de una START-TASK; la conversacion real sale de
  `start-tasks/search` -> `app_conversation_id`. Y la `session_api_key` CAMBIA
  con cada reciclado: si da 401, `bash renovar_key.sh`.

## EL CRON ESTUVO APAGADO 9 HORAS (28/11)
`voz/pings.log` salto de **11:15 a 20:38** el mismo dia. Sin latido, el sandbox
se recicla (~3 h de inactividad) y se lleva TODO: procesos, `/tmp` y la key del
agente (401). **El cron externo es lo unico que lo despierta**: no hay proceso
adentro que pueda resucitar un sandbox pausado.
- URL: `https://work-2-<RUNTIME_ID>.prod-runtime.all-hands.dev/ping`
- cron-job.org: cada **5 min**, GET, timeout 30 s, guardar respuesta.
- Verificar: que aparezca una linea nueva en `voz/pings.log` cada 5 min.
- Si el RUNTIME_ID cambia, hay que editar la URL: `bash /workspace/urls.sh`.

## LA UNIVERSIDAD NO LLEGABA A LOS GOLDFISH ESPONTANEOS (28/11, arreglado)
Leandro: *"quiero ver si se activo la universidad de goldfish para que lo usen
los goldfish espontaneos"* y *"la ia tiene que dar cuenta de eso"*.

**ESTADO MEDIDO**: la universidad YA estaba activa (`activa: true`, 25 temas, 12
facultades). Pero **los goldfish espontaneos NO la usaban**:
- `swarm._acervo()` solo inyectaba `abstraer_mas` (leyes/silogismos). Nada de la
  universidad.
- `arbol_pensamiento` no inyectaba NADA de la universidad: pensaba solo con el
  asunto que le pasaban.
**BUG QUE LO TAPABA**: al agregar `apuntes_para()` aparecio
`TypeError: can only concatenate str (not "list") to str` — **`apuntes_para()`
devuelve una LISTA de hechos, no texto**. Se hacia `"..." + _ap` y reventaba; el
`except` se lo comia en silencio y la facultad no llegaba NUNCA. Hay que hacer
`"\n".join("- " + str(h) for h in _ap)`.
**AHORA** (`swarm._acervo` y `arbol_pensamiento._saber`): acervo + un bloque
`=== LO QUE YA ESTUDIO LA FACULTAD (usalo) ===` con los apuntes del tema.
Medido: `_saber` 557 -> **984 chars** y `_acervo` 557 -> **1014**, los dos con
`incluye facultad: True`.

**LA IA DA CUENTA**: `/salud` publica ahora el campo `universidad`
(`activa`, `temas`, `ultimo_estudio_hace_seg`, `departamentos`) via
`_estado_universidad()`. Y si le preguntas al agente "esta activa la
universidad", el encargo lo manda a `curl /salud` y contesta con eso.
Verificado en charla: *"Sí, la universidad está activa: ya estudió 25 temas y
tiene 12 departamentos."* (7.9 s).

## MODO KREATE: AUTOPLAY REAL CON ARCHIVO LOCAL (28/11)
Leandro: *"descargue kreate que es como RiPlay pero acepta la musica descargada.
Decia para hacer lo de autoplay vigilante"*.

**POR QUE KREATE**: RiPlay **NO** declara `audio/*` ni `file://` en su manifest
(verificado en su codigo), asi que con un archivo local Android abre el selector
y RiPlay ni aparece. **Kreate SI acepta archivos** -> el autoplay deja de
depender del catalogo de YouTube: es "bajar + mandar el intent".

**MODO NUEVO** `REPRODUCTOR=kreate` en `termux_musica2.sh`:
1. `reproducir_kreate()`: resuelve el id, baja a `/sdcard/Music` (reusa
   `descargar_async`), indexa en MediaStore y llama `kreate_abrir()`.
2. `_kreate_pkg()`: detecta el paquete probando una lista
   (`com.kreate.music`, `kreate.music`, `app.kreate`, `com.kreate`,
   `me.kreate.music`, `com.kreate.app`) y si no, `pm list packages -3 | grep -i
   kreate`. **Se cachea en `KREATE_PKG`.**
3. `kreate_abrir()`: intent `VIEW` con el `content://` de MediaStore
   (`termux-media-scan -l`) + `-t audio/*` + `-p <paquete>`, después `monkey`
   para traerla al frente, después `_reanudar_riplay` (cascada de play), y
   **VERIFICA con `dumpsys media_session`** (`state=3|6`). Si esta en pausa
   (`state=2`) devuelve 1 y lo dice: no miente con "sonando".
4. **VIGILANTE**: en modo kreate chequea `_pkg_sonando <paquete de Kreate>` (no
   `$APP`, que es RiPlay) y reanuda con la misma cascada. Y NO exige que RiPlay
   este instalado (`APP`).
**PROBADO con Android simulado** (stubs de `pm`/`am`/`dumpsys`/`monkey`):
`com.kreate.music` detectado, archivo bajado -> indexado -> abierto ->
**"Kreate reproduciendo (confirmado)"**; con `state=2` dice "abierto pero en
pausa"; sin Kreate dice "no esta instalado". Los 6 modos siguen, default `mpv`.
**EN EL CELU**: `REPRODUCTOR=kreate bash termux_musica2.sh`. Pendiente que
Leandro confirme el nombre real del paquete (el log lo dice).

## GPS EN EL MAPA (28/11)
Leandro: *"el mapa se le puede agregar un gps consulto"*. Ya habia un boton 📍
pero solo pintaba el punto y mostraba lat/lon crudos (inservible manejando).
**AHORA** (`agenda/mapa.html`):
- `_ubiPedir()`: promesa sobre `getCurrentPosition` con `enableHighAccuracy`,
  `timeout 12000`, `maximumAge 30000`. En el celu da metros, no kilometros.
- `_ubiResolver()`: pinta "Estas aca", resuelve la **DIRECCION REAL** con
  `GET /inversa?lat=&lon=` (geocoding inverso que ya existia) y muestra la
  PRECISION (±N m). Guarda `_yo` para las rutas. Si falla y NO es https, lo dice
  ("el GPS necesita HTTPS o localhost") en vez de un error tecnico.
- Botones que aparecen tras ubicarte: **Que hay cerca** (`/quehacer`) y
  **Al centro** (ruta desde `_yo` hasta lo que haya en el buscador, via
  `/ruta_dir?desde=lat,lon&hasta=...`; dibuja la polilinea).
- Atajo por URL: `mapa.html?ubi=1` pide la ubicacion al abrir.
- El iframe del panel de la PWA ya tenia `allow="geolocation"`.
**PROBADO con CDP** (`Emulation.setGeolocationOverride` en Sol, Madrid +
`Browser.grantPermissions`): resolvio *"Barrio de los Austrias, Sol, Centro,
Madrid, 28013, España"* ±15 m y la ruta a Barajas dio **23,6 km / 25 min** con
la polilinea dibujada. **EL GPS EXIGE HTTPS** (o localhost): las URLs de
work-1/work-2 ya son https, asi que en el celu anda.

## OIDO: "free li poneme de thrill is gone" (28/11, arreglado)
Leandro mando `REPRODUCTOR=kreate bash termux_musica2.sh` y al pedir el tema:
```
-> free li poneme de thrill is gone de bb king
   no pude encontrar el tema (¿yt-dlp instalado?)
```
Dos problemas DISTINTOS, los dos reales:

### 1) EL MENSAJE MENTIA
`resolver_id()` necesita `ver_resolver.py` **al lado del script** (o en `$HOME`).
Si falta, devuelve "" y el log culpaba a **yt-dlp**, que Leandro SI tenia.
Ahora `reproducir_kreate()` diagnostica de verdad: si falta `ver_resolver.py` lo
dice con el `curl` exacto para bajarlo; si falta python3, lo dice; y solo si
estan los dos avisa que "el buscador no devolvio nada".

### 2) LA BASURA DEL OIDO
El ASR pego `"free li "` ADELANTE del verbo. `corregir_temas.py`:
- **`_limpiar_prefijo()`**: si el verbo ("poneme", "tocá"...) aparece CORRIDO
  (no al principio), se tira todo lo de antes.
- **`_sacar_muletilla()`**: quita el verbo y el conector del principio
  ("poneme de thrill is gone" -> "thrill is gone"), porque la orden no es parte
  del titulo y hacia fallar la busqueda.
- **OJO, dos trampas medidas**: (a) `_VERBOS_MUSICA` se recorre **del mas largo
  al mas corto** y exigiendo palabra completa, si no "poneme un blues" salia
  "me un blues" (`pone ` matcheaba antes que `poneme`); (b) la regla
  `("the thrill is", "thrill is gone")` **rompia el caso correcto** "the thrill
  is gone" -> "thrill is gone gone": se saco y se agrego un colapso de
  `gone gone`.

### 3) LA IA CON ACCESO A WEB (pedido de Leandro)
*"Es the thrill is gone, tiene que tener acceso web para darse cuenta"*.
`corregir_con_ia()`: si el diccionario NO reconocio nada, busca en la web
(`cerebro.buscar_web`) y le pide al modelo SOLO el titulo real (responde `NADA`
si no esta seguro). Se usa solo como respaldo, para no gastar un pedido por tema.
**VERIFICADO**: `boemian rapsodi de queen` -> **Bohemian Rhapsody — Queen**;
`the streele is gone bb king` -> **The Thrill Is Gone — B.B. King**.
Resultado de punta a punta: `free li poneme de thrill is gone de bb king` ->
consulta **`thrill is gone de bb king`**.

## KREATE: PAQUETE REAL + NO ARRANCA-Y-FRENA (28/11)
Leandro: *"Kreate no esta instalado"* (y SI estaba) + *"el vigilante me esta
iniciando kreate con un tema que tenia en cola pero sin respetar pedido"* +
*"inicia y frena, tiene que sonar continuo"*. **Tres bugs distintos.**

### 1) NO DETECTABA EL PAQUETE
`_kreate_pkg()` adivinaba nombres (`com.kreate.music`, `app.kreate`...). El real
puede ser **cualquiera** (`com.ebol.kreateapp` en la prueba). Ahora:
1. lista de nombres (los mas probables), 2. `pm list packages | grep -i kreate`
y 3. **LA PREGUNTA REAL A ANDROID**: `cmd package query-activities -a
android.intent.action.VIEW -t "audio/*"` y se filtra el sistema (video/gallery/
documentsui...). Nuevo `listar_apps_audio()`: si no encuentra nada, LISTA las
apps que aceptan audio para que se vea el paquete. Y en el arranque el script
dice `app para kreate: <paquete>`.
**Se puede forzar**: `KREATE_PKG=<paquete> REPRODUCTOR=kreate bash <script>`.

### 2) EL VIGILANTE REANUDABA UN TEMA VIEJO
Mandaba `play` a ciegas cada 2 s sin mirar QUE estaba cargado. Ahora:
`_pkg_tema_actual()` lee el `description` de `dumpsys media_session` y
`_tema_coincide()` compara el pedido contra lo que suena (2+ palabras en comun,
ignorando de/la/the...). Si NO coincide **no reanuda** y lo loguea.
El pedido se guarda en `$HOME/.vera_tema` (`_est_set_tema`). Probado:
"thrill is gone de bb king" vs "hotel california" -> NO; vs "the thrill is gone
- b.b. king" -> SI.

### 3) "INICIA Y FRENA" = `play-pause` (TOGGLE)
`_reanudar_riplay()` mandaba CINCO ordenes: `dispatch play`, **`dispatch
play-pause`**, broadcast 126, keyevent PLAY, keyevent 126. El **play-pause es un
TOGGLE**: si ya estaba sonando lo PAUSABA y las siguientes lo reanudaban ->
arranque/freno en loop. Ademas `arrancar_riplay()` llamaba DOS veces seguidas.
Ahora: se mira el estado y **si ya suena no manda NADA**; si esta pausado manda
**una** orden (`dispatch play`) y solo escala si sigue pausado. Probado: pausado
-> 1 orden; ya sonando -> 0 ordenes.

## MAPA TIPO GOOGLE MAPS (28/11, tanda grande)
Pedidos de Leandro en cadena: navegar por GPS, buscador que despliegue, click en
lugares, transporte con lineas, tránsito, girar el mapa, street view, desde/hacia,
alternativas de transporte y recalcular si se desvía.

### LA IA ENTIENDE EL LUGAR (lo mas importante)
**FALLO REAL**: "el aeropuerto de barajas" geocodificado LITERAL devolvia
**"AP Hotel & Parking Madrid Aeropuerto"** -> 0,0 km. Peor: `tramo()` ponia el
aeropuerto como ORIGEN y Madrid como destino.
Arreglos en `mapas.py`:
- `_geocodificar_entendiendo()`: saca articulos/muletillas, prueba literal y con
  la ciudad, y **RECHAZA** la coincidencia si el usuario pidio un TIPO de lugar
  (aeropuerto/estacion/museo/plaza...) y le devolvieron un hotel/parking/tienda.
- `_ia_interpreta_lugar()`: si aun asi no sirve, le pasa a la IA las
  COINCIDENCIAS REALES y le pide el nombre limpio ("NUNCA contestes un
  hotel/parking cuando pidieron un aeropuerto").
- `tramo()` respeta **"hasta X"** como DESTINO (antes se lo comia y ponia la
  ciudad entera). Verificado: barajas->aeropuerto, atocha->estacion,
  prado->museo, ezeiza->pistarrini.

### TRANSPORTE (`tiempos_transporte`, `transito`, `alternativas`)
- **TRES PERFILES REALES**: `routing.openstreetmap.de/routed-foot|bike|car`
  (`routed-<tipo>/route/v1/<perfil>`). OJO: el OSRM publico solo tiene auto y
  pedirle "foot" devuelve el MISMO dato que auto (miente).
  Madrid->Barajas: pie 17,2 km/3h53, bici 20,9/1h35, auto 23,6/25min.
- **TRANSITO** (`transito`): `annotations.speed` por tramo. Madrid dio 526
  tramos, media 15 km/h, 100 tramos <10 km/h -> nivel "denso". NO es trafico en
  vivo de Google (pago), pero se calcula en cada pedido.
- **ALTERNATIVAS** (`alternativas`): pie / bici / auto / publico, ordenadas por
  conveniencia. El publico se ESTIMA (18 km/h + 15% de desvio) y se marca
  `estimado: True`; se listan las lineas cercanas.
- **LINEAS** (`lineas_transporte`): Overpass API. TRAMPA: la consulta con 5
  tipos de nodo + `stop_position` TARDA 40 s o da 502/timeout; conviene
  `nwr` y menos tipos. El nombre de la linea sale de `route_ref`.
- **POR VOZ**: `_pide_transporte()` + `_transporte_de_paso()` en servidor.py,
  ANTES de navegar y del agente. Acepta "desde X hasta Y".

### MAPA WEB (`agenda/mapa.html`)
- **Autocompletar** (`/sugerir`): lista desplegable a los 350 ms de escribir.
- **Dictar** (🎤): Web Speech llena el buscador y despliega.
- **Ficha** (`/ficha`): click en un pin = nombre + direccion + que hacer +
  botones "Cómo llego" y "Ver la calle".
- **DESDE/HACIA**: dos inputs; si "Desde" esta vacio usa el GPS.
- **GIRAR**: Leaflet no rota; se rota `.leaflet-map-pane` con CSS y se
  contra-rotan los marcadores. Botones ⟲/⟳/"N" + gesto de dos dedos.
- **STREET VIEW**: Google es pago; se usa **Mapillary** (embed sin key).
- **NAVEGAR** (`/navegar`): pasos numerados en el mapa, "Navegar con voz"
  (watchPosition: anuncia el paso al pasar a <40 m) y **RECALCULO**: si te
  alejas >60 m de la ruta 3 veces seguidas, pide la ruta nueva desde donde estas
  y dice "te desviaste, te busco otro camino".
- La PWA reporta la ubicacion a `GET /ubicacion?lat=&lon=` cada 2 min (asi
  "llevame a X" por voz sabe de donde salir).

## MAPA: BARRA TAPA, LINEAS NO SE DIBUJAN, ZOOM PARPADEA (28/11)
Tres quejas de Leandro, tres causas distintas, las tres medidas:

### 1) "EL NAVEGADOR ME TAPA EL MAPA"
`#map` era `position:absolute;inset:0` y `#barra` flotaba ENCIMA con
`position:absolute;top:0`. La barra tapaba el buscador y el mapa de abajo.
**ARREGLO**: layout flexible. `body{display:flex;flex-direction:column}`,
`#barra` con `flex:0 0 auto` y `#map` con `flex:1 1 auto`.
**TRAMPA**: en el HTML el `#map` esta ANTES que `#barra`, asi que el flex ponia
el MAPA arriba y la barra abajo -> hacia falta **`order`** explicito
(`#barra{order:0} #map{order:1}`). Medido: barra 139px, mapa empieza en y=139 y
mide 761 (antes `top:0` = tapado).
Tambien `#info` tenia `max-height` sin tope: ahora `max-height:38vh` + scroll.

### 2) "SE TIENEN QUE DIBUJAR LAS LINEAS"
`buscar()` usa `params` (las coordenadas del link), pero `const params` estaba
definido **al final** del script. Al abrir `mapa.html?q=...` se llamaba a
`buscar()` ANTES de la declaracion -> **ReferenceError por temporal dead zone**
y la ruta nunca se dibujaba. Se movio `const params` al principio.
Verificado: 3 `path.leaflet-interactive` y el mapa se ve (13 colores, 8 con
colores de OpenStreetMap).

### 3) "EL ZOOM ME PARPADEA"
La rotacion escribia `transform: rotate()` sobre **`.leaflet-map-pane`**, que es
el MISMO elemento cuyo `transform` usa Leaflet para posicionar al zoomear: las
dos escrituras se peleaban. **ARREGLO**: un contenedor PROPIO (`#giroCapa`,
`position:absolute;inset:0`) envuelve al mapa; se rota ESE y el pane de Leaflet
queda intacto. Medido: pane `translate3d(0px,0px,0px)` antes y despues del zoom,
y la capa de giro conserva `rotate(30deg)` incluso zoomeando con giro activo.
`#map{overflow:hidden}` para que no se vean las esquinas al rotar.

## "SERVER CAIDO" QUE NO ESTABA CAIDO: EL GATE FALTABA EN UN CAMINO (28/11)
Leandro: *"Server caido che"*. **No habia nada caido**: voz, agenda, las URLs
publicas y el mapa daban 200, y el agente respondia 200. Lo que pasaba es que un
saludo tardaba **15 s** (antes 1 s) -> se sentia muerto.
**CAUSA**: `_pensar_crudo()` llamaba al agente **SIEMPRE**, sin pasar por
`_amerita_agente()`. Los otros dos caminos (`pensar()` y `pensar_stream()`) si
tenian el gate, pero este no: "hola che como estas" se iba al agente.
**ARREGLO**: `if _amerita_agente(texto):` envolviendo la llamada al agente en
`_pensar_crudo`. Medido despues: saludo 1.1 s, "me entendiste" 1.0 s,
musica 30 ms (antes 15 s / 15 s / 30 ms).
**REGLA**: hay TRES caminos que contestan (pensar, pensar_stream, _pensar_crudo)
y **cualquier filtro tiene que estar en LOS TRES**. Ya paso con el mapa y con
esto: se arregla uno y queda otro sin el gate.
**COMO SE DESCARTA QUE ESTA CAIDO**: mirar procesos + `/salud` local + las URLs
PUBLICAS (work-1/work-2) + una respuesta real. Los cuatro dieron 200 aca.

## KREATE "FALLA EN ABRIR": CONTENT:// SIN ID -> VIA URL (28/11)
Leandro: *"Kreate falla en abrir testealo con un tema y que arranque. Si hay
manera de saltear termux mejor"*.
**CAUSA EXACTA**: `kreate_abrir()` armaba el intent con
`content://media/external/audio/media` **SIN EL ID del archivo** cuando no esta
`termux-media-scan`. Ese URI apunta a la **COLECCION** de MediaStore, no al tema:
Kreate abre pero NO reproduce nada. No es que "no abra": abre vacio.
**SOLUCION SIN TERMUX-API** (lo que pidio): el propio CELU sirve el archivo por
HTTP en `127.0.0.1` y se le pasa a Kreate una **URL**:
- `_kreate_http_arrancar()`: `python3 -m http.server 8899 --bind 127.0.0.1
  --directory <carpeta de musica>`. PID en `$HOME/.vera_kreate_http.pid`
  (el vigilante corre en subshell: por ARCHIVO, no por variable). Verifica que
  responda antes de darlo por bueno.
- `kreate_abrir_url()`: `am start -a VIEW -d "http://127.0.0.1:8899/<archivo>"
  -p <paquete>` **SIN `-t`** (el mimeType descarta el intent, ya paso con
  RiPlay), despues `_reanudar_riplay` y **verifica con dumpsys**.
- `kreate_abrir()` usa la via URL cuando NO hay `termux-media-scan`; si tampoco
  puede levantar el server, abre la app y avisa que hay que elegir a mano.
**PROBADO** (stubs de pm/am/dumpsys + servidor real): servidor arriba en 8899,
URL `.../vera_ZZZ123.m4a`, `Kreate reproduciendo (confirmado)`, y
`curl` del archivo devuelve **HTTP 200 con los 90000 bytes completos**.
**TRAMPA**: `python3 -m http.server` SI soporta `--directory` (verificado);
sirve para no tener que cambiar de carpeta con `cd` en un subshell.

## KREATE: "SUENA LO QUE TENIA EN COLA SIN CAMBIAR EL TEMA" (28/11)
Leandro: *"testealo con un tema y que arranque... me suena lo que tenia en cola
sin cambiar el tema que suena"*.
**CAUSA**: Kreate, al recibir un intent nuevo, **agrega a su cola** en vez de
reemplazar. Si ya estaba sonando algo, sigue sonando ESO. Y el chequeo de antes
solo miraba `state=3` ("hay algo sonando"), sin mirar **QUE** sonaba -> decia
"reproduciendo (confirmado)" aunque fuera el tema viejo.
**ARREGLO** en `kreate_abrir_url()`:
1. **PARAR** antes de abrir: `cmd media_session dispatch pause` + `dispatch stop`
   + broadcast 127 (pause de auriculares). Sin esto el nuevo se encola atras.
2. **VERIFICAR EL TEMA**, no solo el estado: `_pkg_tema_actual` lee la
   `description` de la metadata y se compara con `_tema_coincide`.
3. Si suena otro: **reintento** (abrir la app + stop + mandar el intent otra vez)
   y se vuelve a verificar. Si aun asi no cambia, lo DICE (no miente).

### DOS TRAMPAS que costaron el test
- **`grep -A20 <paquete>` devolvia VACIO** con dumpsys largo: el bloque se
  cortaba antes de la linea `metadata:`. Ahora `awk` recorre TODO el dumpsys y
  busca la metadata mas cercana despues del paquete (tope 40 lineas, no 20).
- **COLISION DE VARIABLES en sh**: `_tema_coincide` usaba `_pedido`/`_actual`
  como globales y `kreate_abrir_url` tambien usa `_pedido` para la consulta del
  usuario -> se PISABAN y el chequeo nunca disparaba. Ahora son `_tc_ped`/`_tc_act`,
  y el vigilante usa `_ped_v`.
**PROBADO con dumpsys real (binario en PATH)**: suena "hotel california", pido
"thrill is gone" -> avisa, reintenta y confirma el tema pedido. Y con la cola
vacia arranca directo en 1 intento.

## MAPA: PANEL MINIMIZABLE + FLECHA QUE TE SIGUE (28/11)
Leandro: *"los pasos de navegacion tapan el mapa"* y *"que aparezca la flechita
que se mueve a medida que me muevo tipo Google"*.

### PANEL MINIMIZABLE
`_navPintarPanel()` con estado `_navMin`. **Arranca MINIMIZADO**: una sola linea
(`🚗 23,6 km, 25 min` + boton ▲). Expandido: lista con `max-height:24vh` +
scroll y el paso ACTUAL resaltado. Medido: **47 px de 900 = 5% de la pantalla**
(antes 15% y tapaba).

### FLECHA QUE SE MUEVE Y ROTA
`_flechaPintar(lat, lon, rumbo)`:
- Marcador con un triangulo CSS (`border-bottom` azul) en `#flechaTri`.
- Se le pasa la posicion en CADA lectura de `watchPosition` -> se mueve.
- **Rumbo**: usa `p.coords.heading` si el celu lo da; si no (parado) lo calcula
  con `_bearing()` entre la lectura anterior y la nueva (solo si se movio >3 m,
  para no rotar con el ruido del GPS).
- Si el mapa esta GIRADO, la flecha se contra-rota para leerse derecha.
- Al empezar la navegacion: flecha + `map.setView(..., 17)` (zoom de navegacion).
- Al parar: `_flechaQuitar()`.

### TRAMPA: `?q=` abria con `buscar()`, NO con navegacion
El link que manda Vera (`?q=...&olat&olon&dlat&dlon`) hacia `buscar()`, que NO
carga pasos -> `_navPasos` quedaba en 0 y el panel minimizado salia vacio
(`🚗 ▲`). Ahora: si el link trae **origen Y destino** se abre directo con
`/navegar` y `_pintarNav`.

**PROBADO con CDP** (GPS simulado): 25 pasos cargados, panel de 47 px (5%),
flecha que pasa de `40.416775` a `40.425` al mover la posicion y rota a
**19.3°**. Captura: 818 colores (mapa visible) y **873 pixeles azules** (flecha).

## "/ping" NO DESPIERTA UN SANDBOX PAUSADO (29/11, medido)
Leandro: *"Server caido a pesar del cronjob"*. **Tenía razon y la doc anterior
estaba MAL.**
**MEDIDO en `voz/pings.log`**: el cron llego PUNTUAL cada 5 min hasta las
**08:35** (08:10, 08:15, 08:20, 08:25, 08:30, 08:35) y despues NADA. El container
arranco de cero a las **10:09**. = **1 h 34 min caido con el cron andando.**
**CAUSA**: `/ping` corre DENTRO del sandbox. Cuando se pausa, la URL publica da
**502** y no hay ningun proceso vivo que pueda reaccionar. El cron le pega a un
502 y no pasa nada. `/ping` sirve para levantar el STACK (ollama, agenda,
supervisor), NO para despertar el sandbox.
**LO QUE SI FUNCIONA** (verificado, 200 en 2.3 s):
```
POST https://app.all-hands.dev/api/v1/sandboxes/<ID>/resume
Authorization: Bearer $OPENHANDS_API_KEY   -> {"success":true}
```
Es **idempotente** (si esta RUNNING devuelve 200 igual).
**`despertar_sandbox.sh`** (nuevo, raiz del repo): estado por API -> resume si
PAUSED -> espera RUNNING -> recien ahi `/ping` -> verifica -> loguea en
`despertador.log`. Acepta `SANDBOX_ID` y `RUNTIME_ID` por entorno.
**LO QUE FALTA (del lado de Leandro)**: cron-job.org **no puede correr scripts**,
solo pegarle a URLs. Hace falta un runner externo (GitHub Actions, PC con cron,
VPS) que ejecute el script cada 5 min. Detalle: `reinstalar/cron_ping.md`
(la version vieja quedo en `cron_ping.md.viejo`).
**OJO**: ademas de pausarse, el runtime RECICLA el container (uptime 1 min, sin
`/tmp`). Despues de un reciclado hay que correr `arrancar.sh`.

## MAPA: ROTAR EL CONTENIDO, PANEL MOVIBLE, VOZ PASO A PASO (29/11)
Tres pedidos de Leandro en cadena.

### 1) "EL GIRAR TIENE QUE SER DEL CONTENIDO, NO DE LA VENTANA"
Rotaba `#giroCapa` (el contenedor entero) y al girar quedaban **esquinas
vacias** del marco. Ahora la rotacion va con **`scale()` compensatorio**:
`_esc = 1 + 0.42 * |sin(2*giro)|` (en 45° da 1.42 = sqrt(2), el peor caso).
Medido: `rotate(45deg) scale(1.42)`. Los **controles de Leaflet NO se rotan**
(`.leaflet-control-container{transform:none !important}`) -> el zoom y el boton
de ubicacion quedan derechos, en el marco.

### 2) "EL INDICADOR DE PASOS MOVIBLE Y TAMAÑO MOVIL"
`_panelArrastrable(el)`: pointer events (como el panel del mapa de la PWA), con
`setPointerCapture`. Se engancha en `#navAsa` (la cabecera con ⠿).
`_panelEsc` + botones **A- / A+** (0.7 a 2.0), aplicados a `max-height` y
`font-size` en `_panelAplicar()`. **Se guarda en `localStorage`**
(`vera_panel_nav`) asi respeta posicion y tamaño al recargar.
Medido: alto 47 px, se movio a (30,200), escala 1.0 -> 1.3 -> 1.6.

### 3) "QUE LA VOZ DIGA LOS PASOS EN RT, NO EL CHOCLO"
Antes `_navDecir(3)` leia TRES pasos de corrido al arrancar y despues solo
avisaba al llegar al punto (tarde). Ahora:
- al arrancar dice **SOLO el primer paso**,
- **aviso anticipado**: a ~200 m del punto dice "En 200 metros, <paso>",
- al estar encima (~40 m) dice el siguiente,
- al final: "Llegaste al destino".
`_navUltimoAviso` evita repetir la misma frase en cada lectura del GPS y
`_navAvisado[idx]` evita repetir el aviso anticipado del mismo paso.
**TRAMPA**: la frase ya trae la distancia ("y seguí 100 m"); agregar `p.dist`
aparte daba **"seguí 100 m, 104 m"**. Se chequea con regex antes de agregarla.

## RESPALDO: `guardar_github.sh` FUNCIONA (29/11)
Leandro: *"Guarda contexto che. Tiene que estar la charla y los archivos
seguros"*.
**RIESGO REAL**: el repo **no tiene remote**. Si el sandbox se BORRA (no solo se
recicla) se pierde todo. Reciclarse no lo borra (el repo queda), pero un borrado
si.
**`guardar_github.sh`** (reescrito): copia el repo a un temporal, **filtra
secretos** y lo empuja a GitHub.
- **TRAMPA GRANDE**: usaba `rsync`, que **NO esta instalado** en el sandbox
  (`command not found`). La copia quedaba en **4 KB** sin avisar y se pusheaba
  vacio. Ahora usa **`tar`** (siempre esta) y **aborta si la copia queda vacia**.
- Excluye: `.git`, `__pycache__`, `*.pyc`, `ollama2` (**6.9 GB** de modelos),
  `apk/*.AppImage` (**360 MB**), `riplay_ma/data`, `*.env`.
- Borra `token*.txt`, `agente.key`, `.env*` y REDACTa claves que hayan quedado
  escritas en codigo/docs (`nvapi-`, `sk-or-v1-`, tokens de Telegram). Si
  despues del redactado todavia encuentra alguna, **ABORTA**.
**MEDIDO**: 16 MB, 413 archivos, 0 binarios pesados, 0 claves.
**USO**: `GH_TOKEN=... bash guardar_github.sh` (REPO y RAMA por entorno).

## TRANSPORTE PUBLICO: OVERPASS CAIDO -> NOMINATIM (29/11)
Leandro: *"el mapa continua sin darme transporte publico... lo intente con
transporte en buenos aires"*.
**DOS CAUSAS**:
1. **NO EXISTIA EL ENDPOINT**. `lineas_transporte()` estaba en `mapas.py` y solo
   lo usaba la VOZ (`decir_transporte`). El MAPA no tenia forma de pedirlo.
2. **OVERPASS SE CAE**: medido 502 *"at capacity, all query workers are busy"* y
   timeouts de 20-40 s, 3 de 3 intentos. Con eso, la respuesta salia **sin
   lineas** y el mapa no mostraba nada.
**ARREGLO**:
- `_paradas_nominatim(lat, lon, radio_km)`: **Nominatim** (mismo OSM, otra API)
  con busquedas acotadas por `viewbox` ("subte", "metro", "estacion",
  "colectivo", "tren"), filtradas por distancia real. Responde en **<1 s**.
  Overpass queda de RESPALDO y el resultado dice `fuente` (nominatim/overpass).
- **`GET /transporte`** (nuevo): devuelve `alternativas`, `paradas`, `fuente` y
  `transito`. Acepta `lat/lon` o usa `_ubicacion_reciente()`.
- El mapa tiene **boton 🚏** (`verTransporte()`): dibuja las paradas como
  `circleMarker` con color por tipo (subte rojo, tren violeta, colectivo azul) y
  el panel con las alternativas y el transito.
**MEDIDO en Buenos Aires** (Congreso): **3 paradas de subte** (Linea C y D) en
**5 s**, contra 31 s fallando antes.

## GIRO: NO ERA EL MAPA, ERA LA BARRA (29/11)
Leandro: *"el giro continua moviendo la ventana"*. Medido con captura: los
"pixeles de mas" arriba de la barra eran **grises (68,68,68) = los bordes de los
INPUTS**, no el mapa. **El giro ya estaba bien.**
Igual se endurecio el recorte: `#map{clip-path:inset(0); z-index:0;
contain:paint}` y `#barra{z-index:2000}`. `body{height:100vh;overflow:hidden;
overscroll-behavior:none}`.
**COMO SE MIDE DE VERDAD**: contar pixeles NO-negros arriba de la barra en la
captura; si son grises del mismo valor que los bordes de los inputs, es la UI.

## REDIMENSIONAR EL PANEL: ERA INVISIBLE (29/11)
`_panelAplicar()` solo tocaba `max-height` y `font-size`. En **minimizado** el
panel es UNA linea -> nada de eso se nota -> parecia roto.
Ahora `_panelEsc` aplica **`transform:scale()`** al panel entero (ancho, alto,
letra y padding), con `transformOrigin:'left bottom'`. Medido: ancho 420 -> 525
con A+ x2. Se agrego **pinch-zoom** (`_panelPinza`) y el paso de escala es
redondeado (`Math.round(x*100)/100`) porque 1.15-0.15 daba 1.2999999.

## KREATE "FALLA EN TOMAR LO DESCARGADO" (29/11)
Leandro: *"respecto de la musica por kreate el problema es que falla en tomar lo
descargado"*.
**CAUSA 1 (la grande)**: el script buscaba solo **m4a, webm, opus, mka**.
`ver_bajar.py` baja con `format: "ba/b"`, que **puede dejar .mp4** (y ogg/aac).
Con .mp4 el script decia "no aparecio el archivo bajado" y Kreate no abria NADA.
**CAUSA 2**: `carpeta_publica()` elige UNA carpeta (la primera escribible), pero
el archivo puede haber quedado en OTRA (`$HOME/storage/music` vs `/sdcard/Music`).
**ARREGLO**:
- Extensiones completas: `m4a webm opus mka mp4 ogg aac`.
- **`buscar_archivo_bajado()`**: prueba las carpetas tipicas Y despues
  `timeout 15 find /sdcard $HOME -maxdepth 3 -name "vera_<vid>.*"`.
- **DIAGNOSTICO**: si no lo encuentra, lista los `vera_*` que SI hay en la
  carpeta y manda a mirar `$HOME/vera_dl.log`. Si pesa <20000 B avisa que
  probablemente sea un error, no audio.
**PROBADO**: `.mp4` de 90000 B en una carpeta DISTINTA a la calculada, sin
termux-api -> lo encontro, levanto el server en 127.0.0.1 y
**"Kreate reproduciendo el tema pedido (confirmado)"**.

## KREATE: "ABRE EN LO QUE ESTABA SONANDO SIN EL TEMA PEDIDO" (29/11)
Leandro: *"script abre kreate en lo que estaba sonando pero sin poner el tema
pedido"* y *"que se descargue en termux/music y que busque ahi"*.

### EL BUG: `am start` NO le pasa el intent a una app YA ABIERTA
Con Kreate **ya en primer plano/recientes**, `am start -a VIEW -d <url> -p <pk>`
la trae al frente pero **NO le entrega el intent nuevo**: sigue con la cola que
tenia. Parar/soltar el media session no alcanza.
**NO SIRVE `am force-stop`**: pide `FORCE_STOP_PACKAGES` (protectionLevel
`signature|privileged`) -> desde Termux falla SIEMPRE.
**ARREGLO**: antes de mandar el tema, si Kreate esta abierto
(`dumpsys activity activities | grep <pk>`), se cierra con **KEYCODE_BACK x2 +
KEYCODE_HOME** (no necesita permisos). Asi el `am start` cae sobre una app
recien arrancada y SI toma la URL.
**PROBADO**: Kreate abierto con "hotel california" + pedido de "thrill is gone"
-> detecta "ya estaba abierto", lo cierra, abre la URL y confirma
**"Kreate reproduciendo el tema pedido"** (y el tema viejo queda en "").

### CARPETA: ahora `$HOME/music` (lo que pidio Leandro)
`carpeta_publica()` prueba **`$HOME/music` primero** (y lo crea con `mkdir -p`),
porque `/sdcard` lo administra Android con Scoped Storage y el server HTTP local
que le pasamos a Kreate lee el archivo directo del filesystem de Termux.
Respaldo: /sdcard/Music, $HOME/storage/... `buscar_archivo_bajado()` tambien
empieza por `$HOME/music`.

## KREATE: EL DETECTOR NO LO ENCONTRABA (29/11)
Log real de Leandro: `OJO: no encontre ninguna app que acepte archivos de audio.
Probando por nombre tampoco aparecio Kreate. apps que aceptan audio/* (VIEW):`
**(la lista salio VACIA)** — y sin embargo *"kreate abre con autoplay continuando
lista vigente"*: la app ESTABA instalada y funcionando.
**POR QUE FALLO CADA VIA**:
1. Nombres fijos (`com.kreate.music`, `app.kreate`...): el real es otro.
2. `pm list packages | grep kreate`: si el paquete se llama `com.ebol.kreateapp`
   matchea, pero puede no estar en `pm` por permisos.
3. `cmd package query-activities ... audio/*`: **devolvio VACIO**.
4. `grep -viE "...media..."` en ese filtro **descartaba paquetes con "media"** en
   el nombre.
**ARREGLO — 5 vias, de la mas confiable a la menos**:
1. **SESION DE MEDIA ACTIVA** (`dumpsys media_session | grep package=`): si la
   app ESTA SONANDO dice su paquete EXACTO. Es la mejor deteccion.
2. Nombres fijos conocidos.
3. `pm list packages | grep -i kreate|creat`.
4. `query-activities audio/*` **sin** el filtro de "media" (solo se descarta lo
   del SISTEMA: android, com.android., com.google.android, com.sec.android).
5. `pm list packages -3 | grep -iE "kreate|creat|music|player|audio"`.
**DIAGNOSTICO**: `listar_apps_audio()` ahora lista **todas las apps de terceros**
(`pm list packages -3`) y las **sesiones de media activas**, y el aviso dice el
comando exacto para forzar: `KREATE_PKG=<paquete> REPRODUCTOR=kreate bash ...`.
**PROBADO con stubs**: paquete detectado por sesion (`com.ebol.kreateapp`) y el
flujo completo: cierra la app que estaba sonando "hotel california" y confirma
**"Kreate reproduciendo el tema pedido"**.

## DOS SERVIDORES DE VOZ PELEANDO POR EL PUERTO (29/11)
Sintoma que reporto Leandro en el log del celu: el oido capto **"mi"** (una sola
palabra) de todo el pedido, y el tema nunca se encolo.
**CAUSA REAL (no el oido)**: habia **DOS procesos `voz/servidor.py`** (PID 7717
y 26059). El segundo moria en loop con
`OSError: [Errno 98] Address already in use` -> el supervisor lo relanzaba cada
5 s -> **el servidor se caia y volvia a cada rato**. El oido de la PWA mandaba
el audio y la conexion se cortaba a la mitad: por eso llego "mi" solo.
**COMO SE DETECTA**: `pgrep -cf 'voz/servidor.py'` debe dar **1**. Si da 2, hay
basura. Y `tail /tmp/voz.log` muestra el `Address already in use` en loop.
**ARREGLO en `supervisor_voz.sh`**:
- **GUARDA de instancia unica**: si ya hay otro supervisor, sale
  (`pgrep -f supervisor_voz.sh` comparando con `$$`). Antes se apilaban.
- Si el hijo murio con exit 1 Y el log dice "Address already in use": **espera
  20 s** (TIME_WAIT tarda 17-20 s, no 5) y **mata el huerfano** que tenga el
  puerto. Con 5 s volvia a fallar en loop.
**PROBADO**: lanzar un segundo supervisor -> sale solo; quedan **1 supervisor y
1 servidor**, `/salud` 200.

## LA GUARDA DEL SUPERVISOR SE MATABA A SI MISMA (29/11)
Al agregar la guarda de instancia unica con `pgrep -f supervisor_voz.sh`,
**la voz no arrancaba NUNCA**: el `pgrep` encontraba el PROPIO comando con el que
se lanzaba (`bash supervisor_voz.sh`) y el script salia con "ya hay otro".
**COMO SE VIO**: `bash -x supervisor_voz.sh` mostraba que moria justo despues
de `pgrep -f supervisor_voz.sh`. `curl /salud` daba **000** y 0 servidores.
**ARREGLO**: la guarda ahora mira `pgrep -f "voz/servidor.py"`: si ya hay un
SERVIDOR vivo, no arranca otro. Eso es lo que realmente importa (evitar dos
procesos peleando por el puerto), y no se auto-detecta.
**REGLA**: nunca usar `pgrep -f <nombre del propio script>` como guarda: el
comando de lanzamiento matchea. Mirar el PROCESO HIJO o un pidfile.

## TITULO CON GUION LARGO (em-dash) EN LA COLA DE MUSICA (29/11)
La IA (corrector de temas) devuelve `"The Thrill Is Gone — B.B. King"` con
**em-dash** (`\u2014`). Ese caracter viajaba a la busqueda del CELU y a la
comparacion de canal de `ver_resolver`, y ademas queda feo en el log.
`musica3.encolar()` ahora normaliza: `\u2014`/`\u2013` -> `-`, comillas curvas
fuera, espacios colapsados. Verificado: la cola queda
**`The Thrill Is Gone - B.B. King`** (sin em-dash).

## `pm` ROTO EN TERMUX: "Failed transaction" (29/11)
Log real de Leandro: `apps de TERCEROS instaladas: cmd: Failure calling service
package: Failed transaction (2147483646) (1 en total)`.
**El servicio `package` de Android esta caido/colgado** en ese Termux: `pm` y
`cmd package` NO responden. Por eso ninguna deteccion por nombre funcionaba.
**Y PEOR**: el script **abortaba ANTES de descargar** si no encontraba el
paquete -> *"la busqueda automatica de termux/musica falla, debería descargar"*.
**ARREGLO 1 (ORDEN)**: `reproducir_kreate()` **descarga PRIMERO** y detecta el
paquete **DESPUES**, justo antes de abrir. Si no hay app, avisa
*"el tema SE BAJO: <ruta>"* (antes perdia la descarga).
**ARREGLO 2 (DETECCION SIN `pm`)** — dos vias nuevas:
- `cmd package resolve-activity --brief -a VIEW -t "audio/*"` (otra entrada del
  mismo servicio; a veces responde cuando `pm list` falla).
- **LEER `/proc/<pid>/cmdline`**: si hay un proceso con "kreate" en la linea de
  comandos, se saca el paquete con un regex de nombres de paquete. **NO depende
  de `pm` ni del servicio package.**
**PROBADO con `pm` ROTO a proposito** (stub que devuelve el error): detecta
`com.ebol.kreateapp` por la sesion de media, baja el archivo, cierra Kreate y
confirma **"Kreate reproduciendo el tema pedido"**.

## KREATE v2.2.5 **NO REPRODUCE ARCHIVOS** (29/11, causa raiz verificada)
Sintoma de Leandro: *"la app abre pero falla en ver la carpeta"* / *"abre en lo
que estaba sonando sin el tema pedido"*.
**Verificado leyendo el codigo fuente** (no adivinado):
- `me.knighthat.kreate` = Kreate **v2.2.5** (F-Droid/GitHub). Es fork de RiMusic,
  o sea un cliente de **YouTube Music**. Su `MainActivity` solo hace
  `Innertube.song(videoId) + forcePlay()` con un link `/watch`.
- Su manifest **NO declara `audio/*`, ni `file://`, ni `content://`**: si se le
  manda un archivo, Android NO le entrega el intent -> la app abre con la cola
  vieja. (El soporte de archivos locales es de **Kreate3**, beta de Patreon,
  paquete `me.knighthat.kreate3`.)
- Su biblioteca local (`OnDeviceMedia.kt`) lee `MediaStore.Audio` con
  `IS_MUSIC > 0`. MediaStore **solo indexa almacenamiento COMPARTIDO**:
  `$HOME` (privado de Termux) **nunca** aparece.
- `.webm` se indexa como VIDEO (`IS_MUSIC=0`) -> invisible en la app. Bajar
  `bestaudio[ext=m4a]` primero (ahora `ver_bajar.py`).
**TRAMPA**: `termux-media-scan -l` **NO EXISTE** (el script solo acepta -v/-r y
sale 0 SIEMPRE, sin verificar nada). Se usaba igual -> `_uri` vacio -> se le
pasaba a la app `content://media/external/audio/media` (la COLECCION, sin id).
**ARREGLO (v2026-11-29-termux44-link-kreate)**:
1. `carpeta_publica()` -> `/storage/emulated/0/Music` (ruta canonica) primero.
2. `uri_mediastore()`: id real por ruta con `content query --where "_data=..."`.
   `indexar()` ahora **verifica** en el indice (antes mentia).
3. `reproducir_kreate()`: si la app es `me.knighthat.kreate3*` -> baja+indexa+
   archivo; si es v2/RiPlay -> **link** `music.youtube.com/watch?v=<id>`.
   Ademas `_bajar_copia_de_fondo()` deja el m4a en /sdcard/Music (biblioteca).
4. `_kreate_pkg()`: nombres REALES (`me.knighthat.kreate`...) y el resultado se
   **guarda en `$HOME/.vera_kreate_pkg`** (con `pm` roto no se puede redetectar).
   Nueva via sin `pm`: lanzar `music.youtube.com/watch` y leer `mResumedActivity`.
**BUG LATENTE ARREGLADO**: `descargar_async` lanza yt-dlp en 2do plano y vuelve
al toque; `_bajar_y_abrir_archivo` buscaba el archivo una linea despues -> decia
"no aparecio el archivo bajado" siempre. Hay que esperar `descarga_terminada`.
**`--parar`**: usaba `am force-stop` (pide FORCE_STOP_PACKAGES: imposible desde
Termux) y decia "listo" igual. Ahora frena la sesion de media y VERIFICA.

## "ARRANCO EL SCRIPT Y SUENA LA COLA VIEJA" (29/11, BUG MIO, arreglado)
Log real de Leandro: apenas arranca `termux_musica2.sh` suena lo que tenia en
cola, sin haber pedido nada.
**Causa**: `detectar_app()` hacia `am start -d music.youtube.com -p <paquete>`
para "probar" si la app existia. **Eso abre la app de verdad** y le inyecta un
link, y la app hace `forcePlay` -> reanuda el tema que tenia en cola.
**REGLA NUEVA**: la DETECCION nunca puede lanzar la app. Si hace falta sondear
(porque `pm` esta roto), se hace SOLO al reproducir y con el link del tema
pedido (`_kreate_pkg <vid>`), nunca en el arranque ni en el vigilante.
Ademas `pm` roto ("Failed transaction") es "no lo se", NO "la app no esta":
no hay que asustar al usuario con un aviso falso.

## N-ZIK vs KREATE (29/11): para lo nuestro NO es mejor
N-Zik = `com.nevar.nzik.foss` (F-Droid), otro cliente de **YouTube Music**
(repo N-Zik-Group/N-Zik). Verificado en su codigo:
- manifest: mismo filtro que Kreate (`music.youtube.com` + `pathPrefix="/watch"`);
  **NO** declara `audio/*` ni `file://`/`content://` -> **no abre archivos
  locales por intent**.
- `OnDeviceMedia.kt`: biblioteca = `MediaStore.Audio` con
  `IS_MUSIC>0 OR DURATION>0 OR MIME LIKE 'audio/%'`.
  **UNICA VENTAJA REAL**: acepta archivos que MediaStore tenga con `MIME
  audio/*` aunque `IS_MUSIC=0`. O sea, un `.webm` de audio **si** aparece en
  N-Zik y NO en Kreate. Es un filtro mas amplio, nada mas.
- Mismo flujo de link (`forcePlay`) que Kreate/RiPlay.
**Conclusion**: no cambia la arquitectura (sigue siendo "link o MediaStore"),
solo afloja el filtro de la biblioteca. NO se migro. Ya esta en
`KREATE_NOMBRES` por si lo instala.

## RESPALDO GITHUB: el token del entorno NO ESCRIBE (29/11)
`LeandroViv/Bot` es **PUBLICO**. El `GITHUB_TOKEN` del entorno es de una
**GitHub App** (`x-oauth-client-id`, sin scopes OAuth): LEE todo, pero al
escribir da **403 "Resource not accessible by integration"** aunque
`permissions.push` diga `true`. Git ademas exige `https://x-access-token:<tok>@`
(con el token pelado da 403 "Permission denied").
Falta: Contents = Read and write en la App (o un PAT clasico con `repo`).
`guardar_github.sh` ya: usa `x-access-token`, no miente con PIPESTATUS y
ABORTA si queda alguna credencial en la copia.
**TRAMPA GRAVE**: `tgbot/token.txt` y `tgbot/token_msg.txt` (tokens REALES del
bot) estaban VERSIONADOS. Se sacaron del indice y se agregaron a `.gitignore`.
Si alguna vez se empujo a un repo publico, HAY QUE ROTAR esos tokens.

## MAPA: "DICE CUANTO DEMORA PERO NO CUALES" (29/11, arreglado)
**CAUSA RAIZ**: en Argentina OSM **no** pone las lineas en la parada
(`route_ref` viene vacio). Las lineas viven en **relaciones** `route=bus`, con
`ref` ("45", "8-5", "50R") y `name` "Línea 45: Ciudad Universitaria → Remedios".
El codigo solo leia `route_ref` -> `lineas: ""` SIEMPRE, y el mapa mostraba
solo el nombre de la parada.
**LA CONSULTA QUE RESUELVE "que colectivo me lleva"** (sin transbordo):
```
(node[...](around:700,OLAT,OLON);)->.po;
(node[...](around:700,DLAT,DLON);)->.pd;
rel(bn.po)[route~"^(bus|tram|subway|train|light_rail)$"](bn.pd);
out tags;
```
Verificado: Obelisco -> Aeroparque devuelve **8 y 45** (las dos puntas).
**ESPEJOS DE OVERPASS (medido)**: `maps.mail.ru/osm/tools/overpass/api/interpreter`
responde en <1 s y **tiene CABA**; `overpass-api.de` da **502**; `kumi` cuelga
(000); `osm.ch` es SOLO Suiza (200 con 0 resultados, ojo: no confundir "anda"
con "tiene datos"). -> `OVERPASS_MIRRORES` en `tgbot/mapas.py`.
**NO HAY GTFS DE ARGENTINA**: Transitous (`api.transitous.org/api/v1/plan`)
devuelve **0 itinerarios** para CABA y **7** para Berlin (verificado). O sea:
el TIEMPO de colectivo sigue siendo ESTIMADO (km/18 km/h); lo REAL es QUE
linea tomar. No prometer horarios.
**DONDE**: `lineas_directas()` y `lineas_en_paradas()` en `tgbot/mapas.py`;
`/transporte` devuelve `lineas_directas` + `lineas_cerca`; `alternativas()`
lleva `lineas` (dato duro, aparte del texto); `mapa.html` las pinta como chips
grandes de color ARRIBA de los tiempos.

## PANELES DEL MAPA: arrastre generico (29/11)
Leandro: *"se tiene que mover si quiero la ventana donde me muestra los bondis"*
/ *"se tapa parte de esa ventana"*.
**CAUSA**: el arrastre existia (`_panelArrastrable`) pero SOLO se enganchaba a
`navAsa` (panel de navegacion). El panel de transporte (🚏) usaba
`mostrarInfo()`: recuadro FIJO abajo con `max-height:38vh`.
**ARREGLO**: `_panelFlotante(html, {titulo, alto})` en `agenda/mapa.html`:
asa ⠿ + arrastre + A-/A+/▼, cuerpo con tope 26vh.
**TRAMPA**: `_panelAplicar()` pisa `max-height` con 38vh -> el panel chico se
agrandaba. Se marca `el.dataset.altoPropio='1'` y `_panelAplicar` lo respeta;
`_navPintarPanel()` limpia la marca (si no, el de navegacion queda sin tope).
**COMO SE PRUEBA** (sirve para cualquier UI del mapa): chromium headless +
CDP por websocket a mano (`--remote-debugging-port=9333
--remote-allow-origins=*`), `Runtime.evaluate` con `awaitPromise`, y el arrastre
con `PointerEvent('pointerdown'|'pointermove'|'pointerup')`. Medido: se mueve
(top 499 -> 52), alto 250 px de 757, y la posicion SE GUARDA en
`localStorage['vera_panel_nav']` (tras recargar vuelve a top=52 left=20).

## MAPA: ESQUINAS de la parada (29/11) — "a 284 m" no sirve
Leandro, tres veces: *"que me diga donde subir y hasta donde pero con las
esquinas precisas"*.
**POR QUE FALLABA**: el `name` del nodo de parada en CABA **no es una esquina**:
es UNA calle ("Avenida Presidente Roque Sáenz Peña") o la estación
("Metrobús 9 de Julio"). No ubica a nadie parado en la vereda.
**COMO SE SACA LA ESQUINA**: `way(around:45,LAT,LON)[highway][name];out geom;`
-> se ordena por distancia REAL a la geometría y se arma "A y B".
Ejemplo verificado: `Av. 9 de Julio y Tucumán`.
**TRAMPA 1**: el Metrobús está como `highway=service` y se colaba como "calle".
-> **LISTA BLANCA** de highway (motorway/trunk/primary/secondary/tertiary/
unclassified/residential/living_street/pedestrian + links). Con lista negra NO
alcanza.
**TRAMPA 2**: `out tags` NO trae geometría -> el orden es arbitrario y en una
esquina de avenida elegía la paralela. Hay que pedir `out geom`.
**TRAMPA 3 (la que me hizo perder tiempo)**: el caché. Si se agrega un campo al
recorrido y no se cambia la CLAVE, se sirve el viejo sin el campo y parece que
el código no anda. La clave ahora es `recorrido3:...`. Además hay que BORRAR las
entradas viejas de `tgbot/memoria/mapas.jsonl`.
**SIN CRUCE**: Aeroparque no tiene esquina (una sola avenida) -> se devuelve
"sobre Av. Costanera Rafael Obligado", que ES la ubicación. No inventar cruce.
**CAMPO**: `donde` = lo que se muestra (esquina > nombre de parada > metros).

## MAPA POR ESCRITO + LA IA PARTE LA FRASE (29/11)
Leandro: *"el mapa se tiene que poder llamar por escrito"* y *"la ia tiene que
darse cuenta en lugar de talarme las frases"*.
**TRIGGERS** (`_pide_ver_mapa` en `voz/servidor.py`): ahora abren el mapa
"mapa" solo, "mapa de X a Y", "abrime el plano", "mostrame como llegar",
"como llego/que colectivo/qué bondi/cómo viajo", "necesito el mapa".
Se normaliza SIN ACENTOS (NFD) para que "abrí"/"abri" sean iguales.
**LA LISTA NO ALCANZABA**: `CONOCIDOS` tiene 9 claves (aeropuerto, centro,
ezeiza, terminal...). "obelisco", "palermo", "retiro" NO estaban. Ahora
`_partir_con_ia()` le pide al modelo **CHICO** (`qwen2.5:0.5b`) que devuelva
`ORIGEN=<lugar>|DESTINO=<lugar>` y despues geocodifica.
**TRAMPAS QUE COSTARON TIEMPO (todas medidas)**:
1. `_marca_antes_de` comparaba sufijos CON espacios (" a ") contra texto con
   `rstrip` -> nunca matcheaba. Hay que comparar por PALABRA.
2. "Obelisco" a secas geocodifica a **VERONA, ITALIA**. La ciudad va PRIMERO
   en la consulta (`"X, Buenos Aires, Argentina"`), no despues.
3. **`egm._llm` CACHEA** por (sistema, user): devolvia respuestas de OTRA
   consulta. Para extraer datos de UNA frase, ir DIRECTO a Ollama
   (`127.0.0.1:11434/v1/chat/completions`).
4. Un prompt con ejemplos literales hace que el modelo los **COPIE**
   ("de retiro a ezeiza" -> Obelisco/Aeroparque). Sin ejemplos.
5. Nunca cachear un resultado VACIO del modelo: deja ese pedido roto para
   siempre.
6. El modelo grande (llama3.2:3b) inventa lugares; el chico acierta mas.
7. No sacar el articulo: "la plata" es el nombre de la ciudad.
**MEDIDO**: obelisco->aeroparque 6.6 km; retiro->ezeiza 33.5 km;
palermo->aeroparque 4.9 km; "como llego al aeroparque" muestra solo el punto
(sin inventar origen). Probado por HTTP `POST /texto`.

## "LINEAS SIN RECORRIDO" (29/11) — 6 bugs encadenados
Leandro: *"me tira las lineas de bondis sin decirme que recorrido harian"*.
1. **`_nombre_parada` habia desaparecido** al reescribir el bloque de esquinas,
   pero `_punto_parada` la llamaba -> `NameError` SILENCIOSO (dentro de un
   `for` con try) -> la linea 8 nunca devolvia recorrido. **REGLA**: al
   reemplazar un bloque por indice, revisar TODAS las funciones que se
   llamaban entre medio (`grep` de cada nombre).
2. **El espejo de Overpass da 504 intermitente** (medido: 2 de 3 andan).
   `_overpass_post` ahora hace **2 vueltas** por los espejos (0 fallos en 10).
3. **Los fallos se cacheaban** (`{'vacio': True}`): un 504 transitorio dejaba
   esa linea sin recorrido PARA SIEMPRE. Hay que purgar
   `"vacio": true` de `tgbot/memoria/mapas.jsonl` cuando se arregla algo.
4. `decir_transporte` pedia la **ubicacion del celu** antes de mirar la frase:
   "estoy en el obelisco, que colectivo..." contestaba "necesito saber donde
   estas". El origen de la FRASE va PRIMERO.
5. **"estoy en X"** no era origen: se agrego al prompt, al post-proceso y a
   las marcas de `tramo` (`estoy en|salgo de`).
6. Se contaba el recorrido de UNA linea; ahora se detalla **cada una** (hasta
   3) con km + esquina de subida + esquina de bajada.
**OJO**: si `_esquina_parada` encuentra UNA sola calle devuelve
"sobre Av. X" (no hay cruce). Eso es correcto; no inventar esquina.

## "CUELGA BUSCANDO TRANSPORTE" (29/11): 96 s -> 13 s
Medido con cache frio: `lineas_directas` **74 s**, `lineas_transporte` **37 s**,
`alternativas` **73 s**, total **96,7 s** (y a veces >4 min).
1. **`out geom` devolvia 18 MB** (195 relaciones con todos sus ways). Ahora
   `out body` + `node(r.r); out skel` = **6 MB y 5 s**.
2. La consulta `rel(bn.po)(bn.pd)` (origen Y destino en Overpass) tardaba 74 s.
   Ahora se piden las lineas del ORIGEN y se filtra por destino **en Python**.
3. **El espejo da 504 intermitente** (1 de 3). Reintentar 2 vueltas.
4. **Nunca cachear VACIO**: un 504 dejaba esa linea rota PARA SIEMPRE.
5. **Los topes por etapa SE SUMAN** (8+16+20+25=69 s). Usar presupuesto
   compartido: cada etapa recibe `total - transcurrido` (`TRANSP_TOTAL`).
6. `alternativas` repetia tiempos/transito/paradas que el llamador ya tenia.
   Pasar `_tt`, `_tr`, `_paradas`, `_directas`.
7. **`_con_limite` con SIGALRM no sirve**: el server es MULTI-HILO y `signal`
   solo anda en el hilo principal (tira ValueError y el tope nunca se aplica).
   Usar HILO + `join(timeout)`.
8. **TRAMPA GRANDE**: al reemplazar un bloque por indice, un `assert` fallo y
   el cambio NO se aplico -> la consulta quedo `rel(...);` sin `->.r` +
   `node(r); out;` = solo nodos, SIN relaciones = siempre vacio. **Siempre
   imprimir el texto generado despues del reemplazo.**
**IMPRECISION**: `ciudad_del_texto` defaulteaba **Cordoba** y "velez"/"obelisco"
no matcheaban -> geocodificaba en **Villafranca di Verona** (2410 km). Ahora
default Buenos Aires + lista de barrios CABA/GBA + rechazo de resultados a
**>300 km** de la ciudad pedida.

## EDITAR POR INDICE: SIEMPRE PYFLAKES DESPUES (29/11, me paso 2 veces)
Reemplazando bloques por indice en `mapas.py`/`servidor.py`, dos veces quedo
mal y el `assert` no lo detecto:
- La consulta de `lineas_directas` quedo `rel(...);` sin `->.r` + `node(r); out;`
  = solo nodos, SIN relaciones = **siempre vacio**.
- **`_rels_de_linea` quedo SIN CUERPO** (solo el encabezado) -> devolvia None
  -> `recorrido_linea` siempre None y la linea desaparecia del texto.
- Restos de `_cache_guardar(_ck, out)` con `_ck` inexistente.
**REGLA**: despues de CUALQUIER reemplazo por indice:
```
python3 -m pyflakes voz/servidor.py tgbot/mapas.py | grep undefined
python3 -c "import ast;ast.parse(open('...').read())"
```
`ast.parse` NO alcanza: un cuerpo vacio es sintaxis valida. **pyflakes si**.
Y `pip install pyflakes` funciona en el sandbox.
**OTRO**: `_dirs` se usaba antes de asignarse (orden invertido de dos
reemplazos) -> "cannot access local variable '_dirs'". En el endpoint
`/transporte` el orden es: lineas directas -> alternativas (que las usan).

## MAPA: UNA SOLA ALTERNATIVA DIBUJADA (29/11, arreglado)
Leandro: *"me muestra el recorrido de una de las lineas en lugar de las
distintas alternativas"*.
**CAUSA**: en `/transporte` el trazado en segundo plano estaba guardado por
`if not _recs:`. Si YA habia UNA ruta en cache, **nunca** se trazaban las
demas -> quedaba una sola linea PARA SIEMPRE (y el cache lo perpetuaba).
**ARREGLO**: se calcula `_faltan` (las lineas sin ruta) y el hilo traza SOLO
esas, partiendo de `_hechos = dict(_guardados)`.
**REGLA**: cuando algo se cachea por partes, la condicion tiene que ser
"¿falta ALGO?", nunca "¿no hay NADA?".
**OTRO BUG**: los chips de linea se pegaban ("19133" = 19 + 133). Con
`display:inline-block` + `min-width`, el `margin-right` colapsaba. Se arregla
con contenedor `display:flex; gap:6px` (gap es mas confiable que el margen) y
borde claro en cada chip.
**COMO SE VERIFICA**: endpoint -> `recorridos: 2`; navegador (CDP) ->
`Object.keys(_recCapa).length === 2`.

## VELOCIDAD DEL MAPA: el cache NO se compartia (29/11, la causa raiz)
`_cache_leer` solo leia el archivo `mapas.jsonl` **si `_mem` estaba vacio**.
Una vez cargado en memoria nunca volvia a mirar el archivo -> lo que el hilo
de trazado (u otro proceso) acababa de guardar NO se veia y cada pedido volvia
a Overpass (20 s). **Ahora, si la clave no esta en memoria, RELEE el archivo.**
MEDIDO: 20 s -> 0,04 s.
**REGLA**: si el cache se escribe desde VARIOS hilos/procesos, la lectura no
puede quedarse con la copia en memoria para siempre.

## ESPEJOS DE OVERPASS: solo uno anda (29/11, medido en /tmp/voz.log)
`overpass-api.de` -> **Connection refused**; `kumi.systems` -> **timeout
SIEMPRE**; `osm.ch` -> solo Suiza. El unico util: `maps.mail.ru/osm/tools/
overpass/api/interpreter`. Tener los muertos en la lista costaba 2 timeouts
por consulta (~40 s). `OVERPASS_MIRRORES` ahora tiene SOLO el bueno.

## ZOOM QUE GIRABA LA PANTALLA (29/11)
El gesto de dos dedos rotaba con el ANGULO entre dedos; al pellizcar cambia
unos grados sin querer. SE SACO: la pinza hace SOLO zoom, se gira con los
botones ⟲/⟳. Probado con `Input.dispatchTouchEvent` (pinza que gira 24°):
`_giro` queda 0 y el zoom sube 12->14.

## TRAMPAS DE CACHE (29/11)
- **Lista vs dict**: el cache guarda LISTAS de lineas y la marca de "vacio" es
  un DICT. `_c.get()` sobre una lista = AttributeError -> devolvia 0 lineas
  en pleno CABA. Usar `isinstance`.
- **Cachear el VACIO con vencimiento** (3 min): si no, cada pedido golpea
  Overpass de nuevo (era lentisimo).
- **Clave por ZONA** (3 decimales ~110 m): con 4 (~11 m) moverse 20 m
  invalidaba todo.
- **`max(_min, resto)` en el presupuesto** garantiza `_min` por llamada aunque
  ya se haya pasado: 4 llamadas = 12 s extra. Devolver 0 si se agoto.

## GTFS DE BUENOS AIRES: EXISTE (29/11, verificado) — para OpenTripPlanner
Leandro paso el link de **OpenTripPlanner** (motor de rutas que carga GTFS).
Lo importante no es el motor, es el feed. **Verificado hoy con curl**:
```
https://apitransporte.buenosaires.gob.ar/colectivos/feed-gtfs  -> 401
https://apitransporte.buenosaires.gob.ar/colectivos/arribos    -> 401
https://apitransporte.buenosaires.gob.ar/ecobici/gbfs/...      -> 401
```
Devuelve **`{"error": "Invalid Client"}`** (NO 404): o sea **la API existe** y
solo pide `client_id`/`client_secret` **GRATIS** (registro en el portal del GCBA).
`/colectivos/arribos` = **horarios en tiempo real** (lo que OSM no da).
TRAMPA: `api-transporte.buenosaires.gob.ar` (CON guion) devuelve un **formulario
HTML** para todo (SPA que atrapa cualquier ruta) -> parece que anda pero no da
datos. El host de datos es `apitransporte` (SIN guion).
PENDIENTE: pedirle a Leandro las credenciales; con eso + OTP se pueden dar
horarios REALES. Antes de eso NO prometer horarios.

## MAPA: bugs de "varias lineas" (29/11)
- `relsids_all` se cacheaba por ZONA con las lineas de la 1ra vez: pidiendo 6
  solo encontraba 2 -> las otras quedaban SIN recorrido para siempre. Hay que
  completar lo que FALTE, no devolver el cache tal cual.
- El filtro por destino tenia `len(_rels) <= 40` "por las dudas": con 145
  relaciones NO filtraba y devolvia las 145 como "te llevan directo"
  (7,8,9,10,17,22 a Aeroparque cuando solo van 8 y 45). Sacar ese chequeo.
- La esquina vacia se cacheaba para siempre ("sube: Lima"); ahora vence 10 min.

## GTFS OFICIAL DE CABA: HORARIOS REALES (29/11) — LO QUE FALTABA
**Mobility Database** (catalogo abierto en GitHub:
`MobilityData/mobility-database-catalogs`) tiene los feeds de Argentina con
**descarga directa y SIN credenciales** (`authentication_type: 0`):
```
catalogs/sources/gtfs/schedule/
  ar-buenos-aires-colectivos-buenos-aires-gtfs-1220.json
  ar-buenos-aires-subterraneos-de-buenos-aires-subte-gtfs-6.json
  ar-buenos-aires-trenes-argentinos-gtfs-647.json
```
URLs: `cdn.buenosaires.gob.ar/datosabiertos/datasets/.../colectivos-gtfs.zip`
(209 MB, 1052 rutas, 43.594 paradas, stop_times 1,4 GB). La 45 viene como
`45A/45B/45C/45D`. **La API `api.mobilitydatabase.org` pide token** (302); el
catalogo de GitHub NO.
**MODULO `tgbot/gtfs_ba.py`**: `construir_indice()` (~90 s) deja
`gtfs/indice.json` (103 MB) con paradas + horas por (linea, parada). NO carga
1,4 GB en memoria. Funciones instantaneas: `horarios_en_parada`,
`parada_mas_cercana`, `lineas_que_pasan`, `decir_horarios`.
Regenerar: `python3 tgbot/gtfs_ba.py --bajar` (zip+indice van en .gitignore).
**TRAMPA**: `horarios_en_parada` miraba solo las N paradas MAS CERCANAS; la de
la linea pedida quedaba afuera (la 45 esta a 289 m y habia 6 mas cerca) ->
devolvia vacio. Recorrer TODAS las del radio y limitar al final.
**LIMITE**: son horarios PROGRAMADOS. Tiempo real = `/colectivos/arribos` de
`apitransporte.buenosaires.gob.ar` (client_id/secret gratis, da 401 "Invalid
Client" sin ellos). `api-transporte` (CON guion) es un formulario HTML, NO la API.

### `pm` ROTO EN EL ANDROID DE LEANDRO (30/11) — IMPORTANTISIMO
El servicio `package` de ese celular **NO RESPONDE**
(`Failure calling service package`). Consecuencia: `pm list packages`,
`pm list packages -3` y `cmd package list packages` devuelven **VACIO**, y el
script concluia "SimpMusic no instalado" aunque SI estaba (y elegia mpv).
**REGLA**: en ese celular NUNCA concluir "la app no esta" a partir de una
lista vacia. `pm` roto = "no lo se", NO "no esta".
**COMO SE DETECTA UNA APP SIN `pm list`**:
- `cmd package resolve-activity --brief -a android.intent.action.VIEW -d <uri> <pkg>`
- `pm path <pkg>`
- ultimo recurso: ASUMIR el paquete (`com.maxrave.simpmusic`) y dejar que
  `am start` decida (su error si es informativo).
**ADEMAS**: `reproducir_simpmusic` usaba `APP="${APP:-...}"` en vez de abortar;
`am start` NO se tapa con `2>/dev/null` (se loguea y se reporta), y si falla
se reintenta SIN `-p`.
**VER**: `v2026-11-30-termux53-fix-unbound`.
**TRAMPA**: el script usa `set -u`. Un `$_1` (en vez de `$1`) tumba TODO el
arranque con "unbound variable" sin decir donde. Si aparece ese error, buscar
`$_<digito>` y variables de funcion usadas sin asignar.

### AUTOPLAY CONTINUO CON SIMPMUSIC (30/11)
Leandro: *"que se fuerce el autoplay continuo como teniamos"*.
**CAUSA**: el vigilante que reanuda la musica YA existia, pero su condicion de
arranque no incluia `simpmusic`:
`case "${REPRODUCTOR:-simpmusic}" in riplay|riplayurl|riplaybuscar|strawberry|kreate)`
-> con SimpMusic NUNCA arrancaba. **REGLA: al agregar un reproductor nuevo,
agregarlo a TODAS las listas de modos** (`iniciar_vigia` y el arranque global).
**ARREGLO**: `simpmusic` en las dos listas + rama en el bucle que manda
`KEYCODE_MEDIA_PLAY` si no esta sonando + bucle de 1 s (antes 2) + se RESPETA
la pausa manual (`continue` si `_est_set "pausa"`). La PWA suelta el micro al
cerrar el turno (antes esperaba 8 s del push-to-talk).
**VERIFICADO** (simulacion): manda UN PLAY y no insiste -> no pelea.
**LIMITE**: es REANUDADO automatico, no manos libres. Mientras hablas SimpMusic
se pausa (audio focus) y vuelve 1 s despues de soltar. Tocar el mic una vez
sigue siendo necesario sin root.
**VER**: `v2026-11-30-termux54-autoplay-continuo`.

### OIDO DEL NAVEGADOR QUEDABA SORDO CON MUSICA (30/11) — el bug real
Leandro: *"con oido sensible va pero falla con el del navegador"*.
**POR QUE EL DEL SERVIDOR ANDA Y EL DEL NAVEGADOR NO**: el del servidor usa
`getUserMedia` (stream persistente, no se cierra). El del NAVEGADOR usa
`SpeechRecognition`, que **Chrome cierra solo cada pocos segundos**. Sin rearme
queda SORDO para siempre.
**LO QUE LO ROMPIO** (mi cambio anterior): `_musicaCambio()` hacia `_oidoOff()`
al empezar la musica y `onend` no rearmaba con `!_musicaSonando` -> 0 rearmes.
**ARREGLO**: no cerrar el oido con musica; `onend` rearma SIEMPRE (700 ms con
musica, 150 sin); el rearme del onend va con `window._rearmeForzado` y saltea el
throttle de 400 ms de `_oidoOn` (un cierre real no es un doble start).
**COMO SE PRUEBA**: inyectar un `SpeechRecognition` FALSO con
`Page.addScriptToEvaluateOnNewDocument` (ANTES de cargar; si se inyecta despues,
`const SR` ya tomo el nativo) que llame `onend` solo cada 400 ms, y contar
`window.__armados`. ANTES: 0 en 5 s. AHORA: 10 en 5 s.
**DATO**: `sordoHasta` se asigna pero NUNCA se lee (codigo muerto).

## OIDO DEL NAVEGADOR + MUSICA = AUDIO FOCUS (30/11)
Leandro: *"con oido del navegador se silencia o se pausa"* / *"quiero usar el
oido del navegador"*.
**CAUSA**: con el `SpeechRecognition` abierto el microfono queda TOMADO y
Android da el audio a UNA sola app -> PAUSA SimpMusic. Lo que lo dejaba tomado
para siempre era el `onend` que REARMABA cada 150 ms.
**ARREGLO**: `_hayMusica()` (mira `auTema` —el `<audio>` REAL—, el iframe de
YouTube en estado 1 y `radioEl` si existiera) + `_musicaCambio()` en un vigia
de 2 s: si empieza la musica CIERRA el oido y avisa "🎵 música · tocá el mic";
si para, restaura manos libres. `onend` no rearma con musica; `_oidoOn` solo se
abre con `window._pttForzado` (boton = push-to-talk, se suelta a los 8 s).
**TRAMPA**: invente `radioEl`, que NO EXISTE en la PWA. El elemento real es
`auTema` (`<audio id="auTema">`). El test con CDP lo cazo.
**LIMITE REAL**: la PWA y SimpMusic son apps distintas; sin root no se puede
compartir el audio focus. Con musica el oido queda en PUSH-TO-TALK.

## SIMPMUSIC: REEMPLAZA A mpv (30/11)
Leandro: *"tengo simpmusic descargado... si se puede saltear el termux mejor"*
y *"simpmusic://watch?v= con ese"*.
**QUE ES**: cliente FOSS de YouTube Music (Kotlin, `maxrave-dev/SimpMusic`,
GPL-3). Paquete **`com.maxrave.simpmusic`**.
**EL DEEP LINK QUE REPRODUCE** (verificado en `composeApp/.../App.kt`):
```
simpmusic://watch?v=<VIDEO_ID>   ->  viewModel.loadSharedMediaItem(videoId)
```
Tambien anda `youtu.be/<id>` y `youtube.com/watch?v=<id>`, pero el esquema
propio es inequivoco (no cae en otra app).
**POR QUE ES MEJOR QUE mpv + yt-dlp**: SimpMusic resuelve el audio CON LA IP
DEL CELU. Se va yt-dlp del celu, mpv, el socket IPC y el script de resolucion.
**LIMITE IMPORTANTE**: declara `MEDIA_PLAY_FROM_SEARCH` en el manifest pero
**NO lo maneja** (el codigo solo lee `intent.data`). NO se puede pedir
"reproducí X" por texto: hay que mandar el `video_id` (el sandbox lo busca).
**CONTROL**: declara `SimpleMediaService` (MediaSessionService +
MediaLibraryService, EXPORTADO) y `MediaButtonReceiver` -> los
`input keyevent KEYCODE_MEDIA_*` le llegan. Con mpv se sigue usando el socket
(flag `APP_ES_MPV` en `termux_musica2.sh`).
**SILENCIO**: con SimpMusic NO se mata la app (perderia la cola): se PAUSA por
MediaSession. `_reportar_posicion` sale sola si no hay socket mpv.
**VER**: `v2026-11-30-termux51-simpmusic-default` (SimpMusic es el
REPRODUCTOR POR DEFECTO; antes era mpv).
**EL ID VIENE DEL SERVIDOR**: `musica3.encolar()` guarda `video_id` y el script
lo lee de la cola (`_C_VIDEO_ID`) -> NO hace falta yt-dlp en el celu. Solo si
la cola no trae id, cae a `resolver_id` local.
**Para forzar otro reproductor**: `REPRODUCTOR=mpv|kreate|riplayurl|strawberry`.
**NO PROBADO EN EL CELU** (no esta en el sandbox): falta confirmar que el deep
link abre y suena. Probar a mano:
`am start -a android.intent.action.VIEW -d "simpmusic://watch?v=zEmi8dkD1BQ"`

## N27: "SI ANDA QUIERO QUE APAREZCA EN LOS DOS LADOS" (30/11)
Leandro: *"la n27 figura en transporte sin estar en pasos"* -> yo la SAQUE de
transporte (arreglo al reves) -> *"che pero si anda quiero que aparezca en los
dos lados"*.
**LA N27 SIRVE** (llega a Cibeles); es NOCTURNA: su proximo pase es 23:54
(578 min de espera). El problema era la INCONSISTENCIA: `pasos_viaje` filtraba
por `MAX_ESPERA_MIN` (45) y `/transporte` no.
**REGLA**: cuando dos paneles no coinciden, la salida NO es borrar el dato del
que lo muestra: es que el OTRO tambien lo muestre, marcado. Un dato real con
espera larga se muestra con su hora y se ordena al final.
**ARREGLO**: `pasos_viaje` no descarta por espera; el filtro de "absurdo"
(3x el mejor) tiene EXCEPCION para espera > MAX (la N27 tarda 638 min por
esperar, es real). Orden: directas pronto -> combos -> espera larga al final,
con "(pasa en 578 min)" en ambar.

## "ME MUESTRA LAS COMBINADAS UNICAMENTE" = CAJA DE 24vh (30/11)
Leandro: *"pasos me muestra las combinadas unicamente"*.
**NO faltaban datos**: la directa (203) SI venia del servidor, pero la caja de
pasos tenia `max-height:24vh` (220 px) y el contenido media **1411 px**. Se
veian las primeras (las combinadas) y la directa quedaba 1200 px abajo.
**REGLA**: cuando el usuario dice "no me muestra X", MEDIR `scrollHeight` vs
`clientHeight` del contenedor ANTES de tocar la logica de datos.
**ARREGLO**: la caja interna sin tope propio; scrollea el PANEL entero
(`max-height:calc(100vh - 190px)`). Ademas ORDEN: directas primero, despues
las que combinan (y por duracion dentro de cada grupo).
**TRAMPA**: `#info` arranca MINIMIZADO (`_navMin=true`); para medir hay que
hacer `_navMin=false; _navPintarPanel()`.

## DOS MOTORES: TRANSPORTE vs PASOS (30/11)
Leandro: *"en el ejemplo pasos te dan mas alternativas que transporte, por que
esa diferencia"*.
**LA DIFERENCIA ERA REAL**: habia DOS motores para lo mismo.
- `/navegar` (pasos): directas **+ combinaciones** -> 7.
- `/transporte` (boton 🚏): solo directas -> 2.
**ARREGLO**: `/transporte` ahora devuelve `viajes` con el MISMO motor
(`mapas.pasos_viaje`) y un flag `combinacion`. El panel muestra
"Alternativas (N)". El encabezado dice "N recorridos dibujados (lineas
directas)" para que no parezca contradecir: el recorrido DIBUJADO es por linea
directa; la ALTERNATIVA de viaje puede combinar dos.
**REGLA (ya van 4 veces)**: si hay dos endpoints/paneles que responden lo
mismo, TIENEN que usar el mismo motor. Revisar `grep -n "pasos_viaje\|lineas_directas"`
en servidor.py antes de dar algo por terminado.

## "DECIS QUE ARREGLAS Y ESTA IGUAL" (30/11) — LEER ANTES DE DECIR LISTO
Leandro: *"por que decis que arreglas y esta igual / desde aeropuerto a museo
del Prado dos alternativas y pasos muestra una"*.
**EL CASO EXACTO HAY QUE PROBARLO, NO UNO PARECIDO.** Yo probaba Sol->Prado
(funcionaba) y el reportaba Aeropuerto->Prado (fallaba). **REGLA: reproducir
con los MISMOS datos que el usuario, en el navegador, antes de decir listo.**
**4 bugs reales de ese caso**:
1. **ORIGEN EN TEXTO IGNORADO**: el mapa manda `desde` como TEXTO cuando lo
   escribis a mano; `/navegar` solo entendia `lat,lon` y si no usaba el CENTRO
   de la ciudad. Ahora geocodifica el origen en texto.
2. **TRANSBORDO SOLO SI NO HABIA DIRECTA**: Aeropuerto->Prado tiene la 203
   directa (58 min) y se descartaban las combinaciones (101+5 = 44 min, MEJOR).
   Ahora tambien se agregan cuando mejoran a la directa.
3. **CACHE CON RESULTADO VIEJO**: `pasos_viaje` cachea por coordenadas; el
   origen geocodificado caia en la misma clave. Purgar `pasos:` al cambiar la
   logica de armado.
4. **`mapa.html` SIN ANTI-CACHE**: el celular usaba la version vieja del mapa
   (por eso "esta igual"). Ahora `Cache-Control: no-store` + ETag.
**RESULTADO**: 1 alternativa -> 7 (33 pasos en el panel).
**TRAMPA DE VERIFICACION**: el panel arranca MINIMIZADO; para ver pasos hacer
`_navMin=false; _navPintarPanel()` antes de leer `innerText`.

## PASOS DE TODAS LAS ALTERNATIVAS (30/11)
Leandro: *"me tira dos alternativas de transporte y los pasos únicamente me
muestran una"*.
**CAUSA**: los pasos del panel salian SIEMPRE de `_navPasos` = solo el viaje
ELEGIDO. Las alternativas estaban en los chips (`.navLin`), pero habia que
tocarlas de a una para ver sus pasos.
**ARREGLO**: flag `_navTodas` + boton "📋 Ver los pasos de las N alternativas"
/ "Ver solo la elegida". En ese modo se listan TODAS: encabezado por viaje
(linea + min + "(elegida)") y sus pasos debajo. Arranca en ese modo si hay
mas de una. Tocar un chip sale del modo y enfoca esa (para ver su recorrido).
**VERIFICADO**: T4 (transbordo) 4 alternativas -> 20 pasos; Prado 7 -> 21.
**TRAMPA AL PROBAR**: el panel arranca MINIMIZADO (`_navMin=true`), asi que
`innerText` solo trae el resumen. Para verificar los pasos hay que hacer
`_navMin=false; _navPintarPanel()` primero.

## VELOCIDAD: EL "TRAZANDO RECORRIDO" ERA OSRM (30/11)
Leandro: *"se cuelga en trazando recorrido"* / *"el asunto es que muestre
rapido con el gtfs"*. **CUATRO causas medidas** (no adivinadas):
1. **LA PEOR**: al final de `/navegar` habia
   `_nav["ruta"] = _mpn.puntos_ruta(_o, _d)` -> **OSRM** (servicio VIEJO, ruta
   en AUTO, 0,4-3,5 s) y **pisaba la geometria del colectivo** del GTFS. Ahora
   solo se usa si el GTFS no dio ruta. **REGLA**: despues de armar la ruta con
   GTFS, NO sobrescribirla con `puntos_ruta`.
2. `pasos_viaje` no tenia cache: recalculaba 8 lineas x 4 consultas por
   busqueda. Ahora cachea por (origen, destino, ciudad, linea, radio).
3. Cada caminata llamaba a OSRM a pie (0,56 s) x2 por viaje x8. Ahora
   `_caminata()` devuelve LINEA RECTA si el tramo es <= 1200 m.
4. `/transporte` preguntaba `hay_datos()` SIN ciudad -> en Madrid False -> no
   trazaba -> la UI quedaba en "trazando..." para siempre. Ademas
   `_recReintentar` reseteaba su contador en cada vuelta (infinito): ahora el
   contador vive FUERA de la funcion, tope 6 intentos, y avisa al rendirse.
**MEDIDO**: 12 consultas en frio -> ANTES 1,91 s prom / 6,20 s peor (Retiro);
AHORA 1,15 s / 3,10 s. Repetida 0,003 s. En el navegador (celu, tocar Buscar):
**102 ms** hasta ver 7 lineas.
**TRAMPA AL INSTRUMENTAR**: agregar un `_lap()` dentro de un `try` rompe la
sintaxis (`expected except`) y el supervisor reinicia en loop. Verificar con
`ast.parse` ANTES de reiniciar.

## EL MAPA TENIA DOS CAMINOS: "BUSCAR" ERA EL VIEJO (30/11)
Leandro: *"falla en encontrar el museo del Prado y usa servicio anterior en
lugar de gtfs"*.
**CAUSA**: el mapa tenia DOS botones con caminos distintos:
- **"Buscar"** (`buscar()`) -> `/mapa` + `/geo`: el servicio **VIEJO** (ruta en
  auto por OSRM y `geocodificar` SIN recuadro). "Museo del Prado" caia en
  **"Prado, Punta Chica, Victoria, Partido de San Fernando"** (barrio de Tigre).
- **"Ir"** (`navegar()`) -> `/navegar`: el camino NUEVO con GTFS.
**REGLA**: al arreglar algo, revisar TODOS los caminos que llevan al mismo
lugar. Ya paso con la geocodificacion (voz vs `/navegar`) y ahora con el boton.
**ARREGLOS**: "Buscar" llama a `navegar()`; sin GPS ni "Desde" pero con ciudad
elegida el origen es el CENTRO de esa ciudad (Sol/Obelisco) y `/navegar` sin
`desde` usa ese centro para el recuadro; se elimino el fallback a `_navConGeo`.
**VERIFICADO** (celu 412x915, solo "Buscar" + Madrid + "Museo del Prado"): 7
lineas (2, 26, 9, 20, 5, 1, 15), destino Madrid, metro 2 SOL->Cibeles, cero
texto de "en auto".

## MADRID GTFS: FALTABAN 238 LINEAS + TRANSBORDOS (30/11)
Leandro: *"en Madrid falla en usar gtfs"* y *"si es subte que me muestre donde
combinar lineas si requiere"*.
**BUG GRAVE**: en `_construir_de_zips`, `_r2` (las rutas del **SEGUNDO zip**,
la EMT de Madrid) se usaba para los viajes pero **NUNCA se sumaba a `rutas`**.
El indice quedaba con **13 rutas (solo metro)** y **238 lineas** en `horarios`:
las de la EMT salian SIN TIPO y todo fallaba. Fix: `rutas.update(_r2)` (+ las
formas del 2do zip en `forma_de_linea`). Ahora 251 rutas (238 bus + 13 subway).
**SIEMPRE verificar**: `len(ind["rutas"])` tiene que ser ~igual a la cantidad de
lineas distintas en `ind["horarios"]`. Si no, falta un `update`.
**TRANSBORDOS** (`gtfs_ba.lineas_con_transbordo`): cuando no hay directa, busca
pares linea1+linea2 por ESTACIONES COMPARTIDAS (por nombre normalizado) y arma
`caminar -> linea1 -> combinar -> linea2 -> caminar`. El paso es
`tipo="combinar"` y la voz lo dice textual ("Hacé COMBINACIÓN en X: tomá el
metro 8"). Verificado Sol->T4: metro 9 + colectivo 200 en Avenida de America.
**TRAMPA 1**: en `pasos_viaje` habia un `return None` si no habia directas
ANTES del bloque de transbordo -> nunca se intentaba y caia a la ruta en AUTO.
El chequeo de transbordo va PRIMERO.
**TRAMPA 2**: `parada_mas_cercana` elegia "BARAJAS" (417 m, cercanias) en vez de
"AEROPUERTO T-4" (2412 m) porque miraba solo la distancia. Ahora acepta
`nombre=` y prefiere la que coincide: margen 5x, se ignoran palabras de relleno
(madrid/barajas/aeropuerto/terminal/...) y se comparan DIGITOS (T4 == T-4).
OJO: `_norm_est` parte "T4" en "t 4" -> comparar tambien sin espacios.

## MAPA ANDROID: EL SELECTOR NO SE VEIA + MADRID SIN GPS (30/11)
Leandro: *"el coso de elegir ciudad queda sin verse en android"*, *"me pide
activar la ubicación, quiero saber los bondis y subte de Madrid estando acá"*,
*"los resultados salen tapados"*.
**MEDIR SIEMPRE CON CDP** (`Emulation.setDeviceMetricsOverride` mobile:true +
`getBoundingClientRect`). Tres bugs que solo se ven asi:
1. **SELECTOR FUERA DE PANTALLA**: en 360 px arrancaba en x=337 y terminaba en
   557 (197 px afuera). Causa: el bloque de inputs tenia `flex:1` y se comia el
   ancho. Ahora `#barra` es `flex-direction:column` (fila 1 inputs, fila 2
   botones+ciudad) + `box-sizing:border-box` + `min-width:0`.
2. **LA BARRA SE COMIA MEDIO MAPA** (372 px de 800): los botones que agrega el
   JS (`busBtn`, `giroLbl`, `micBtn`, `navBtn`) son `display:block` y con la
   barra en columna cada uno era UNA FILA entera. En `@media (max-width:899px)`
   van `#barra{flex-wrap:wrap;flex-direction:row}` y `#barra>button{width:auto}`.
   Resultado: 170 px de barra, mapa 630 px.
3. **EL PANEL SE SALIA 89 px POR ABAJO** en escritorio: `height:calc(100vh-74px)`
   suponia barra de 74 y mide 139. Ahora el alto sale del AREA de la grilla
   (`grid-template-rows:auto minmax(0,1fr)` + `height:100%` + `min-height:0`).
   En el celu: `max-height:min(38vh, calc(100vh - 190px))`.
**SIN GPS**: `verTransporte` exigia `_yo` y decia "tocá 📍". Ahora, con ciudad
elegida a mano alcanza escribir "Desde"; si esta vacio usa el CENTRO de la
ciudad (`_CENTRO`: madrid Sol, ba Obelisco). NUNCA pide permiso de ubicacion.
**DESPLEGABLE**: `datalist` en `#desde` y `#q` con `_LUGARES[ciudad]` (cambia al
elegir la ciudad; con "Auto" muestra las dos listas) + boton "▾" con
`showPicker()` y fallback de chips.
**GTFS PRIMERO EN /transporte TAMBIEN**: `lineas_en_paradas` y las paradas
cercanas usaban Overpass (15 s; en Madrid "no encontre paradas cerca"). Ahora
salen del indice local. Medido: Madrid -> subte 1/2/3/5 + directas
3/5/6/147/150 al instante.

## MAPA: EL PANEL TAPABA + SELECTOR DE CIUDAD (30/11, cierre)
Leandro: *"me sigue tirando los bondis de aca y queria testear con los de
Madrid"* y *"el desde hacia me tapa resultados"*.
**EL BUG DE FONDO**: el endpoint `/navegar` (el que usa el MAPA) geocodificaba
con `geocodificar` PELADO. La VOZ ya estaba arreglada pero el MAPA no, y por eso
seguia "tirando los bondis de aca": "Palermo" desde el Obelisco caia en
**PORTUGAL** (3549 km) -> sin paradas cerca -> sin colectivos. Ahora el endpoint
usa `geocodificar_cerca` igual que la voz. **REGLA: si se arregla la
geocodificacion, hay que arreglarla en LOS DOS CAMINOS** (voz `_navegar_de_paso`
y endpoint `/navegar`).
- **SELECTOR DE CIUDAD** (`<select id="ciudad">`): Auto / Buenos Aires / Madrid.
  Viaja como `&ciudad=` en `/navegar` y `pasos_viaje(ciudad=...)` lo respeta
  (valida que origen y destino esten dentro; si no, `None` -> ruta normal).
  Sirve para TESTEAR Madrid sin mover el GPS.
- **PANEL TAPABA RESULTADOS**: `#info` era `position:absolute` encima del mapa,
  justo donde va la ruta. Ahora `@media (min-width:900px)` usa
  `body{display:grid;grid-template-columns:1fr 380px}` con areas
  barra/mapa/info: en ESCRITORIO el panel va al COSTADO (mapa 1020 + panel 380,
  medido con getBoundingClientRect: se tocan, no se superponen). En el CELU
  (<900px) sigue flotando (no hay lugar). El `transform:scale` del panel de
  navegacion se desactiva en escritorio (`#info[style*="scale"]`).
**MEDIR EL LAYOUT**: chromium headless con `--window-size=1400,900` (y 390x844
para celu) + `getBoundingClientRect()` de `#map` y `#info`. OJO: headless
reporta `innerWidth` 500 aunque se pida 390 (minimo de ventana).

## MULTI-CIUDAD: MADRID (30/11) — "me tiró bondis de acá"
Leandro: *"le pedí viaje de Madrid y me tiró bondis de acá"*.
**CAUSA**: la ciudad del GTFS salia de `GTFS_CIUDAD` (default "ba", que nadie
setea). Un viaje en Madrid consultaba el indice de CABA -> sin paradas ->
`None` -> caia a **Overpass de CABA** -> lineas porteñas.
**ARREGLO**: `gtfs_ba.ciudad_de(lat, lon)` deduce la ciudad por RECUADRO
(`RECUADROS`: ba -35.05..-34.30/-58.90..-58.05, madrid 39.90..40.75/-4.10..-3.30).
`_indice(ciudad)` guarda **UN INDICE POR CIUDAD** en `_IND_CACHE` (antes habia un
slot y volver de Madrid a BA recargaba 123 MB). Todas las publicas aceptan
`ciudad=`. Si origen y destino son de ciudades distintas -> `None` (no hay
colectivo) y la voz lo avisa.
**6 BUGS que aparecieron probando** (todos arreglados):
1. La clave de cache `gtfsdir:` NO incluia la ciudad -> Madrid reusaba CABA.
   Ahora `gtfsdir:<ciudad>:lat,lon->lat,lon`.
2. **Zona horaria**: se comparaba el GTFS de Madrid contra la hora de BUENOS
   AIRES (5 h). Ahora `_ahora_de(ciudad)` -> `Europe/Madrid` /
   `America/Argentina/Buenos_Aires` (fallback offset fijo).
3. Gatillo de navegacion pedia `"llevame a"` LITERAL: **"llevame AL bernabeu"**
   no matcheaba y contestaba el LLM con una respuesta inventada. Ahora regex
   `verbos + (a|al|a la|a las|hasta|hacia|para)`. Probado 8/8, 0 falsos.
4. El origen se resolvia DESPUES de geocodificar el destino -> el recuadro
   `bounded=1` nunca se aplicaba. Ahora `_org` va PRIMERO.
5. El indice no guardaba `route_type`: decia "el colectivo 5" para el METRO de
   Madrid. Ahora `tipo` = subway/train/bus (hay que REGENERAR el indice de
   Madrid, tarda 9 s; el de BA no hace falta para esto).
6. Esperas > 45 min se filtran (`MAX_ESPERA_MIN`); si TODAS son largas
   (madrugada en Madrid, el metro arranca 6:00) se avisa "el servicio recien
   arranca: el primero pasa a las 06:28".
**VERIFICADO**: Madrid Sol->Bernabeu = metro 5 + EMT 51/147/150 (a las 08:00 da
9-21 min con hora real); BA Obelisco->Palermo = 5-7 colectivos. Voz y mapa.

## MAPA: TODAS LAS LINEAS + PUNTO MOVIL + HORARIOS REALES (30/11)
Leandro: *"los pasos me indica uno solo de los colectivos, que se pueda poner en
todos"*, *"el punto móvil con dónde estoy en cualquier navegación"*, *"que diga
horarios los reales en lugar de en 2 minutos"*, *"navegación con voz de GPS en
rt también"*.
1. **TODAS LAS LINEAS**: `mapas.pasos_viaje()` ahora arma el viaje de CADA
   linea directa (`_pasos_de_linea` por linea) y devuelve `viajes` ordenados
   por `min_total`. `pasos` sigue siendo el mejor (compatibilidad).
   `/navegar` devuelve `viajes`; `agenda/mapa.html` pinta un chip por linea
   (`.navLin`) y `_navElegirViaje(i)` cambia pasos, `capaRuta`, numeros y
   resumen. `&linea=` en `/navegar` fija el colectivo (lo usa el recalculo del
   GPS para no cambiarte de linea en el camino).
   **FILTRO**: viajes > 3x el mejor + 15 min se descartan (la 60 daba 241 min
   por un ramal mal trazado; con espera > 90 min tampoco se ofrece).
2. **PUNTO MOVIL**: `_puntoYo` es un circleMarker FUERA de `marcadores`
   (si va adentro, `limpiar()` lo borra en cada busqueda y desaparece).
   `_puntoYoSeguir()` hace getCurrentPosition (rapido) + watchPosition (sigue).
   `_flechaPintar()` mueve el mismo punto. Se prende al abrir el mapa.
3. **HORARIOS REALES (BUG GRANDE)**: `horarios_en_parada` comparaba contra
   `time.localtime()` del CONTENEDOR, que corre en **UTC**. A las 03:50 UTC
   (00:50 en CABA) decia "pasa en 3 min" con el servicio ya terminado. Ahora
   `_ahora_ba()` usa `ZoneInfo("America/Argentina/Buenos_Aires")` (fallback
   UTC-3 fijo). Ademas el texto dice la HORA: "pasa en 2 minutos a las 00:58".
4. **HOMONIMOS**: "Palermo" desde CABA resolvia a **Sicilia** (y "Obelisco"
   tambien, porque `geocodificar_en` busca por NOMBRE de ciudad). Nuevo
   `mapas.geocodificar_cerca(lugar, centro, radio_km=60)` con `viewbox` +
   `bounded=1`: solo devuelve lo que esta en el recuadro. Medido: Palermo de
   CABA desde el Obelisco; en Madrid, la calle Palermo de Madrid.
5. **`decir_transporte` USA GTFS PRIMERO**: Overpass daba 504 y la voz decia
   "no encontre una linea directa" aunque habia 7. Ahora `_usar_gtfs` evita
   llamar a `recorrido_linea` (20-70 s por linea, era lo que colgaba 4 min) y
   detalla 5-6 lineas en **2,5 s**. El pie ya no miente ("no hay horarios en
   vivo" era falso: los hay, programados del GTFS).
**TRAMPA AL PROBAR**: el Chromium headless NIEGA la geolocalizacion aunque se
use `Emulation.setGeolocationOverride` + `Browser.grantPermissions` ("User
denied Geolocation"). Para probar el punto hay que llamar `_puntoYoPintar()`
a mano por CDP; para el flujo real, `GET /ubicacion?lat=&lon=` y despues
`POST /texto`.
**VERIFICADO**: `/navegar` -> 7 viajes, chips 7, cambio de linea OK, punto
sobrevive a `limpiar()`, hora real en el paso del bondi. Voz: "llevame a
palermo" -> 5 lineas + pasos; "que colectivo me lleva a palermo" -> 5 lineas
con hora de cada pase.

## EL SERVER SE CAIA AL RECICLARSE: GUARDIAN EXTERNO (30/11) — LEER PRIMERO
Sintoma de Leandro: *"el server cae cuando se reinicia sandbox"*.
**CAUSA**: TODO lo que lo mantiene vivo (`latido.sh`, `vigilante.sh`,
`supervisor_voz.sh`) corre ADENTRO del sandbox -> si el sandbox se pausa o se
recicla, se mueren los tres juntos y no queda nadie que los levante. `/ping`
desde afuera NO despierta un sandbox pausado (ya estaba medido el 29/11: 1 h 34
min caido con el cron pegando puntual).
**NO USAR AUTOMATIONS DE OPENHANDS PARA ESTO**: el servicio de Automations
**crea un SANDBOX POR CORRIDA**. A 10 min son 144/dia; el tope es 20/dia y por
eso las 2 automatizaciones viejas de este repo quedaron `SKIPPED` con
`status_detail.kind = "daily_sandbox_limit"`. Un guardian asi se auto-mata.
**SOLUCION (implementada, PR #1 de LeandroViv/Bot)**: GitHub Actions.
- `guardia_externa.py` (raiz del repo): busca el sandbox que YA existe
  (`SANDBOX_ID` -> conversacion -> el mas nuevo con imagen agent-server),
  `resume` si esta PAUSED, manda la guardia por bash al agent-server y verifica
  /salud desde afuera. NUNCA llama a endpoints de creacion.
- `guardia_rapida.sh` (corre adentro): levanta `arrancar.sh` DESPRENDIDO y
  rearma `latido.sh`. Se manda **inline en base64** (`/tmp/guardia_rapida.sh`)
  para no depender del checkout; el script busca el checkout por `arrancar.sh`.
- `.github/workflows/guardian_vera.yml`: cron `*/10 * * * *`.
- Requiere secret `OPENHANDS_API_KEY` y variables `VERA_SANDBOX_ID` +
  `VERA_CONVERSATION_ID` (ya cargados).
- **DESTRUYE los anteriores**: PAUSED/MISSING con `created_at` previo al de
  Vera. No toca RUNNING ni los mas nuevos. Pedido textual de Leandro: *"que el
  guardian evite generar sandbox, y si genera que destruya los anteriores"*.
- **TRAMPA**: GitHub solo corre `schedule`/`workflow_dispatch` de workflows
  que estan en la rama DEFAULT. En una rama no aparecen ni en la lista. Para
  probar en una rama: agregar `push: branches: [...]` (temporal), push, y
  sacarlo despues.
**BUG QUE APARECIO PROBANDO**: al matar el server, `arrancar.sh` quedaba
colgado en `do_wait` (esperando a `ollama serve` / `servidor.py`) y el chequeo
decia "arranque ya en curso" PARA SIEMPRE -> ninguna recuperacion posterior
andaba. Ahora se mata si tiene >10 min (`etimes`).
**OTRA TRAMPA**: el repo local NO comparte historia con `main` de GitHub
(commit `6cdbd17`). Un PR desde esa historia da 422 "no history in common":
clonar `main` aparte y copiar los archivos.
**VERIFICADO EN ACTIONS** (run 46346218927): `guardia (http 200): ok`,
`FINAL: voz 200 | agenda 200`.
**TOKEN**: `GITHUB_TOKEN` del entorno es de una GitHub App SIN escritura (403 en
PRs y push). Para escribir hay que usar el PAT del usuario (`ghp_...`).

## EL MAPA USA EL GTFS LOCAL (29/11) — ya no depende de Overpass
`gtfs_ba.py` ahora indexa tambien `shapes.txt`:
`formas` (shape_id -> [[lat,lon],...]) y `forma_de_linea`
(linea -> sentido -> shape_id). Indice: 118 MB.
Funciones instantaneas:
- `recorrido(linea, origen, destino)` -> recorta el shape entre la parada de
  subida y la de bajada (0,01 s).
- `lineas_directas(origen, destino)` -> lineas con parada en origen Y destino
  (2 s la 1ra vez, 0,02 s con cache).
`/transporte` usa GTFS PRIMERO (lineas + recorridos); Overpass solo de respaldo.
Los recorridos se arman EN EL MISMO PEDIDO (son instantaneos): sin hilo.
**MEDIDO** Obelisco->Palermo: 1,8 s, 6 lineas, **6 capas dibujadas** (CDP).
Antes: 20 s y una sola.
**NO ES BUG**: "Congreso" geocodifica a **Belgrano** (calle Congreso de
Belgrano) -> da 1 linea. Si el usuario dice un lugar ambiguo, el geocoder
puede elegir otro. Revisar `ciudad_del_texto`/`geocodificar` antes de culpar al
mapa.
**LIMITE**: el GTFS de CABA **no cubre el Aeroparque** (parada mas cercana de
la 8 a 5,7 km). Destinos fuera de la Ciudad -> cae a Overpass.
**NUNCA versionar** `gtfs/*.zip` ni `gtfs/indice.json` (209/118 MB).

## APP DE MUSICA: portada + playlist (29/11)
`https://work-2-.../musica.html` (tambien `/musica_app`, `/reproductor`).
Muestra QUE suena en mpv con la **portada de YouTube** y la cola.
**CADENA**: `reproducir_termux()` del script del celu -> `_sonando_guardar`
guarda `$HOME/.vera_sonando.json` y hace
`/reporte?que=sonando&detalle=<video_id>|<titulo>` -> el server lo junta en
**`GET /musica_ahora`** (titulo, video_id, portada, hace_seg, pausa, playlist
de `musica3`) -> la app lo pinta y refresca cada 3 s.
**PORTADA**: `https://i.ytimg.com/vi/<id>/maxresdefault.jpg` es **publica y sin
clave**. TRAMPA: `maxresdefault` NO existe para todos los videos (404) -> en la
app el `onerror` cae a `hqdefault.jpg`. Verificado: las dos dan 200.
**CONTROLES**: pausa/silencio/siguiente mandan `POST /texto` (la unica puerta
al celular). **PWA**: `musica_manifest.json` + `musica_icono.svg` (servidos
aparte) -> "Agregar a pantalla de inicio".
**COMO SE PRUEBA**: se puede simular el celu con
`curl --get --data-urlencode "que=sonando" --data-urlencode "detalle=<vid>|<tit>"
<server>/reporte` y despues mirar `/musica_ahora`. Para el dibujo: chromium
headless + CDP (`naturalWidth` de la portada, `.fila .mini` cargadas).

## APP DE MUSICA: 3 bugs (29/11) — pausa falsa, silencio, minutos
1. **"en pausa aunque suene"**: el celu reporta bajo la clave `pausa` TANTO
   `"pausado (mpv socket)"` COMO `"reanudado (mpv nuevo)"`. La app mostraba el
   texto crudo. Arreglo: `_es_pausa()` (solo si EMPIEZA con "paus"), y si el
   tema empezo DESPUES del ultimo reporte de pausa -> no es pausa. Si hay
   `posicion` (mas fresca), manda esa.
2. **"comando silencio falla"**: `_silenciar_todo_seguro()` encolaba
   `am force-stop __APP__` -> **imposible desde Termux** (FORCE_STOP_PACKAGES).
   Ahora `musica3.encolar_parar(_URL_MUDO)` -> el celu carga `/mudo.mp3` con el
   mismo intent de mpv. Ademas `/musica_control?accion=` encola DIRECTO (por
   `/texto` el LLM podia contestar "silencio" sin ejecutarlo).
   OJO: las acciones son `consulta=__pausa__` / `__reanudar__` (el script mira
   `consulta`, NO `comando`); `__siguiente__` NO existe.
3. **minutos**: el bucle del celu llama `_reportar_posicion()` cada 5 s:
   `mpv_cmd get_property time-pos|duration|pause` -> reporta
   `posicion=<pos>/<dur>/<pausa>`. El server lo expone como `pos`, `dur`,
   `pausado_mpv` en `/musica_ahora`. La app muestra
   **"Playing · 1:23 / 4:56"** + barra al % real.
VERIFICADO: SONANDO `Playing · 1:23 / 4:56` barra 28% boton ⏸; PAUSADO
`Pausado · 1:23 / 4:56` boton ▶.

## ESTADO GUARDADO 30/11 — LEER ESTO PRIMERO
**Todo commiteado en `fb0822f`** (repo `/workspace/project/46f8fa06c9da45968718351458471c11`).
**EL SANDBOX SE RECICLA Y MATA LOS PROCESOS** (30/11 01:12 paso: 502 y 0 procesos).
Levantar: `cd /workspace/project/46f8fa06c9da45968718351458471c11 && nohup bash supervisor_voz.sh > /tmp/sup.log 2>&1 &`
y esperar ~25 s. `/salud` da 200 con `cerebro:True voz:True`.
La PRIMERA linea del log dice `cerebro=NO voz=NO`: es porque todavia arranca, NO es error.
Las claves salen de `/workspace/.env.voz` (tiene `NVIDIA_API_KEY`).

### QUE HAY EN EL REPO AHORA (musica)
- `voz/musica.html` — la APP: portada, titulo, **"Playing · 1:23 / 4:56"**, barra,
  controles y cola. Servida en `/musica.html` (tambien `/musica_app`,
  `/reproductor`). PWA: `musica_manifest.json` + `musica_icono.svg`.
- `/musica_ahora` — junta todo (titulo, video_id, portada YouTube, pos, dur,
  pausa, playlist).
- `/musica_control?accion=` — pausa/seguir/silencio/siguiente DIRECTO (sin LLM).
- El celu reporta `sonando=<vid>|<titulo>` y `posicion=<pos>/<dur>/<pausa>`.
- RESUELTO (30/11, `c7f566c`): el contador va en TIEMPO REAL. Reloj LOCAL en la
  app (suma el tiempo desde el ultimo reporte, `setInterval` de 1 s) + `pos_t`
  para no reiniciarlo con el mismo reporte. Sin posicion dice "Playing · ahora".
  **TRAMPA GRANDE**: si se agrega algo al script del CELU hay que SUBIR `VER=`
  o el auto-update no lo baja y se prueba codigo viejo (me paso con
  `posicion`: el celu seguia en termux45).

## GUARDADO 30/11 (2da vez) — TODO AL DIA
Ultimo commit: **`c7f566c`**. Server arriba y verificado (200 en /salud,
/musica.html, /mapa.html, /transporte).
`termux_musica2.sh` VER=`v2026-11-30-termux46-posicion` (el celu se actualiza
solo al arrancar; si dice otra version, bajarlo a mano).
Pendiente unico: tiempo REAL de colectivos (api de CABA con client_id gratis).

## ARRANQUE EN SILENCIO + RESOLVER (30/11, `3d312d4`)
Leandro: *"tiene que arrancar en silencio"* / *"no pude encontrar el tema"* /
*"antes andaba rapidisimo"*.
1. **EL ARRANQUE NO ERA EN SILENCIO**: el log decia literal
   `arranque: sin tocar lo que este sonando` -> si habia un tema de la vez
   anterior, SEGUIA. Ahora frena la sesion de media y carga `/mudo.mp3` en mpv
   (mismo mecanismo que "silencio", sin permisos). `ARRANCAR_EN_SILENCIO=0` lo
   apaga.
2. **`buscar()` del resolver devolvia VACIO** si ningun canal coincidia con el
   artista (desde el celu YouTube devuelve subidas/remixes) -> "no pude
   encontrar el tema". Ahora cae al primer resultado razonable.
3. **El error estaba tapado** por `2>/dev/null` en `resolver_id`. Ahora escribe
   `$HOME/vera_resolver.err` y loguea la ultima linea. **REGLA**: nunca tapar
   el stderr de yt-dlp/python en el celu; sin eso no hay diagnostico.
**VELOCIDAD OK (verificado)**: `/transporte` con GTFS = **2,2 s la 1ra vez,
0,05 s despues** (6 lineas + 6 recorridos). `gtfs_ba.lineas_directas` 0,00 s,
`gtfs_ba.recorrido` 0,01 s. Si alguna medicion da 20-80 s es porque se llamo a
`mapas.lineas_directas` / `mapas.recorridos_varias` (version OVERPASS, que el
servidor YA NO usa).

## "LA VELOCIDAD DE MPV" = YO LO FRENE CON PYTHONS (30/11, `eef4131`)
Leandro: *"la velocidad mpv decia"* -> mpv TARDABA EN ARRANCAR. No era el
servidor (ese va a 2,2 s / 0,05 s con GTFS).
**CAUSA (la arme yo)**: el bucle del celu corre cada 2 s y en CADA vuelta
lanzaba **6 procesos python**:
- 3 en `_reportar_posicion` (un `mpv_cmd` = un python POR PROPIEDAD);
- 3 en `get_campo` (t, consulta, comando).
En un celular eso come CPU y el bucle se bloquea esperando cada uno.
**ARREGLO**: `_reportar_posicion` pide las 3 propiedades en **UNA conexion**
(lector en `$HOME/.vera_pos.py`, creado por `_crear_lector_pos`), y
`_leer_campos` saca t/consulta/comando en **UN python** (deja `_C_T`,
`_C_CONSULTA`, `_C_COMANDO`). **6 -> 2 procesos por vuelta**.
**REGLA**: en el celu, cada `python3 -c` es caro. Juntar TODO en una llamada.
**TRAMPA**: no anidar heredocs `<<'PY'` dentro de otro `python3 - <<'PY'`:
rompe el script. El lector se escribe con un archivo aparte.
GUARDADO 30/11 (3ra) — PEDIDOS PENDIENTES DE LEANDRO

## URGENTE: mpv tarda en arrancar ("antes era instantaneo")
Sospecha: el bucle del celu hace cosas antes de reproducir. Revisar el ORDEN:
`reproducir_termux()` llama `resolver_id` (yt-dlp, tarda 5-20 s) ANTES de
levantar mpv. Antes era instantaneo porque el video_id YA venia en la cola
(el server lo resolvia). AHORA `musica3.encolar()` guarda `video_id` vacio en
los pedidos de la voz -> el celu tiene que buscar en YouTube SIEMPRE.
ARREGLO PENSADO: usar el `video_id` de la cola si viene; si no, resolver.

## PEDIDOS NUEVOS
1. "en cuantos minutos estarian llegando los colectivos segun programado"
   -> ya hay GTFS; falta mostrarlo en el MAPA (hoy solo en el texto).
2. En los PASOS: agregar "ir caminando a la parada" y "caminar desde la parada
   al destino" (antes solo el tramo en bondi).
3. DESCARGAR GTFS DE MADRID (subtes y colectivos/EMT) y dejarlo listo.

## REGLAS QUE NO SE PUEDEN OLVIDAR
- Subir `VER=` del script SIEMPRE que se lo toque (si no, el celu no lo baja).
- En el celu cada `python3 -c` es CARO: juntar todo en UNA llamada.
- No anidar heredocs `<<'PY'` dentro de `python3 - <<'PY'`.
- El servidor NO espera a Overpass: GTFS primero (0,05 s).

## 12/12: "me frena" y APK 7 s
El vigilante nativo cortaba a los 6 s aunque hubiera voz -> ahora 20 s y solo sin voz. APK: silencio 4 s -> 7 s (build 48922020101). Detalle: .openhands/memory/2026-12-12.md

## 2026-12-14: estado y pedidos (ver 2026-12-14.md)
Voz sin topes, mic off al hablar, IA con contexto, mapas a pie/transporte, radio IA continua, llamadas solo a pedido con motivo corto.
## 2026-12-15: un clasificador y un agente (regla)
UN clasificador (`_clasificar_todo`, modelo chico local, 1 pedido cacheado) y UN agente (la conversacion de OpenHands). Clasificar NO va al agente ni tiene conversacion propia: eso creaba "Clasificador de Vera" a mansalva y costaba 2-6 s por frase. Oido: 1 pasada de whisper salvo texto raro; parcial sin re-transcribir; cierre por silencio real. Detalle: .openhands/memory/2026-12-15.md
## 2026-12-15 (2): el oido es el de la APK
El oido que importa es el SpeechRecognizer nativo (puente VeraOido), NO Whisper. La APK ahora ACUMULA el turno entre sesiones y entrega una sola vez con 7 s de silencio real (antes Android cerraba a los 1-2 s y cortaba la frase). Parciales a `veraOidoParcial`. APK v2.1 compilada local (firma debug distinta: desinstalar la vieja). Detalle: .openhands/memory/2026-12-15.md
## 2026-12-15 (3): playlist por vibecoding
El cuadro de musica ya no genera UN tema: el prompt define una VIBRA y `radio_playlist.py` arma una playlist (N temas) en segundo plano; con "auto" sigue generando tandas cada 30 s con variaciones locales (sin pedirle nada al agente). Endpoints /generar_playlist, /playlist_estado, /playlist_parar. Detalle: RADIO.md + .openhands/memory/2026-12-15.md
## 2026-12-15 (4): playlist por voz
Intencion nueva `generar`: "generame cumbia lenta con ia" arranca la playlist (n por voz, modo auto con "que siga sola") y contesta en ~2 s. `_generar_por_voz` va antes del agente en pensar/pensar_stream. "poneme X" sigue yendo a la musica de siempre (respaldo estructural). Detalle: RADIO.md
## 2026-12-15 (5): GPS en la APK
El WebView no daba el GPS: faltaban los permisos de ubicacion en el manifest y `onGeolocationPermissionsShowPrompt` (la respuesta por defecto es NO). APK v2.3-gps con permisos + callback + codigo 8; PWA reintenta y reporta al volver de Ajustes; el server marca `pedir` en /ubicacion y la pagina la manda en <=5 s. Build tools en /workspace/.herramientas. Detalle: .openhands/memory/2026-12-15.md
## 2026-12-15 (6): frases cortadas a la mitad
La APK ya no cierra el turno si la frase parece a medias (`pareceIncompleta()`: termina en conector o <=2 palabras -> espera 4 s en vez de 2). Y `_pide_navegar` acepta rutas SIN verbo ("del X hasta Y"), asi una frase a la que el oido le comio el principio igual navega. APK v2.4-oido-frase. Detalle: .openhands/memory/2026-12-15.md
## 2026-12-15 (7): mapa, "Ir" dos veces
El boton "Ir" del mapa recalculaba en cada toque y cambiaba los pasos/viaje elegido. Ahora hay firma (destino+origen+ciudad): mismo pedido -> solo repinta el panel. Detalle: .openhands/memory/2026-12-15.md
## 2026-12-15 (8): desde donde estoy
donde
estoy se geocodificaba como lugar (hay un pueblo asi en Cuba) y el destino podia caer en un homonimo lejano (Portugal). Ahora: donde estoy -> GPS, y si el destino queda a >300 km del GPS sin ciudad nombrada, se busca a <60 km. Detalle: .openhands/memory/2026-12-15.md
## 2026-12-15 (9): velocidad e inventos
Cortesia -> modelo chico local (1,3 s en vez de 8); aviso a los 1,5 s si el agente tarda; auditor salteado en respuestas cortas. Y el bug de fondo de inventa
cosas: la respuesta del agente se leia POR HORA, asi que agarraba la del loop de automejora; ahora hay marca unica por pedido. Detalle: .openhands/memory/2026-12-15.md
## 2026-12-15 (10): cola de Levyra
Levyra no tiene extra de cola: la IA arma la lista (radio_levyra.py), la PWA la manda con VeraOido.cola() y la APK avanza cuando isMusicActive() da false 12 s. Por voz: armame
una
cola
de
X
con
levyra -> temas reales; generame
una
playlist
de
X -> musica sintetizada. APK v2.5. OJO: edge-tts se pierde al reciclar (Vera muda) -> agregado a reiniciar_voz.sh. Detalle: RADIO.md
## 2026-12-15 (11): radio continua Levyra
Al terminar la cola, la APK avisa veraColaFin -> /cola_mas arma 6 temas nuevos de la misma vibra (sin repetir los que sonaron) y se agregan con VeraOido.colaAgregar. Espera 90 s; si no llegan, corta. APK v2.6-radio-levyra.
## 2026-12-15 (12): Levyra radio continua
El tilde de radio continua es Personal
Levyra
radio DENTRO de Levyra (no hay extra para prenderlo). Y un
tema
sin
playlist era porque mandabamos levyra.autoplay=true: Levyra encadenaba su radio, nunca habia silencio y la cola no avanzaba. Ahora autoplay=false, avance a los 4 s de silencio y tope duro de 8 min. APK v2.7.

## CONTEXTO: RADIO DE LEVYRA (estado 17/12, leer esto primero)
- **Regla de Leandro**: UN clasificador y UN agente. El agente (DeepSeek) elige
  los temas; clasificar no pasa por el agente.
- **`radio_levyra.py`**: mantiene una cola de 10 adelantados en
  `/workspace/subwave/cola_levyra.json` (`{"vibe","cola":[{"q","dur"}],"historial"}`).
  `siguiente()` saca el primero (instantaneo); `lote_json()` entrega una tanda de
  10 con `total_seg` y repone en segundo plano.
- **Sin repetir**: `_mismo_tema` (igualdad / uno contenido en otro / difflib
  0.85) + **`_ia_verificar`** (la IA decide si es la misma cancion, aunque sea
  version/cover) + `_artista_reciente` (no repite artista en 15 temas).
  `_es_tema` descarta respuestas tipo "NINGUNO".
- **Como se le pasa a Levyra**: `ACTION_SEND` + `text/plain` (una linea por
  tema) — es lo UNICO que acepta de terceros. Su `PlaybackService` (media3 y
  MediaBrowser) **rechaza clientes externos**: no se puede controlar su cola.
- **Encadenado**: la app cuenta los cambios de tema del now playing
  (`_listaRestantes`); al llegar a 0 manda la tanda siguiente. Respaldo por
  DURACION (`_listaVenceMs = now + total_seg`) y por silencio 30 s.
  OJO: Levyra sigue con SU lista si no se le manda otra (por eso el conteo).
- **Now playing**: `MediaWatcher` (NotificationListenerService + acceso a
  notificaciones) lee la sesion de CUALQUIER app -> `POST /now_playing` ->
  webapp `/ahora` (publica la app cada tick; la PWA si esta despierta).
- **APK**: release firmada (`/workspace/.herramientas/vera-release.keystore`,
  pass en `/workspace/.vera-release.txt`), v4.6. Se instala encima (misma firma).
- **Play Protect** bloquea por origen desconocido: "Mas detalles -> Instalar de
  todos modos" o `adb install`.
