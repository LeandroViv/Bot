# MUSICA — como funciona TODO (2026-11-13)

## LA IDEA
Le pedís música a Vera (por voz, Telegram o el chat de la agenda) y **suena en el
celu**. Legal: usa las URLs públicas de búsqueda/stream (uso personal).

## COMO FUNCIONA (3 piezas)

1. **Vera detecta el pedido** y **encola** el comando.
   - Módulo: `tgbot/musica.py` (`pedido`, `encolar`, `pendientes`, `marcar_hecho`).
   - Cola: `tgbot/memoria/musica_cola.jsonl`.
   - Endpoint: `GET /musica` (lista pendientes) y `GET /musica?hecho=<url>`.

2. **El celu (Termux) lee la cola** y reproduce.
   - `GET /musica` cada 5s → ejecuta el comando → avisa `?hecho=`.

3. **Por qué COLA y no getUpdates**: Telegram deja **UN solo poller por token**,
   y el bot ya lo usa. Si el script del celu también polleara, se pelean.

## LOS 3 SCRIPTS (todos servidos por el server)

| URL | Qué hace | Para quién |
|---|---|---|
| `/fondo.sh` | **2do PLANO** (mpv). El celu busca y reproduce. | **RECOMENDADO** |
| `/musica.py` | Abre el video en la app de YouTube (autoplay). | Simple |
| `/musica.sh` | Igual pero bash, sin Python. | Alternativa |

### `/fondo.sh` — SUENA EN SEGUNDO PLANO (lo que pidió el usuario)
- El **celu mismo** saca la URL del audio con `yt-dlp -g` (su IP → sin 403) y lo
  reproduce con **mpv** → **sigue sonando al cambiar de app**.
- Por qué: la app de YouTube **pausa** al cambiar de app (salvo Premium). mpv no.
- Requiere: `pkg install python mpv termux-api jq curl` + `pip install yt-dlp`.

### `/musica.py` — abre el video en la app (autoplay)
- Vera busca el video (yt-dlp en el SANDBOX) y manda `am start -d "vnd.youtube:<id>"`.
- La app de YouTube abre ESE video y **reproduce solo**. Pero pausa en 2do plano.

## LO QUE NO FUNCIONA (probado, no repetir)
1. **Búsqueda** (`spotify:search:`, `music.youtube.com/search`) → solo deja las
   palabras en el buscador. **NO suena solo.** El usuario lo notó.
2. **URL directa de audio desde el sandbox** (`googlevideo.com`) → está atada a la
   **IP del server** → el celu (otra IP) recibe **403**. Por eso el celu la saca él.
3. **VLC** → no tiene buscador. Para que reproduzca hay que darle la URL directa
   (y con la IP correcta). Sirve solo si el mismo aparato la saca.

## SERVICIOS QUE ENTIENDE
- Sin decir nada → **video puntual de YouTube** (`vnd.youtube:<id>`, suena solo).
- `"en spotify"` → `spotify:search:<q>` (esquema nativo; la URL web no navega).
- `"en deezer"` → `deezer://www.deezer.com/search/<q>`.
- `"con vlc"` → YouTube Music (VLC no busca).

## EN EL CELU (Termux)
```bash
# 2do plano (recomendado):
curl -O https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/fondo.sh
pkg install python mpv termux-api jq curl
pip install yt-dlp
bash fondo.sh
```

## TRAMPAS
- **`/musica.py` NO es el módulo del bot**: el del bot es `tgbot/musica.py`; el que
  se sirve es `voz/vera_musica.py` (cliente del celu). No confundir.
- **`termux-api`** (app Termux:API) es necesario para `termux-open-url`. Sin ella
  no abre nada.
- **`termux-wake-lock`**: sin eso, Android mata el script en 2do plano.
- **El proceso viejo del puerto 12001**: si el server no toma los cambios, hay un
  proceso viejo agarrado al puerto. Matarlo por inodo (ver ESTADO.md).
- **La key NO va en los scripts**: las URLs son públicas. Va en `~/.vera_key`.
