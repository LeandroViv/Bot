#!/data/data/com.termux/files/usr/bin/bash
# VERA MUSICA — SimpMusic (antes RiPlay/RiMusic). Escucha la cola y
# abre los temas con el deep link simpmusic://watch?v=<id>.
#
# v2026-11-26-riplay2
#
# POR QUE RIPLAY Y NO VLC:
#   RiPlay es cliente de YouTube Music: reproduce el TEMA (audio) directo.
#   VLC abria el video porque necesita una URL de stream firmada, y esa URL
#   solo funciona con la IP que la pidio (403 desde el celu).
#
# Uso:
#   bash termux_musica2.sh              (arranca)
#   bash termux_musica2.sh --diag       (que falta)
#   bash termux_musica2.sh --parar      (corta la musica)
#   SERVER=https://... bash termux_musica2.sh
set -u
VER="v2026-11-30-termux54-autoplay-continuo"
SERVER="${SERVER:-https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev}"
COLA="$SERVER/musica"

log() {
  # Respeta -n (printf '%s\n' se comia el -n y lo imprimia literal).
  if [ "${1:-}" = "-n" ]; then shift; printf '%s' "$*"; else printf '%s\n' "$*"; fi
}

# El celu REPORTA al servidor: los errores de `am` y de la app no salen del
# telefono, asi que sin esto hay que adivinar que fallo.
reportar() {
  curl -s -m 8 --get --data-urlencode "que=$1" --data-urlencode "ok=$2" \
    --data-urlencode "detalle=${3:-}" "$SERVER/reporte" >/dev/null 2>&1
}

# ---------- auto-actualizacion ----------
# Se lee la linea VER="..." EXACTA. (Antes una regex sacaba la "v" de
# "serVidor" y re-lanzaba en bucle infinito.)
if [ "${VERA_NO_UPDATE:-0}" != "1" ] && [ "${1:-}" != "--diag" ]; then
  REMOTO="$(curl -s -m 10 "$SERVER/termux_musica2.sh" 2>/dev/null \
            | grep -m1 '^VER="' | cut -d'"' -f2)"
  if [ -n "$REMOTO" ] && [ "$REMOTO" != "$VER" ]; then
    log "version nueva ($REMOTO) -> actualizando..."
    if curl -s -m 20 "$SERVER/termux_musica2.sh" -o "$0.nuevo" 2>/dev/null \
       && [ -s "$0.nuevo" ] && head -1 "$0.nuevo" | grep -q '^#!'; then
      mv "$0.nuevo" "$0"
      log "listo. re-lanzando..."
      exec env VERA_NO_UPDATE=1 bash "$0" "$@"
    fi
    rm -f "$0.nuevo"
  fi
fi

# ---------- detectar la app de musica ----------
detectar_app() {
  APP=""
  # OJO (29/11, BUG REAL): antes el paso 4 hacia
  #   am start ... music.youtube.com -p <paquete>
  # para "probar" si la app existia. **Eso ABRE la app de verdad** y, si ya
  # estaba sonando algo, la trae al frente y le inyecta un link con
  # `forcePlay` -> el tema que tenia en cola vuelve a arrancar. Es exactamente
  # lo que reporto Leandro: *"arranco el script y suena lo que habia en cola"*.
  # REGLA: detectar NUNCA puede lanzar la app.
  # Y ademas: si `pm` esta roto ("Failed transaction") NO se puede concluir que
  # la app falte. Eso es "no lo se", no "no esta".
  APP_SABIDO=1
  APP_ES_MPV=0
  # 0) SIMPMUSIC PRIMERO (30/11): es la que se usa ahora. Leandro: *"tengo
  # simpmusic descargado"*. Paquete confirmado en su manifest:
  # com.maxrave.simpmusic. Se busca por NOMBRE EXACTO y despues por patron.
  for p in com.maxrave.simpmusic com.maxrave.simpmusic.debug; do
    if timeout 6 pm list packages 2>/dev/null | grep -q "package:$p$"; then
      APP="$p"; APP_SABIDO=1; APP_ES_MPV=0; return 0
    fi
  done
  # 1) pm list packages (todas)
  for p in it.fast4x.riplay com.riplay it.fast4x.rimusic; do
    if timeout 6 pm list packages 2>/dev/null | grep -q "package:$p$"; then
      APP="$p"; return 0
    fi
  done
  # 2) solo apps de USUARIO (pm a veces no las ve)
  APP=$(timeout 6 pm list packages -3 2>/dev/null \
        | grep -iE "simpmusic|riplay|rimusic|fast4x" | head -1 | cut -d: -f2)
  [ -n "$APP" ] && return 0
  # 3) cmd package (Android 8+)
  APP=$(timeout 6 cmd package list packages 2>/dev/null \
        | grep -iE "simpmusic|riplay|rimusic|fast4x" | head -1 | cut -d: -f2)
  [ -n "$APP" ] && return 0
  # 4) SIN lanzar nada: la sesion de media dice el paquete de lo que suena.
  APP=$(timeout 8 dumpsys media_session 2>/dev/null \
        | grep -oE "package=[a-zA-Z0-9_.]+" | sed 's/package=//' \
        | grep -iE "riplay|rimusic|fast4x" | head -1)
  [ -n "$APP" ] && return 0
  # 5) SIN `pm` (30/11): en el Android de Leandro el servicio `package` NO
  # RESPONDE ("pm roto"), asi que TODAS las listas de arriba vuelven vacias y
  # el script concluia "SimpMusic no instalado" aunque SI estaba. La salida es
  # NO PREGUNTAR: se prueba el paquete directamente con `cmd package
  # resolve-activity` (no lista, resuelve UNO) y, si tampoco anda, se ASUME que
  # esta y se deja que `am start` decida.
  _pkg_existe() {
    # Devuelve 0 si el paquete parece existir. Sin `pm list`.
    # OJO: el parametro es $1 (NO $_1: con `set -u` eso es "unbound variable").
    _pk="$1"
    for _q in "pm path $_pk" \
              "cmd package resolve-activity --brief -a android.intent.action.VIEW -d simpmusic://watch?v=x $_pk"; do
      _o="$(timeout 8 $_q 2>&1)"
      case "$_o" in
        *"$_pk"*) return 0 ;;            # lo encontro
        *"Failure"*|*"Error"*|*"Unknown"*|*"not found"*) ;;  # no dice nada util
      esac
    done
    return 1
  }
  # Si `pm` no puede listar NADA (servicio caido), se confia en el default.
  if timeout 6 pm list packages 2>&1 | grep -qi "Failure calling service package"; then
    APP_SABIDO=0
    log "aviso: el servicio 'package' de Android no responde (pm roto)."
    log "       no puedo LISTAR apps; pruebo el paquete directamente."
    for p in com.maxrave.simpmusic com.maxrave.simpmusic.debug; do
      if _pkg_existe "$p"; then
        APP="$p"; APP_ES_MPV=0; APP_SABIDO=1
        log "       encontrado por resolve-activity: $p"
        return 0
      fi
    done
    # Ultimo recurso: ASUMIR SimpMusic. `am start` avisa si no existe, y es
    # mejor intentarlo que decir "no hay app" cuando si la hay.
    APP="com.maxrave.simpmusic"; APP_ES_MPV=0; APP_SABIDO=1
    log "       no pude confirmar; ASUMO $APP (si no existe, am start falla)"
    return 0
  fi
  return 1
}

# ---------- probar los FORMATOS de URL ----------
# RiPlay puede decir "URL valida" si el esquema no le sirve. El comando trae
# varios formatos separados por " ;; ": los pruebo en orden.
probar_formatos() {
  CMD="$1"; PKG="$2"
  RESTANTE="$CMD"
  N=0
  while [ -n "$RESTANTE" ]; do
    N=$((N+1))
    PARTE="${RESTANTE%% ;; *}"
    if [ "$PARTE" = "$RESTANTE" ]; then RESTANTE=""; else
      RESTANTE="${RESTANTE#* ;; }"
    fi
    PARTE2="$(printf '%s' "$PARTE" | sed "s/__APP__/$PKG/g")"
    eval "$PARTE2" >/dev/null 2>&1
    # le doy 2 s para que la app reaccione antes del proximo intento
    sleep 2
  done
  echo "$N"
}

# ---------- resolver el TEMA con la IP DEL CELU ----------
# POR QUE ACA Y NO EN EL SANDBOX: YouTube/Music devuelve resultados distintos
# segun la IP. Desde el datacenter la busqueda vuelve SOLO videos de usuarios
# (subidos por cualquiera), y RiPlay con esos abre la pantalla pero con
# DURACION 0 (no los puede resolver: no son del catalogo). Con la IP del celu
# la busqueda devuelve el catalogo y el tema suena entero.
#
# `watch?v=<id>` es la UNICA forma que hace AUTOPLAY: MainActivity de RiMusic
# hace Environment.song(videoId) + forcePlay(). El intent `/search?q=` ni
# siquiera matchea el manifest (no declara pathPrefix="/search"), asi que por
# ahi nunca va a arrancar solo.
resolver_id() {
  CONSULTA="$1"
  command -v python3 >/dev/null 2>&1 || return 1
  # MUSIC primero (catalogo, lo que RiPlay reproduce). `ytsearch` es YouTube
  # comun y devuelve videos de usuarios -> RiPlay abre con DURACION 0.
  # El resolver vive AL LADO de este script ($HOME/ver_resolver.py en el celu).
  # NO usar /workspace/...: esa ruta es del SANDBOX y en el celu no existe.
  _dir="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
  for _r in "$_dir/ver_resolver.py" "$HOME/ver_resolver.py" ./ver_resolver.py; do
    if [ -f "$_r" ]; then
      # YA NO SE TAPA EL ERROR (30/11): con `2>/dev/null` un fallo de yt-dlp
      # (modulo viejo, YouTube bloqueando) salia como "no encontre el tema" y
      # no habia forma de saber POR QUE. Ahora se guarda la ultima linea.
      _out="$(timeout 120 python3 "$_r" "$CONSULTA" 2>"$HOME/vera_resolver.err")"
      _err="$(tail -1 "$HOME/vera_resolver.err" 2>/dev/null | cut -c1-160)"
      if [ -z "$_out" ] && [ -n "$_err" ]; then
        log "   [resolver] fallo: $_err"
      fi
      printf '%s' "$_out"
      return 0
    fi
  done
  return 1
}


# URL DIRECTA del audio, resuelta ACA (la de googlevideo va firmada para esta IP).
url_audio() {
  command -v python3 >/dev/null 2>&1 || return 1
  # El archivo vive AL LADO de este script ($HOME en el celu). NUNCA
  # /workspace/...: esa ruta es del SANDBOX y en el telefono no existe (fue el
  # bug: devolvia vacio y el tema nunca sonaba).
  _dir="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
  for _r in "$_dir/ver_audio_url.py" "$HOME/ver_audio_url.py" ./ver_audio_url.py; do
    if [ -f "$_r" ]; then
      python3 "$_r" "$1" 2>/dev/null
      return 0
    fi
  done
  return 1
}

# ---------- mandar PLAY despues de abrir ----------
# `am start` abre el tema EN PAUSA: Android no hace autoplay desde un intent.
# Se insiste unos segundos (la app puede tardar en estar lista) por 3 vias:
# broadcast MEDIA_BUTTON, keyevent MEDIA_PLAY y keyevent 126.
mandar_play() {
  for _k in 1 2 3 4 5; do
    am broadcast -a android.intent.action.MEDIA_BUTTON --es command 126 \
      >/dev/null 2>&1
    input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1
    input keyevent 126 >/dev/null 2>&1
    sleep 1
  done
}

# ---------- tocar el primer resultado con el D-pad ----------
# Respaldo cuando NO hay yt-dlp. uiautomator falla en este Android, asi que no
# se lee la pantalla: se baja con el D-pad y se confirma con ENTER (los
# resultados de una lista son navegables por foco). Despues se manda play.
tocar_primer_resultado() {
  # foco al contenido, bajar 2 veces (primer item) y abrir
  input keyevent KEYCODE_DPAD_DOWN >/dev/null 2>&1
  sleep 1
  input keyevent KEYCODE_DPAD_DOWN >/dev/null 2>&1
  sleep 1
  input keyevent KEYCODE_DPAD_CENTER >/dev/null 2>&1
  sleep 3
  mandar_play
}

# ---------- REPRODUCIR CON TERMUX (mpv/ffplay) ----------
# POR QUE: el sonido lo emite TERMUX, no una app de Android ni la PWA. Un proceso
# de Termux NO pertenece al ciclo de vida de la app: minimizar la app del agente,
# abrir otra app o apagar la pantalla NO lo pausa (a diferencia de un <audio> o
# de un iframe). Es la forma mas robusta de que suene "de fondo".
#
# Se usa la URL DIRECTA del audio (resuelta ACA, con la IP del celu: la de
# googlevideo queda firmada para esta IP, por eso la resuelve el telefono).
# Orden de preferencia: mpv (mejor, soporta seek) -> ffplay -> RiPlay.
REPRO_PID=""

termux_despertar() {
  # Sin esto Android puede dormir la CPU al apagar la pantalla y el audio corta.
  command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock >/dev/null 2>&1
}

parar_reproduccion() {
  if [ -n "${REPRO_PID:-}" ]; then
    kill "$REPRO_PID" >/dev/null 2>&1
    wait "$REPRO_PID" 2>/dev/null
    REPRO_PID=""
  fi
  # Huerfanos de otra corrida. Se busca por NUESTRO socket
  # (--input-ipc-server=$MPV_SOCK) y no por "googlevideo": la URL de YouTube no
  # siempre tiene ese dominio, y cuando no lo tenia el pkill no matcheaba NADA
  # -> el "silencio" no paraba la musica.
  pkill -f "input-ipc-server=$MPV_SOCK" >/dev/null 2>&1
  pkill -f "ffplay .*${MPV_SOCK:-zzz}" >/dev/null 2>&1
  # El archivo del socket NO se borra solo cuando mpv muere: si queda, un
  # `mpv_cmd` posterior se cuelga 4 s intentando conectar. Se limpia aca.
  # OJO: NO se borra ~/.vera_mpv.url (es lo que permite reanudar despues).
  rm -f "$MPV_SOCK" 2>/dev/null
}

# Reanuda DESPUES de un silencio: mpv ya no existe, hay que volver a arrancarlo
# con la misma URL y en la posicion donde estaba.
_reanudar_mpv_desde_cero() {
  _u="$(cat "$HOME/.vera_mpv.url" 2>/dev/null)"
  [ -n "$_u" ] || return 1
  _pos="$(cat "$HOME/.vera_mpv.pos" 2>/dev/null)"
  rm -f "$MPV_SOCK"
  _LOG="${HOME:-.}/vera_mpv.log"
  # --start: retoma donde quedo. Sin posicion arranca del principio.
  mpv --no-video --no-terminal --ytdl=no --force-window=no \
      --cache=yes --cache-secs=30 --audio-display=no \
      --input-ipc-server="$MPV_SOCK" \
      ${_pos:+--start="$_pos"} \
      "$_u" >"$_LOG" 2>&1 &
  REPRO_PID=$!
  # mpv tarda en abrir el socket: se espera a que RESPONDA, no un sleep fijo.
  # (Con sleep 3 el `kill -0` corria antes de que el proceso se estabilizara y
  # daba falso negativo -> Vera decia "no me confirmo".)
  _i=0
  while [ "$_i" -lt 12 ]; do
    sleep 1
    _i=$((_i+1))
    if mpv_cmd '["get_property","pause"]' >/dev/null 2>&1; then
      return 0
    fi
    kill -0 "$REPRO_PID" 2>/dev/null || break
  done
  # Ultimo recurso: si el proceso sigue vivo, se considera reanudado.
  kill -0 "$REPRO_PID" 2>/dev/null
}

# True si TODAVIA hay algo sonando.
# TRAMPA MEDIDA: el ARCHIVO del socket queda en disco aunque mpv ya haya
# muerto (verificado: mpv sale, el socket sigue ahi y connect da
# "Connection refused"). Mirar `[ -S "$MPV_SOCK" ]` daba falso positivo y hacia
# creer que el silencio habia fallado. La prueba valida es el PROCESO.
_sigue_sonando() {
  pgrep -f "input-ipc-server=$MPV_SOCK" >/dev/null 2>&1 && return 0
  [ -n "${REPRO_PID:-}" ] && kill -0 "$REPRO_PID" 2>/dev/null && return 0
  return 1
}



