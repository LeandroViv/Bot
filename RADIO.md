# RADIO (SUB/WAVE) — estado y cómo se mantiene

Radio continua con DJ de IA, corriendo en Docker dentro del sandbox, publicada en
**work-1**. Vera (la PWA de voz) sigue en **work-2**. Son cosas separadas.

## Reparto de puertos (IMPORTANTE)
| host | puerto | qué hay |
|---|---|---|
| work-1 | 12000 | **Caddy de SUB/WAVE** (web, player, /api, /stream.mp3) + ruta `/salud` -> agenda |
| work-2 | 12001 | Vera (PWA, /mapa.html, /radio.mp3 puente al stream) |
| interno | 12010 | agenda de Vera (movida desde 12000) |
| interno | 7700 | ya no se usa |

El guardián (`guardia_externa.py`) chequea `work-1/salud` DESDE GitHub: por eso
Caddy tiene `handle /salud* { reverse_proxy host.docker.internal:12010 }`.

## Instalación
- Carpeta: `/workspace/subwave` (fuera del repo de Vera).
- `docker compose -f docker-compose.yml -f docker-compose.navidrome.yml up -d`
  (el override agrega **Navidrome**, monta el **Caddyfile** y
  `host.docker.internal` en caddy).
- Admin: **leandro / 79ee47bf5fdc531f708e927e** (en `/workspace/subwave/.env`).
- Docker NO arranca solo: `sudo -n setsid dockerd > /tmp/dockerd.log 2>&1 &`
  + `sudo chmod 666 /var/run/docker.sock`. El `vigilante.sh` ya lo hace (`_radio()`).
- Al reciclarse el sandbox se van las **imágenes (6 GB)**: `up -d` las baja de nuevo.

## Fuentes de música (plugins, en `state/router/plugins/`)
- **`ccmixter`** — CC, tracks reales, `dataview=files` (sin eso: "Header overflow"
  y 3-14 s por consulta), `Referer` obligatorio para el MP3, cache por tag.
- **`audius`** — artistas independientes, tracks completos, `api.audius.co/v1`.
  Rate-limitea (429) en lookups de metadata; la reproducción no se corta.
- **`navidrome`** (built-in) — carpeta local `/workspace/subwave/state/../musica`
  (admin/admin123). Es la vía para SU música.
- **`mock`** (built-in) — biblioteca demo.

Cambiar de fuente: `POST /api/settings/music-source {mode:"router", merge:false,
sources:[{plugin:"audius", config:{}}]}` (admin) o Admin -> **System -> Music
source** -> "Where is your music?" -> tarjeta -> **Switch to …**.
Antes de cambiar: `POST /api/settings/music-source/rescan`.

## Cambiar de fuente en un toque
`bash /workspace/radio_fuente.sh`            -> muestra cual esta activa
`bash /workspace/radio_fuente.sh audius`     -> artistas independientes
`bash /workspace/radio_fuente.sh ccmixter`   -> Creative Commons
`bash /workspace/radio_fuente.sh navidrome`  -> tu carpeta de musica
`bash /workspace/radio_fuente.sh mock`       -> demo
(El cambio dispara un reconcile; el tema que suena termina y el siguiente ya
sale de la fuente nueva.)

## Musica GENERADA por IA (sintetizada con codigo, gratis)
`radio_ia.py` (en la raiz del proyecto, copia en `/workspace/radio_ia.py`)
sintetiza musica con numpy — sin modelos ni APIs — a partir de un prompt:

    python3 radio_ia.py "cumbia electronica para el mate" -o /workspace/subwave/musica
    python3 radio_ia.py --lista      # presets: lofi, ambient, techno, cumbia, funk

- El prompt elige el PRESET por palabras clave (cumbia/lofi/techno/ambient/funk/
  estudiar/mate/relax...) y una SEMILLA (mismo prompt = mismo tema).
- Genera 2-3 min en **3-4 segundos** (44.1 kHz estereo), convierte a MP3 con
  ffmpeg (si no hay ffmpeg en el PATH usa el de `imageio-ffmpeg`; si tampoco,
  guarda WAV).
