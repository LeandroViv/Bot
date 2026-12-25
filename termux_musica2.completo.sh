#!/data/data/com.termux/files/usr/bin/bash
# VERA MUSICA — MPV. Escucha la cola del servidor y la reproduce en el celular.
#
# v2026-11-30-mpv-simpmusic
#
# Uso:
#   bash termux_musica2.sh                    (arranca el bucle de la cola)
#   bash termux_musica2.sh --simpmusic        (lo pendiente, en SimpMusic, y sale)
#   bash termux_musica2.sh --simpmusic blues  (busca eso y lo abre en SimpMusic)
#   bash termux_musica2.sh --instalar-mpv     (baja el APK de mpv-android)
#   bash termux_musica2.sh --probar blues     (muestra la URL y el intent de Android)
#   bash termux_musica2.sh --diag             (que falta)
#   bash termux_musica2.sh --parar            (prueba el silencio)
#   SERVER=https://... bash termux_musica2.sh
#
# REQUISITOS EN EL CELU (una sola vez):
#   1. mpv-android instalado (paquete is.xyz.mpv).
#   2. mpv -> Ajustes -> "Ignore audio focus"          (si no, se corta al hablar)
#   3. mpv -> Ajustes -> Background playback = audio-only
#   4. mpv -> Ajustes -> "Play new files immediately"  (si no, el silencio se
#      AGREGA al final de la lista en vez de cortar)
#   5. pkg install python yt-dlp deno                  (para buscar en YouTube)
set -u
VER="v2026-12-01h-simpmusic"

SERVER="${SERVER:-https://work-2-hnpniskyspmekcyb.prod-runtime.all-hands.dev}"
# OJO: en Termux /tmp puede dar "Permission denied". El log de yt-dlp va a $HOME.
ERRF="${TMPDIR:-$HOME}/.vera_ytdlp.err"
COLA="$SERVER/musica"
MPV_PKG="is.xyz.mpv"
SIMP_PKG="com.maxrave.simpmusic"   # SimpMusic (cliente de YouTube Music)
# REPRODUCTOR: mpv aguanta el microfono abierto; SimpMusic se auto-baja
# (responde al ducking de Android). Se recuerda en ~/.vera_player.
PLAYER="${PLAYER:-$(cat "$HOME/.vera_player" 2>/dev/null || echo mpv)}"

log() { printf '%s\n' "$*"; }

# ---------- auto-actualizacion ----------
if [ "${VERA_NO_UPDATE:-0}" != "1" ] && [ "${1:-}" != "--diag" ]; then
  REMOTO="$(curl -sL -m 10 "$SERVER/termux_musica2.sh" 2>/dev/null \
            | grep -m1 '^VER="' | cut -d'"' -f2)"
  if [ -n "$REMOTO" ] && [ "$REMOTO" != "$VER" ]; then
    log "version nueva ($REMOTO) -> actualizando..."
    if curl -sL -m 20 "$SERVER/termux_musica2.sh" -o "$0.nuevo" 2>/dev/null \
       && [ -s "$0.nuevo" ]; then
      mv "$0.nuevo" "$0"
      log "listo. re-lanzando..."
      exec env VERA_NO_UPDATE=1 bash "$0" "$@"
    fi
    rm -f "$0.nuevo"
  fi
fi

# ---------- utilidades ----------
hay() { command -v "$1" >/dev/null 2>&1; }

reportar() {  # reportar <que> <ok> <detalle>
  curl -sL -m 6 --get \
    --data-urlencode "que=$1" --data-urlencode "ok=$2" \
    --data-urlencode "detalle=$3" "$SERVER/reporte" >/dev/null 2>&1
}

# ---------- mpv ----------
# El intent TIENE que ser MPVActivity con -p (paquete). Con `-n is.xyz.mpv/.MainActivity`
# se abre el SELECTOR de archivos, no el reproductor.
# La URL de googlevideo no tiene extension: sin `-t audio/*` el filtro no matchea.
mpv_instalado() {
  # TRAMPA: `pm list packages | grep is.xyz.mpv` puede no verlo (multi-usuario,
  # otro nombre de paquete, o pm no disponible). Se prueban varias vias.
  local p
  for p in is.xyz.mpv is.xyz.mpv.debug org.mpv.mpv com.mpv.mpv; do
    if pm list packages 2>/dev/null | grep -q "$p"; then return 0; fi
    if cmd package list packages 2>/dev/null | grep -q "$p"; then return 0; fi
    if dumpsys package "$p" 2>/dev/null | head -1 | grep -q "Package"; then return 0; fi
  done
  # Ultima: ver si Android tiene QUIEN atienda un audio.
  if cmd package resolve-activity --brief -a android.intent.action.VIEW \
       -t 'audio/*' 2>/dev/null | grep -qi mpv; then return 0; fi
  return 1
}

