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
VER="v2026-11-27-termux3"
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

reproducir_termux() {
  CONSULTA="$1"
  VID="$(resolver_id "$CONSULTA")"
  if [ -z "$VID" ]; then
    log "   no pude resolver el id (¿yt-dlp?)"
    reportar id 0 "$CONSULTA"
    return 1
  fi
  log "   id resuelto en el celu: $VID"
  reportar id 1 "$VID"
  URL_A="$(url_audio "$VID")"
  if [ -z "$URL_A" ]; then
    log "   no pude resolver la URL del audio"
    reportar directa 0 "$VID"
    return 1
  fi
  reportar directa 1 "$VID"
  parar_reproduccion
  termux_despertar
  if command -v mpv >/dev/null 2>&1; then
    log "   reproduciendo con mpv (Termux)"
    mpv --no-video --really-quiet --no-terminal --cache=yes \
        --cache-secs=30 --audio-display=no "$URL_A" >/dev/null 2>&1 &
    REPRO_PID=$!
    reportar abrir 1 "mpv $VID"
    return 0
  fi
  if command -v ffplay >/dev/null 2>&1; then
    log "   reproduciendo con ffplay (Termux)"
    ffplay -nodisp -autoexit -loglevel quiet "$URL_A" >/dev/null 2>&1 &
    REPRO_PID=$!
    reportar abrir 1 "ffplay $VID"
    return 0
  fi
  log "   no hay mpv ni ffplay: uso RiPlay"
  reportar abrir 0 "sin mpv/ffplay"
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
ULTIMO=""
while true; do
  RESP="$(curl -s -m 8 "$COLA" 2>/dev/null)"

  if [ -z "$RESP" ]; then
    sleep 3
    continue
  fi

  # El comando ya viene armado por el servidor (detecta el paquete solo).
  CMD="$(printf '%s' "$RESP" | python3 -c '
import json,sys
try:
    d=json.load(sys.stdin); p=d.get("pendientes") or []
    print(p[0].get("comando","") if p else "")
except Exception:
    print("")
' 2>/dev/null)"
  CONSULTA="$(printf '%s' "$RESP" | python3 -c '
import json,sys
try:
    d=json.load(sys.stdin); p=d.get("pendientes") or []
    print(p[0].get("consulta","") if p else "")
except Exception:
    print("")
' 2>/dev/null)"

  if [ -n "$CMD" ] && [ "$CMD" != "$ULTIMO" ]; then
    ULTIMO="$CMD"
    log "-> ${CONSULTA:-pedido}"

    case "$CMD" in
      *SIN-APPMUSICA*)
        log "   NO encontre RiPlay/RiMusic instalado"
        ;;
      *)
        # El comando trae el marcador __APP__: lo reemplazo por el paquete que
        # YA detecte al arrancar. Asi no hay dos detecciones distintas.
        if [ -z "$APP" ]; then
          detectar_app || true
        fi
        # TERMUX REPRODUCE PRIMERO (no necesita RiPlay instalado): el sonido lo
        # emite un proceso de Termux, que no depende de ninguna app de Android.
        if reproducir_termux "$CONSULTA"; then
          curl -s -m 8 --get --data-urlencode "hecho=$CMD" "$COLA" >/dev/null 2>&1
          sleep 2
          continue
        fi
        if [ -z "$APP" ]; then
          log "   NO encontre RiPlay/RiMusic instalado"
        else
          # saco la URL del comando (viene con comillas simples)
          case "$CMD" in
            *" ;; "*)
              # Varios formatos de URL: se prueban todos.
              N="$(probar_formatos "$CMD" "$APP")"
              log "   probe $N formatos en $APP (uno de esos abrio el tema)"
              ;;
            *)
              URL="$(printf '%s' "$CMD" | sed -n "s/.*-d '\([^']*\)'.*/\1/p")"
              # TEMA: el ID se resuelve ACA, con la IP del celu. El que resuelve
              # el sandbox sale del datacenter y suele ser un video de usuario
              # (RiPlay lo abre pero con DURACION 0). Con el ID del celu suena.
              VID="$(resolver_id "$CONSULTA")"
              if [ -n "$VID" ]; then
                # youtube.com (NO music.youtube.com): RiPlay trata el link de
                # MUSIC como "catalogo" y si el id no es de Music lo abre con
                # DURACION 0 / lo bloquea. Con youtube.com lo reproduce igual,
                # y el id lo resuelve ESTE telefono (su IP, no la del sandbox).
                URL="https://www.youtube.com/watch?v=$VID"
                log "   id resuelto en el celu: $VID"
                reportar id 1 "$VID"
                VIA="$(abrir_con_alternativas "$URL" "$APP")"
                if [ -n "$VIA" ]; then
                  log "   abierto en $APP (via $VIA)"
                  reportar abrir 1 "$VIA $URL"
                  ( sleep 2; mandar_play ) >/dev/null 2>&1 &
                else
                  log "   NO pude abrir $APP"
                  log "   FALTA el permiso: Ajustes > Apps > Termux"
                  log "                     > Mostrar sobre otras apps > Permitir"
                fi
              else
                # Sin yt-dlp: abro la busqueda y bajo hasta el primer resultado
                # con el D-pad. NO usa uiautomator (falla en este Android).
                log "   sin yt-dlp: abro la busqueda y navego con el D-pad"
                reportar id 0 "sin id para: $CONSULTA"
                case "$URL" in
                  *music.youtube.com/search*|*youtube.com/results*) ;;
                  *) URL="https://music.youtube.com/search?q=$(printf '%s' \
                       "$CONSULTA" | sed 's/ /%20/g')" ;;
                esac
                VIA="$(abrir_con_alternativas "$URL" "$APP")"
                if [ -n "$VIA" ]; then
                  log "   abierto en $APP (via $VIA)"
                  ( sleep 4; tocar_primer_resultado ) >/dev/null 2>&1 &
                else
                  log "   NO pude abrir $APP (falta el permiso de arriba)"
                fi
              fi
              ;;
          esac
        fi
        ;;
    esac

    # marcar HECHO con el comando completo (asi no se repite)
    curl -s -m 8 --get --data-urlencode "hecho=$CMD" "$COLA" >/dev/null 2>&1
  fi

  # REANUDAR TRAS EL AUDIO FOCUS: si Vera esta hablando, Android le dio el
  # QUE SE MANTENGA SONANDO (Leandro): se manda play cuando Vera habla Y
  # cuando el micro esta abierto. NUNCA se pausa: solo el comando de silencio
  # la para (esa rama esta arriba, con force-stop).
  AUD="$(curl -s -m 4 "$SERVER/audio" 2>/dev/null)"
  case "$AUD" in
    *'"hablando": true'*|*'"hablando":true'*|\
    *'"micro": true'*|*'"micro":true'*)
      am broadcast -a android.intent.action.MEDIA_BUTTON --es command 126 \
        >/dev/null 2>&1
      input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1
      # VOLUMEN: Android lo baja en modo comunicacion y no lo devuelve.
      if [ "${_VOL_OK:-0}" != "1" ]; then
        if command -v cmd >/dev/null 2>&1; then
          cmd audio set-stream-volume music 15 >/dev/null 2>&1 && _VOL_OK=1
        fi
        if [ "${_VOL_OK:-0}" != "1" ] && command -v media >/dev/null 2>&1; then
          media volume --stream 3 --set 15 >/dev/null 2>&1 && _VOL_OK=1
        fi
        [ "${_VOL_OK:-0}" = "1" ] && log "   (musica sigue + volumen)"
      fi
      ;;
    *)
      _VOL_OK=0
      ;;
  esac

  sleep 2
done