- Sale con tags (artist "Vera IA", album "Generado por IA", genre = preset) para
  que Navidrome lo muestre lindo.
- Para que la radio lo pase: `bash /workspace/radio_fuente.sh navidrome` y
  Navidrome escanea la carpeta cada 1 min.
- Es instrumental (sin voz); suena a lofi/ambient/techno/cumbia/funk de sintetizador.

## Voz del DJ
- Motor **piper**. Las voces van en `state/voices/` como `<nombre>.onnx` +
  `.onnx.json`. Instalada: **es_AR-daniela-high**, hardlinkeada a los nombres que
  usan las personas (`bm_george`, `bf_alice`, `bm_daniel`).
- Sin voz instalada el log dice `voice "..." not found in voice dir — using
  built-in default` y suena una voz de relleno.

## Cerebro del DJ (LLM)
- Hoy: **Ollama local** (`qwen2.5:1.5b`) en `http://172.18.0.1:11434`, porque
  NVIDIA da connect timeout desde el contenedor y el llm-proxy de OpenHands
  rechaza la clave (`token_not_found_in_db`).
- Ollama tiene que escuchar en **0.0.0.0** (si arranca en 127.0.0.1 los
  contenedores no lo ven). `arrancar.sh` y `vigilante.sh` YA lo arrancan en
  0.0.0.0:11434 (12/12). Verificar desde el contenedor:
  `docker exec sub-wave-controller node -e 'fetch("http://172.18.0.1:11434/api/version").then(r=>r.text()).then(console.log)'`
- Modelos medidos (12/12): `llama3.2:1b` ~14 s pero contesta una palabra o
  mezcla ingles; `qwen2.5:1.5b` ~24 s y contesta en castellano; `llama3.2:3b`
  ~21 s (mejor prosa) pero con cold start se iba a 25-90 s y el scheduler lo
  descartaba. Hoy: **qwen2.5:1.5b**.
- Idioma: el `locale` de la app solo acepta en-GB/en-US; el castellano se logra
  con `personas[].soul` y `djPrompt` en `state/settings.json` (editado a mano y
  controller reiniciado). El prompt pide "SOLO la frase, sin comillas, sin
  preambulos, sin ingles" (los modelos chicos agregan meta-texto si no).
- La persona activa tiene que tener `djMode: true` (si no, es un selector
  callado y casi no habla). Verificado 12/12: Marlowe con djMode true genera
  `intro`/`link`/`station-id` y suena (`state/voice-playing.json`).

## Comandos útiles
- Estado: `curl -u leandro:PASS http://127.0.0.1:12000/api/state`
- Forzar segmento: `POST /api/dj/segment {"type":"station-id"|"link"|"hourly"}`
- Pedido de oyente: `POST /api/request {"text":"algo de funk"}`
- Logs: `docker logs -f sub-wave-controller`

## TRAMPAS
- `nohup dockerd &` no queda vivo: usar `setsid`.
- Si el puerto 12000 está ocupado, Caddy se crea sin mapeo: liberar y
  `up -d --force-recreate caddy`.
- El agente del DJ necesita un modelo con tool-calls; con modelos chicos cae a
  los fallbacks (pool picker) y los segmentos salen igual.
- Relayar la radio de otro (laut.fm) es REEMISIÓN: no cubierto por su licencia.

## PLAYLIST POR VIBECODING (15/12)

Pedido de Leandro: *"en lugar de elegir tema de música, que pueda elegir por
vibecoding la playlist que se va a auto generar radio"*.

Antes: el cuadro de la página generaba **un** tema (`/generar_tema`) y listo.
Ahora el texto define una **VIBRA** y de ahí sale una **playlist** que se
genera sola, de a un tema por vez, sin colgar el pedido.

### Cómo se usa
En la página de Vera (work-2), cuadro de música:
`describí la playlist (ej: cumbia espacial para el mate)` -> **Generar playlist**
- **temas**: 4 / 8 / 12 / 16
- **que siga generando sola**: cada 30 s agrega otra tanda con la misma vibra
  (botón **Parar** para cortar).