# ---------- HOSTEAR EN RIPLAY VIA MediaStore ----------
# RiPlay tiene una pagina "On device" que NO lee una carpeta: lee MediaStore
# (verificado en su codigo: `musicFilesAsFlow` hace un query a
# MediaStore.Audio.Media). Si el archivo esta registrado ahi, APARECE SOLO en
# RiPlay y se puede reproducir desde su lista, con su propio player (que si
# sigue en segundo plano).
#
# Como se registra: el archivo tiene que estar en el almacenamiento COMPARTIDO
# (no en el home privado de Termux) y hay que pedirle a Android que lo indexe:
#   termux-media-scan -v <archivo>     (paquete termux-api)
# respaldo: am broadcast MEDIA_SCANNER_SCAN_FILE
DIR_PUBLICA=""

carpeta_publica() {
  # CARPETA DE DESCARGA — tiene que ser COMPARTIDA (/sdcard), NO $HOME.
  #
  # POR QUE CAMBIO (29/11, verificado en el codigo de Kreate): la biblioteca
  # local de Kreate sale de `MediaStore.Audio` con `IS_MUSIC != 0`
  # (MediaStoreScanner.kt). MediaStore solo indexa almacenamiento COMPARTIDO;
  # $HOME es privado de Termux y Android no lo ve -> el tema bajado ahi NO
  # aparece NUNCA en la app. Ese era el sintoma exacto de Leandro: *"la app abre
  # pero falla en ver la carpeta"*.
  #
  # /storage/emulated/0 es la RUTA CANONICA (lo que MediaStore guarda en DATA):
  # con /sdcard la comparacion por ruta puede no matchear.
  for d in /storage/emulated/0/Music /sdcard/Music "$HOME/storage/music"; do
    mkdir -p "$d" 2>/dev/null
    if [ -d "$d" ] && [ -w "$d" ]; then echo "$d"; return 0; fi
  done
  # Ultimo recurso: $HOME/music. Se baja igual, pero la app NO lo va a ver
  # (solo sirve para mpv).
  for d in "$HOME/music" "$HOME/Music"; do
    mkdir -p "$d" 2>/dev/null
    if [ -d "$d" ] && [ -w "$d" ]; then echo "$d"; return 0; fi
  done
  echo ""
}

indexar() {
  # Agrega el archivo a MediaStore (asi la biblioteca de Kreate lo ve).
  # CON TIMEOUT: estas llamadas a Android pueden quedarse esperando y trabar
  # todo el script (fue el bug: "ya estaba bajado..." y ahi quedaba).
  #
  # NO MIENTE: `termux-media-scan` sale 0 SIEMPRE (solo dispara el escaneo
  # asincrono y no mira el resultado), asi que antes se reportaba "indexado"
  # aunque el archivo no estuviera en el indice. Ahora se dispara el escaneo y
  # se COMPRUEBA de verdad con `uri_mediastore` (que consulta el proveedor).
  _f="$1"
  [ -s "$_f" ] || { log "   no existe el archivo a indexar"; return 1; }
  log "   indexando en MediaStore..."
  if command -v termux-media-scan >/dev/null 2>&1; then
    timeout 8 termux-media-scan "$_f" >/dev/null 2>&1
  else
    log "   sin termux-media-scan (falta 'pkg install termux-api')"
  fi
  # Respaldo del escaneo (en Android 10+ este broadcast esta deprecado, pero
  # algunos ROMs lo siguen atendiendo; no molesta).
  timeout 5 am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE \
    -d "file://$_f" >/dev/null 2>&1
  # El escaneo es ASINCRONO: se le da tiempo y se verifica en el indice.
  if ! command -v content >/dev/null 2>&1; then
    log "   escaneo pedido (sin 'content' no puedo verificar que entro al indice)"
    return 0
  fi
  _u=""
  for _i in 1 2 3 4 5 6; do
    _u="$(uri_mediastore "$_f")"
    [ -n "$_u" ] && break
    sleep 1
  done
  if [ -n "$_u" ]; then
    log "   indexado: $_u"
    return 0
  fi
  log "   NO pude indexar: la app no lo va a ver"
  log "   (el archivo tiene que estar en /sdcard: MediaStore no indexa \$HOME)"
  return 1
}

# El content:// REAL del archivo en MediaStore, o "" si no esta en el indice.
# POR QUE (29/11): `termux-media-scan -l` NO EXISTE (el script solo acepta
# -v/-r), asi que el `content://` con ID nunca se armaba y se le pasaba a la
# app `content://media/external/audio/media` (la COLECCION, sin id) -> Kreate
# abria y no reproducia nada. Aca se busca el id por RUTA con `content query`.
uri_mediastore() {
  _fm="$1"
  [ -s "$_fm" ] || return 1
  command -v content >/dev/null 2>&1 || return 1
  # MediaStore guarda la ruta CANONICA: con /sdcard/... puede no matchear.
  _fm="$(printf '%s' "$_fm" | sed 's|^/sdcard/|/storage/emulated/0/|')"
  # Se escapan las comillas simples (SQL de `content query`).
  _fq="$(printf '%s' "$_fm" | sed "s/'/''/g")"
  _id="$(timeout 10 content query --uri content://media/external/audio/media \
          --projection _id --where "_data='$_fq'" 2>/dev/null \
          | grep -oE '_id=[0-9]+' | head -1 | cut -d= -f2)"
  [ -n "$_id" ] || return 1
  printf 'content://media/external/audio/media/%s' "$_id"
}

# DESCARGA EN SEGUNDO PLANO: si se hace en primer plano, el bucle NO puede
# atender "silencio" ni otro pedido mientras baja (medido: se "cuelga").
# Se lanza con nohup, se escribe un archivo de estado y el bucle sigue vivo.
DL_PID=""
DL_ESTADO=""

descargar_async() {
  # $1 = vid, $2 = carpeta destino
  VID_DL="$1"; _carpeta="$2"
  DL_ESTADO="$HOME/vera_dl.estado"
  : > "$DL_ESTADO"
  # PYTHON, NO EL CLI: el CLI de yt-dlp en Termux se CUELGA resolviendo la firma
  # ("Downloading web player API JSON" y ahi queda). La misma libreria por Python,
  # con los parametros que ya usa ver_audio_url.py (el que alimenta a mpv y SI
  # funciona), descarga bien.
  _py="$HOME/ver_bajar.py"
  if [ ! -f "$_py" ]; then
    _d="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
    [ -f "$_d/ver_bajar.py" ] && _py="$_d/ver_bajar.py"
  fi
  nohup timeout 300 python3 "$_py" "$VID_DL" "$_carpeta" \
    >"$HOME/vera_dl.log" 2>&1 &
  DL_PID=$!
  echo "bajando" > "$DL_ESTADO"
}

descarga_terminada() {
  [ -n "${DL_PID:-}" ] || return 0
  if kill -0 "$DL_PID" 2>/dev/null; then
    # FEEDBACK SIEMPRE: si no hay %, muestro la ultima linea del log. Antes solo
    # imprimia con porcentaje y, si yt-dlp se quedaba resolviendo, la pantalla
    # quedaba muda y parecia colgado.
    _pct=$(grep -oE '[0-9]+\.[0-9]%' "$HOME/vera_dl.log" 2>/dev/null | tail -1)
    if [ -n "$_pct" ]; then
      log "   ... bajando $_pct"
    else
      _ult=$(tail -1 "$HOME/vera_dl.log" 2>/dev/null | cut -c1-90)
      log "   ... ${_ult:-arrancando yt-dlp}"
    fi
    return 1
  fi
  wait "$DL_PID" 2>/dev/null; _rc=$?
  DL_PID=""
  echo "listo" > "$DL_ESTADO"
  return 0
}


# ---------- KREATE: AUTOPLAY DE VERDAD (archivo local) ----------
# POR QUE KREATE (Leandro, 28/11): *"descargue kreate que es como RiPlay pero
# acepta la musica descargada"*. RiPlay NO declara audio/* ni file:// en su
# manifest, asi que con un archivo local Android abre el selector y RiPlay ni
# aparece (verificado en su codigo). Kreate SI acepta archivos: con eso el
# autoplay deja de depender del catalogo de YouTube y pasa a ser "bajar y
# mandar el intent", que es justo lo que el vigilante necesita para reanudar.
KREATE_PKG=""
# Archivo donde se RECUERDA el paquete detectado. Con `pm` roto (el caso real de
# Leandro: "Failure calling service package") no hay forma de volver a
# detectarlo, y el usuario no deberia tener que exportar KREATE_PKG cada vez.
KREATE_PKG_FILE="$HOME/.vera_kreate_pkg"

# NOMBRES REALES (verificados 29/11 en F-Droid + GitHub, no adivinados):
#   me.knighthat.kreate   = Kreate v2.2.5 (la que se instala desde GitHub/F-Droid)
#   me.knighthat.kreate3  = Kreate3 (beta de Patreon; SI acepta archivos)
#   it.fast4x.riplay / it.fast4x.rimusic = RiPlay/RiMusic
#   com.ebol.kreateapp    = el paquete que aparecia en el log del celu
KREATE_NOMBRES="me.knighthat.kreate me.knighthat.kreate3 com.ebol.kreateapp \
com.nevar.nzik.foss com.nevar.nzik \
it.fast4x.riplay it.fast4x.rimusic com.kreate.music app.kreate com.kreate"

_kreate_pkg_guardar() {
  # Se guarda SOLO lo detectado por una via fuerte (nombre exacto / actividad).
  [ -n "${1:-}" ] || return 0
  printf '%s\n' "$1" > "$KREATE_PKG_FILE" 2>/dev/null
}

_kreate_pkg() {
  # $1 (opcional) = id del tema que se va a pedir. SOLO si viene se permite
  # sondear abriendo la app, y se sondea con ESE link: si la sonda abre la app
  # y arranca algo, arranca justo lo pedido.
  # Con $1 vacio (diagnostico de arranque, vigilante) NO se abre NADA: abrir la
  # app en el arranque es lo que hacia sonar la cola vieja (bug real 29/11).
  _vid_sonda="${1:-}"
  [ -n "$KREATE_PKG" ] && { echo "$KREATE_PKG"; return 0; }
  # 0) LO YA DETECTADO (y verificado) en una corrida anterior.
  if [ -s "$KREATE_PKG_FILE" ]; then
    _p0="$(head -1 "$KREATE_PKG_FILE" 2>/dev/null | tr -d '[:space:]')"
    if [ -n "$_p0" ]; then KREATE_PKG="$_p0"; echo "$_p0"; return 0; fi
  fi
  # 1) NOMBRE EXACTO (lo mas barato y lo mas probable).
  for p in $KREATE_NOMBRES; do
    if timeout 6 pm list packages 2>/dev/null | grep -qi "package:$p$"; then
      KREATE_PKG="$p"; _kreate_pkg_guardar "$p"; echo "$p"; return 0
    fi
  done
  # 2) NOMBRE PARCIAL (por si el paquete no esta en la lista de arriba).
  _k=$(timeout 6 pm list packages 2>/dev/null | grep -i "kreate\|creat" \
       | head -1 | sed 's/^package://')
  [ -n "$_k" ] && { KREATE_PKG="$_k"; _kreate_pkg_guardar "$_k"; echo "$_k"; return 0; }
  # 3) LA SESION DE MEDIA ACTIVA: si la app ESTA SONANDO, la sesion dice su
  #    paquete EXACTO. Es la deteccion mas confiable de todas.
  _k=$(timeout 8 dumpsys media_session 2>/dev/null \
       | grep -oE "package=[a-zA-Z0-9_.]+" | sed 's/package=//' \
       | grep -viE "^android$|^com\\.android\\.|^com\\.google\\.android" \
       | sort -u | head -1)
  [ -n "$_k" ] && { KREATE_PKG="$_k"; _kreate_pkg_guardar "$_k"; echo "$_k"; return 0; }
  # 4) SONDA CON INTENT: solo cuando se va a REPRODUCIR (ver arriba). Abre la
  #    app un instante; por eso nunca se hace en el arranque ni en el vigilante.
  if [ -n "$_vid_sonda" ]; then
    _k="$(_kreate_pkg_por_intent "$_vid_sonda" 2>/dev/null)"
    [ -n "$_k" ] && { KREATE_PKG="$_k"; _kreate_pkg_guardar "$_k"; echo "$_k"; return 0; }
  fi
  # 5) `cmd package resolve-activity`: otra entrada del mismo servicio; a veces
  #    responde cuando `pm list` falla.
  _k=$(timeout 10 cmd package resolve-activity --brief \
       -a android.intent.action.VIEW \
       -d "https://music.youtube.com/watch?v=dQw4w9WgXcQ" 2>/dev/null \
       | grep -oE "^[a-zA-Z0-9_.]+/" | sed 's|/$||' | head -1)
  case "$_k" in
    ""|android|com.android.*|com.google.android.*) ;;
    *) KREATE_PKG="$_k"; _kreate_pkg_guardar "$_k"; echo "$_k"; return 0 ;;
  esac
  # 6) LEER EL PAQUETE DEL PROPIO PROCESO: si la app esta abierta,
  #    `/proc/<pid>/cmdline` la nombra. No depende de `pm`.
  for _pid in $(timeout 6 ps -A -o PID 2>/dev/null | tail -n +2); do
    _cl=$(tr '\0' ' ' < "/proc/$_pid/cmdline" 2>/dev/null)
    case "$_cl" in
      *kreate*|*Kreate*|*KREATE*|*riplay*|*RiPlay*|*rimusic*)
        _cand=$(printf '%s' "$_cl" | grep -oE "[a-z][a-zA-Z0-9_]*(\.[a-zA-Z0-9_]+){2,}" | head -1)
        [ -n "$_cand" ] && { KREATE_PKG="$_cand"; _kreate_pkg_guardar "$_cand"; echo "$_cand"; return 0; }
        ;;
    esac
  done
  return 1
}

# DIAGNOSTICO: lista las apps que aceptan audio, para saber el paquete real.
listar_apps_audio() {
  log "apps de TERCEROS instaladas (asi se ve el paquete de Kreate):"
  _todas=$(timeout 10 pm list packages -3 2>/dev/null | sed 's/^package://' | sort)
  if [ -z "$_todas" ]; then
    log "  (pm no devolvio nada: ¿Termux tiene permiso? probá 'pm list packages')"
  else
    printf '%s\n' "$_todas" | head -25 | while read -r _p; do log "  $_p"; done
    _cuantas=$(printf '%s\n' "$_todas" | wc -l)
    log "  ($_cuantas en total)"
  fi
  # Ademas, si hay una sesion de media viva, su paquete es el reproductor.
  _sess=$(timeout 8 dumpsys media_session 2>/dev/null \
          | grep -oE "package=[a-zA-Z0-9_.]+" | sed 's/package=//' | sort -u)
  if [ -n "$_sess" ]; then
    log "sesiones de media ACTIVAS (el reproductor que esta sonando):"
    printf '%s\n' "$_sess" | while read -r _p; do log "  $_p"; done
  fi
}

# Manda el archivo a Kreate con el intent VIEW. Usa el content:// de MediaStore
# (con file:// Android 7+ tira FileUriExposedException).
# Busca `vera_<vid>.*` en TODAS las carpetas posibles y devuelve la ruta.
# POR QUE: `carpeta_publica()` elige UNA (la primera escribible) pero el celu
# puede haber bajado a otra (`$HOME/storage/music` vs `/sdcard/Music`). Sin esto
# el script decia "no aparecio el archivo bajado" aunque estuviera ahi.
buscar_archivo_bajado() {
  _vid_b="$1"
  # 1) PRIMERO la carpeta propia de Termux (donde ahora se baja).
  for _d in "$HOME/music" "$HOME/Music" \
            /sdcard/Music /storage/emulated/0/Music \
            "$HOME/storage/music" "$HOME/storage/shared/Music" \
            "$HOME/storage/downloads" "$HOME/Download" /sdcard/Download \
            "$HOME" /sdcard; do
    [ -d "$_d" ] || continue
    for _e in m4a webm opus mka mp4 ogg aac; do
      _f="$_d/vera_$_vid_b.$_e"
      if [ -s "$_f" ]; then echo "$_f"; return 0; fi
    done
  done
  # 2) BUSQUEDA REAL: `find` acotado (2 niveles) por si bajo a cualquier otro
  #    lado. Con timeout: `find` en /sdcard entero puede tardar mucho.
  _f2="$(timeout 15 find /sdcard "$HOME" -maxdepth 3 -type f \
          -name "vera_${_vid_b}.*" 2>/dev/null | head -1)"
  [ -n "$_f2" ] && [ -s "$_f2" ] && { echo "$_f2"; return 0; }
  return 1
}

