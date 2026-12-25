
# RiPlay + Music Assistant

La idea es **RiPlay como fuente**: RiPlay tiene la musica y su servidor de
streaming la entrega; Music Assistant la reproduce y la manda a los parlantes.

```
┌──────────────┐   /api/v1 (Bearer)   ┌──────────────────┐
│ Music        │ ───────────────────► │ RiPlay           │
│ Assistant    │ ◄─────────────────── │  (relay :8765)   │
└──────┬───────┘   streamUrl          └──────────────────┘
       │  HTTP GET (audio, Range)
       ▼
 /relay/<token>/s/<id>  <- el audio sale DE RIPLAY
```

## Que descargar (y cual va donde)

| Archivo | Donde va | Trae el bridge? |
|---|---|---|
| `/riplay-foss.apk` | **celu** (Android) | si, pero **solo desde v0.8.8-rc.2** |
| `/riplay-desktop.AppImage` | **compu** (Linux) | si |

Se bajan del server de Vera:

```
https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/riplay-foss.apk
https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/riplay-desktop.AppImage
```

La **0.8.7 no trae el bridge** (entro el 24/11). La version "full" de Android
tampoco: tiene que ser la **foss**.

## Prender el bridge

**En Android**: RiPlay -> Ajustes -> servidor de streaming ON + **Music
Assistant library bridge** ON. Ahi estan IP, puerto (`8765`) y token.

**En Linux**: se puede sin tocar la UI, en `~/.riplay/relay.properties`:

```properties
relay.enabled=true
ma.enabled=true
token=el-que-quieras
```

Despues:

```sh
chmod +x riplay-desktop.AppImage && ./riplay-desktop.AppImage
# o sin entorno grafico:
sudo apt-get install xvfb && Xvfb :99 -screen 0 1280x800x24 &
DISPLAY=:99 ./riplay-desktop.AppImage --appimage-extract-and-run
```

Los errores de `dbus` en el log son ruido: arranca igual.

## Agregar el provider en Music Assistant

Marketplace -> Music sources -> **RiPlay** -> Add: host, puerto `8765`, token.

## Que temas se pueden transmitir

El bridge expone como `servable=true` los temas que RiPlay **tiene**:
- Music Vault (descargados dentro de RiPlay),
- on device (`local:<ruta>`),
- URLs http directas (WebDAV).

Los que son **solo de YouTube** van con `servable=false`: YouTube exige que el
audio quede dentro de su WebView. Para esos, `ytmusic` **no sirve sin Premium**
(ver abajo); la vuelta es descargarlos primero.

## YouTube sin Premium: descargar

`ytmusic` exige cuenta paga: `handle_async_init` hace
`raise LoginFailed` si `_user_has_ytm_premium()` da False, y eso pide el
formato 141 (AAC 256k), que solo devuelve Premium. La doc dice "Free accounts
are NOT supported". No hay flag.

En el celu:

```sh
REPRODUCTOR=descarga bash termux_musica2.sh
```

Baja a `/sdcard/Music`, lo indexa en MediaStore y **no abre reproductor** (no
pelea el audio focus). RiPlay lo ve como `local:<id>` y **eso si es
`servable=true`**. Desde ahi lo reproduce Music Assistant.

## Verificado de punta a punta (con RiPlay real, no simulado)

Levante el AppImage de RiPlay en el sandbox y medi cada eslabon:

1. `/api/v1/ping` -> `{"ok":true,"app":"RiPlay","bridgeVersion":"0.1.0"}`
2. `/api/v1/health` -> `trackCount: 1` (sin token: **401**)
3. `/api/v1/library/tracks` -> el tema con **`"servable": true`**
4. `/api/v1/tracks/<id>` -> `streamUrl` `/relay/<token>/s/<sha20>`, `relay`
5. Ese stream: **HTTP 200**, 481577 B, `audio/mpeg`; con
   `Range: bytes=100000-200000` -> **206 + Content-Range**; ffprobe:
   `mp3, 20.000000 s, 192630 bps`
6. MA sincronizo el tema como `riplay--...://track/local_song_1`
7. Al reproducir, el log de **RiPlay** muestra
   `GET /s/010ba58b... da 172.18.0.2 -> 206 range=bytes=0-4095 mime=audio/mpeg`
   y el de **MA** `Start Streaming queue track: riplay--...` con loudness
   **-22.0 LUFS**. O sea: **Music Assistant bajo el audio DEL RIPLAY.**

## Trampas que ya me costaron tiempo

- `servableTrackCount` del `/health` viene **siempre en 0** (el propio codigo
  dice "conteggio pesante"). No significa que los temas no sean servibles;
  mira `servable` en cada track.
- En la base de RiPlay (`~/.local/share/RiPlay/data.db`), `musicVaultState` es
  TEXT con el **nombre** del enum (`'NONE'`). Con `0` explota:
  `No enum constant MusicVaultState.0`.
- El Chromium del sandbox **no decodifica audio**: el player del navegador
  queda en `playing` con el tiempo congelado. Verificar siempre con ffmpeg.
- El `riplay` 0.2.0 del catalogo no trae `setup_flow.py`: sin el, el boton Add
  falla con `Configuration is invalid: bridge_host is required`. Por eso va en
  `./provider` con el archivo escrito (modo dev).

## Micrófono: que no pida permiso en cada turno

El permiso de micrófono en Android/Chrome es **por origen** (dominio). Si el
sandbox cambia de URL (`work-2-<otro>.prod-runtime...`), Chrome lo considera
otro sitio y vuelve a preguntar.

- La PWA ahora pide el micro **una sola vez** (`getUserMedia` en el primer
  toque), lo guarda en `localStorage` (`veraMicOk`) y **reusa** el mismo
  `SpeechRecognition` (antes creaba uno por turno).
- En el navegador interno de Telegram el permiso no se conserva bien: el botón
  de la llamada ahora tiene **"Abrir en Chrome (micro fijo)"**. También sirve
  la APK (`com.vera.app`), que usa el micro nativo (`VeraOido`) y no pregunta.
- Para que el permiso quede fijo de verdad, usá **siempre el mismo dominio**
  (por ejemplo un túnel/DDNS apuntando al sandbox), no la URL que rota.

## Levyra y audio focus (pausar/reanudar mientras Vera habla)

El problema: Android hace *ducking* de Levyra cuando Vera habla y a veces no le
devuelve el volumen. Solucion: **pausar Levyra antes de que hable y reanudarla
despues**, mirando `/audio_estado` del servidor.

En el celu:

```bash
bash termux_musica2.sh --levyra     # guarda PLAYER=levyra en ~/.vera_player
bash termux_musica2.sh --focus      # focus auto (default para levyra)
bash termux_musica2.sh --sin-focus  # apagarlo
bash termux_musica2.sh --pause      # pausar Levyra a mano
bash termux_musica2.sh --play       # reanudar (y salir del modo llamada)
```

- `focus_auto()` corre en el bucle: si `/audio_estado` dice `hablando:true`,
  manda `cmd media_session dispatch pause` (fallback `input keyevent 127`);
  cuando termina, `... dispatch play` (fallback 126).
- `atender_ring` pausa Levyra al recibir una llamada y **no** la reanuda sola
  hasta que mandes `--play` (para que no suene durante la charla).
- Kreate no se usa: si quedo `PLAYER=kreate` viejo, el script avisa y pasa a
  Levyra. `--kreate` solo muestra el mensaje.
