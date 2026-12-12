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
- Hoy: **Ollama local** (`llama3.2:1b`) en `http://172.18.0.1:11434`, porque
  NVIDIA da connect timeout desde el contenedor y el llm-proxy de OpenHands
  rechaza la clave (`token_not_found_in_db`).
- Ollama tiene que escuchar en **0.0.0.0** (si arranca en 127.0.0.1 los
  contenedores no lo ven). El `vigilante.sh` lo arranca en 127.0.0.1: corregir.
- Con `llama3.2:3b` tardaba 25-90 s por segmento y el scheduler los descartaba;
  con **1b** ~7 s (el primero ~160 s por cold start).
- Idioma: el `locale` de la app solo acepta en-GB/en-US; el castellano se logra
  con `personas[].soul` y `djPrompt` en `state/settings.json` (editado a mano y
  controller reiniciado).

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