_kreate_pkg_por_intent() {
  # $1 = id del tema: se sondea con SU link, no con uno cualquiera.
  # DETECTAR EL PAQUETE SIN `pm` (que en el Termux de Leandro esta roto:
  # "Failure calling service package: Failed transaction").
  #
  # COMO: se prueba CADA paquete candidato con `am start -p <paquete>`. Si el
  # paquete NO existe, `am start` falla y no pasa nada. Si existe, se abre: se
  # lee la activity al frente y se CIERRA enseguida (BACK+HOME).
  #
  # POR QUE ASI Y NO LANZANDO UN LINK SUELTO (29/11): `am start -d <link>` SIN
  # `-p` lo resuelve Android, y si la app no esta registrada como manejadora
  # del link lo abre el NAVEGADOR. Asi fue como el script termino abriendo
  # RiPlay (y arrancando lo que tenia en cola) en vez de detectar nada.
  #
  # OJO: esta funcion ABRE la app un instante. Solo se llama cuando el paquete
  # NO se pudo detectar de otra forma (con `pm` roto).
  _link_sonda="https://music.youtube.com/watch?v=${1:-dQw4w9WgXcQ}"
  for _cand in $KREATE_NOMBRES; do
    timeout 6 am start -a android.intent.action.VIEW \
      -d "$_link_sonda" -p "$_cand" >/dev/null 2>&1 || continue
    sleep 2
    _act=$(timeout 8 dumpsys activity activities 2>/dev/null \
           | grep -m1 -oE "mResumedActivity.*" \
           | grep -oE "[a-zA-Z0-9_.]+/[a-zA-Z0-9_.$]+" | head -1)
    _pkp=$(printf '%s' "$_act" | cut -d/ -f1)
    # Se cierra lo que se abrio para probar: no se deja sonando nada.
    if [ -n "$_pkp" ]; then
      timeout 4 input keyevent KEYCODE_BACK >/dev/null 2>&1
      timeout 4 input keyevent KEYCODE_HOME >/dev/null 2>&1
    fi
    # Tiene que haber quedado AL FRENTE ESE paquete: si no, el intent no lo
    # tomo (paquete inexistente, o el sistema lo redirigio).
    [ "$_pkp" = "$_cand" ] || continue
    echo "$_cand"
    return 0
  done
  return 1
}

kreate_abrir_url() {
  # Abre el tema en la app por LINK de YouTube Music.
  #
  # POR QUE POR LINK Y NO POR ARCHIVO (29/11, verificado en el codigo de la
  # app, no adivinado): Kreate v2.2.5 (la que se instala desde GitHub/F-Droid)
  # es un cliente de YouTube Music. Su `MainActivity` solo sabe hacer
  # `Innertube.song(videoId)` + `forcePlay()` con un link /watch, y su manifest
  # NO declara `audio/*` ni `file://`/`content://`: si se le manda un archivo,
  # Android no le entrega el intent y la app abre con la cola vieja.
  # (El soporte de archivos locales es de Kreate3, la beta de Patreon.)
  #
  # Se CERRARLA antes de mandar el link: con la app ya abierta, `am start`
  # puede traerla al frente sin entregar el intent nuevo y sigue sonando lo de
  # antes (fallo real: *"abre kreate en lo que estaba sonando pero sin poner el
  # tema pedido"*). `am force-stop` no sirve (permiso de sistema) -> BACK + HOME.
  _vid="$1"
  _pedido="${2:-}"
  _pk="${3:-$(_kreate_pkg)}"
  [ -n "$_pk" ] || { log "   no se detecto la app de musica"; return 1; }
  [ -n "$_vid" ] || { log "   falta el id del tema"; return 1; }

  if timeout 6 dumpsys activity activities 2>/dev/null | grep -q "$_pk"; then
    log "   la app ya estaba abierta: la cierro para que tome el tema nuevo"
    timeout 4 input keyevent KEYCODE_BACK >/dev/null 2>&1
    sleep 1
    timeout 4 input keyevent KEYCODE_BACK >/dev/null 2>&1
    sleep 1
    timeout 4 input keyevent KEYCODE_HOME >/dev/null 2>&1
    sleep 2
  fi
  timeout 5 cmd media_session dispatch pause >/dev/null 2>&1
  timeout 5 cmd media_session dispatch stop >/dev/null 2>&1
  sleep 1

  _url="https://music.youtube.com/watch?v=$_vid"
  log "   abriendo $_url en $_pk"
  # SIN `-t`: el filtro por mimeType descarta el intent si no matchea.
  timeout 10 am start -a android.intent.action.VIEW -d "$_url" -p "$_pk" \
    >/dev/null 2>&1
  sleep 4
  _reanudar_riplay "$_pk"
  sleep 2
  _verificar_tema "$_pk" "$_pedido" "$_vid"
}

_verificar_tema() {
  # Dice la VERDAD: mira la sesion de media y compara QUE suena con lo pedido.
  _pk="$1"; _pedido="${2:-}"; _vid="${3:-}"
  _est="$(timeout 6 dumpsys media_session 2>/dev/null | grep -A 2 "$_pk" \
          | grep -oE 'state=[0-9]+' | head -1)"
  _t_act="$(_pkg_tema_actual "$_pk")"
  if [ "$_est" = "state=3" ]; then
    if [ -n "$_pedido" ] && [ -n "$_t_act" ] \
       && ! _tema_coincide "$_pedido" "$_t_act"; then
      _tc=$(printf '%s' "$_t_act" | cut -c1-38)
      log "   OJO: suena '$_tc' y NO lo pedido. Reintento."
      timeout 6 monkey -p "$_pk" -c android.intent.category.LAUNCHER 1 \
        >/dev/null 2>&1
      sleep 2
      timeout 5 cmd media_session dispatch stop >/dev/null 2>&1
      sleep 1
      timeout 10 am start -a android.intent.action.VIEW \
        -d "https://music.youtube.com/watch?v=$_vid" -p "$_pk" \
        >/dev/null 2>&1
      sleep 4
      _reanudar_riplay "$_pk"
      sleep 2
      _t_act2="$(_pkg_tema_actual "$_pk")"
      _est2="$(timeout 6 dumpsys media_session 2>/dev/null | grep -A 2 "$_pk" \
               | grep -oE 'state=[0-9]+' | head -1)"
      if [ "$_est2" = "state=3" ] && _tema_coincide "$_pedido" "$_t_act2"; then
        log "   reproduciendo EL TEMA PEDIDO (confirmado)"
        return 0
      fi
      _tc2=$(printf '%s' "$_t_act2" | cut -c1-38)
      log "   NO pude cambiar el tema (sigue '${_tc2:-desconocido}')"
      return 1
    fi
    log "   reproduciendo el tema pedido (confirmado)"
    return 0
  fi
  case "$_est" in
    state=*) log "   app abierta pero en pausa ($_est)"; return 1 ;;
  esac
  log "   app abierta (no pude confirmar el estado)"
  return 0
}

kreate_abrir() {
  # Camino de KREATE. Dos casos:
  #   a) Kreate3 (acepta archivos): se baja + se indexa y se le pasa el
  #      content:// REAL de MediaStore (con id). Asi suena el archivo LOCAL
  #      aunque YouTube bloquee.
  #   b) Kreate v2 (solo YouTube Music): se le pasa el LINK del tema. El
  #      archivo se baja igual (queda en /sdcard/Music para escucharlo a mano
  #      desde la biblioteca de la app, que lee MediaStore).
  _arch="$1"
  _pk="$(_kreate_pkg "${VID:-}")" || { log "   no se detecto la app de musica"; return 1; }

  case "$_pk" in
    me.knighthat.kreate3*)
      # Kreate3: archivo local.
      _uri="$(uri_mediastore "$_arch")"
      if [ -z "$_uri" ]; then
        indexar "$_arch" >/dev/null 2>&1
        _uri="$(uri_mediastore "$_arch")"
      fi
      if [ -n "$_uri" ]; then
        log "   abriendo el ARCHIVO ($_uri) en Kreate3"
        timeout 8 am start -a android.intent.action.VIEW -d "$_uri" \
          -t "audio/*" -p "$_pk" >/dev/null 2>&1
        sleep 3
        _reanudar_riplay "$_pk"
        sleep 2
        _verificar_tema "$_pk" "$CONSULTA" "$VID"
        return $?
      fi
      log "   no pude indexar el archivo; pruebo con el link"
      ;;
  esac

  # Kreate v2 (o respaldo): link de YouTube Music.
  [ -n "${VID:-}" ] || { log "   no hay id de tema para abrir"; return 1; }
  kreate_abrir_url "$VID" "$CONSULTA" "$_pk"
}

# ---------- AUTOPLAY EN RIPLAY ----------
# RiPlay NO arranca solo con un archivo (no declara audio/* en el manifest). Pero
# SI se mantiene sonando una vez que arranca, incluso con la PWA abierta (lo
# confirmo Leandro a mano). Entonces el autoplay se arma en dos pasos:
#   1) abrir la app (launcher) -> con el ajuste "Resume Playback On Start"
#      (Ajustes > General) reanuda lo ultimo que sono.
#   2) mandar un PLAY explicito (MEDIA_BUTTON / KEYCODE_MEDIA_PLAY) por si el
#      ajuste esta apagado.
# No se usa el intent con el link: eso volveria a depender de Piped/catalogo.

# ---------- STRAWBERRY (GUI en Termux via X11) ----------
# POR QUE: es un reproductor de ARCHIVOS con interfaz grafica de verdad (como
# RiPlay) y corre DENTRO de Termux, asi que no lo pausa ninguna app de Android.
# Acepta la cancion por linea de comandos: `strawberry --play-track <n>` y
# controles por CLI (`--play`, `--pause`, `--next`...). Verificado en su
# commandlineoptions.cpp.
# Necesita un servidor X: `termux-x11` (app aparte).
X11_DISPLAY="${X11_DISPLAY:-:0}"

_x11_arriba() {
  # OJO: termux-x11 necesita DOS cosas instaladas:
  #   1) el paquete de Termux:  pkg install termux-x11-nightly
  #   2) la APK de Android:     termux-x11-universal-release.apk
  #      (github.com/termux/termux-x11/releases/tag/nightly)
  # Sin la APK no hay servidor grafico y Qt falla con
  # "Available platform plugins are: minimal, offscreen, ... xcb" (no conecta).
  # OJO: en TERMUX **/tmp NO EXISTE**. El socket de X vive en $PREFIX/tmp (o
  # $TMPDIR). Buscar en /tmp/.X11-unix daba SIEMPRE "no arranco" aunque X11
  # estuviera andando perfecto (mismo error que ya nos paso con /tmp/mpv.log).
  _sock=""
  for _d in "${TMPDIR:-}" "$PREFIX/tmp" "$PREFIX/var/run" /tmp; do
    [ -z "$_d" ] && continue
    if [ -S "$_d/.X11-unix/X${X11_DISPLAY#:}" ]; then
      _sock="$_d/.X11-unix/X${X11_DISPLAY#:}"
      break
    fi
  done
  if [ -n "$_sock" ]; then
    export XDG_RUNTIME_DIR="${_sock%/.X11-unix/*}"
    return 0
  fi
  command -v termux-x11 >/dev/null 2>&1 || {
    log "   FALTA el paquete: pkg install termux-x11-nightly"
    return 1
  }
  log "   arrancando termux-x11 ($X11_DISPLAY)..."
  nohup termux-x11 "$X11_DISPLAY" >"$HOME/x11.log" 2>&1 &
  # ESPERAR DE VERDAD (antes dormia 4 s y seguia igual, aunque no arrancara):
  # el socket tiene que aparecer. Tope 20 s.
  _t0=$(date +%s)
  while [ $(( $(date +%s) - _t0 )) -lt 20 ]; do
    for _d in "${TMPDIR:-}" "$PREFIX/tmp" "$PREFIX/var/run" /tmp; do
      [ -z "$_d" ] && continue
      if [ -S "$_d/.X11-unix/X${X11_DISPLAY#:}" ]; then
        export XDG_RUNTIME_DIR="$_d"
        log "   X11 listo"
        return 0
      fi
    done
    sleep 1
  done
  log "   X11 NO arranco. Suele faltar la APK Termux:X11:"
  log "     github.com/termux/termux-x11/releases/tag/nightly"
  log "     -> termux-x11-universal-release.apk  (la 'release', NO sharedUid)"
  [ -s "$HOME/x11.log" ] && tail -3 "$HOME/x11.log" 2>/dev/null | sed 's/^/      /'
  return 1
}

reproducir_strawberry() {
  CONSULTA="$1"
  command -v strawberry >/dev/null 2>&1 || { log "   falta strawberry"; return 1; }
  VID="$(resolver_id "$CONSULTA")"
  [ -z "$VID" ] && { log "   no encontre el tema"; reportar id 0 "$CONSULTA"; return 1; }
  log "   id: $VID"
  reportar id 1 "$VID"

  _dir="$(carpeta_publica)"
  [ -z "$_dir" ] && { log "   sin acceso a /sdcard/Music (termux-setup-storage)"; return 1; }
  _f=""
  for _c in "$_dir/vera_$VID".m4a "$_dir/vera_$VID".webm \
            "$_dir/vera_$VID".opus "$_dir/vera_$VID".mka; do
    [ -s "$_c" ] && { _f="$_c"; break; }
  done
  if [ -z "$_f" ]; then
    log "   bajando a $_dir ..."
    descargar_async "$VID" "$_dir"
    _t0=$(date +%s)
    while ! descarga_terminada; do
      [ $(( $(date +%s) - _t0 )) -gt 180 ] && { log "   descarga abortada"; kill "$DL_PID" 2>/dev/null; DL_PID=""; return 1; }
      sleep 3
    done
    for _c in "$_dir/vera_$VID".m4a "$_dir/vera_$VID".webm \
              "$_dir/vera_$VID".opus "$_dir/vera_$VID".mka; do
      [ -s "$_c" ] && { _f="$_c"; break; }
    done
  fi
  [ -z "$_f" ] && { log "   la descarga FALLO"; tail -3 "$HOME/vera_dl.log" 2>/dev/null | sed 's/^/      /'; reportar abrir 0 "descarga fallo"; return 1; }
  log "   archivo: $(basename "$_f") ($(du -h "$_f" 2>/dev/null | cut -f1))"

  _x11_arriba || { log "   falta termux-x11 (pkg install termux-x11-nightly)"; return 1; }
  export DISPLAY="$X11_DISPLAY"
  termux_despertar

  # Si ya esta corriendo, se le manda a reproducir ese archivo; si no, se abre.
  if pgrep -f "strawberry" >/dev/null 2>&1; then
    timeout 10 strawberry --play-track "$_f" >/dev/null 2>&1
  else
    nohup strawberry --play-track "$_f" >"$HOME/strawberry.log" 2>&1 &
    sleep 5
  fi
  if pgrep -f "strawberry" >/dev/null 2>&1; then
    log "   Strawberry abierto reproduciendo el tema"
    MUSICA_DESDE_ST="$(date +%s)"
    reportar abrir 1 "strawberry $VID"
    return 0
  fi
  log "   Strawberry no arranco:"
  tail -3 "$HOME/strawberry.log" 2>/dev/null | sed 's/^/      /'
  reportar abrir 0 "strawberry no arranco"
  return 1
}


