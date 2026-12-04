
# PANELES + ARBOL: autoplay en RiPlay (27/11)

Se convocaron ARBOL (3 ramas, 3 criticas, 2 rondas) y 3 PANELES (4 goldfish,
critica mutua, superador r3), nutridos con una BATERIA DE 1000 SITUACIONES
(`bateria/casos.js` + `bateria/correr.js`, node).

## LO QUE DIJO LA BATERIA (16.2% suenan: 162/1000)
| modo | suenan | principal motivo de fallo |
|---|---|---|
| mpv | 104/186 | falta mpv (53), id muerto (29) |
| strawberry | 31/197 | falta strawberry (99), falta X11 (44) |
| riplayurl | 27/205 | no es catalogo (60), falta yt-dlp (39), am no abrio (31) |
| riplaybuscar | 0/206 | abre el buscador: hay que TOCAR el resultado (141) |
| riplay | 0/206 | queda en On device: hay que TOCARLO (120) |

De los `riplayurl` que ABRIERON y no sonaron: 11 PAUSADO, 8 SIN DATO.
Los 27 que si sonaron eran TODOS catalogo (18) o sello (9). Nunca video de usuario.

## VEREDICTO DE LOS PANELES
Panel A: RiPlay NO es confiable desde Termux (16.2%). Causa raiz ESTRUCTURAL:
falta `onPlayFromSearch` y falta `mimeType` en el filtro `/watch`.
Panel B: forzar estado con broadcast + extras (forcePlay=true).
Panel C (superador): forzar `playFromSearch()` via intent y verificar con logcat.

## LO QUE SE VERIFICO DESPUES (con el codigo, no de palabra)
1. `onStartCommand` de PlayerServiceModern: `super.onStartCommand(...)` y
   `return START_NOT_STICKY`. **NO procesa ningun intent** -> mandar extras al
   servicio NO sirve. (Hipotesis del Panel B DESCARTADA.)
2. Hay un `NotificationActionReceiver` con acciones
   `it.fast4x.rimusic.play|pause|next|previous`, y ahi `player.play()` SI existe.
   PERO se registra con `ContextCompat.RECEIVER_NOT_EXPORTED`: **Termux no puede
   mandarle broadcasts**. (Camino ideal CERRADO por Android.)
3. `logcat` de otra app: desde Android 4.1 `READ_LOGS` es signature -> Termux solo
   ve sus propios logs. **No sirve para verificar** lo que hace RiPlay.
4. `dumpsys media_session` sigue siendo la UNICA verificacion disponible; cuando
   no hay dato, hay que decir "no pude confirmar" (ya se hace).

## CONCLUSION TECNICA
Autoplay en RiPlay desde un proceso externo NO es alcanzable: los tres canales
(intent con mimeType, extras al servicio, broadcast al receiver) estan cerrados
por el manifest/Android, y el unico que queda (shortcut/widget PendingIntent) es
para SU PROPIO proceso.
**Queda:** aceptar que RiPlay abre y el usuario toca play, o usar mpv/Strawberry
(proceso del sistema, sin depender de otra app).
