# Contexto OpenHands — Vera (actualizado 2026-12-31)

Este archivo lo mantiene el agente de OpenHands para conservar el contexto aunque
la sandbox se recicle. Se versiona en GitHub (rama `cola-por-turno` y backup en
`vera-backup`).

## Arquitectura de puertos (IMPORTANTE)
- **work-2 :12001 = VOZ** (`voz/servidor.py`) → sirve la PWA (`index.html`), el mapa
  (`mapa.html`), `/llamar` (puente), `/saludo`, `/texto_stream`, `/ping`, etc.
- **work-1 :12000 = CADDY (docker subwave)** → proxy a la **agenda** que corre en
  **:12010** (`agenda/servidor.py`, `PUERTO=12010`). NO confundir: la agenda NO
  escucha en 12000; 12000 es el caddy.
- RID actual: `cggskukbpfpfmajs`. Sandbox id `35CpDXuFywkAhCicgP9sSs`.

## Recuperación en frío (cuando el sandbox se recicla: no hay procesos NI dockerd)
1. `( sudo -n setsid dockerd >/tmp/dockerd.log 2>&1 </dev/null & )`; esperar
   `/var/run/docker.sock`; `sudo -n chmod 666 /var/run/docker.sock`.
2. `cd /workspace/subwave && docker compose -f docker-compose.yml -f docker-compose.navidrome.yml up -d`
   (levanta caddy :12000).
3. `cd /workspace && setsid bash arrancar.sh` (voz/bot/decidir/radio; agenda).
4. Si la agenda no subió: `cd /workspace/agenda && setsid env PUERTO=12010 python3 servidor.py`.
- Watchdogs que corren cuando el sandbox está caliente: `latido.sh` (corre
  `vigilante.sh` cada 300 s → levanta dockerd+compose+servicios), `supervisor_voz.sh`,
  `respaldo.sh`. No hay cron interno (`crontab` no existe) → el keepalive de verdad
  es EXTERNO: cron-job.org → `work-2/ping`.

## Fixes de la sesión 2026-12-31 (todos testeados y pusheados)
- **Transporte (🚏)**: líneas por parada (GTFS `stop_routes`) + `lineas_cerca`; no
  queda en "Buscando"; y **traza recorrido** origen→destino con `gtfs.trazar`
  (recortado al tramo).
- **Mapa Desde/Hasta**: el deep-link sin `oNombre` ya no pone el destino en "Desde"
  (resuelve el origen por `/inversa`). Server agrega `oNombre/dNombre`.
- **Selector de ciudad**: agregado **Edimburgo** (centro 55.9533,-3.1883).
- **Minimizar panel**: no se escala al minimizar (el ▲ no se va de pantalla) y tocar
  la barra restaura.
- **Autocompletar UK**: `mapas.buscar_direcciones` busca por país en UK
  (`countrycodes=gb`, por relevancia) en vez de recuadro de ~90 km. AR/ES igual.
- **Veto de "poneme el mapa"**: el 🎤, el panel (`?q=`) y el aviso del PWA
  (`_abrir_mapa` → `q=""`) no toman una orden como destino.
- **Keepalive**: mientras corre el agente se manda `AVISO_PENSAR` cada ~8 s para que
  el proxy no corte la respuesta ("ya te digo y no dice nada").
- **Hora del celular**: la PWA manda `tz/hora/fecha`; `_verificar_hora`/`_contexto`/
  agente la usan. Respaldo `_tz_lugar()` (gb→Europe/London).
- **Voseo/tildes en TTS**: `_acento_voseo()` repone tilde (andas→andás, veni→vení…).
- **Saludo**: lo contesta el AGENTE con encargo "directo, sin analizar"; `_saludo_natural`
  convierte "Buenas tardes, ¿puedo hacerle algo?" → "Buenas tardes, ¿cómo andás?".
- **Audio encimado**: el TTS cliente (`_decirPiperEntera`) se agenda en `_vozFin`
  (no `src.start(0)`) → no se encima con el wav.
- **Playlist que "salta de tema"**: lo causaba `armar` (reposición) seteando
  `"arranque"` → la app re-iniciaba la lista. Ahora `armar` NO setea `arranque`
  (sólo `fijar_vibe` = pedido explícito). NO dejar `arranque.hay` persistente.
- **/llamar (puente de llamada)**: "Vera te está llamando" SOLO si la inicia Vera
  (saliente/destino). Al llamar VOS, oculta el botón y **auto-abre la APK**
  (webview: openLink→Chrome→intent; Chrome: intent directo). SIN fallback a webapp
  (la web pide micro por turno). El botón queda oculto.

## Reglas de Leandro
- **Pushear automático** a `LeandroViv/Bot` rama `cola-por-turno`, sin preguntar.
  Backup completo a `vera-backup` con `guardar_github.sh`.
- **Música/playlist**: no tocar salvo pedido puntual (romper el flujo que anda = mal).
- Tono rioplatense (voseo), no llamarlo antes de las 18:00, avisarle proactivamente.

## Pendientes / ojo
- `GH_TOKEN` en `/workspace/.env.voz` está VENCIDO → el respaldo automático falla;
  el backup manual se corre con el `GITHUB_TOKEN` actual. **Rotar** el `ghp_…` que se
  filtró en un log.
- El sandbox se suspende por inactividad y se lleva procesos+dockerd → mantener el
  cron-job.org externo apuntando a `work-2/ping`.