# ---------- RIPLAY POR URL (autoplay REAL) ----------
# POR QUE ESTE ES EL CAMINO: en el codigo de RiMusic, MainActivity hace
# `Environment.song(videoId)` y despues **forcePlay()** cuando le llega un link
# `watch?v=`. O sea: ARRANCA SOLO, no hay que mandar play a ciegas.
# El problema de antes (DURACION 0) era el ID: le pasabamos videos de usuario.
# Ahora el ID lo resuelve EL CELU y se valida que exista (`ver_resolver.py`).
# Y la pausa al abrir la PWA la cubre el vigilante (`strawberry --play` /
# `_reanudar_riplay`).
# Devuelve el ID SOLO si la API confirmo que es del catalogo (vacio si no).
resolver_id_verificado() {
  command -v python3 >/dev/null 2>&1 || return 1
  _dir="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
  for _r in "$_dir/ver_resolver.py" "$HOME/ver_resolver.py" ./ver_resolver.py; do
    if [ -f "$_r" ]; then
      timeout 120 python3 "$_r" --verificado "$1" 2>/dev/null
      return 0
    fi
  done
  return 1
}


# ---------- RIPLAY: SU PROPIO BUSCADOR ----------
# Idea de Leandro: en vez de que el sandbox adivine el ID, ABRIR LA PANTALLA DE
# BUSQUEDA de RiPlay con el texto y que busque con SU motor (el catalogo de
# Music, con la IP del celu).
# VERIFICADO en el codigo de RiMusic: `MainActivity` maneja
#   "search" -> navController.navigate("searchResults/$query")
# o sea que la ruta EXISTE. El problema es que el manifest NO declara
# `pathPrefix="/search"`, asi que hay que mandar el intent de otra forma.
# Estrategias (en orden), todas con timeout:
#   1) `am start` con `music.youtube.com/search?q=` (host declarado).
#   2) `am start` con la action MEDIA_PLAY_FROM_SEARCH + query (filtro declarado).
#   3) la BUSQUEDA normal de YouTube con el mismo texto.
reproducir_riplay_buscar() {
  CONSULTA="$1"
  [ -n "${APP:-}" ] || { log "   no hay app de musica"; return 1; }
  log "   busco en el buscador de RiPlay: $CONSULTA"
  reportar buscar 1 "$CONSULTA"

  # 1) el buscador de Music (host music.youtube.com SI esta declarado)
  _q="$(printf '%s' "$CONSULTA" | sed 's/ /%20/g')"
  timeout 12 am start -a android.intent.action.VIEW \
    -d "https://music.youtube.com/search?q=$_q" -p "$APP" >/dev/null 2>&1
  sleep 3
  if _riplay_abierto; then
    log "   RiPlay abierto en su buscador (toca el resultado)"
    reportar abrir 1 "riplay-buscar $CONSULTA"
    return 0
  fi

  # 2) action MEDIA_PLAY_FROM_SEARCH (declarada en su manifest)
  timeout 12 am start -a android.media.action.MEDIA_PLAY_FROM_SEARCH \
    --es query "$CONSULTA" --es android.intent.extra.focus v:music \
    -p "$APP" >/dev/null 2>&1
  sleep 3
  if _riplay_abierto; then
    log "   RiPlay abierto por MEDIA_PLAY_FROM_SEARCH"
    reportar abrir 1 "riplay-search $CONSULTA"
    return 0
  fi

  # 3) respaldo: busqueda normal de YouTube en RiPlay
  timeout 12 am start -a android.intent.action.VIEW \
    -d "https://www.youtube.com/results?search_query=$_q" -p "$APP" >/dev/null 2>&1
  sleep 3
  if _riplay_abierto; then
    log "   RiPlay abierto en la busqueda de YouTube"
    reportar abrir 1 "yt-buscar $CONSULTA"
    return 0
  fi
  log "   no pude abrir el buscador de RiPlay"
  reportar abrir 0 "buscador no abrio"
  return 1
}

# True si RiPlay esta al frente (con timeout: dumpsys puede colgarse).
_riplay_abierto() {
  timeout 5 dumpsys window 2>/dev/null | grep -q "mCurrentFocus.*${APP:-riplay}"
}

reproducir_kreate() {
  CONSULTA="$1"
  command -v python3 >/dev/null 2>&1 || { log "   falta python3"; return 1; }

  VID="$(resolver_id "$CONSULTA")"
  if [ -z "$VID" ]; then
    # NO culpar a yt-dlp sin mirar: el fallo real (28/11) fue que faltaba
    # `ver_resolver.py` al lado del script, y el mensaje decia "¿yt-dlp
    # instalado?" mandando a Leandro a revisar algo que SI tenia.
    _dir_s="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
    if [ ! -f "$_dir_s/ver_resolver.py" ] && [ ! -f "$HOME/ver_resolver.py" ]; then
      log "   FALTA ver_resolver.py (el buscador de temas)"
      log "   bajalo: curl -sL $SERVER/ver_resolver.py -o $HOME/ver_resolver.py"
      reportar abrir 0 "falta ver_resolver.py"
    else
      log "   el buscador no devolvio nada para: $CONSULTA"
      log "   (puede ser que la red del celu no llegue a YouTube)"
      reportar abrir 0 "sin resultado para la busqueda"
    fi
    return 1
  fi
  log "   id: $VID"
  reportar id 1 "$VID"

  # Aca SI se permite sondear (vamos a reproducir): se sondea con el link del tema.
  _pk="$(_kreate_pkg "$VID" 2>/dev/null)"
  if [ -z "$_pk" ]; then
    log "   no pude detectar la app de musica."
    log "   abrila a mano una vez, o forzá el paquete:"
    log "     KREATE_PKG=<paquete> REPRODUCTOR=kreate bash $0"
    listar_apps_audio
    reportar abrir 0 "sin app detectada"
    return 1
  fi

  case "$_pk" in
    me.knighthat.kreate3*)
      # Kreate3 SI reproduce archivos locales: se baja y se le pasa el archivo.
      _bajar_y_abrir_archivo "$VID" "$_pk"
      return $?
      ;;
  esac

  # Kreate v2 / RiPlay / RiMusic = clientes de YouTube Music: NO leen archivos
  # locales por intent (verificado en su manifest y en MainActivity: solo
  # `Innertube.song(id) + forcePlay` con un link /watch). Se manda el LINK.
  kreate_abrir_url "$VID" "$CONSULTA" "$_pk"
  _ok=$?
  # ADEMAS se baja una copia a /sdcard/Music (la UNICA carpeta que la app ve en
  # su biblioteca "On device"). Va en SEGUNDO PLANO: no demora la reproduccion.
  # Asi el tema queda tambien como archivo, para escucharlo sin datos.
  _bajar_copia_de_fondo "$VID"
  return $_ok
}

_bajar_copia_de_fondo() {
  # Copia local para la biblioteca. NO bloquea y NO cambia el resultado.
  _vid="$1"
  [ -n "$_vid" ] || return 0
  _dir="$(carpeta_publica)"
  [ -n "$_dir" ] || return 0
  case "$_dir" in
    /storage/emulated/0/*|/sdcard/*) ;;
    *) return 0 ;;   # si no es compartida, la app no la veria: no gastar datos
  esac
  [ -n "$(buscar_archivo_bajado "$_vid")" ] && return 0
  (
    _d="$(dirname "$0")"
    _py="$_d/ver_bajar.py"
    [ -f "$_py" ] || _py="$HOME/ver_bajar.py"
    [ -f "$_py" ] || exit 0
    command -v python3 >/dev/null 2>&1 || exit 0
    timeout 300 python3 "$_py" "$_vid" "$_dir" >>"$HOME/vera_dl.log" 2>&1
    _f="$(ls -1 "$_dir"/vera_"$_vid".* 2>/dev/null | head -1)"
    [ -s "$_f" ] || exit 0
    timeout 8 termux-media-scan "$_f" >/dev/null 2>&1
  ) >/dev/null 2>&1 &
}

_bajar_y_abrir_archivo() {
  # Solo para apps que ACEPTAN archivos (Kreate3). Baja a /sdcard/Music (lo
  # unico que MediaStore indexa), indexa y abre el content:// REAL.
  _vid="$1"; _pk="$2"
  _dir="$(carpeta_publica)"
  if [ -z "$_dir" ]; then
    log "   no tengo carpeta escribible (corre: termux-setup-storage)"
    reportar abrir 0 "sin carpeta escribible"
    return 1
  fi
  _arch="$(buscar_archivo_bajado "$_vid")"
  if [ -n "$_arch" ]; then
    _b=$(wc -c < "$_arch" 2>/dev/null || echo 0)
    [ "${_b:-0}" -lt 50000 ] && { rm -f "$_arch"; _arch=""; }
  fi
  if [ -z "$_arch" ]; then
    log "   bajando a $_dir ..."
    descargar_async "$_vid" "$_dir" \
      || { log "   no pude bajar"; reportar abrir 0 "descarga fallo"; return 1; }
    # `descargar_async` lanza yt-dlp en SEGUNDO PLANO y vuelve enseguida: hay
    # que ESPERARLA. Antes se buscaba el archivo una linea despues y siempre
    # decia "no aparecio el archivo bajado" (bug real).
    _t0=$(date +%s)
    while ! descarga_terminada; do
      if [ $(( $(date +%s) - _t0 )) -gt 180 ]; then
        log "   la descarga supero 180s: la aborto"
        kill "$DL_PID" 2>/dev/null; DL_PID=""
        reportar abrir 0 "descarga abortada (180s)"
        return 1
      fi
      sleep 3
    done
    _arch="$(buscar_archivo_bajado "$_vid")"
  fi
  if [ -z "$_arch" ]; then
    log "   no aparecio el archivo bajado (revisá $HOME/vera_dl.log)"
    reportar abrir 0 "no se bajo el archivo"
    return 1
  fi
  log "   archivo: $(basename "$_arch") ($(wc -c < "$_arch" 2>/dev/null) bytes)"
  if ! indexar "$_arch" >/dev/null 2>&1; then
    log "   NO esta en MediaStore: la app no lo va a ver"
    log "   el tema quedo en: $_arch"
    reportar abrir 0 "descargado pero sin indexar"
    return 1
  fi
  VID="$VID"
  kreate_abrir "$_arch" "$CONSULTA"
}

# ---------- LEVYRA (04/12): la via "sin termux" ----------
# POR QUE BUSCAR Y NO MANDAR EL LINK: si se le pasa
# `music.youtube.com/watch?v=<id>`, Levyra lo trata como VIDEO y muestra la
# etiqueta "Video". Si se le manda el TEXTO por MEDIA_PLAY_FROM_SEARCH, Levyra
# hace su propia busqueda de canciones y abre la cancion (etiqueta "Cancion"),
# ademas de arrancar sola (autoplay). Ese es el comportamiento que se pidio.
#
# OJO: Levyra busca en YouTube Music. Si el tema NO existe como cancion
# (solo hay video subido por un usuario), no va a sonar nada: es a proposito,
# se pidio "solo etiqueta cancion". El llamador debe poder caer a otro player.
#
# Sin termux: este bloque corre en Termux igual que el resto del script, pero
# NO necesita mpv, ni yt-dlp, ni descargar nada: Levyra resuelve el audio con la
# IP del celular. Es el camino mas liviano.
LEVYRA_PKGS="com.luc4n3x.levyra com.luc4n3x.levyra.debug"

_levyra_pkg() {  # el paquete de Levyra que esta instalado ("" si ninguno)
  local p
  for p in $LEVYRA_PKGS; do
    if timeout 5 pm list packages 2>/dev/null | grep -qx "package:$p"; then
      printf '%s' "$p"; return 0
    fi
  done
  # `pm` puede estar roto: se devuelve el primero y que `am start` decida.
  printf '%s' "${LEVYRA_PKGS%% *}"
}

_levyra_sonando() {  # 1 si Levyra tiene sesion de media en PLAYING
  local p _st
  p="$(_levyra_pkg)"
  [ -n "$p" ] || return 1
  _st="$(timeout 5 dumpsys media_session 2>/dev/null \
         | grep -A8 "$p" \
         | grep -oE 'state=PlaybackState \{state=[0-9]+' \
         | grep -oE '[0-9]+$' | head -1)"
  case "${_st:-}" in 3|6) return 0 ;; esac
  return 1
}

_levyra_vivo() {  # 1 si Levyra esta en primer plano O sonando
  local f
  # OJO: NO confiar solo en el formato de `dumpsys activity` (cambia entre
  # versiones de Android: mResumedActivity / topResumedActivity / Activities).
  # Se mira tambien la sesion de media, que es lo que importa: si esta sonando,
  # arranco, aunque la pantalla muestre otra cosa.
  _levyra_sonando && return 0
  f="$(timeout 8 dumpsys activity activities 2>/dev/null \
       | grep -iE 'mResumedActivity|topResumedActivity|ResumedActivity' | head -1)"
  case "$f" in *levyra*) return 0 ;; esac
  return 1
}

reproducir_levyra() {  # reproducir_levyra <consulta>
  local CONSULTA="$1" pkg _q
  CONSULTA="$(printf '%s' "$CONSULTA" | sed 's/^ *//; s/ *$//')"
  [ -n "$CONSULTA" ] || { log "   levyra: consulta vacia"; return 1; }
  _q="$(printf '%s' "$CONSULTA" | sed 's/ /%20/g')"
  reportar abrir 0 "levyra: buscando $CONSULTA"

  for pkg in $LEVYRA_PKGS; do
    # 1) LA BUENA: que Levyra BUSQUE y reproduzca (sale "Cancion" + autoplay).
    log "   levyra: MEDIA_PLAY_FROM_SEARCH \"$CONSULTA\" ($pkg)"
    # `--ez levyra.autoplay true`: la APK parcheada arranca sola la primera
    # cancion (sin autoplay se queda en el dialogo esperando "Play").
    # `--es query` es SearchManager.QUERY; el parche lo lee de ahi.
    _out="$(timeout 12 am start --user 0 \
      -a android.media.action.MEDIA_PLAY_FROM_SEARCH \
      --es query "$CONSULTA" \
      --ez levyra.autoplay true \
      --es android.intent.extra.focus "v:music" \
      -p "$pkg" 2>&1)"
    case "$_out" in
      *Error*|*Exception*|*"not found"*|*"does not exist"*)
        log "   levyra: am start fallo: $_out" ;;
      *)
        sleep 3
        if _levyra_vivo; then
          log "   levyra abierto por busqueda (y sonando)"
          reportar abrir 1 "levyra-search $CONSULTA"
          return 0
        fi ;;
    esac

    # 2) Respaldo: abrir el buscador de YouTube Music DENTRO de Levyra. Sigue
    #    siendo busqueda (no link de video): Levyra muestra canciones.
    log "   levyra: buscador interno ($pkg)"
    _out="$(timeout 12 am start --user 0 -a android.intent.action.VIEW \
      -d "https://music.youtube.com/search?q=$_q" -p "$pkg" 2>&1)"
    case "$_out" in
      *Error*|*Exception*|*"not found"*|*"does not exist"*) log "   levyra: $_out" ;;
      *)
        sleep 3
        if _levyra_vivo; then
          log "   levyra abierto en su buscador (tocar el resultado)"
          reportar abrir 1 "levyra-buscar $CONSULTA"
          return 0
        fi ;;
    esac
  done
  log "   levyra: no pude abrirlo"
  return 1
}

