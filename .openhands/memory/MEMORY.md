# MEMORY — bot de voz "Vera" (proyecto de Leandro)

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