### Cómo funciona (código)
| pieza | qué hace |
|---|---|
| `radio_playlist.py` | el estado y el hilo. `/workspace/subwave/playlist_vibe.json` |
| `radio_vibe.playlist_ia(vibe, n)` | UN pedido al modelo -> N recetas (JSON corto; `normalizar()` completa) |
| `radio_vibe.variar(rec, i)` | variación local: bpm, escala, progresión y grilla |
| `radio_vibe.guardar()` | render + MP3 (192k, tags "Vera IA") en `/workspace/subwave/musica` |
| `radio_vibe.rescan()` / `podar()` | Navidrome ve los temas / se guardan los 16 últimos "IA *" |

- **Sólo la primera tanda** le pregunta al modelo. Las siguientes son
  variaciones locales de esas mismas recetas: misma vibra, **cero** pedidos al
  agente (antes era un pedido por tema: lento y ensuciaba la conversación).
- Endpoints: `POST /generar_playlist {texto,n,auto}`, `GET /playlist_estado`,
  `POST /playlist_parar`.
- La página hace polling cada 2,5 s y muestra `generando… k/n` y el último tema.
- Si el server se reinicia con `auto` prendido, el hilo se retoma solo.

### Medido (15/12)
- `POST /generar_playlist` responde en **0,01 s**.
- 3 temas de "cumbia espacial para el mate": **18 s** (títulos: *mate en orbita*,
  *yerba lunar*, *bombilla de neón*).
- Modo auto: 2 temas, y a los 30 s otra tanda de 2 (5 s).
- La radio ya los tenía en cola (`upcoming: mate en orbita`).
- MP3 de 1,5-3 MB (antes WAV de 10-20 MB: se instaló `imageio-ffmpeg`).

### Pedir la playlist POR VOZ (15/12)
Leandro: *"quiero poder pedir eso por voz"*. Antes "generame cumbia lenta con
ia" caía en el AGENTE, que contestaba *"abrí la PWA y escribí..."*. Ahora lo
arranca.