# ---------- SIMPMUSIC (30/11): el reproductor nuevo ----------
# Leandro confirmo que `simpmusic://watch?v=<id>` abre y suena.
# VENTAJA GRANDE: el ID ya viene resuelto por el SERVIDOR (campo `video_id` de
# la cola). NO hace falta yt-dlp en el celu, ni mpv, ni socket, ni descargar
# nada: SimpMusic resuelve el audio con la IP del celular.
reproducir_simpmusic() {
  CONSULTA="$1"
  # NO se aborta por APP vacio (30/11): con `pm` roto la deteccion no puede
  # confirmar nada y antes se cortaba con "SimpMusic no instalado" aunque SI
  # estaba. Se intenta igual con el paquete conocido: si no existe, `am start`
  # falla y ahi si es un error real.
  APP="${APP:-com.maxrave.simpmusic}"

  # 1) EL ID QUE YA MANDO EL SERVIDOR (lo normal).
  VID="${_C_VIDEO_ID:-}"
  # 2) Si no vino, se resuelve ACA (respaldo; puede tardar).
  if [ -z "$VID" ]; then
    log "   sin video_id en la cola: lo resuelvo con el resolver local"
    VID="$(resolver_id "$CONSULTA")"
  fi
  if [ -z "$VID" ]; then
    log "   no encontre el tema"
    reportar id 0 "$CONSULTA"
    return 1
  fi
  log "   id: $VID"
  reportar id 1 "$VID"

  # El esquema propio: inequivoco (no cae en otra app como pasaria con
  # youtube.com si hay varias instaladas).
  _url="simpmusic://watch?v=$VID"
  log "   abriendo $APP con $_url"
  # SIN `-t` (mimeType): el filtro del manifest no lo declara y el intent se
  # descarta. `-p` (paquete) alcanza. TODO con timeout: `am` puede colgarse.
  # NO se tapa la salida: si falla hay que SABER POR QUE (antes `2>&1 >/dev/null`
  # dejaba solo "rc=1" y no habia forma de diagnosticar a la distancia).
  _am_out="$(timeout 12 am start -a android.intent.action.VIEW -d "$_url" \
             -p "$APP" 2>&1)"
  _rc=$?
  case "$_am_out" in
    *Error*|*error*|*Exception*|*not*found*)
      log "   am start: $(printf '%s' "$_am_out" | head -2 | tr '\n' ' ')"
      reportar abrir 0 "$(printf '%s' "$_am_out" | head -1 | cut -c1-120)"
      # Plan B: sin `-p` (que Android elija la app que maneje el esquema).
      log "   reintento SIN -p (que Android elija la app)"
      _am_out="$(timeout 12 am start -a android.intent.action.VIEW -d "$_url" 2>&1)"
      _rc=$?
      ;;
  esac
  if [ "$_rc" != "0" ]; then
    log "   am start fallo (rc=$_rc): $(printf '%s' "$_am_out" | head -1)"
    reportar abrir 0 "am start rc=$_rc"
    return 1
  fi
  reportar abrir 1 "$VID"
  # Se guarda para poder reanudar despues de un silencio.
  printf '%s\n' "$VID" > "$HOME/.vera_ultimo_vid" 2>/dev/null
  sleep 2
  return 0
}

reproducir_riplay_url() {
  CONSULTA="$1"
  [ -n "${APP:-}" ] || { log "   no hay app de musica"; return 1; }
  # SOLO se usa un ID VERIFICADO como catalogo. Antes se usaba un candidato sin
  # verificar y RiPlay abria con la PANTALLA VACIA (medido: "THE REFLEX", que es
  # un video de usuario, no catalogo).
  VID="$(resolver_id_verificado "$CONSULTA")"
  if [ -z "$VID" ]; then
    log "   no pude confirmar un tema del CATALOGO de Music"
    log "   (RiPlay solo reproduce catalogo; con video de usuario queda vacio)"
    reportar id 0 "$CONSULTA"
    log "   no lo pongo (modo riplayurl: solo catalogo; nada de mpv automatico)"
    log "   si quieres que suene igual, usa: REPRODUCTOR=mpv"
    return 1
  fi
  log "   id de catalogo (verificado): $VID"
  reportar id 1 "$VID"

  # youtube.com (NO music.youtube): RiPlay abre los de MUSIC como catalogo y
  # con un id que no es del catalogo queda en DURACION 0.
  _url="https://www.youtube.com/watch?v=$VID"
  log "   abriendo $VID en RiPlay (autoplay del intent)"
  # TODA llamada a Android con timeout: `am` puede colgarse y traba el bucle.
  # OJO: SIN `-t` (mimeType). El filtro `/watch` del manifest de RiPlay NO
  # declara mimeType; si se manda `-t text/plain` o `-t audio/*`, Android NO
  # matchea y el intent se descarta: la app se abre pero SIGUE CON LA LISTA
  # ANTERIOR, sin cambiar de tema (fue el sintoma exacto).
  # El flag `-p` (paquete) alcanza para dirigirlo a RiPlay.
  timeout 12 am start -a android.intent.action.VIEW -d "$_url" \
    -p "$APP" >/dev/null 2>&1
  sleep 4
  # Si no arranco sola, un play de refuerzo (el intent ya deberia haberlo hecho)
  if ! _riplay_sonando; then
    _reanudar_riplay
    sleep 3
  fi
  if _riplay_sonando; then
    log "   sonando (confirmado)"
    reportar abrir 1 "riplay-url $VID"
    return 0
  fi
  log "   RiPlay no arranco el tema (y NO paso a mpv: modo riplayurl)"
  reportar abrir 0 "riplay-url sin confirmar"
  return 1
}

arrancar_riplay() {
  _arch="$1"
  [ -n "${APP:-}" ] || return 1
  log "   abriendo RiPlay..."
  # 1) ABRIR EL ARCHIVO (lo mas confiable): `am start` con el content URI de
  #    MediaStore. Antes se abria con `file://` y Android 7+ lo bloquea
  #    (FileUriExposedException). Con `content://` la app SI lo recibe.
  # OJO (29/11): `termux-media-scan -l` NO EXISTE (solo acepta -v/-r). Se
  # usaba igual y devolvia vacio -> caia en el respaldo `.../audio/media`, que
  # es la COLECCION (sin id) y la app abria sin tema. Ahora se resuelve el
  # content:// REAL con `uri_mediastore` (busca el id por ruta).
  _uri=""
  [ -n "$_arch" ] && _uri="$(uri_mediastore "$_arch")"
  if [ -n "$_uri" ]; then
    timeout 8 am start -a android.intent.action.VIEW -d "$_uri" \
      -t "audio/*" -p "$APP" >/dev/null 2>&1
    sleep 2
  fi
  # 2) abrir la app (por si el intent no la trajo al frente)
  timeout 6 monkey -p "$APP" -c android.intent.category.LAUNCHER 1 \
    >/dev/null 2>&1 &
  _mp=$!
  ( sleep 8; kill "$_mp" 2>/dev/null ) >/dev/null 2>&1 &
  wait "$_mp" 2>/dev/null
  log "   app abierta"
  sleep 3
  # 3) play por la via oficial. UNA SOLA VEZ: dos seguidas hacian el
  # "arranca y frena" (la segunda entraba mientras la app todavia arrancaba).
  _reanudar_riplay "$APP"
  sleep 3
  if _riplay_sonando; then
    log "   sonando (confirmado)"
    return 0
  fi
  log "   no pude confirmar que suene. El tema esta en RiPlay > On device."
  return 1
}



# ---------- CONTROLES DE mpv POR SOCKET IPC ----------
# POR QUE: mpv es un PROCESO DE TERMUX, no una app de Android. Mandarle
# `input keyevent` o MEDIA_BUTTON NO le llega (ese era el bug: "reanudar" no
# andaba en modo mpv). mpv expone un socket JSON con --input-ipc-server.
# Verificado: set_property pause / get_property pause responden "success".
MPV_SOCK="$HOME/.vera_mpv.sock"

mpv_cmd() {
  # $1.. = comando JSON de mpv. Devuelve la linea de respuesta.
  [ -S "$MPV_SOCK" ] || return 1
  python3 - "$MPV_SOCK" "$*" <<'PY' 2>/dev/null
import json, socket, sys
sock, cmd = sys.argv[1], sys.argv[2]
try:
    s = socket.socket(socket.AF_UNIX); s.settimeout(4); s.connect(sock)
    s.sendall(json.dumps({"command": json.loads(cmd)}).encode() + b"\n")
    print(s.recv(2000).decode().strip())
except Exception:
    sys.exit(1)
PY
}

mpv_pausado() {
  # True si mpv esta en pausa (o no responde: mejor intentar reanudar).
  _r="$(mpv_cmd '["get_property","pause"]')" || return 0
  case "$_r" in *'"data":true'*) return 0 ;; *) return 1 ;; esac
}

mpv_control() {
  # $1 = pausar|reanudar|parar|estado|volumen|siguiente
  # CON SIMPMUSIC NO HAY SOCKET mpv (30/11). El control va por MediaSession:
  # SimpMusic declara MediaSessionService + MediaButtonReceiver, asi que
  # `input keyevent` le llega. Con mpv se sigue usando el socket.
  case "$1" in
    pausar)
      if [ "${APP_ES_MPV:-0}" = "1" ]; then
        mpv_cmd '["set_property","pause",true]' >/dev/null
      else
        timeout 4 input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1
      fi ;;
    reanudar)
      if [ "${APP_ES_MPV:-0}" = "1" ]; then
        mpv_cmd '["set_property","pause",false]' >/dev/null
      else
        timeout 4 input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1
      fi ;;
    parar)
      if [ "${APP_ES_MPV:-0}" = "1" ]; then
        mpv_cmd '["quit"]' >/dev/null
      else
        timeout 4 input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1
      fi ;;
    estado)
      if [ "${APP_ES_MPV:-0}" = "1" ]; then
        mpv_cmd '["get_property","pause"]'
      else
        timeout 6 dumpsys media_session 2>/dev/null \
          | grep -oE "state=[A-Za-z]+" | head -1
      fi ;;
    volumen)
      if [ "${APP_ES_MPV:-0}" = "1" ]; then
        mpv_cmd "[\"set_property\",\"volume\",${2:-80}]" >/dev/null
      fi ;;
    *) return 1 ;;
  esac
}

# ---------- VIGILANTE: MANTENER RIPLAY SONANDO CON LA PWA ABIERTA ----------
# Medido: RiPlay arranca bien y suena, pero se PAUSA cuando la PWA toma el
# microfono (Android le da el audio a una sola app). Antes de arrancar con play,
# RiPlay NO se recuperaba solo.
# Este vigilante consulta /audio (que ya expone `micro` mientras la PWA escucha)
# y le manda PLAY a RiPlay. Se llama desde el bucle, sin bloquear.
# CON TIMEOUT: `input`/`am` pueden colgarse y trabar el bucle.
VIGIA_PID=""
VIGIA_ACTIVO=0

# Strawberry tiene CLI propia: es MUCHO mas confiable que keyevents.
_reanudar_strawberry() {
  export DISPLAY="${X11_DISPLAY:-:0}"
  timeout 8 strawberry --play >/dev/null 2>&1
}

_reanudar_riplay() {
  # CONTINUIDAD (fallo real 28/11: "inicia y frena, tiene que sonar continuo").
  # La version anterior mandaba CINCO ordenes seguidas:
  #   dispatch play, dispatch **play-pause**, broadcast 126, keyevent PLAY, 126
  # El `play-pause` es un TOGGLE: si el tema ya estaba sonando, lo PAUSABA, y
  # las ordenes siguientes lo volvian a arrancar -> ARRANQUE/FRENO en loop.
  # Ahora: UNA sola orden, y solo si de verdad esta pausado.
  _pk_r="${1:-$APP}"
  # Si ya esta reproduciendo, no tocar NADA.
  if [ -n "$_pk_r" ] && _pkg_sonando "$_pk_r" 2>/dev/null; then
    return 0
  fi
  # 1) La via OFICIAL: dispatch play (NO play-pause).
  timeout 5 cmd media_session dispatch play >/dev/null 2>&1
  sleep 1
  # 2) Si siguio pausado, recien ahi el broadcast de los auriculares.
  if [ -n "$_pk_r" ] && ! _pkg_sonando "$_pk_r" 2>/dev/null; then
    timeout 4 am broadcast -a android.intent.action.MEDIA_BUTTON \
      --es command 126 >/dev/null 2>&1
    sleep 1
  fi
  # 3) Ultimo recurso: keyevent PLAY (nunca KEYCODE_MEDIA_PLAY y 126 juntos:
  #    dos PLAY no molestan, pero no hace falta insistir).
  if [ -n "$_pk_r" ] && ! _pkg_sonando "$_pk_r" 2>/dev/null; then
    timeout 4 input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1
  fi
}

# Estado COMPARTIDO entre el script y el vigilante. El vigilante corre en un
# SUBSHELL (`( ... ) &`), asi que NO ve las variables del padre que cambian
# despues: `MUSICA_DESDE` y `PAUSA_MANUAL` quedaban congeladas en el valor del
# arranque (vacio/0) -> la condicion de la ventana nunca se cumplia y NUNCA
# reanudaba. Fue el bug de "se pausa y no vuelve".
ESTADO_VIGIA="$HOME/.vera_estado"
_est_set() { printf '%s\n' "$1" > "$ESTADO_VIGIA" 2>/dev/null; }
_est_get() { cat "$ESTADO_VIGIA" 2>/dev/null; }
# QUE tema se pidio: en OTRO archivo, para no pisar el timestamp.
ESTADO_TEMA="$HOME/.vera_tema"
_est_set_tema() { printf '%s\n' "$1" > "$ESTADO_TEMA" 2>/dev/null; }
_est_get_tema() { cat "$ESTADO_TEMA" 2>/dev/null; }

# True si RiPlay esta REPRODUCIENDO ahora (lee su MediaSession).
# Se usa para no mandar play a ciegas y para detectar que el usuario pauso.
# "SONANDO" para CUALQUIER paquete (Kreate, RiPlay). 3=PLAYING, 6=BUFFERING.
# QUE esta sonando en ese paquete: devuelve el "description" de la sesion.
# `dumpsys media_session` imprime metadata=... con la descripcion del track.
_pkg_tema_actual() {
  # QUE esta sonando en ese paquete: la `description` de la metadata de la
  # sesion de media. Devuelve "" si no la encuentra.
  #
  # OJO (fallo real 28/11): la version anterior hacia `grep -A20 <paquete>` y
  # despues buscaba `metadata:` DENTRO de esas 20 lineas. Con dumpsys largo (o
  # si el paquete aparece varias veces) el bloque se cortaba y devolvia VACIO ->
  # el chequeo "suena otro tema" comparaba contra "" y decia cosas raras
  # ("suena '' y NO lo pedido").
  # Ahora: se toma TODO el dumpsys y se busca la linea de metadata mas cercana
  # DESPUES del paquete, sin limite fijo de lineas.
  _pk_t="${1:-}"
  [ -n "$_pk_t" ] || return 1
  timeout 8 dumpsys media_session 2>/dev/null | awk -v pk="$_pk_t" '
    index($0, pk) { dentro = 1; sig = 0; next }
    dentro && /metadata:/ { print; exit }
    dentro { sig++ }
    dentro && sig > 40 { dentro = 0 }
  ' | sed -e 's/.*description=//' -e 's/,.*//' -e 's/^ *//' -e 's/ *$//' \
    | tr '[:upper:]' '[:lower:]'
}


# ¿El tema que esta sonando es el que PEDIMOS? Compara palabras del pedido
# contra la descripcion de la sesion. Evita que el vigilante "reanude" un tema
# VIEJO cuando el usuario pidio otro (fallo real 28/11: "me esta iniciando
# kreate con un tema que tenia en cola pero sin respetar pedido").
_tema_coincide() {
  # OJO: NO usar `_pedido`/`_actual` aca. Son los nombres que usa
  # `kreate_abrir_url` para la consulta del usuario, y al ser globales en sh se
  # PISABAN: el chequeo "suena otro tema" nunca se disparaba (el aviso no
  # aparecia y se reintentaba sin motivo).
  _tc_ped="$(_sinac_sh "$1")"
  _tc_act="$(_sinac_sh "$2")"
  [ -n "$_tc_ped" ] || return 1
  [ -n "$_tc_act" ] || return 1
  _ok=0
  for _w in $_tc_ped; do
    case "$_w" in
      de|del|la|el|los|las|un|una|y|the|a|is|en|con) continue ;;
    esac
    [ ${#_w} -lt 3 ] && continue
    case "$_tc_act" in
      *"$_w"*) _ok=$((_ok+1)) ;;
    esac
  done
  [ "$_ok" -ge 2 ]
}

_sinac_sh() {
  printf '%s' "$1" | tr '[:upper:]' '[:lower:]' \
    | sed 's/[áàäâ]/a/g; s/[éèëê]/e/g; s/[íìïî]/i/g; s/[óòöô]/o/g; s/[úùüû]/u/g'
}

_pkg_sonando() {
  _pk_s="${1:-$APP}"
  [ -n "$_pk_s" ] || return 1
  _st="$(timeout 5 dumpsys media_session 2>/dev/null \
         | grep -A8 "$_pk_s" \
         | grep -oE 'state=PlaybackState \{state=[0-9]+' \
         | grep -oE '[0-9]+$' | head -1)"
  case "${_st:-}" in 3|6) return 0 ;; esac
  return 1
}

