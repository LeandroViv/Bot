#!/data/data/com.termux/files/usr/bin/bash
# VERA MUSICA — RiPlay / RiMusic. Escucha la cola y abre los temas en la app.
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
VER="v2026-11-27-termux8-riplayfile"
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
  # 1) pm list packages (todas)
  for p in it.fast4x.riplay com.riplay it.fast4x.rimusic; do
    if pm list packages 2>/dev/null | grep -q "package:$p$"; then
      APP="$p"; return 0
    fi
  done
  # 2) solo apps de USUARIO (RiPlay lo es; pm a veces no las ve)
  APP=$(pm list packages -3 2>/dev/null | grep -iE "riplay|rimusic|fast4x" \
        | head -1 | cut -d: -f2)
  [ -n "$APP" ] && return 0
  # 3) cmd package (Android 8+)
  APP=$(cmd package list packages 2>/dev/null \
        | grep -iE "riplay|rimusic|fast4x" | head -1 | cut -d: -f2)
  [ -n "$APP" ] && return 0
  # 4) probar el intent DIRECTO: si el paquete existe, abre
  for p in it.fast4x.riplay com.riplay it.fast4x.rimusic; do
    if am start -a android.intent.action.VIEW \
         -d "https://music.youtube.com/" -p "$p" >/dev/null 2>&1; then
      APP="$p"; return 0
    fi
  done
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
      python3 "$_r" "$CONSULTA" 2>/dev/null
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
  # por si quedo un mpv/ffplay huerfano de otra corrida
  pkill -f "mpv .*googlevideo" >/dev/null 2>&1
  pkill -f "ffplay .*googlevideo" >/dev/null 2>&1
}

# RIPLAY COMO HOST (pantalla): abre la app para verla, pero SIN el link del tema.
# POR QUE SIN LINK: si se abre con `watch?v=`, RiPlay intenta reproducir y pelea
# el audio con mpv (dos reproductores). Abierta "sola" (launcher) queda de
# pantalla y el sonido lo sigue emitiendo mpv desde Termux.
# Se activa con RIPLAY_HOST=1 (apagado por defecto: no hace falta).
abrir_host_riplay() {
  [ "${RIPLAY_HOST:-0}" = "1" ] || return 0
  [ -n "${APP:-}" ] || return 0
  # Si ya esta al frente, no molestar.
  dumpsys window 2>/dev/null | grep -q "mCurrentFocus.*$APP" && return 0
  monkey -p "$APP" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1 \
    || am start -n "$APP/.MainActivity" >/dev/null 2>&1
  log "   RiPlay abierto como pantalla (el audio sigue en mpv)"
}

# RIPLAY REPRODUCE EL ARCHIVO: Termux lo BAJA (yt-dlp) y RiPlay lo TOCA.
# POR QUE PUEDE ANDAR: al ser un ARCHIVO LOCAL, RiPlay usa su propio servicio de
# media (background playback real) y no depende de Piped ni del catalogo ni de
# una URL firmada. Termux solo prepara el archivo.
# Requiere: yt-dlp + ffmpeg en Termux (ffmpeg para extraer el audio).
DIR_MUSICA="${HOME:-.}/vera_musica"

