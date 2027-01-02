# SESIÓN 2027-01-01/02 — resumen para no perder contexto

Todo lo de abajo se hizo en el sandbox vivo `35CpDXuFywkAhCicgP9sSs`
(host `cggskukbpfpfmajs`), proyecto `/workspace/project/46f8fa06c9da45968718351458471c11`.

## APK de Vera (Android)
- **Vera 2** = `com.vera.app.v2`, label "Vera 2". Se instala **al lado** de la vieja
  (que está firmada con otra clave y no deja actualizar encima). Se sirve en `/vera-v2.apk`.
- Versión publicada al cierre: **7.0-rt (51)**. sha256 del archivo en `apk/vera-v2.apk.sha256`.
- Firma: clave de release `CN=Vera` (`/workspace/.vera-release.txt` → VERA_*).
  Build: ver "Toolchain" más abajo.
- Funciones agregadas en la APK:
  1. `ServicioCola` (servicio en primer plano): sondea `/pendiente` (música) y
     `/llamada_pendiente` (llamadas), se re-cita solo cada 60 s con una alarma
     (`setExactAndAllowWhileIdle`) y con `onTaskRemoved`.
  2. Llamada entrante: notificación de **pantalla completa** (categoría CALL,
     `USE_FULL_SCREEN_INTENT`) que abre la app aunque esté cerrada; se borra sola a los 4 s.
  3. `ServicioAcciones` (**AccessibilityService**): control del teléfono SIN Termux.
  4. Permisos que pide: "aparecer encima" (`SYSTEM_ALERT_WINDOW`), notificaciones,
     batería sin restricciones.
- **NO se puede** abrir la app después de *Forzar detención* (regla de Android).
- Telegram **rechaza** botones con `url` que no sea http(s) (`vera://` → 400).

## Control del celular por voz (sin Termux) — el corazón de lo nuevo
- Server (`voz/servidor.py`): cola `_CELU` + endpoints
  `GET /celu?cmd=<orden>` (encola), `GET /celu` (el celu levanta), `GET /celu_resultado`.
- APK: `ServicioCola` lee `/celu` cada 5 s y ejecuta con `ServicioAcciones`:
  `pantalla`, `tap X Y`, `tocar <texto>`, `texto <...>`, `deslizar x1,y1 x2,y2`,
  `volver`, `home`, `abrir <paquete>`.
- Server rutea los pedidos **antes** que la música y el agente (`_celu_pedido`):
  "abrí <app>" (mapa `_APPS` de nombres a paquetes), "¿qué dice la pantalla?",
  "tocá <texto>", "escribí <texto>", "volvé", "home", "activá/apagá <cosa>".
- **Cadenas**: "abrí Ajustes y decime qué dice" → parte en pasos por " y ", ",", "luego".
- **Confirmación**: tocar algo de `_RIESGO` (enviar/mandar/pagar/transferir/borrar/
  eliminar/comprar/confirmar/publicar/aceptar) NO se ejecuta: pregunta "¿Toco X?" y
  espera sí/no (estado `_CONFIRMA`, vence a los 120 s).
- `_celu_tocar` prueba sinónimos (modo avión → conexiones/red e internet) y baja la
  pantalla; si no lo encuentra, entra a un contenedor y reintenta.
- Probado en vivo: leyó la pantalla del celu, abrió Ajustes, volvió, y pidió
  confirmación al tocar "enviar".

## Radio (Subwave ya instalado) y música generada
- `docker compose` en `/workspace/subwave` (caddy/web/controller/broadcast/analyzer/
  navidrome/router/docker-proxy). Caddy escucha en **:12000** (por eso la agenda usa 12010).
- API que usa el server: `GET /api/now-playing`, `POST /api/request {"text":...}`
  (pedido en lenguaje natural), `POST /api/dj/skip` (con auth admin del `.env`).
  Puente propio: `/radio_sonando`, `/radio_pedir?text=`, `/radio_skip`.
- **Decisión de Leandro**: NO cambiar la cola; se queda la nuestra (Levyra/cola propia).
- Generación (`radio_vibe.py`):
  - **Variedad interna**: secciones intro/A/B/A/outro, en B la armonía sube 2 grados,
    bajo con síncopa, batería por partes + fill, melodía frasea. Medido: energía por
    cuarto 0.176/0.234/0.244/0.197 (antes plana).
  - **El pedido manda**: el texto crudo viaja server → `radio_playlist.arrancar(pedido=)`
    → `playlist_ia(vibe, n, pedido=)` y el prompt traduce ("más movido" → bpm alto;
    "con guitarra" → ondas/patrones). Probado: "algo mas movido, blues con guitarra"
    → bpm 132, escala de blues, 12 compases.
  - **Dirección persistente**: `radio_vibe_loop.py` lee `playlist_vibe.json` (pedido
    vigente) y lo aplica a CADA tema nuevo.
- Llamadas: `pedidos_ventana.py` ("en estos dos días llámame con X" = ventana sin hora,
  puede re-llamar con anti-spam 2 h y tope 4). "llamame" = ahora. Horario 9-22 solo
  para las espontáneas.

## Reglas / harness
- `PERSONALIDAD` quedó mínima (quién es y cómo habla). Se sacaron los bloques
  PROHIBIDO/opinión/capacidades, el reintento forzado de opinión y las reglas de
  saludo/voseo del encargo.
- Clasificador: cortesía y frases cortas sin pedido → charla SIN modelo; "generar"
  exige palabra de música; "silencio" sin pedido de silencio → charla.
- `/pensando` (frase de relleno) limitada a una cada 20 s; se sacó el "dale, ya te digo"
  hablado del stream.
- **El respaldo del harness viejo NO se borra**: `_versiones_respaldo/harness-20261227/`.

## Herramientas nuevas en el sandbox
- `craft-anything-cli` 0.8.0 (Craft Anything): AppImage extraído en
  `/workspace/.herramientas/squashfs-root/`, symlink en `/usr/local/bin/craft-anything-cli`.
  Rutina del agente: `--deep android-package-show --path <apk>` antes de publicar,
  `js-app-map --input-path <carpeta>`, `triage <ruta>`.
- `Freefall` (computer use) descargado y verificado en `/workspace/.herramientas/freefall-root/`
  pero **no corre**: sin DISPLAY, sin Xvfb y le falta `libpipewire-0.3`.

## Toolchain Android (solo en este sandbox)
```
/workspace/.herramientas/jdk | andsdk | gradle-8.7 | gradle-home
/workspace/.vera-release.txt   (VERA_KEYSTORE/STOREPASS/KEYALIAS/KEYPASS)
cd apk && gradle assembleRelease --no-daemon   (~25 s) → app/build/outputs/apk/release/
```
Publicar: `cp app-release.apk vera-v2.apk` + `sha256sum > apk/vera-v2.apk.sha256` +
`echo "X.Y-rt (NN) com.vera.app.v2 Vera 2" > apk/version.txt`.

## Operación del sandbox (se pausa/recicla)
- Si la API del sandbox da **502**: `GET /api/v1/sandboxes/search` → si está PAUSED,
  `POST /api/v1/sandboxes/{id}/resume`; después `sudo -n dockerd &` y
  `cd /workspace/subwave && sudo -n docker compose up -d`, y `bash arrancar.sh`.
- OOM (exit 137) mató el server de voz varias veces: se levanta con
  `setsid nohup bash supervisor_voz.sh` (carga `/workspace/.env.voz`).
- El server de voz tarda ~20-30 s en levantar (Whisper + Piper).