- Intención nueva **`generar`** en el clasificador (ejemplos: *"generame cumbia
  lenta con ia"*, *"hacete una playlist de lofi para programar"*). Está en
  `_NO_AGENTE`: no va al agente.
- `_generar_por_voz()` corre ANTES del agente en `pensar_stream()` y en
  `pensar()`; `_vibe_de_pedido()` saca la vibra y `radio_playlist.arrancar()`
  larga la tanda. Contesta en ~2 s: *"Dale: te armo 4 temas de cumbia lenta con
  IA. Van entrando a la radio a medida que se generan."*
- Entiende el número (*"generame 12 temas de jazz suave"* -> 12) y el modo
  continuo (*"que siga sola"* / *"infinita"*).
- `poneme cumbia` NO se confunde: si el verbo es de poner/reproducir, va a la
  música de siempre (Levyra). Respaldo estructural: `poneme/poner/reproducí/que
  suene` -> `musica`; `pausa/silencio` -> `silencio` (sin esto, "poneme cumbia"
  se iba 73 s al agente cuando el modelo chico no contestaba).
- La página se entera igual si la pediste por voz: mira `/playlist_estado` cada
  15 s y muestra el progreso.
- `podar()` ahora guarda 30 temas (antes 16) para no borrar uno que esté al aire.

## COLA DE LEVYRA (15/12)
Pedido: *"si ponemos el levyra que es opensource que arme la playlist radio con
cola armada con la ia vibecoding"*.

### Lo que Levyra acepta (revisado en el dex del APK)
`MEDIA_PLAY_FROM_SEARCH` + `SearchManager.QUERY`, y los extras:
`levyra.autoplay`, `levyra.open_release_id/_title/_artist/_artwork/_year`.
**NO hay extra de COLA.** Por eso la cola la maneja la APK.

### Como funciona
1. **La IA arma la lista** (`radio_levyra.py`): un pedido al agente ->
   `[{"q":"artista - tema"}, ...]` (temas reales, variados, misma vibra).
   Se guarda en `/workspace/subwave/cola_levyra.json`.
2. **Endpoints**: `POST /generar_cola {texto,n}`, `GET /cola_levyra`.
3. **La PWA** mira `/cola_levyra` cada 5 s; si cambio, se la manda a la APK con
   `VeraOido.cola(JSON.stringify(lista))`.
4. **La APK** (v2.5-cola-levyra) guarda la lista, lanza el primero con
   `MEDIA_PLAY_FROM_SEARCH` + `levyra.autoplay` y, cuando
   `AudioManager.isMusicActive()` da false durante **12 s**, lanza el siguiente.
   `VeraOido.colaParar()` corta la cola.
5. **Por voz**: "armame una cola de rock nacional con levyra" -> intencion
   `generar` + la palabra levyra/cola/youtube -> cola de Levyra (temas reales).
   "generame una playlist de cumbia lenta" -> musica sintetizada (SUB/WAVE).

### Medido
- `POST /generar_cola` responde al toque; la cola esta lista en ~3 s.
- "cumbia lenta" -> Los Palmeras, Los Tekis, Néstor en Bloque, La Nueva Luna...
- "rock nacional" -> Soda Stereo, Charly García, Spinetta Jade, Los Redondos.
- Por voz: 3,2 s la confirmacion; la cola arranca sola en el celu.

### OJO (se perdio al reciclar el sandbox)
`edge-tts` NO estaba instalado -> `/salud` daba `"voz": false` (Vera muda). Se
instalo y se agrego al `reiniciar_voz.sh` para que no vuelva a pasar.

### RADIO CONTINUA CON LEVYRA (15/12)
Leandro: *"el punto es que siga encontrando temas con ese prompt cuando completa
esos temas y habilitarle radio"*.

- Cuando la cola se termina, la APK llama `window.veraColaFin()`; la PWA pide
  `POST /cola_mas` y `radio_levyra.mas()` arma **6 temas nuevos de la MISMA
  vibra** (un pedido al agente), salteando los que ya sonaron (`historial`, se
  guardan los ultimos 80).
- La PWA los manda con `VeraOido.colaAgregar(...)` (no reinicia lo que suena) y
  la APK sigue: espera hasta **90 s**; si no llegan, corta la radio.
- `modo` en `cola_levyra.json`: `nueva` (reemplaza y arranca) o `mas` (agrega).
- Levyra ya va con `levyra.autoplay=true` (su modo radio). No hay extra
  `levyra.radio`: se reviso el dex y no existe.
- Medido: cola inicial 4 temas -> `/cola_mas` -> 3 nuevos SIN repetir
  (Los Tekis, Grupo Sombras, Los Charros).
APK v2.6-radio-levyra (versionCode 8).

## 15/12 (12): Levyra "radio continua" y "un tema sin playlist"
Leandro: *"hay un tilde que es habilitar radio continua"* + *"me pone un tema
sin playlist"*.

### Lo que hay en Levyra (revisado en resources.arsc del APK)
- Cadenas: **"Personal Levyra radio"** y **"Continuous personal mix"** -> ese es
  el "tilde de radio continua": una opcion DENTRO de Levyra (sus preferencias).
- NO hay extra de intent para prenderla (`levyra.radio` no existe). Vera no
  puede escribir las preferencias de otra app sin root.
- Lo unico que acepta es `levyra.autoplay` por intent.

### La causa de "un tema sin playlist"
Mandabamos `levyra.autoplay=true` en cada tema de la cola: Levyra encadenaba SU
radio y **nunca se callaba**, asi que `isMusicActive()` seguia true y nuestra
cola no avanzaba (sonaba el primer tema y nada mas).

ARREGLO (APK v2.7):
- Los temas de la COLA se lanzan con `levyra.autoplay=false`: termina el tema,
  hay silencio, y pasamos al siguiente.
- Silencio para avanzar: **4 s** (antes 12).
- **Tope duro de 8 min** por tema: si Levyra no se calla igual (porque el tilde
  de radio continua esta prendido DENTRO de Levyra), pasamos al siguiente.
- Si el tilde de Levyra esta encendido, conviene apagarlo: si no, compite con
  nuestra cola.