reproducir_con_riplay() {
  CONSULTA="$1"
  [ -n "${APP:-}" ] || { log "   no hay RiPlay"; return 1; }
  command -v yt-dlp >/dev/null 2>&1 || { log "   falta yt-dlp"; return 1; }

  VID="$(resolver_id "$CONSULTA")"
  [ -z "$VID" ] && { log "   no encontre el tema"; reportar id 0 "$CONSULTA"; return 1; }
  log "   id: $VID"
  reportar id 1 "$VID"

  mkdir -p "$DIR_MUSICA" 2>/dev/null
  _f="$DIR_MUSICA/$VID.m4a"
  # Si ya esta bajado, se reusa (no gasta datos).
  if [ ! -s "$_f" ]; then
    log "   bajando el audio (yt-dlp)..."
    # --no-playlist: solo ese tema. Formato m4a (RiPlay lo toca nativo).
    # extractor-args android: usa el cliente de Android (la IP del celu).
    if ! yt-dlp --no-warnings --no-playlist \
         -f "bestaudio[ext=m4a]/bestaudio" --extract-audio --audio-format mp4 \
         -o "$_f" "https://www.youtube.com/watch?v=$VID" >"$DIR_MUSICA/dl.log" 2>&1; then
      # respaldo: sin re-encode (a veces ffmpeg falla en Termux)
      yt-dlp --no-warnings --no-playlist -f "bestaudio[ext=m4a]" \
        -o "$_f" "https://www.youtube.com/watch?v=$VID" >>"$DIR_MUSICA/dl.log" 2>&1
    fi
  fi

  if [ ! -s "$_f" ]; then
    log "   la descarga FALLO:"
    tail -3 "$DIR_MUSICA/dl.log" 2>/dev/null | sed 's/^/      /'
    reportar abrir 0 "descarga fallo: $(tail -1 "$DIR_MUSICA/dl.log" 2>/dev/null | cut -c1-120)"
    return 1
  fi
  log "   archivo listo: $(du -h "$_f" 2>/dev/null | cut -f1)"

  parar_reproduccion
  termux_despertar
  # Abrir el ARCHIVO en RiPlay. termux-open usa el FileProvider de Termux (lo
  # correcto en Android 7+: un file:// crudo da FileUriExposedException).
  if command -v termux-open >/dev/null 2>&1; then
    termux-open --content-type audio/mp4 "$_f" >/dev/null 2>&1
  else
    am start -a android.intent.action.VIEW -d "file://$_f" -t "audio/mp4" \
      -p "$APP" >/dev/null 2>&1
  fi
  sleep 3
  am start -a android.intent.action.VIEW -d "file://$_f" -t "audio/mp4" \
    -p "$APP" >/dev/null 2>&1 || true
  log "   RiPlay deberia estar tocando el archivo"
  reportar abrir 1 "riplay-archivo $VID"
  # mpv en paralelo NO: se pisarian. Se deja que suene RiPlay.
  return 0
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
    mpv --no-video --no-terminal --ytdl=no --force-window=no \
        --cache=yes --cache-secs=30 --audio-display=no \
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
    abrir_host_riplay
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
  log "reproductor: ${REPRODUCTOR:-riplay} (riplay=archivo local / mpv=Termux)"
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
    log "app de musica: $APP"
  else
    log "FALTA RiPlay/RiMusic"
    log "  MANDAME ESTO (para saber el nombre del paquete):"
    log "  --- apps de usuario ---"
    pm list packages -3 2>/dev/null | head -25 | sed 's/^/    /'
    log "  --- las que parecen de musica ---"
    pm list packages 2>/dev/null | grep -iE "music|ri|tube|vlc|spot" \
      | head -10 | sed 's/^/    /'
  fi
  log -n "servidor: "; curl -s -m 8 -o /dev/null -w "%{http_code}\n" "$SERVER/salud"
  log -n "cola:     "; curl -s -m 8 "$COLA" | head -c 120; log ""
  log -n "script:   "; curl -s -m 8 -o /dev/null -w "%{http_code}\n" "$SERVER/termux_musica2.sh"
  exit 0
fi

# ---------- parar ----------
if [ "${1:-}" = "--parar" ]; then
  log "parando la app de musica..."
  detectar_app && am force-stop "$APP" >/dev/null 2>&1
  log "listo"
  exit 0
fi

# ---------- arranque ----------
log "== VERA MUSICA (RiPlay) $VER =="
if detectar_app; then
  log "app de musica: $APP"
else
  log "AVISO: no encontre RiPlay/RiMusic (abri la app una vez)"
fi
command -v am >/dev/null 2>&1 || log "  FALTA termux-api (pkg install termux-api)"
# OJO: NO hacer force-stop al arrancar. RiPlay tiene servicio propio y puede
# estar REPRODUCIENDO: cerrarlo al arrancar el script corta el tema (fue un bug
# real). El silencio es un comando aparte (tipo=parar / __parar__).
# REPORTA que reproductor tiene al arrancar (sino, desde el server no hay forma
# de saber si falta mpv: el log del telefono no se ve a la distancia).
if command -v mpv >/dev/null 2>&1; then
  REPRO="mpv"; reportar reproductor 1 "mpv"
elif command -v ffplay >/dev/null 2>&1; then
  REPRO="ffplay"; reportar reproductor 1 "ffplay"
else
  REPRO="ninguno"; reportar reproductor 0 "FALTA mpv: pkg install mpv"
fi
command -v yt-dlp >/dev/null 2>&1 && reportar ytdlp 1 "ok"   || reportar ytdlp 0 "pip install yt-dlp"
log "reproductor: $REPRO"
log "arranque: sin tocar lo que este sonando"
log "escuchando (cada 2s) | server: $SERVER"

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
  printf '%s' "$RESP" | python3 -c "
import json,sys
try:
    d=json.load(sys.stdin); p=(d.get('pendientes') or [])
    v=p[0].get('$1','') if p else ''
    print('' if v is None else v)
except Exception:
    print('')
" 2>/dev/null
}

