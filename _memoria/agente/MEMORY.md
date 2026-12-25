# MEMORY — workspace /workspace/project

## Dónde está el código de verdad (importante)
- `/workspace/project` es un **git vacío**. El bot de voz "Vera" de Leandro NO vive acá: corre en otro sandbox.
- Sandbox real: `https://cggskukbpfpfmajs.prod-runtime.all-hands.dev`, key `X-Session-API-Key` en `/workspace/rbash.sh` (env `V`/`K`). Se maneja con `POST /api/bash/execute_bash_command`.
- Proyecto: `/workspace/project/46f8fa06c9da45968718351458471c11/` (`voz/`, `agenda/`, `tgbot/`, `radio_levyra.py`, `apk/`). Symlinks en `/workspace` (`voz -> .../voz`, `agenda`, `arrancar.sh`).
- Server de voz: puerto **12001**, `GET /salud` para ver si está vivo. Reinicio: matar el PID dueño del socket de :12001 (`/proc/net/tcp`, estado `0A`) y `supervisor_voz.sh` (PID file `/tmp/supervisor_voz.pid`) lo levanta en ~6 s. Log: `/tmp/voz.log`.
- Estado de la cola de música: `/workspace/subwave/cola_levyra.json` (respaldar antes de cualquier prueba).

## Radio / encolado (23/12)
- **Diseño**: cola única en el server, UN tema "en vuelo" por vez (patrón SQS visibility-timeout + ack, tipo MPD `next`). Estado `en_curso = {q,id,dur,desde,hasta}`.
- API: `GET /pendiente` (entrega solo si no hay nada en vuelo; si no, `{"sonando":true,"faltan":N}`), `POST /cola_siguiente` (el cliente avisa que terminó → entrega el siguiente; ignora pedidos con <5 s de antigüedad), `GET /pendiente?suena=0` (salteo explícito), `POST /saltear`, `POST /now_playing` (ack: mismo tema renueva; tema de la tanda lo pone en vuelo; título viejo/ajeno no toca nada).
- El bug histórico era entregar un tema en CADA pedido → la app apilaba en la playlist de Levyra ("LEVYRA COLA silencio: agrego y suena" cada 2 s).
- La app del celu NO puede leer notificaciones → `/now_playing` no es confiable; lo que sí sabe nativo es `AudioManager.isMusicActive()`.
- La APK (WebView, carga la página del server) tiene cola propia y pide `/cola_siguiente` al terminar; la página PWA también. Los dos conviven gracias al vuelo único.
- **Tandas encadenadas**: `_tanda()` deja `enviada` + `enviada_idx`; cuando quedan ≤2 temas se hace `_bump_ts()` (la página agrega la tanda siguiente cada 5 s) o se estima por reloj con `_idx_por_tiempo()` (porque `/now_playing` no es confiable). `lote_json()` sin temas nuevos repite la tanda.
- `COLA_GRACIA` (default 3 s) = margen del vuelo. `_guardar()` usa tmp único por hilo (dos guardados simultáneos rompían con FileNotFoundError).

## Reglas del proyecto (de los AGENTS.md)
- UN clasificador y UN agente; nunca conversación dedicada al clasificador. Nunca borrar sandboxes. No subir secretos (`.env*`, `token*.txt`, `agente.key`).
- Preferencias de Leandro: rioplatense, directo. Odia las promesas sin probar: **probar antes de contestar**. Cuando pide "copiá el manejo de X de alguna app", quiere un patrón probado, no un invento propio.
- Errores recurrentes ya resueltos: CORS entre :12000 y :12001 (`Access-Control-Allow-Origin` en `agenda/servidor.py`); `BrokenPipeError`/`ConnectionResetError` en `voz/servidor.py` (try/except + `close_connection`); los logs de llama.cpp (`slot select`, `n_gen ... t/s`) NO son errores.

## Radio de Vera: el camino REAL (25/12)
- **Levyra parcheado** se compila en CI (`levyra.yml` → release `levyra-vera`) aplicando
  `levyra_focus/parchear_levyra.py` al clon de `LUC4N3X/Levyra-deepsound` (35 parches).
  Paquete resultante: **`com.luc4n3x.levyra.debug`**.
- **OJO: puede haber DOS Levyra instaladas** (release `com.luc4n3x.levyra` + `.debug`). La APK de Vera
  debe usar SOLO la `.debug` (helper `_pkgsLevyra()`), si no abre la de fábrica y pide confirmar.
- **Camino que funciona**: voz → la página pide `/playlist_link` (M3U) → puente
  `VeraOido.playlist` → `_enviarPlaylist` (archivo `Vera.m3u` por `content://`) → importador de Levyra
  → parche aprieta "Importar" solo → playlist **"Vera"** (los parches hacen que las importaciones
  SUMEN temas a la misma lista, no la reemplacen).
- APK de Vera: CI `vera-apk.yml` → release `vera-apk`; el server sirve `/vera.apk` y
  `/levyra-vera.apk` desde `apk/` (rutas `/vera.apk` y `/levyra-vera.apk`, no `/apk/...`).
- Tests: `bash tests/correr.sh` (encolado en proceso + contrato HTTP).
- El sandbox se pausa/recicla: se reanuda con `POST /api/v1/sandboxes/{id}/resume` y `bash arrancar.sh`;
  `/tmp` se borra (recrear los scripts auxiliares).