simp_instalado() {
  local p
  for p in com.maxrave.simpmusic com.maxrave.simpmusic.debug; do
    if pm list packages 2>/dev/null | grep -q "$p"; then return 0; fi
    if cmd package list packages 2>/dev/null | grep -q "$p"; then return 0; fi
    if dumpsys package "$p" 2>/dev/null | head -1 | grep -q "Package"; then return 0; fi
  done
  return 1
}

# SimpMusic abre links de YouTube Music (music.youtube.com/watch?v=ID).
simp_play() {  # simp_play <video_id|url>
  local obj="$1"
  case "$obj" in
    http*) : ;;
    *) obj="https://music.youtube.com/watch?v=$obj" ;;
  esac
  AM_OUT="$(am start -a android.intent.action.VIEW -d "$obj" -p "$SIMP_PKG" 2>&1)"
  if printf '%s' "$AM_OUT" | grep -qiE "error|exception|not found|unable"; then
    AM_OUT="$(am start -a android.intent.action.VIEW -d "$obj" 2>&1)"
  fi
  printf '%s' "$AM_OUT" | grep -qiE "error|exception|not found|unable" && {
    log "  am dijo: $(printf '%s' "$AM_OUT" | head -2 | tr '\n' ' ')"
    return 1
  }
  return 0
}

# Reproduce con el reproductor elegido. Con SimpMusic alcanza el video_id
# (no hace falta resolver la URL con yt-dlp): abre el tema en la app.
reproducir() {  # reproducir <consulta> <video_id>
  local consulta="$1" vid="${2:-}"
  if [ "$PLAYER" = "simpmusic" ] && simp_instalado; then
    if [ -n "$vid" ]; then
      log "  SimpMusic: $vid"
      simp_play "$vid" && return 0
      log "  SimpMusic no abrio; pruebo mpv"
    else
      log "  (sin video_id de YouTube Music: no puedo abrir SimpMusic)"
    fi
  fi
  local url
  url="$(buscar "$consulta" "$vid")"
  [ -z "$url" ] && return 1
  log "-> $consulta"
  mpv_play "$url"
}

mpv_play() {  # mpv_play <url> -> 0 si Android acepto abrir mpv
  am force-stop "$MPV_PKG" >/dev/null 2>&1
  sleep 1
  AM_OUT="$(am start -a android.intent.action.VIEW -d "$1" -t 'audio/*' \
              -p "$MPV_PKG" 2>&1)"
  if printf '%s' "$AM_OUT" | grep -qiE "error|exception|not found|unable"; then
    # Sin -p, por si el paquete cambio de nombre en alguna version.
    AM_OUT="$(am start -a android.intent.action.VIEW -d "$1" -t 'audio/*' 2>&1)"
  fi
  printf '%s' "$AM_OUT" | grep -qiE "error|exception|not found|unable" && {
    log "  am dijo: $(printf '%s' "$AM_OUT" | head -2 | tr '\n' ' ')"
    return 1
  }
  return 0
}

# Para PARAR no se puede matar mpv desde Termux (force-stop pide permisos de
# sistema). Se le carga 30 s de silencio real con el MISMO intent: si esta
# "Play new files immediately", reemplaza el tema al instante.
mpv_parar() {
  mpv_play "$SERVER/mudo.mp3"
}

# ---------- busqueda ----------
_ytdlp() {  # _ytdlp <url> -> imprime la URL de audio (o vacio)
  local objetivo="$1" salida err
  # Se prueban varios "clientes" de YouTube: si uno esta bloqueado, otro anda.
  for cliente in "" "android_vr" "tv_embedded" "ios"; do
    local extra=""
    [ -n "$cliente" ] && extra="--extractor-args youtube:player_client=$cliente"
    # shellcheck disable=SC2086
    salida="$(yt-dlp -g --no-warnings --js-runtimes deno $extra \
                -f "bestaudio/best" "$objetivo" 2>"$ERRF" | head -1)"
    if [ -n "$salida" ]; then
      YT_ERR=""
      printf '%s\n' "$salida"
      return 0
    fi
    err="$(tail -2 "$ERRF" 2>/dev/null | tr '\n' ' ')"
    YT_ERR="${err:-sin salida de yt-dlp}"
  done
  return 1
}

