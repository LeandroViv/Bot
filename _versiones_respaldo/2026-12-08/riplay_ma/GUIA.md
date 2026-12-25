# Server de musica + bridge de RiPlay

Dos formas de usarlo, segun donde quieras que suene.

## A) En tu compu (recomendado)

`bash instalar.sh` levanta Music Assistant en <http://localhost:8095>, con:

- el provider de RiPlay (con el `setup_flow.py` que le falta al 0.2.0),
- **`potoken`**: el generador de tokens de YouTube en `:4416`,
- **`./musica`** montada como `/media`: la biblioteca del server.

El celu y la compu tienen que estar en la misma red. Ahi el bridge de RiPlay
funciona de verdad: MA le pide el audio al celu y lo manda al parlante que
elijas.

## B) En el sandbox (para probar desde cualquier lado)

```sh
sudo docker compose up -d
/tmp/cloudflared tunnel --url http://127.0.0.1:8095
```

Te da una URL `https://<algo>.trycloudflare.com`. Sirve para abrir la UI desde
el celu. **Ojo**: en el sandbox MA NO puede hablar con el bridge del celu (el
celu esta detras de tu red, el sandbox en un datacenter). Ahi solo suena lo que
este en `./musica`.

## Como suena, en concreto

### Lo que ya tenes en el celu (Music Vault / On device)

1. RiPlay -> Ajustes -> servidor de streaming ON + **Music Assistant library
   bridge** ON. Anotá IP, puerto (`8765`) y token.
2. MA -> Marketplace -> Music sources -> **RiPlay** -> Add -> cargá los tres.
3. Play. MA pide `/api/v1/tracks/<id>`, el bridge devuelve
   `/relay/<token>/s/<id>` y MA baja el audio del celu con Range (seek).

### Temas de YouTube sin Premium

`ytmusic` **no se puede**: `handle_async_init` exige Premium (`_user_has_ytm_premium`
pide el formato 141, AAC 256k, que sólo devuelve una cuenta paga). La doc dice
"Free accounts are NOT supported" y no hay flag para saltearlo.

La vuelta es **descargar en el celu** y que el server lo tenga:

```sh
# en Termux, modo que NO abre reproductor (no pelea el audio focus)
REPRODUCTOR=descarga bash termux_musica2.sh
```

Eso baja el tema a `/sdcard/Music` y lo indexa en MediaStore. RiPlay lo ve como
`local:<id>` y **eso sí es `servable=true`** para el bridge. A partir de ahí lo
reproduce Music Assistant, y podés sumarlo a una playlist o mandarlo a varios
parlantes.

## Verificado

- `/ping` y `/health` del bridge, con el contrato camelCase exacto.
- Librería importada (artista, album, temas, playlist).
- **Audio real en el server**: el log muestra
  `Start Streaming queue track` -> `Detected input stream info: codec=s16le 44100`
  -> `End of media stream`, y el archivo medido con ffmpeg da
  `rms=1986 peak=2813 ceros=0.25%` (no es silencio).
- `potoken` responde en `:4416`.

## Trampas que ya me costaron tiempo

- El Chromium del sandbox **no decodifica audio**: el player queda en `playing`
  con `elapsed_time` congelado. Verificar siempre con ffmpeg.
- Los únicos puertos expuestos del sandbox son 12000 y 12001 (Vera y agenda).
  Para MA hace falta el túnel; la URL cambia en cada arranque.
- Poner `onboard_done` a mano en `settings.json` no sirve: es el comando oculto
  `config/onboard_complete`.
- El `riplay` 0.2.0 del catálogo no trae `setup_flow.py`: sin eso el botón Add
  falla con `Configuration is invalid: bridge_host is required`.