_riplay_sonando() {
  # `dumpsys media_session` imprime el estado asi:
  #   state=PlaybackState {state=3, position=..., speed=1.0, ...}
  # (con la coma). Mi patron viejo exigia "state=N" al FINAL de la linea, cosa
  # que nunca pasaba -> siempre devolvia "no sonando" -> mandaba play a ciegas y
  # despues decia "sonando" sin ser cierto.
  # Se busca la PRIMERA aparicion de state=<n> dentro de un PlaybackState.
  _st="$(timeout 5 dumpsys media_session 2>/dev/null \
         | grep -A8 "$APP" \
         | grep -oE 'state=PlaybackState \{state=[0-9]+' \
         | grep -oE '[0-9]+$' | head -1)"
  # 3 = PLAYING, 2 = PAUSED, 6 = BUFFERING (cuenta como sonando).
  case "${_st:-}" in
    3|6) return 0 ;;
  esac
  return 1
}

iniciar_vigia() {
  # Solo en modo riplay y si hay app. No lanza dos veces.
  case "${REPRODUCTOR:-simpmusic}" in riplay|riplayurl|riplaybuscar|strawberry|kreate|simpmusic|levyra) ;; *) return 0 ;; esac
  # En modo kreate la app es KREATE, no RiPlay: no exigir $APP.
  if [ "${REPRODUCTOR:-mpv}" != "kreate" ]; then
    [ -n "${APP:-}" ] || return 0
  fi
  [ "$VIGIA_ACTIVO" = "1" ] && return 0
  VIGIA_ACTIVO=1
  (
    # OJO: solo se reanuda si la PWA TOMO EL MICRO *y* el usuario NO lo pauso a
    # mano. Antes reanudaba siempre con micro=true, asi que si pausabas vos, el
    # vigilante te lo volvia a poner (bug real: "yo habia pausado el tema y sin
    # reanudar").
    # `PAUSA_MANUAL` lo pone el script cuando el usuario pausa desde el celular
    # (ver _toggle_pausa) o cuando pide silencio.
    _micro_antes=0
    while [ "$VIGIA_ACTIVO" = "1" ]; do
      _a="$(curl -s -m 5 "$SERVER/audio" 2>/dev/null)"
      _micro=0
      case "$_a" in
        *'"micro": true'*|*'"micro":true'*) _micro=1 ;;
      esac
      # REANUDO SI RIPLAY SE PAUSO Y EL USUARIO NO LO PAUSO.
      # OJO: antes exigia `micro=1`, pero la PWA puede NO reportarlo aunque
      # Android si le haya sacado el audio (el oido de Chrome falla por red y
      # `activoRec` queda en false). Entonces la condicion es el ESTADO REAL de
      # RiPlay: si esta pausado y no fue el usuario, se reanuda.
      # Ventana: solo dentro de los 10 min de haber puesto un tema, para no
      # revivir musica vieja.
      # LEE DEL ARCHIVO (no de variables del padre: el subshell no las ve).
      _ms="$(_est_get)"
      # REANUDA SIEMPRE que haya un tema puesto (dentro de 10 min), aunque el
      # usuario lo haya pausado: Leandro lo pidio asi ("que reanude aunque lo
      # pause"). Si el estado esta en "pausa" se renueva el timestamp para que la
      # ventana siga viva.
      # La UNICA forma de cortar es "silencio": detiene el vigilante y limpia el
      # estado.
      if [ "$_ms" = "pausa" ]; then
        # OJO: en SimpMusic se RESPETA la pausa manual (Leandro pausa y no
        # quiere que se le vuelva a prender). Antes se renovaba el timestamp y
        # el vigilante reanudaba igual.
        if [ "${REPRODUCTOR:-simpmusic}" = "simpmusic" ]; then
          sleep 1
          continue
        fi
        _est_set "$(date +%s)"
        _ms="$(date +%s)"
      fi
      # QUE se pidio (lo deja marcar_play_manual en el archivo de estado).
      _ped_v="$(_est_get_tema)"
      if [ -n "$_ms" ] && [ $(( $(date +%s) - _ms )) -lt 600 ]; then
        if [ "${REPRODUCTOR:-mpv}" = "strawberry" ]; then
          _reanudar_strawberry
        elif [ "${REPRODUCTOR:-simpmusic}" = "kreate" ]; then
          # KREATE: se reanuda con la misma cascada (media_session dispatch),
          # pero el chequeo es sobre SU paquete, no el de RiPlay. Sin esto el
          # vigilante miraba `$APP` (RiPlay) y Kreate quedaba pausado para
          # siempre cuando la PWA le sacaba el audio.
          _pk_k="$(_kreate_pkg 2>/dev/null)"
          if [ -n "$_pk_k" ] && ! _pkg_sonando "$_pk_k"; then
            # ANTES de mandar play: ¿lo que tiene cargado es lo que pedimos?
            # Si es OTRO tema (uno viejo de la cola), NO se reanuda: se deja
            # que el script abra el correcto. Mandar play a ciegas era lo que
            # ponia a sonar un tema que nadie pidio.
            _t_act="$(_pkg_tema_actual "$_pk_k")"
            if [ -n "$_t_act" ] && [ -n "$_ped_v" ] && ! _tema_coincide "$_ped_v" "$_t_act"; then
              _tc=$(printf '%s' "$_t_act" | cut -c1-40)
              _pc=$(printf '%s' "$_ped_v" | cut -c1-30)
              log "   vigilante: sono '$_tc' pero pediste '$_pc': no reanudo"
            else
              _reanudar_riplay "$_pk_k"
            fi
          fi
        elif [ "${REPRODUCTOR:-simpmusic}" = "levyra" ]; then
          # LEVYRA: el vigia SOLO reanuda si esta pausado. Antes aca estaba el
          # bloque de "reproducir_levyra", que corre EN EL LOOP (cada segundo):
          # abria Levyra una y otra vez -> "empieza a abrir en loop".
          _pk_l="$(_levyra_pkg 2>/dev/null)"
          if [ -n "$_pk_l" ] && ! _levyra_sonando; then
            _reanudar_riplay "$_pk_l"
          fi
      elif [ "${REPRODUCTOR:-simpmusic}" = "simpmusic" ]; then
          # SIMPMUSIC: se PAUSA solo cuando la PWA toma el micro (Android le da
          # el AUDIO FOCUS a una sola app y SimpMusic obedece el
          # AUDIOFOCUS_LOSS_TRANSIENT). Leandro: *"que se fuerce el autoplay
          # continuo como teniamos"*. Se reanuda con MEDIA_PLAY.
          if ! _pkg_sonando "$APP" 2>/dev/null; then
            timeout 4 input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1
          fi
        elif ! _riplay_sonando; then
          _reanudar_riplay
        fi
      fi
      _micro_antes="$_micro"
      # SimpMusic se pausa al instante cuando el micro toma el foco; con 2 s se
      # notaba el corte. 1 s en modo simpmusic.
      if [ "${REPRODUCTOR:-simpmusic}" = "simpmusic" ]; then sleep 1; else sleep 2; fi
    done
  ) >/dev/null 2>&1 &
  VIGIA_PID=$!
  log "   vigilante activo (reanuda RiPlay SOLO si lo pauso Android)"
}

# Pausa/reanuda desde el celular (o desde la voz) sin que el vigilante lo pise.
# PAUSA_MANUAL tambien va al ARCHIVO: el vigilante corre en un subshell y NO ve
# las variables del padre. Con la variable sola, "pausa" no le llegaba y seguia
# reanudando (o al reves).
PAUSA_MANUAL=0
marcar_pausa_manual() { PAUSA_MANUAL=1; _est_set "pausa"; log "   pausa manual: el vigilante no reanuda"; }
marcar_play_manual()   { PAUSA_MANUAL=0; _est_set "$(date +%s)"; }

detener_vigia() {
  [ -n "${VIGIA_PID:-}" ] || return 0
  VIGIA_ACTIVO=0
  kill "$VIGIA_PID" 2>/dev/null
  VIGIA_PID=""
}

bajar_a_publica() {
  # $1 = consulta. Baja a /sdcard/Music en SEGUNDO PLANO y avisa el estado.
  CONSULTA="$1"
  command -v yt-dlp >/dev/null 2>&1 || true
  command -v python3 >/dev/null 2>&1 || { log "   falta python3"; return 1; }
  VID="$(resolver_id "$CONSULTA")"
  [ -z "$VID" ] && { log "   no encontre el tema"; return 1; }
  log "   id: $VID"
  reportar id 1 "$VID"

  _dir="$(carpeta_publica)"
  if [ -z "$_dir" ]; then
    log "   NO tengo acceso a /sdcard/Music"
    log "   corre una vez:  termux-setup-storage"
    reportar abrir 0 "sin acceso a /sdcard/Music"
    return 1
  fi

  # Ya bajado? (el archivo puede tener cualquier extension)
  _ya=""
  for _c in "$_dir/vera_$VID".m4a "$_dir/vera_$VID".webm \
            "$_dir/vera_$VID".opus "$_dir/vera_$VID".mka; do
    [ -s "$_c" ] && { _ya="$_c"; break; }
  done
  if [ -n "$_ya" ]; then
    log "   ya estaba bajado: $(basename "$_ya")"
    _bytes=$(wc -c < "$_ya" 2>/dev/null || echo 0)
    if [ "${_bytes:-0}" -lt 50000 ]; then
      log "   el archivo esta incompleto (${_bytes} bytes): lo vuelvo a bajar"
      rm -f "$_ya"
      _ya=""
    fi
  fi
  if [ -n "$_ya" ]; then
    _est_set "$(date +%s)"
    if ! indexar "$_ya"; then
      log "   esta en el celu pero NO en MediaStore (falta termux-api)"
      reportar abrir 0 "sin indexar: falta termux-api"
      return 1
    fi
    # En modo biblioteca NO se abre nada: el archivo queda listo para que
    # Music Assistant lo lea por el bridge de RiPlay.
    if [ "${SOLO_BIBLIOTECA:-0}" != "1" ]; then
      arrancar_riplay "$_ya"
      iniciar_vigia
      reportar abrir 1 "riplay-media $VID (ya estaba)"
    else
      reportar abrir 1 "biblioteca $VID (ya estaba)"
    fi
    return 0
  fi

  log "   bajando en 2do plano a $_dir ..."
  log "   (podes pedir 'silencio' o cambiar de tema mientras baja)"
  descargar_async "$VID" "$_dir"
  log "   bajando..."

  _t0=$(date +%s)
  while ! descarga_terminada; do
    if [ $(( $(date +%s) - _t0 )) -gt 180 ]; then
      log "   la descarga supero 180s: la aborto"
      kill "$DL_PID" 2>/dev/null; DL_PID=""
      tail -4 "$HOME/vera_dl.log" 2>/dev/null | sed 's/^/      /'
      reportar abrir 0 "descarga abortada (180s)"
      return 1
    fi
    sleep 3
  done

  # Python imprime la RUTA del archivo que bajo (ultima linea del log).
  _ruta="$(grep -E '^/.*vera_' "$HOME/vera_dl.log" 2>/dev/null | tail -1)"
  if [ -z "$_ruta" ] || [ ! -s "$_ruta" ]; then
    # por si el log trae otra cosa: busco el archivo a mano
    for _c in "$_dir/vera_$VID".m4a "$_dir/vera_$VID".webm \
              "$_dir/vera_$VID".opus "$_dir/vera_$VID".mka; do
      [ -s "$_c" ] && { _ruta="$_c"; break; }
    done
  fi

  if [ -z "$_ruta" ] || [ ! -s "$_ruta" ]; then
    log "   la descarga FALLO:"
    tail -4 "$HOME/vera_dl.log" 2>/dev/null | sed 's/^/      /'
    reportar abrir 0 "descarga fallo: $(tail -1 "$HOME/vera_dl.log" 2>/dev/null | cut -c1-120)"
    return 1
  fi

  # CHEQUEO FINAL: el archivo tiene que existir DE VERDAD antes de decir
  # "listo". Si el log de python traia una ruta vieja o el archivo quedo en 0
  # bytes, aca se corta y se reporta el fallo (no se miente).
  if [ ! -f "$_ruta" ]; then
    log "   la descarga FALLO: el archivo no existe ($_ruta)"
    tail -4 "$HOME/vera_dl.log" 2>/dev/null | sed 's/^/      /'
    reportar abrir 0 "descarga fallo: archivo inexistente"
    return 1
  fi
  _bytes=$(wc -c < "$_ruta" 2>/dev/null || echo 0)
  if [ "${_bytes:-0}" -lt 50000 ]; then
    # 50 KB es el piso: un tema real pesa megabytes. Menos que eso es un error
    # disfrazado de archivo (pagina de error, preview cortado, 0 bytes).
    log "   la descarga FALLO: el archivo pesa solo ${_bytes} bytes"
    tail -4 "$HOME/vera_dl.log" 2>/dev/null | sed 's/^/      /'
    reportar abrir 0 "descarga fallo: archivo de ${_bytes} bytes"
    return 1
  fi

  _est_set "$(date +%s)"
  # Si no se pudo indexar, el tema NO va a aparecer en RiPlay: hay que decirlo.
  if ! indexar "$_ruta"; then
    log "   el archivo esta ($(basename "$_ruta"), ${_bytes} bytes) pero NO esta en MediaStore"
    reportar abrir 0 "descargado pero sin indexar: falta termux-api"
    return 1
  fi
  log "   listo: $(basename "$_ruta") ($(du -h "$_ruta" 2>/dev/null | cut -f1))"
  if [ "${SOLO_BIBLIOTECA:-0}" = "1" ]; then
    # Sin reproductor: el tema queda en MediaStore y lo reproduce Music
    # Assistant (o el reproductor que elijas). Nada pelea por el audio focus.
    log "   queda en la biblioteca del celu (modo descarga)"
    reportar abrir 1 "biblioteca $VID ($_bytes bytes)"
    return 0
  fi
  arrancar_riplay "$_ruta"
  iniciar_vigia
  reportar abrir 1 "riplay-media $VID"
  return 0
}

_sonando_guardar() {
  # Guarda QUE se esta reproduciendo: {video_id, titulo, t}.
  # Lo lee la app web (via el servidor) para mostrar la portada.
  _vid="$1"; _tit="${2:-}"
  printf '{"video_id":"%s","titulo":"%s","t":%s}\n' \
    "$_vid" "$(printf '%s' "$_tit" | sed 's/"/\\"/g')" "$(date +%s)" \
    > "$HOME/.vera_sonando.json" 2>/dev/null
  reportar sonando 1 "$_vid|$_tit"
}

reproducir_termux() {
  CONSULTA="$1"
  VID="$(resolver_id "$CONSULTA")"
  if [ -z "$VID" ]; then
    log "   no pude encontrar el tema (¿yt-dlp instalado?)"
    reportar id 0 "$CONSULTA"
    return 1
  fi
  log "   id: $VID"
  reportar id 1 "$VID"
  # QUE SUENA (29/11): la app del celular necesita SABER el tema para mostrar
  # la portada. Se guarda el id y el titulo y se reporta al servidor.
  _sonando_guardar "$VID" "$CONSULTA"

  URL_A="$(url_audio "$VID")"
  if [ -z "$URL_A" ]; then
    log "   no pude obtener la URL del audio"
    reportar directa 0 "$VID"
    return 1
  fi
  reportar directa 1 "$VID"
  parar_reproduccion
  termux_despertar

  # LOG en $HOME (en TERMUX /tmp NO ES ESCRIBIBLE: bash fallaba con
  # "Permission denied" ANTES de ejecutar mpv y el tema nunca sonaba).
  _LOG="${HOME:-.}/vera_mpv.log"
  if ! : > "$_LOG" 2>/dev/null; then _LOG="/dev/null"; fi

  if command -v mpv >/dev/null 2>&1; then
    log "   reproduciendo con mpv"
    # --ytdl=no ES CLAVE: sin eso mpv intenta re-resolver la URL con su
    # ytdl_hook y YouTube responde 403 ("Unable to download webpage"). La URL ya
    # la resolvio yt-dlp con la IP del telefono: hay que usarla TAL CUAL.
    # --force-window=no + --no-video: solo audio.
    rm -f "$MPV_SOCK"
    # GUARDO LA URL: "silencio" hace `quit` y mata mpv, asi que despues no hay
    # proceso al que mandarle "reanudar". Con la URL se puede volver a arrancar
    # donde estaba. (Ese era el bug: silencio -> quit -> reanudar no tenia nada.)
    printf '%s\n' "$URL_A" > "$HOME/.vera_mpv.url" 2>/dev/null
    mpv --no-video --no-terminal --ytdl=no --force-window=no \
        --cache=yes --cache-secs=30 --audio-display=no \
        --input-ipc-server="$MPV_SOCK" \
        "$URL_A" >"$_LOG" 2>&1 &
    REPRO_PID=$!
  elif command -v ffplay >/dev/null 2>&1; then
    log "   reproduciendo con ffplay"
    ffplay -nodisp -autoexit -loglevel warning "$URL_A" >"$_LOG" 2>&1 &
    REPRO_PID=$!
  else
    log "   FALTA reproductor:  pkg install mpv"
    reportar abrir 0 "sin mpv/ffplay: pkg install mpv"
    return 1
  fi

  # Verificacion REAL: el proceso tiene que seguir vivo unos segundos. Si murio,
  # es un fallo de verdad (no se dice "sonando").
  sleep 5
  if kill -0 "$REPRO_PID" 2>/dev/null; then
    log "   sonando"
    reportar abrir 1 "mpv $VID"
    return 0
  fi
  log "   el reproductor FALLO:"
  [ -s "$_LOG" ] && tail -3 "$_LOG" 2>/dev/null | sed 's/^/      /'
  reportar abrir 0 "murio: $(grep -iE 'error|forbidden|fail' "$_LOG" 2>/dev/null | head -1 | cut -c1-140)"
  REPRO_PID=""
  return 1
}