buscar() {  # buscar <consulta> [video_id] -> imprime la URL de audio o nada
  local consulta="$1" vid="${2:-}"
  YT_ERR=""
  if ! hay yt-dlp; then
    YT_ERR="falta yt-dlp (pkg install yt-dlp deno)"
    log "  $YT_ERR" >&2
    return 1
  fi
  if [ -n "$vid" ]; then
    # El servidor ya busco en el CATALOGO de YouTube Music: se resuelve ESE
    # video (la firma la hace YouTube con la IP del celular).
    _ytdlp "https://music.youtube.com/watch?v=$vid" && return 0
    log "  yt-dlp fallo con el id $vid: $YT_ERR" >&2
    return 1
  fi
  [ -z "$consulta" ] && return 1
  # CATALOGO: se busca en YouTube Music (igual que el servidor) y se resuelve
  # el primer video. Si no hay, se cae a la busqueda normal de YouTube.
  local vid_music
  vid_music="$(yt-dlp --flat-playlist --no-warnings --js-runtimes deno \
      --print id "https://music.youtube.com/search?q=$(printf '%s' "$consulta" \
      | sed 's/ /+/g')" 2>/dev/null | head -1)"
  if [ -n "$vid_music" ]; then
    log "  YouTube Music: $vid_music" >&2
    _ytdlp "https://music.youtube.com/watch?v=$vid_music" && return 0
  fi
  _ytdlp "ytsearch1:$consulta" && return 0
  log "  yt-dlp fallo buscando '$consulta': $YT_ERR" >&2
  return 1
}

# ---------- cola ----------
json_campo() {  # json_campo <texto> <campo>
  printf '%s' "$1" | sed -n 's/.*"'"$2"'"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'
}

atender_pendiente() {  # devuelve 0 si hizo algo
  local resp tipo consulta cmd url cod
  COD="$(curl -sL -m 8 -o /tmp/vera_cola.json -w '%{http_code}' "$COLA" 2>/dev/null)"
  resp="$(cat /tmp/vera_cola.json 2>/dev/null)"
  if [ -n "$COD" ] && [ "$COD" != "200" ]; then
    log "  la cola contesto HTTP $COD (esperaba 200)"
    reportar cola "http_$COD" "$SERVER/musica"
    return 1
  fi
  [ -z "$resp" ] && return 1
  case "$resp" in
    *'"pendiente":null'*|*'"pendiente": null'*) return 1 ;;
  esac

  tipo="$(json_campo "$resp" tipo)"
  consulta="$(json_campo "$resp" consulta)"
  cmd="$(json_campo "$resp" cmd)"
  VIDEO="$(json_campo "$resp" video_id)"
  REPRO="$(json_campo "$resp" reproductor)"
  [ -n "$REPRO" ] && PLAYER="$REPRO"

  if [ "$tipo" = "parar" ] || [ "$consulta" = "__parar__" ]; then
    mpv_parar
    reportar parar ok "silencio cargado"
    curl -sL -m 8 --get --data-urlencode "hecho=__parar__" "$COLA" >/dev/null 2>&1
    return 0
  fi

  if [ -n "$cmd" ] && [ "$cmd" != "null" ]; then
    # El servidor mando el comando armado (compatibilidad).
    eval "$cmd" >/dev/null 2>&1 && reportar play ok "$consulta" \
      || reportar play error "$consulta"
    curl -sL -m 8 --get --data-urlencode "hecho=$consulta" "$COLA" >/dev/null 2>&1
    return 0
  fi

  if reproducir "$consulta" "$VIDEO"; then
    reportar play ok "$consulta"
  else
    log "  no pude reproducir: $consulta"
    reportar play error "$(tail -2 "$ERRF" 2>/dev/null | tr '\n' ' ')"
  fi
  curl -sL -m 8 --get --data-urlencode "hecho=$consulta" "$COLA" >/dev/null 2>&1
  return 0
}