marcar_hecho() {
  curl -s -m 8 --get --data-urlencode "hecho=$1" "$COLA" >/dev/null 2>&1
}

# Reporto la version al arrancar: asi se puede comprobar desde el server que el
# telefono corra ESTE codigo y no una copia vieja.
reportar version 1 "$VER"

while true; do
  # Si murio mpv (se corto el tema o lo mataron), lo damos por terminado.
  if [ -n "$REPRO_PID" ] && ! kill -0 "$REPRO_PID" 2>/dev/null; then
    REPRO_PID=""
  fi

  RESP="$(curl -s -m 8 "$COLA" 2>/dev/null)"
  if [ -z "$RESP" ]; then sleep 3; continue; fi

  T="$(get_campo t)"
  [ -z "$T" ] && { sleep 2; continue; }          # cola vacia
  [ "$T" = "$ULTIMO_T" ] && { sleep 2; continue; } # ya procesado

  ULTIMO_T="$T"
  CMD="$(get_campo comando)"
  CONSULTA="$(get_campo consulta)"

  case "$CONSULTA" in
    __parar__|__silencio__)
      log "-> silencio"
      parar_reproduccion
      marcar_hecho "$CMD"
      reportar silencio 1 "mpv detenido"
      ;;
    *)
      log "-> ${CONSULTA:-pedido}"
      # ---- QUIEN REPRODUCE ----
      # REPRODUCTOR=riplay (default): Termux baja el ARCHIVO y lo toca RiPlay,
      #   que tiene su propio servicio de media -> sigue en 2do plano.
      # REPRODUCTOR=mpv: mpv emite el audio desde Termux (proceso del sistema).
      if [ "${REPRODUCTOR:-riplay}" = "mpv" ]; then
        _ok_rep=0
        reproducir_termux "$CONSULTA" && _ok_rep=1
      else
        _ok_rep=0
        reproducir_con_riplay "$CONSULTA" && _ok_rep=1
        # si RiPlay falla, NO se deja al usuario sin musica: se prueba mpv
        if [ "$_ok_rep" = "0" ]; then
          log "   RiPlay no pudo: pruebo mpv"
          reproducir_termux "$CONSULTA" && _ok_rep=1
        fi
      fi
      if [ "$_ok_rep" = "1" ]; then
        marcar_hecho "$CMD"
        FALLOS_SEGUIDOS=0
        log "   sonando"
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