# ---------- abrir la app probando VARIAS formas ----------
# Android 10+ bloquea `am start` desde background sin el permiso
# "Mostrar sobre otras apps". Se prueban 4 vias, de la mas directa a la mas
# permisiva, y se devuelve la que anduvo (o "" si ninguna).
abrir_con_alternativas() {
  URL="$1"; PKG="$2"
  # a) am start con -p (filtro de intent normal)
  if am start -a android.intent.action.VIEW -d "$URL" -p "$PKG" \
       >/dev/null 2>&1; then echo "am start -p"; return 0; fi
  # b) am start con la ACTIVITY explicita (saltea el filtro)
  if am start -n "$PKG/.MainActivity" -a android.intent.action.VIEW -d "$URL" \
       >/dev/null 2>&1; then echo "am start -n"; return 0; fi
  # c) monkey: abre la app por el launcher
  if command -v monkey >/dev/null 2>&1; then
    if monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 \
         >/dev/null 2>&1; then echo "monkey"; return 0; fi
  fi
  # d) termux-open-url: Termux elige la app (necesita termux-api)
  if command -v termux-open-url >/dev/null 2>&1; then
    if termux-open-url "$URL" >/dev/null 2>&1; then echo "termux-open-url"; return 0; fi
  fi
  echo ""
  return 1
}

# El permiso que hace falta para lanzar apps desde Termux.
tiene_permiso_overlay() {
  # No hay forma 100% confiable de leerlo desde Termux (el log de la v33 ya
  # decia "no pude comprobarlo"). Se intenta; si no, se asume que si.
  if command -v appops >/dev/null 2>&1; then
    appops get com.termux SYSTEM_ALERT_WINDOW 2>/dev/null \
      | grep -qi "allow" && return 0
  fi
  return 1
}

# ---------- diagnostico ----------
if [ "${1:-}" = "--diag" ]; then
  log "== VERA MUSICA ($VER) =="
  log "server: $SERVER"
  command -v curl >/dev/null 2>&1 || log "FALTA curl"
  command -v am   >/dev/null 2>&1 || log "FALTA termux-api (pkg install termux-api)"
  # REPRODUCTOR: el sonido lo emite TERMUX (no una app), asi sigue de fondo.
  if command -v mpv >/dev/null 2>&1; then
    log "reproductor: mpv"
  elif command -v ffplay >/dev/null 2>&1; then
    log "reproductor: ffplay"
  else
    log "SIN reproductor -> va a usar RiPlay (se pausa al minimizar)"
    log "  para que suene de fondo:  pkg install mpv"
  fi
  command -v yt-dlp >/dev/null 2>&1 && log "yt-dlp: si" || log "yt-dlp: NO (pip install yt-dlp)"
  log "modo: ${REPRODUCTOR:-mpv}"
  log "  mpv        = suena ya, sin interfaz (proceso del sistema)"
  log "  strawberry = GUI en Termux (necesita termux-x11-nightly + strawberry)"
  log "  riplaybuscar= abre el BUSCADOR de RiPlay con el texto (busca con SU motor)"
  log "  riplayurl  = abre el tema en RiPlay por URL (AUTOPLAY real del intent)"
  log "  riplay     = baja el tema y aparece en RiPlay > On device"
  log "  descarga   = solo baja e indexa, SIN abrir reproductor (para Music Assistant)"
  command -v strawberry >/dev/null 2>&1 && log "strawberry: si" || log "strawberry: NO (pkg install strawberry)"
  command -v termux-x11 >/dev/null 2>&1 && log "termux-x11: si" || log "termux-x11: NO (pkg install termux-x11-nightly)"
  command -v termux-media-scan >/dev/null 2>&1 && log "termux-media-scan: si" || log "termux-media-scan: no (pkg install termux-api)"
  if [ -w /sdcard/Music ] 2>/dev/null; then log "/sdcard/Music: escribible"; else log "/sdcard/Music: SIN acceso (corre termux-setup-storage)"; fi
  command -v termux-open >/dev/null 2>&1 && log "termux-open: si" || log "termux-open: NO (pkg install termux-api)"
  command -v termux-wake-lock >/dev/null 2>&1 && log "wake-lock: si" || log "wake-lock: no (pkg install termux-api)"
  if tiene_permiso_overlay; then
    log "permiso 'Mostrar sobre otras apps': OK"
  else
    log "OJO: si la app NO se abre, falta el permiso:"
    log "     Ajustes > Apps > Termux > Mostrar sobre otras apps > Permitir"
    log "     (Android 10+ bloquea lanzar apps desde Termux sin eso)"
  fi
  if detectar_app; then
    log "app de musica (RiPlay): $APP"
  fi
  # PAQUETE QUE USA EL MODO ELEGIDO. Se detecta con las 6 vias de `_kreate_pkg`
  # (no depende de `pm`: en este Termux el servicio package esta caido).
  _pk_d="$(_kreate_pkg 2>/dev/null)"
  if [ -n "$_pk_d" ]; then
    log "app detectada para el modo: $_pk_d"
    case "$_pk_d" in
      me.knighthat.kreate3*)
        log "  -> Kreate3: reproduce ARCHIVOS locales (baja + indexa)" ;;
      me.knighthat.kreate*|it.fast4x.*)
        log "  -> cliente de YouTube Music: reproduce por LINK (no lee archivos)" ;;
    esac
  else
    log "NO pude detectar la app de musica. Esto es lo que hay:"
    listar_apps_audio
    log "  forzala asi: KREATE_PKG=<paquete> REPRODUCTOR=kreate bash $0"
  fi
  # LO QUE IMPORTA PARA LA BIBLIOTECA: `content` es el comando que CONSULTA
  # MediaStore (sin el no se puede verificar el indexado ni armar el content://).
  command -v content >/dev/null 2>&1 \
    && log "content (MediaStore): si" \
    || log "content (MediaStore): NO -> no puedo verificar el indexado"
  log -n "servidor: "; curl -s -m 8 -o /dev/null -w "%{http_code}\n" "$SERVER/salud"
  log -n "cola:     "; curl -s -m 8 "$COLA" | head -c 120; log ""
  log -n "script:   "; curl -s -m 8 -o /dev/null -w "%{http_code}\n" "$SERVER/termux_musica2.sh"
  exit 0
fi

# ---------- elegir Levyra ----------
# Deja el modo guardado y sale. Sin esto no habia forma de activar Levyra desde
# el celular (el modo solo se podia pasar por variable de entorno).
if [ "${1:-}" = "--levyra" ]; then
  printf 'levyra' > "$HOME/.vera_player"
  log "modo guardado: levyra (solo canciones, con autoplay)"
  log "  para volver: bash $0 --simpmusic"
  exit 0
fi
if [ "${1:-}" = "--simpmusic" ]; then
  printf 'simpmusic' > "$HOME/.vera_player"
  log "modo guardado: simpmusic"
  exit 0
fi

# ---------- parar ----------
if [ "${1:-}" = "--parar" ]; then
  log "parando la app de musica..."
  # `am force-stop` NO sirve desde Termux (pide FORCE_STOP_PACKAGES, permiso de
  # sistema): siempre fallaba y el script igual decia "listo". Se usa la via
  # que si funciona: frenar la sesion de media y mandar la app atras.
  _pkp="$(_kreate_pkg 2>/dev/null)"
  timeout 5 cmd media_session dispatch pause >/dev/null 2>&1
  timeout 5 cmd media_session dispatch stop >/dev/null 2>&1
  timeout 4 am broadcast -a android.intent.action.MEDIA_BUTTON \
    --es command 127 >/dev/null 2>&1
  if [ -n "$_pkp" ]; then
    timeout 4 input keyevent KEYCODE_BACK >/dev/null 2>&1
    timeout 4 input keyevent KEYCODE_HOME >/dev/null 2>&1
  fi
  sleep 2
  # SE VERIFICA: si la sesion sigue en PLAYING, no se dice "listo".
  if [ -n "$_pkp" ] && _pkg_sonando "$_pkp"; then
    log "OJO: $_pkp sigue sonando (cerrala a mano o pedi 'silencio' desde Vera)"
    exit 1
  fi
  log "listo (nada sonando)"
  exit 0
fi

# ---------- arranque ----------
log "== VERA MUSICA (RiPlay) $VER =="
if detectar_app; then
  log "app de musica (RiPlay): $APP"
elif [ "${APP_SABIDO:-1}" = "0" ]; then
  # `pm` roto NO significa que la app falte: no se asusta al usuario.
  log "aviso: el servicio 'package' de Android no responde (pm roto)"
  log "        no puedo listar apps; el modo kreate detecta la suya aparte"
else
  log "aviso: no encontre RiPlay/RiMusic (abri la app una vez)"
fi
command -v am >/dev/null 2>&1 || log "  FALTA termux-api (pkg install termux-api)"
# OJO: NO hacer force-stop al arrancar. RiPlay tiene servicio propio y puede
# estar REPRODUCIENDO: cerrarlo al arrancar el script corta el tema (fue un bug
# real). El silencio es un comando aparte (tipo=parar / __parar__).
# REPORTA que reproductor tiene al arrancar (sino, desde el server no hay forma
# de saber si falta mpv: el log del telefono no se ve a la distancia).
# QUE REPRODUCTOR SE VA A USAR (30/11). Antes esto solo miraba mpv/ffplay y
# decia "modo elegido: mpv" aunque el default fuera SimpMusic: confundia el
# diagnostico (Leandro leyo "mpv" y creyo que no usaba la app).
# MODO GUARDADO: `--levyra` / `--simpmusic` lo dejan en ~/.vera_player. Antes
# solo se podia pasar por variable de entorno, asi que al reiniciar el script
# (o el celular) se volvia al default y Levyra dejaba de usarse.
if [ -z "${REPRODUCTOR:-}" ] && [ -f "$HOME/.vera_player" ]; then
  REPRODUCTOR="$(cat "$HOME/.vera_player" 2>/dev/null)"
  [ -n "$REPRODUCTOR" ] && export REPRODUCTOR
fi
REPRO="${REPRODUCTOR:-simpmusic}"
# En modo levyra, APP tiene que ser el paquete de Levyra: el vigia y los
# reportes lo usan para saber que app es. Antes quedaba vacio y `iniciar_vigia`
# se volvia sin hacer nada (el audio focus de Vera no se reanudaba).
if [ "${REPRODUCTOR:-simpmusic}" = "levyra" ] && [ -z "${APP:-}" ]; then
  APP="$(_levyra_pkg)"
  [ -n "$APP" ] && export APP
fi
if [ "$REPRO" = "simpmusic" ]; then
  if [ -n "${APP:-}" ]; then
    reportar reproductor 1 "simpmusic ($APP)"
  else
    reportar reproductor 0 "simpmusic: no pude confirmar el paquete"
  fi
elif [ "$REPRO" = "levyra" ]; then
  if [ -n "${APP:-}" ]; then
    reportar reproductor 1 "levyra ($APP)"
  else
    reportar reproductor 0 "levyra: no pude confirmar el paquete"
  fi
elif command -v mpv >/dev/null 2>&1; then
  REPRO="mpv"; reportar reproductor 1 "mpv"
elif command -v ffplay >/dev/null 2>&1; then
  REPRO="ffplay"; reportar reproductor 1 "ffplay"
else
  reportar reproductor 0 "FALTA mpv: pkg install mpv"
fi
command -v yt-dlp >/dev/null 2>&1 && reportar ytdlp 1 "ok"   || reportar ytdlp 0 "no hace falta con simpmusic"
log "modo elegido: $REPRO (app: ${APP:-ninguna})"
if [ "$REPRO" != "simpmusic" ] && command -v mpv >/dev/null 2>&1; then
  log "  (mpv tambien esta disponible, pero el default es SimpMusic)"
fi
# DIAGNOSTICO del modo kreate: decir de una vez que app se va a usar.
if [ "${REPRODUCTOR:-simpmusic}" = "kreate" ]; then
  _pk_diag="$(_kreate_pkg 2>/dev/null)"
  if [ -n "$_pk_diag" ]; then
    log "app para kreate: $_pk_diag"
    case "$_pk_diag" in
      me.knighthat.kreate3*)
        log "   Kreate3: bajo el tema y lo abro como ARCHIVO (no depende de YouTube)" ;;
      *)
        log "   cliente de YouTube Music: abro el tema por LINK (no lee archivos)" ;;
    esac
  else
    # NO se abre la app para detectar (eso arrancaba la cola vieja: bug 29/11).
    # El paquete se resuelve recien cuando pidas un tema.
    log "aviso: no pude leer el paquete con 'pm' (servicio caido)."
    log "       lo detecto sola cuando pidas un tema."
    log "       si falla, forzalo: KREATE_PKG=<paquete> REPRODUCTOR=kreate bash $0"
  fi
fi
# ARRANQUE EN SILENCIO (30/11): Leandro: *"tiene que arrancar en silencio"*.
# Antes decia "sin tocar lo que este sonando" y si habia un tema de la vez
# anterior, SEGUIA SONANDO al arrancar. Ahora se corta al arrancar.
# Se usa el MISMO mecanismo que el comando "silencio" (mpv + /mudo.mp3): no
# necesita permisos (matar la app desde Termux es imposible).
if [ "${ARRANCAR_EN_SILENCIO:-1}" = "1" ]; then
  log "arranque en silencio: corto lo que este sonando"
  timeout 5 cmd media_session dispatch pause >/dev/null 2>&1
  timeout 5 cmd media_session dispatch stop >/dev/null 2>&1
  _mudo_url="$SERVER/mudo.mp3"
  # mpv: cargar el silencio reemplaza el tema.
  if command -v mpv >/dev/null 2>&1; then
    timeout 8 am start -a android.intent.action.VIEW -d "$_mudo_url" \
      -t "audio/*" -p is.xyz.mpv >/dev/null 2>&1
  fi
  # Cualquier reproductor: un PLAY/PAUSE explicito no molesta si no hay nada.
  timeout 4 input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1
  sleep 1
fi
log "escuchando (cada 2s) | server: $SERVER"

# ARRANQUE "ALERTA": el script queda ESCUCHANDO la cola y NO abre nada.
# NO se abre la app ni se busca nada al arrancar: cada cosa se hace cuando el
# usuario la pide. (Antes estaba ABRIR_APP=1 por defecto y abria la PWA sola:
# "eso lo puso automatico" -> estaba mal.)
# SE SACO EL ARRANQUE AUTOMATICO (06/12): Leandro: "sacale lo de que abre
# automatico... empieza a abrir en loop". Ya no hay NINGUNA forma de que el
# script abra una app al arrancar: solo abre cuando pides un tema.
# (Antes existia ABRIR_APP=1 y, ademas, el bloque de Levyra estaba metido DENTRO
# del vigia, que corre cada segundo -> abria en loop.)
log "listo: esperando pedidos (no abro nada hasta que pidas)"
# En modo riplay el vigilante arranca YA: si RiPlay ya estaba sonando de antes,
# tambien hay que reanudarlo cuando la PWA tome el micro.
case "${REPRODUCTOR:-simpmusic}" in riplay|riplayurl|riplaybuscar|strawberry|kreate|simpmusic|levyra) iniciar_vigia ;; esac