# ---------- modos ----------
case "${1:-}" in
  --diag)
    log "VER:      $VER"
    log "SERVER:   $SERVER"
    log "cola:     $(curl -sL -m 8 -o /dev/null -w '%{http_code}' "$COLA" 2>/dev/null) ($COLA)"
    log "mpv:      $(pm list packages 2>/dev/null | grep -c "$MPV_PKG") (1 = instalado)"
    log "yt-dlp:   $(hay yt-dlp && yt-dlp --version 2>/dev/null || echo NO)"
    log "ffmpeg:   $(hay ffmpeg && echo si || echo NO)"
    if mpv_instalado; then
      log "mpv pkg:  INSTALADO ($MPV_PKG)"
    else
      log "mpv pkg:  *** FALTA INSTALAR mpv-android ($MPV_PKG) ***"
      log "          bajalo de https://f-droid.org/packages/is.xyz.mpv/ o"
      log "          https://github.com/mpv-android/mpv-android/releases"
    fi
    if simp_instalado; then
      log "simpmusic: INSTALADO ($SIMP_PKG)"
    else
      log "simpmusic: NO ($SIMP_PKG)"
    fi
    log "deno:     $(hay deno && echo si || echo NO)"
    log "python:   $(hay python && echo si || echo NO)"
    log "server:   $(curl -sL -m 8 -o /dev/null -w '%{http_code}' "$SERVER/salud" 2>/dev/null)"
    exit 0
    ;;
  --parar)
    mpv_parar
    log "silencio cargado (si sigue sonando, activa 'Play new files immediately')"
    exit 0
    ;;
  --estado)
    log "VER:      $VER"
    log "SERVER:   $SERVER"
    log "cola:     $(curl -sL -m 8 -o /dev/null -w '%{http_code}' "$COLA" 2>/dev/null)"
    PEND="$(curl -sL -m 8 "$COLA" 2>/dev/null)"
    case "$PEND" in
      *'"pendiente":null'*) log "pendiente: (nada)" ;;
      *) log "pendiente: $(printf '%s' "$PEND" | sed -n 's/.*"consulta"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')" ;;
    esac
    if [ -f "$HOME/.vera_bucle.pid" ] && kill -0 "$(cat "$HOME/.vera_bucle.pid")" 2>/dev/null; then
      log "bucle:    CORRIENDO (pid $(cat "$HOME/.vera_bucle.pid"))"
    else
      log "bucle:    PARADO  -> arrancalo con: bash $0"
    fi
    log "player:   $(cat "$HOME/.vera_player" 2>/dev/null || echo mpv)"
    log "ultimos reportes:"
    curl -sL -m 8 "$SERVER/reportes" 2>/dev/null | sed -n 's/.*"que":"\([^"]*\)","ok":"\([^"]*\)","detalle":"\([^"]*\)".*/  \1: \2 \3/p' | tail -5
    exit 0
    ;;
  --una-vez)
    # Procesa lo pendiente UNA vez y sale (para probar sin dejar el bucle).
    log "procesando una vez con $PLAYER..."
    if atender_pendiente; then
      log "listo (revisa si sono)"
    else
      log "no habia nada pendiente o fallo"
    fi
    exit 0
    ;;
  --usar)
    case "${2:-}" in
      mpv|simpmusic) printf '%s' "$2" > "$HOME/.vera_player"
                     log "reproductor guardado: $2" ;;
      *)             log "uso: --usar mpv|simpmusic"; exit 1 ;;
    esac
    exit 0
    ;;
  --foco-test)
    # PRUEBA DEL FOCO: se reproduce algo y se abre el microfono 6 s. Si la
    # musica sigue, ese reproductor aguanta el "modo comunicacion" de Android.
    PLAYER="${2:-mpv}"
    CONSULTA="${3:-the thrill is gone}"
    log "foco-test con reproductor=$PLAYER"
    VID="$(yt-dlp --flat-playlist --no-warnings --js-runtimes deno --print id \
            "https://music.youtube.com/search?q=$(printf '%s' "$CONSULTA" | sed 's/ /+/g')" \
            2>/dev/null | head -1)"
    if ! reproducir "$CONSULTA" "$VID"; then
      log "no pude arrancar la musica"
      exit 1
    fi
    sleep 3
    if ! hay termux-microphone-record; then
      log "falta termux-microphone-record: pkg install termux-api"
      log "(instala tambien la app Termux:API de F-Droid)"
      exit 1
    fi
    log "abriendo el microfono 6 s... ¿sigue sonando la musica?"
    termux-microphone-record -l 0 -f "$HOME/foco.m4a" >/dev/null 2>&1
    sleep 6
    termux-microphone-record -q >/dev/null 2>&1
    log "micro cerrado. Si la musica se corto, ese reproductor pausa al perder"
    log "el foco (SimpMusic suele hacerlo; mpv no)."
    reportar foco "$PLAYER" "prueba hecha"
    exit 0
    ;;
  --instalar-simpmusic)
    case "$(uname -m)" in
      aarch64|arm64) APK="SimpMusic-full-arm64-v8a-release.apk" ;;
      armv7l|armv8l) APK="SimpMusic-full-armeabi-v7a-release.apk" ;;
      x86_64)        APK="SimpMusic-full-x86_64-release.apk" ;;
      *)             APK="SimpMusic-full-universal-release.apk" ;;
    esac
    DEST="$HOME/simpmusic.apk"
    log "bajando SimpMusic ($APK)..."
    if curl -L --progress-bar -o "$DEST" \
         "https://github.com/maxrave-dev/SimpMusic/releases/latest/download/$APK"; then
      log "listo: $DEST"
      log "abriendo el instalador (toca INSTALAR)..."
      if command -v termux-open >/dev/null 2>&1; then
        termux-open "$DEST"
      else
        am start -a android.intent.action.VIEW -d "file://$DEST" \
          -t application/vnd.android.package-archive >/dev/null 2>&1 \
          || log "abrilo a mano desde el explorador: $DEST"
      fi
      log "despues: bash $0 --diag   (tiene que decir simpmusic: INSTALADO)"
    else
      log "no pude bajar el APK (¿internet?)"
      exit 1
    fi
    exit 0
    ;;
  --instalar-mpv)
    case "$(uname -m)" in
      aarch64|arm64) APK="app-default-arm64-v8a-release.apk" ;;
      armv7l|armv8l) APK="app-default-armeabi-v7a-release.apk" ;;
      x86_64)        APK="app-default-x86_64-release.apk" ;;
      i686|x86)      APK="app-default-x86-release.apk" ;;
      *)             APK="app-default-universal-release.apk" ;;
    esac
    DEST="$HOME/mpv-android.apk"
    log "bajando mpv-android ($APK)..."
    if curl -L --progress-bar -o "$DEST" \
         "https://github.com/mpv-android/mpv-android/releases/latest/download/$APK"; then
      log "listo: $DEST"
      log "abriendo el instalador (toca INSTALAR)..."
      if command -v termux-open >/dev/null 2>&1; then
        termux-open "$DEST"
      else
        am start -a android.intent.action.VIEW -d "file://$DEST" \
          -t application/vnd.android.package-archive >/dev/null 2>&1 \
          || log "abrilo a mano desde el explorador: $DEST"
      fi
      log "despues de instalar: bash $0 --diag"
    else
      log "no pude bajar el APK (¿internet?)"
      exit 1
    fi
    exit 0
    ;;
  --probar)
    CONSULTA="${2:-}"
    [ -z "$CONSULTA" ] && { log "uso: --probar 'divididos alas'"; exit 1; }
    log "probando: $CONSULTA"
    URL="$(buscar "$CONSULTA")"
    if [ -z "$URL" ]; then
      MOTIVO="$(tail -3 "$ERRF" 2>/dev/null | tr '\n' ' ')"
      log "yt-dlp NO devolvio URL. Motivo: ${MOTIVO:-?}"
      exit 1
    fi
    log "URL: $(printf '%s' "$URL" | cut -c1-90)..."
    log "abriendo mpv..."
    if mpv_play "$URL"; then
      log "OK: mpv deberia estar sonando"
    else
      log "FALLO al abrir mpv"
      exit 1
    fi
    exit 0
    ;;
  --simpmusic)
    # Un solo tema y sale, abriendolo en SimpMusic.
    PLAYER="simpmusic"
    CONSULTA="${2:-}"
    if [ -z "$CONSULTA" ]; then
      CONSULTA="$(json_campo "$(curl -sL -m 8 "$COLA" 2>/dev/null)" consulta)"
    fi
    if [ -z "$CONSULTA" ] || [ "$CONSULTA" = "__parar__" ]; then
      log "nada para reproducir (pasale una busqueda: --simpmusic 'divididos')"
      exit 1
    fi
    log "simpmusic: $CONSULTA (reproductor: $PLAYER)"
    # Se busca el video en YouTube Music para tener el id.
    VID="$(yt-dlp --flat-playlist --no-warnings --js-runtimes deno --print id \
            "https://music.youtube.com/search?q=$(printf '%s' "$CONSULTA" | sed 's/ /+/g')" \
            2>/dev/null | head -1)"
    if reproducir "$CONSULTA" "$VID"; then
      reportar simpmusic ok "$CONSULTA"
      log "listo"
      exit 0
    fi
    log "no pude reproducir con $PLAYER"
    reportar simpmusic error "no abrio $PLAYER"
    exit 1
    ;;
esac

# ---------- bucle principal ----------
printf '%s' "$$" > "$HOME/.vera_bucle.pid"
log "VERA MUSICA $VER"
log "  servidor: $SERVER"
log "  mpv:      $MPV_PKG"
log "  reproductor: $PLAYER  (--usar mpv|simpmusic para cambiarlo)"
log "  (Ctrl+C para salir)"
log "  SI SE CORTA AL HABLAR: mpv -> Ajustes -> Ignore audio focus"
log "  SI EL SILENCIO NO CORTA: mpv -> Ajustes -> Play new files immediately"

while true; do
  atender_pendiente || true
  sleep 2
done
