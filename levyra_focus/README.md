# Levyra para Vera

APK de Levyra parcheada para que Vera la pueda usar como reproductor.

## Que cambia

| # | Cambio | Por que |
|---|---|---|
| 1 | Sin audio focus | Levyra pedia audio focus; Android le bajaba el volumen a la musica mientras Vera hablaba. |
| 2 | **Solo canciones** | `resolveSearch` hacia `songs.ifEmpty { topTrack }`. Si no habia cancion, abria el `topTrack`, que puede ser un **video** (etiqueta "Video"). Ahora no hay fallback. |
| 3 | Atiende `MEDIA_PLAY_FROM_SEARCH` | El manifest lo declaraba pero `LevyraLaunchActions` solo miraba SEND/VIEW: Vera no podia pedirle "busca y suena", tenia que mandar un link, y un link se resuelve como **video**. |
| 4 | `levyra.autoplay` | Con el intent de busqueda, arranca sola la primera cancion en vez de quedarse en el dialogo esperando "Play". |

## Por que "etiqueta cancion"

La etiqueta la pone Levyra segun el tipo del item de YouTube Music. Un **video
subido por un usuario** (UGC) sale como "Video"; una **cancion del catalogo**
sale como "Cancion". El parche (2) evita caer al video; el (3) hace que Levyra
busque por texto en vez de recibir un id fijo.

Limite real: si un tema **solo existe como video** (no esta en el catalogo de
YouTube Music), con el parche **no va a sonar**. Es a proposito: se pidio "solo
etiqueta cancion". El script del celu cae a SimpMusic en ese caso para no quedar
mudo.

## Como se compila

No hay Android SDK en el sandbox. Compila GitHub:

- Workflow `.github/workflows/levyra.yml`.
- Manual: **Actions > Levyra para Vera > Run workflow**.
- Deja el APK como artifact y, si es manual, como release `levyra-vera`.

El build **falla a proposito** si el fuente de Levyra cambio y un ancla del
parche ya no existe: mejor un build roto y visible que un APK que dice
"parcheado" y sigue abriendo videos.

## Instalar

La firma es distinta de la del Levyra original: hay que desinstalar la anterior.

```bash
adb uninstall com.luc4n3x.levyra.debug
adb install -r levyra-vera.apk
```

Para que Vera lo use:

```bash
bash ~/termux_musica2.sh --levyra
```

## Probar el intent a mano

```bash
am start --user 0 -a android.media.action.MEDIA_PLAY_FROM_SEARCH \
  --es query "divididos alas" --ez levyra.autoplay true \
  -p com.luc4n3x.levyra.debug
```

Tiene que abrir Levyra y **sonar sola** una cancion.