# ---------- bucle ----------
# FLUJO SIMPLE Y UNICO: la cola manda. Hay UN solo camino:
#   pedido -> (silencio?  cortar) | (tema?  mpv) | (fallo?  avisar)
# Cada pedido se identifica por su `t` (timestamp del item), NO por el texto del
# comando: antes se comparaba el comando contra ULTIMO y, si el tema fallaba, el
# mismo comando quedaba ignorado PARA SIEMPRE (la cola se trababa y "prometia
# sin sonar").
ULTIMO_T=""
REPRO_PID=""
FALLOS_SEGUIDOS=0

get_campo() {
  # $1 = campo del primer pendiente ("t", "consulta", "comando")
  # OJO (30/11): se llamaba 3 veces por pedido = 3 procesos python. Ahora
  # `_leer_campos` los saca TODOS de una sola vez.
  case "$1" in
    t) printf '%s' "${_C_T:-}" ;;
    consulta) printf '%s' "${_C_CONSULTA:-}" ;;
    comando) printf '%s' "${_C_COMANDO:-}" ;;
    *) printf '' ;;
  esac
}

_leer_campos() {
  # Saca t / consulta / comando del primer pendiente en UN SOLO python.
  eval "$(printf '%s' "$RESP" | python3 -c "
import json,sys,shlex
try:
    d=json.load(sys.stdin); p=(d.get('pendientes') or [])
    if p:
        for k in ('t','consulta','comando','video_id'):
            v=p[0].get(k,'')
            print('_C_%s=%s' % (k.upper(),
                  shlex.quote('' if v is None else str(v))))
except Exception:
    pass
" 2>/dev/null)"
}

marcar_hecho() {
  curl -s -m 8 --get --data-urlencode "hecho=$1" "$COLA" >/dev/null 2>&1
}

# Reporto la version al arrancar: asi se puede comprobar desde el server que el
# telefono corra ESTE codigo y no una copia vieja.
reportar version 1 "$VER"

# POSICION DEL TEMA (29/11): cada 5 s se le pregunta a mpv por socket en que
# minuto va y cuanto dura, y se reporta. Asi la app puede mostrar "Playing ·
# 1:23 / 4:56" en vez de solo el titulo.
_ULT_POS_T=0
_reportar_posicion() {
  # OJO (30/11): antes hacia TRES `mpv_cmd` = TRES procesos python cada 5 s.
  # En un celular eso come CPU y FRENA mpv (el tema tardaba en arrancar).
  # Ahora las 3 propiedades van en UNA SOLA conexion al socket.
  [ -S "$MPV_SOCK" ] || return 0
  _ahora=$(date +%s)
  [ $(( _ahora - _ULT_POS_T )) -lt 5 ] && return 0
  _ULT_POS_T="$_ahora"
  _r="$(timeout 6 python3 "$HOME/.vera_pos.py" "$MPV_SOCK" 2>/dev/null)"
  [ -z "$_r" ] && return 0
  reportar posicion 1 "$_r"
}

# El lector de posicion vive en un .py aparte: asi NO se anida un heredoc
# dentro de otro (eso rompio el script el 30/11).
_crear_lector_pos() {
  cat > "$HOME/.vera_pos.py" <<'PY'
import json, socket, sys
try:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(3)
    s.connect(sys.argv[1])
    out = {}
    for i, prop in enumerate(("time-pos", "duration", "pause")):
        s.sendall(json.dumps({"command": ["get_property", prop],
                              "request_id": i}).encode() + b"\n")
        buf = b""
        while b"\n" not in buf:
            buf += s.recv(400)
        try:
            d = json.loads(buf.split(b"\n")[0].decode())
            out[prop] = d.get("data")
        except Exception:
            pass
    print("%d/%d/%d" % (int(out.get("time-pos") or 0),
                        int(out.get("duration") or 0),
                        1 if out.get("pause") else 0))
except Exception:
    sys.exit(1)
PY
}
_crear_lector_pos

while true; do
  # Si murio mpv (se corto el tema o lo mataron), lo damos por terminado.
  if [ -n "$REPRO_PID" ] && ! kill -0 "$REPRO_PID" 2>/dev/null; then
    REPRO_PID=""
  fi
  # Mientras suena algo, se reporta la posicion (barra de progreso de la app).
  [ -n "$REPRO_PID" ] && _reportar_posicion

  RESP="$(curl -s -m 8 "$COLA" 2>/dev/null)"
  if [ -z "$RESP" ]; then sleep 3; continue; fi

  _C_T=""; _C_CONSULTA=""; _C_COMANDO=""; _C_VIDEO_ID=""
  _leer_campos
  T="$_C_T"
  [ -z "$T" ] && { sleep 2; continue; }          # cola vacia
  [ "$T" = "$ULTIMO_T" ] && { sleep 2; continue; } # ya procesado

  ULTIMO_T="$T"
  CMD="$(get_campo comando)"
  CONSULTA="$(get_campo consulta)"

  case "$CONSULTA" in
    __pausa__)
      log "-> pausa (manual: el vigilante NO reanuda)"
      marcar_pausa_manual
      # MODO mpv: pausa por SOCKET (con keyevent no se pausa un proceso).
      case "${REPRODUCTOR:-simpmusic}" in
        mpv|"")
          if mpv_control pausar; then
            log "   pausado por socket (mpv)"
            marcar_hecho "$CMD"
            reportar pausa 1 "pausado (mpv socket)"
            continue
          fi
          ;;
      esac
      timeout 5 input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1
      timeout 5 input keyevent 127 >/dev/null 2>&1
      marcar_hecho "$CMD"
      reportar pausa 1 "pausa manual"
      ;;
    __reanudar__)
      log "-> reanudar"
      marcar_play_manual
      # MODO mpv: se reanuda por el SOCKET (los keyevent NO le llegan a un
      # proceso de Termux). Ese era el bug de "reanudar falla".
      case "${REPRODUCTOR:-simpmusic}" in
        mpv|"")
          if mpv_control reanudar; then
            log "   reanudado por socket (mpv)"
            marcar_hecho "$CMD"
            reportar pausa 1 "reanudado (mpv socket)"
            continue
          fi
          # NO hay mpv vivo (tipicamente porque antes se pidio "silencio", que
          # hace quit y mata el proceso). Se vuelve a arrancar con la URL
          # guardada, retomando donde iba.
          if _reanudar_mpv_desde_cero; then
            log "   reanudado (mpv nuevo, desde la posicion guardada)"
            marcar_hecho "$CMD"
            reportar pausa 1 "reanudado (mpv nuevo)"
            continue
          fi
          log "   no hay nada para reanudar (no hay mpv ni URL guardada)"
          marcar_hecho "$CMD"
          reportar pausa 0 "no hay nada que reanudar"
          continue
          ;;
      esac
      # REANUDAR: mismo camino que el vigilante (varias vias), y se CONFIRMA.
      # Antes mandaba UN solo keyevent y avisaba "ok" sin verificar: si el
      # keyevent no le llegaba (pasa seguido), Vera decia "sigo" y no sonaba.
      _reanudar_riplay
      sleep 2
      if _riplay_sonando; then
        log "   reanudado (confirmado)"
        marcar_hecho "$CMD"
        reportar pausa 1 "reanudado (confirmado)"
      else
        log "   no pude confirmar que reanude"
        marcar_hecho "$CMD"
        reportar pausa 0 "no confirmo reanudacion"
      fi
      ;;
    __volumen__*)
      log "-> volumen"
      _v="$(printf '%s' "$CMD" | grep -oE '[0-9]+' | head -1)"
      if mpv_control volumen "${_v:-80}"; then
        log "   volumen ${_v:-80} por socket (mpv)"
        marcar_hecho "$CMD"
        reportar volumen 1 "${_v:-80}"
      else
        marcar_hecho "$CMD"
        reportar volumen 0 "mpv no responde"
      fi
      ;;
    __parar__|__silencio__)
      log "-> silencio"
      detener_vigia
      if [ "${APP_ES_MPV:-0}" = "1" ]; then
        # GUARDO DONDE IBA antes de matarlo: asi "reanudar" retoma ahi y no
        # desde el principio. (`quit` mata mpv: sin esto se pierde la posicion.)
        _p="$(mpv_cmd '["get_property","time-pos"]' 2>/dev/null | \
              sed -n 's/.*"data":\([0-9.]*\).*/\1/p')"
        if [ -n "$_p" ]; then
          printf '%s\n' "$_p" > "$HOME/.vera_mpv.pos" 2>/dev/null
          log "   posicion guardada: ${_p}s"
        fi
        mpv_control parar >/dev/null 2>&1
        _est_set ""
        parar_reproduccion
      else
        # SIMPMUSIC: no se mata la app (perderia la cola). Se PAUSA por
        # MediaSession y, si no obedece, se manda PAUSA otra vez.
        timeout 4 input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1
        sleep 1
        timeout 4 input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1
        log "   pausa enviada por MediaSession (SimpMusic)"
        _est_set ""
      fi
      # ANTES reportaba exito SIEMPRE: decia "listo, silencio" y la musica
      # seguia. Ahora se verifica que de verdad no quede nada sonando.
      sleep 1
      if _sigue_sonando; then
        log "   SIGUE SONANDO: reintento matando por PID"
        pkill -f "input-ipc-server=$MPV_SOCK" >/dev/null 2>&1
        sleep 1
      fi
      if _sigue_sonando; then
        log "   no pude callarlo (mpv sigue vivo)"
        marcar_hecho "$CMD"
        reportar silencio 0 "mpv sigue sonando"
      else
        log "   silencio confirmado"
        marcar_hecho "$CMD"
        reportar silencio 1 "mpv detenido"
      fi
      ;;
    *)
      # CORREGIR LO MAL OIDO antes de buscar: el ASR escucha "the thrill is
      # FINE de bb king" y el catalogo no lo encuentra. `corregir_temas.py` tiene
      # la tabla de lo que el oido transcribe mal (medido, no inventado).
      _dir_ct="$(cd "$(dirname "$0")" 2>/dev/null && pwd)"
      for _ct in "$_dir_ct/corregir_temas.py" "$HOME/corregir_temas.py"; do
        if [ -f "$_ct" ]; then
          _nueva="$(timeout 15 python3 -c "
import sys
sys.path.insert(0, '$(dirname "$_ct")')
import corregir_temas as c
print(c.corregir_tema(sys.argv[1]))
" "$CONSULTA" 2>/dev/null)"
          if [ -n "$_nueva" ] && [ "$_nueva" != "$CONSULTA" ]; then
            log "   oido: \"$CONSULTA\" -> \"$_nueva\""
            CONSULTA="$_nueva"
          fi
          break
        fi
      done
      log "-> ${CONSULTA:-pedido}"
      # ---- QUIEN REPRODUCE: mpv (UNICO CAMINO) ----
      # mpv emite el audio desde Termux: es un proceso del sistema, no depende de
      # ninguna app de Android, asi que minimizar o cambiar de app NO lo pausa.
      #
      # POR QUE NO RIPLAY: se probo bajar el archivo y abrirlo en RiPlay y NO
      # FUNCIONA. Verificado en su AndroidManifest: RiPlay NO declara
      # mimeType="audio/*" ni scheme="file"/"content", y su MainActivity solo
      # entiende links de YouTube ("watch"/"youtu.be"). Al abrirle un archivo
      # Android muestra el selector de apps y RiPlay no aparece. No se puede
      # arreglar desde afuera.
      # MODO:
      #   mpv (default) -> suena YA, desde Termux. Proceso del sistema.
      #   kreate        -> IGUAL que riplay (baja + indexa) pero ademas lo ABRE con
#                    intent en Kreate, que SI acepta archivos -> autoplay REAL.
#                    Es el modo recomendado para "poneme <tema>" con archivo
#                    local y que el vigilante lo reanude solo.
#   riplay        -> baja el archivo a /sdcard/Music y lo INDEXA en
      #                    MediaStore: aparece en RiPlay > "On device" y lo
      #                    tocas ahi con su propio player. NO abre solo: es una
      #                    lista. Verificado en el codigo de RiPlay (su pagina
      #                    On device consulta MediaStore.Audio.Media).
      if [ "${REPRODUCTOR:-simpmusic}" = "kreate" ]; then
        # KREATE: depende de QUE app haya.
        #   Kreate3 (beta)  -> baja el tema, lo indexa y le pasa el ARCHIVO.
        #   Kreate v2/RiPlay-> cliente de YouTube Music: se le pasa el LINK
        #                      (NO acepta archivos por intent: verificado en su
        #                      manifest y en MainActivity).
        # Igual queda una copia en /sdcard/Music para la biblioteca.
        marcar_play_manual
        # GUARDAR QUE PIDIO: el vigilante lo usa para no reanudar un tema VIEJO.
        _est_set_tema "$CONSULTA"
        _ok_rep=0
        reproducir_kreate "$CONSULTA" && _ok_rep=1
      elif [ "${REPRODUCTOR:-mpv}" = "strawberry" ]; then
        marcar_play_manual
        _ok_rep=0
        reproducir_strawberry "$CONSULTA" && _ok_rep=1
      elif [ "${REPRODUCTOR:-mpv}" = "riplaybuscar" ]; then
        marcar_play_manual
        _ok_rep=0
        reproducir_riplay_buscar "$CONSULTA" && _ok_rep=1
      elif [ "${REPRODUCTOR:-simpmusic}" = "levyra" ]; then
        # LEVYRA (aca SI: este bloque corre UNA VEZ por pedido, no en el loop).
        marcar_play_manual
        _est_set_tema "$CONSULTA"
        _ok_rep=0
        reproducir_levyra "$CONSULTA" && _ok_rep=1
        # Si no hay CANCION (solo video), se cae a SimpMusic para no quedar mudo.
        if [ "$_ok_rep" != "1" ]; then
          log "   levyra no la tiene como cancion -> pruebo SimpMusic"
          reproducir_simpmusic "$CONSULTA" && _ok_rep=1
        fi
      elif [ "${REPRODUCTOR:-simpmusic}" = "simpmusic" ]; then
        marcar_play_manual
        _ok_rep=0
        reproducir_simpmusic "$CONSULTA" && _ok_rep=1
      elif [ "${REPRODUCTOR:-simpmusic}" = "riplayurl" ]; then
        marcar_play_manual
        _ok_rep=0
        reproducir_riplay_url "$CONSULTA" && _ok_rep=1
      elif [ "${REPRODUCTOR:-mpv}" = "descarga" ]; then
        # Solo baja e indexa: NO abre ningun reproductor. Pensado para que el
        # tema aparezca en la libreria de RiPlay y lo suene Music Assistant.
        marcar_play_manual
        _ok_rep=0
        SOLO_BIBLIOTECA=1 bajar_a_publica "$CONSULTA" && _ok_rep=1
      elif [ "${REPRODUCTOR:-mpv}" = "riplay" ]; then
        marcar_play_manual
        _ok_rep=0
        bajar_a_publica "$CONSULTA" && _ok_rep=1
      else
        _ok_rep=0
        reproducir_termux "$CONSULTA" && _ok_rep=1
      fi
      if [ "$_ok_rep" = "1" ]; then
        marcar_hecho "$CMD"
        FALLOS_SEGUIDOS=0
        # En modo descarga NO suena nada todavia: el tema queda en la
        # biblioteca y lo reproduce Music Assistant. Decir "sonando" ahi
        # seria mentirle a Leandro.
        if [ "${REPRODUCTOR:-mpv}" = "descarga" ]; then
          log "   listo: quedo en la biblioteca (no lo abri, lo suena Music Assistant)"
        else
          log "   sonando"
        fi
      else
        FALLOS_SEGUIDOS=$((FALLOS_SEGUIDOS+1))
        log "   NO pude reproducir (fallo $FALLOS_SEGUIDOS)"
        # Se marca hecho IGUAL: si no, se reintenta en loop y la cola se traba.
        # El fallo queda REPORTADO para poder verlo desde el server.
        marcar_hecho "$CMD"
        reportar tema 0 "$CONSULTA"
      fi
      ;;
  esac

  sleep 1
done
