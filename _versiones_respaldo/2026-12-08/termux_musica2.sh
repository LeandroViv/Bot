#!/data/data/com.termux/files/usr/bin/bash
# VERA MUSICA — version SIMPLE. Un solo archivo, sin dependencias raras.
#
# Uso:
#   bash termux_musica2.sh              -> bucle: escucha la cola y reproduce
#   bash termux_musica2.sh --una-vez    -> reproduce lo pendiente y sale
#   bash termux_musica2.sh --probar X   -> busca X y lo abre (para testear)
#   bash termux_musica2.sh --estado     -> que hay pendiente / si el bucle corre
#   bash termux_musica2.sh --diag       -> que falta (yt-dlp, mpv, deno)
#   bash termux_musica2.sh --parar      -> manda silencio
#   SERVER=https://... bash termux_musica2.sh
#
# Requiere: pkg install curl python yt-dlp deno  +  mpv-android (is.xyz.mpv)
set -u
VER="v2026-12-02-apk2"

SERVER="${SERVER:-https://work-2-hnpniskyspmekcyb.prod-runtime.all-hands.dev}"
COLA="$SERVER/musica"
MPV="is.xyz.mpv"
MODO="${MODO:-stream}"      # stream (pedido por Leandro) | descargar
# REPRODUCTOR: "termux" usa el binario `mpv` de Termux (pkg install mpv);
# "android" abre mpv-android con am start. Por defecto, si hay binario, termux.
if [ -z "${PLAYER:-}" ] && [ -f "$HOME/.vera_player" ]; then
  PLAYER="$(cat "$HOME/.vera_player" 2>/dev/null)"
fi
if [ -z "${PLAYER:-}" ]; then
  if command -v mpv >/dev/null 2>&1; then PLAYER="termux"; else PLAYER="android"; fi
fi
# FOCUS: "auto" pausa/reanuda el reproductor mientras Vera habla (Levyra).
FOCUS="${FOCUS:-auto}"
[ -f "$HOME/.vera_focus" ] && FOCUS="$(cat "$HOME/.vera_focus" 2>/dev/null)"
# Kreate quedo atras (fallaba el foco): si hay un modo viejo, se usa Levyra.
case "$PLAYER" in
  termux|android|levyra) ;;
  *) say "player '$PLAYER' no soportado -> uso levyra"; PLAYER="levyra" ;;
esac
FOCUS_PAUSADO=0
EN_LLAMADA=0
MPVPID="$HOME/.vera_mpv.pid"
ACTUAL="$HOME/.vera_actual"     # video_id del tema que esta sonando
MPVSOCK="$HOME/.vera_mpv.sock"
MPVLOG="$HOME/.vera_mpv.log"
ERR="$HOME/.vera_ytdlp.err"
PIDF="$HOME/.vera_bucle.pid"

mkdir -p "$HOME" 2>/dev/null
say() { printf '%s\n' "$*"; }
hay() { command -v "$1" >/dev/null 2>&1; }
aviso() { curl -sL -m 6 --get --data-urlencode "que=$1" --data-urlencode "ok=$2" \
            --data-urlencode "detalle=$3" "$SERVER/reporte" >/dev/null 2>&1; }

# ---------- AUDIO FOCUS (Levyra) ----------
# Android baja el volumen de Levyra (ducking) cuando Vera habla y a veces no lo
# devuelve. Aca se PAUSA Levyra antes de que hable y se REANUDA despues.
focus_on() {
  [ "$FOCUS" = "0" ] && return 1
  [ "$FOCUS" = "off" ] && return 1
  case "$PLAYER" in levyra|android) return 0 ;; esac
  return 1
}
focus_pausar() {
  focus_on || return 0
  [ "$FOCUS_PAUSADO" = "1" ] && return 0
  if ! cmd media_session dispatch pause >/dev/null 2>&1; then
    input keyevent KEYCODE_MEDIA_PAUSE >/dev/null 2>&1 || \
      input keyevent 127 >/dev/null 2>&1
  fi
  FOCUS_PAUSADO=1
  say "  focus: pausa Levyra"
}
focus_reanudar() {
  focus_on || return 0
  [ "$FOCUS_PAUSADO" = "1" ] || return 0
  if ! cmd media_session dispatch play >/dev/null 2>&1; then
    input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1 || \
      input keyevent 126 >/dev/null 2>&1
  fi
  FOCUS_PAUSADO=0
  say "  focus: reanuda Levyra"
}
focus_auto() {
  focus_on || return 0
  local h
  h="$(curl -sL -m 3 "$SERVER/audio_estado" 2>/dev/null \
        | sed -n 's/.*"hablando"[[:space:]]*:[[:space:]]*\(true\|false\).*/\1/p')"
  case "$h" in
    true) focus_pausar ;;
    false)
      # en llamada NO se reanuda sola: la musica queda pausada hasta --play
      [ "$EN_LLAMADA" = "1" ] || focus_reanudar
      ;;
  esac
}

# ---------- buscar y abrir ----------
# Devuelve la URL de audio. Primero YouTube Music, despues busqueda normal.
URLS="$HOME/.vera_urls"      # video_id|epoch|url resuelta (vence ~4 h)

ya_bajado() {  # ya_bajado <video_id> -> ruta del archivo si ya esta bajado
  local vid="${1:-}" f
  [ -z "$vid" ] && return 1
  for f in "$HOME/.vera/$vid".m4a "$HOME/.vera/$vid".webm \
           "$HOME/.vera/$vid".opus "$HOME/.vera/$vid".mp3; do
    [ -f "$f" ] && { printf '%s' "$f"; return 0; }
  done
  return 1
}

url_cache() {  # url_cache <video_id> -> url guardada si no vencio
  local vid="${1:-}" vid_g t url
  [ -f "$URLS" ] || return 1
  while IFS='|' read -r vid_g t url; do
    [ "$vid_g" = "$vid" ] || continue
    [ -n "$url" ] || return 1
    if [ $(( $(date +%s) - ${t:-0} )) -lt 14400 ]; then
      printf '%s' "$url"
      return 0
    fi
    return 1
  done < "$URLS"
  return 1
}

url_guardar() {  # url_guardar <video_id> <url>
  local vid="${1:-}" url="${2:-}" tmp
  [ -n "$vid" ] && [ -n "$url" ] || return 0
  tmp="$(mktemp)"
  [ -f "$URLS" ] && grep -v "^$vid|" "$URLS" > "$tmp" 2>/dev/null
  printf '%s|%s|%s\n' "$vid" "$(date +%s)" "$url" >> "$tmp"
  tail -200 "$tmp" > "$URLS" 2>/dev/null
  rm -f "$tmp"
}

buscar() {
  local q="${1:-}" vid="${2:-}" url cliente extra
  YT_ERR=""
  if [ -n "$vid" ]; then
    url="$(url_cache "$vid")"          # resuelta hace poco: instantaneo
    [ -n "$url" ] && { printf '%s' "$url"; return 0; }
    url="$(yt-dlp -g --no-warnings -f "bestaudio/best" \
             "https://music.youtube.com/watch?v=$vid" 2>"$ERR" | head -1)"
    [ -n "$url" ] && { url_guardar "$vid" "$url"; printf '%s' "$url"; return 0; }
    YT_ERR="$(tail -2 "$ERR" 2>/dev/null | tr '\n' ' ')"
  fi
  [ -z "$q" ] && return 1
  # probar varios clientes de YouTube
  for cliente in "" android_vr ios tv_embedded; do
    extra=""
    [ -n "$cliente" ] && extra="--extractor-args youtube:player_client=$cliente"
    # shellcheck disable=SC2086
    url="$(yt-dlp -g --no-warnings $extra -f "bestaudio/best" \
             "ytsearch1:$q" 2>"$ERR" | head -1)"
    [ -n "$url" ] && { printf '%s' "$url"; return 0; }
  done
  YT_ERR="$(tail -2 "$ERR" 2>/dev/null | tr '\n' ' ')"
  return 1
}

# BAJAR EL AUDIO Y ABRIR EL ARCHIVO: streaming de googlevideo falla seguido
# (403 por headers/vencimiento) y mpv abre pero no suena. Bajando primero,
# mpv reproduce un archivo local y anda siempre.
descargar() {  # descargar <consulta> <video_id> -> imprime la ruta del archivo
  local q="${1:-}" vid="${2:-}" dir="$HOME/.vera" out extra cliente
  mkdir -p "$dir"
  if [ -n "$vid" ]; then
    out="$(ya_bajado "$vid")"           # ya lo tengo: no vuelvo a bajar
    [ -n "$out" ] && { printf '%s' "$out"; return 0; }
    out="$(yt-dlp -f "bestaudio[ext=m4a]/bestaudio" --no-playlist \
             -o "$dir/$vid.%(ext)s" --print after_move:filepath \
             "https://music.youtube.com/watch?v=$vid" 2>"$ERR" | tail -1)"
    [ -n "$out" ] && [ -f "$out" ] && { printf '%s' "$out"; return 0; }
    YT_ERR="$(tail -2 "$ERR" 2>/dev/null | tr '\n' ' ')"
  fi
  [ -z "$q" ] && return 1
  for cliente in "" android_vr ios tv_embedded; do
    extra=""
    [ -n "$cliente" ] && extra="--extractor-args youtube:player_client=$cliente"
    # shellcheck disable=SC2086
    out="$(yt-dlp -f "bestaudio[ext=m4a]/bestaudio" --no-playlist $extra \
             -o "$dir/%(id)s.%(ext)s" --print after_move:filepath \
             "ytsearch1:$q" 2>"$ERR" | tail -1)"
    [ -n "$out" ] && [ -f "$out" ] && { printf '%s' "$out"; return 0; }
  done
  YT_ERR="$(tail -2 "$ERR" 2>/dev/null | tr '\n' ' ')"
  return 1
}

atender_ring() {  # si Vera llamo, abre la APK y saluda (micro nativo)
  focus_pausar
  EN_LLAMADA=1
  local r motivo url
  r="$(curl -sL -m 6 "$SERVER/ring" 2>/dev/null)"
  [ -z "$r" ] && return 0
  case "$r" in *'"ring":null'*) return 0 ;; esac
  motivo="$(printf '%s' "$r" | sed -n 's/.*"motivo"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
  url="$SERVER/?ring=1"
  [ -n "$motivo" ] && url="$url&motivo=$(printf '%s' "$motivo" | sed 's/ /%20/g')"
  say "  LLAMADA de Vera -> abro la APK"
  # La APK solo tiene MAIN/LAUNCHER (no acepta VIEW): se abre por componente.
  am start -n "$APP/.MainActivity" >/dev/null 2>&1 \
    || am start -a android.intent.action.VIEW -d "$url" -p "$APP" >/dev/null 2>&1 \
    || am start -a android.intent.action.VIEW -d "$url" >/dev/null 2>&1
}

precargar_siguiente() {  # deja RESUELTAS las urls de los proximos 3
  local actual="${1:-}"
  [ -z "$actual" ] && return 0
  (
    act="$actual"
    for _i in 1 2 3; do
      r="$(curl -sL -m 8 --get --data-urlencode "actual=$act" \
            "$SERVER/playlist/siguiente" 2>/dev/null)"
      vid="$(printf '%s' "$r" | sed -n 's/.*"video_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
      [ -z "$vid" ] && break
      if ! url_cache "$vid" >/dev/null 2>&1; then
        url="$(yt-dlp -g --no-warnings -f "bestaudio/best" \
                 "https://music.youtube.com/watch?v=$vid" 2>/dev/null | head -1)"
        [ -n "$url" ] && url_guardar "$vid" "$url"
      fi
      act="$vid"
    done
  ) &
  return 0
}

LEVYRA="com.luc4n3x.levyra"
APP="com.vera.app"          # la APK de Vera: tiene el micro NATIVO (no pide permiso)

abrir_levyra() {  # abrir_levyra <video_id> -> Levyra reproduce el tema
  local vid="${1:-}"
  [ -n "$vid" ] || return 1
  # Levyra acepta el link de YouTube Music: resuelve el stream solo.
  am start -a android.intent.action.VIEW \
    -d "https://music.youtube.com/watch?v=$vid" -p "$LEVYRA" >/dev/null 2>&1 \
    && return 0
  am start -a android.intent.action.VIEW \
    -d "https://music.youtube.com/watch?v=$vid" >/dev/null 2>&1
}

abrir() {  # abrir <url-o-archivo>
  local U
  if [ "$PLAYER" = "termux" ]; then
    # mpv DE TERMUX: un proceso nuestro -> podemos ver si falla y matarlo.
    [ -f "$MPVPID" ] && kill "$(cat "$MPVPID")" 2>/dev/null
    : > "$MPVLOG"
    rm -f "$MPVSOCK"
    setsid mpv --no-video --really-quiet --volume=100 --audio-display=no \
      --input-ipc-server="$MPVSOCK" "$1" >> "$MPVLOG" 2>&1 < /dev/null &
    echo $! > "$MPVPID"
    # Se confirma apenas arranca (antes esperaba 3 s fijos y se sentia lento):
    # se pregunta por la duracion por IPC; en cuanto responde, ya esta sonando.
    local _i _dur
    for _i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
      sleep 0.15
      if ! kill -0 "$(cat "$MPVPID" 2>/dev/null)" 2>/dev/null; then
        say "  mpv (termux) murio: $(tail -3 "$MPVLOG" | tr '\n' ' ')"
        return 1
      fi
      _dur="$(mpv_get duration)"
      case "$_dur" in ""|null|None) ;; *) return 0 ;; esac
    done
    return 0
  fi
  # mpv-ANDROID (app): necesita file:// para archivos locales
  case "$1" in
    http*|content*) U="$1" ;;
    *) U="file://$1" ;;
  esac
  am force-stop "$MPV" >/dev/null 2>&1
  sleep 1
  am start -a android.intent.action.VIEW -d "$U" -t 'audio/*' -p "$MPV" \
    >/dev/null 2>&1 && return 0
  am start -a android.intent.action.VIEW -d "$U" -t 'audio/*' >/dev/null 2>&1
}

mpv_get() {  # mpv_get <propiedad> -> imprime el valor o vacio
  [ -S "$MPVSOCK" ] || return 1
  python3 - "$MPVSOCK" "$1" <<'PYEOF' 2>/dev/null
import json, socket, sys
try:
    s = socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect(sys.argv[1])
    s.sendall((json.dumps({"command": ["get_property", sys.argv[2]]}) + "\n").encode())
    buf = b""
    while b"\n" not in buf:
        buf += s.recv(4096)
    v = json.loads(buf.decode().splitlines()[0]).get("data", "")
    # mpv devuelve true/false; python los imprime "True"/"False" y el que
    # compara espera minusculas -> el "pausado" nunca se detectaba.
    print("true" if v is True else "false" if v is False else v)
except Exception:
    print("")
PYEOF
}

mpv_cmd() {  # mpv_cmd <comando-json...>  (se pasan como argumentos)
  [ -S "$MPVSOCK" ] || return 1
  python3 - "$MPVSOCK" "$@" <<'PYEOF' 2>/dev/null
import json, socket, sys
cmd = [json.loads(x) if x[:1] in "[{\"" or x.replace(".","",1).isdigit() else x for x in sys.argv[2:]]
try:
    s = socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect(sys.argv[1])
    s.sendall((json.dumps({"command": cmd}) + "\n").encode())
    s.recv(4096)
except Exception:
    pass
PYEOF
}

# ejecutar las ordenes que deja el reproductor web
ordenes() {
  local r accion valor
  r="$(curl -sL -m 6 "$SERVER/orden" 2>/dev/null)"
  [ -z "$r" ] && return 0
  local extraidos
  extraidos="$(printf '%s' "$r" | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: raise SystemExit
for o in d.get("ordenes") or []:
    print("%s|%s" % (o.get("accion"), o.get("valor") if o.get("valor") is not None else ""))
' 2>/dev/null)"
  [ -z "$extraidos" ] && return 0
  while IFS='|' read -r accion valor; do
    [ -z "$accion" ] && continue
    case "$accion" in
      pause)
        if [ "$PLAYER" = "levyra" ]; then
          input keyevent KEYCODE_MEDIA_PLAY_PAUSE >/dev/null 2>&1
        else
          mpv_cmd cycle pause
        fi ;;
      seek)    mpv_cmd seek "${valor:-0}" absolute ;;
      volumen) mpv_cmd set_property volume "${valor:-100}" ;;
      stop)    parar ;;
      next)
        if [ "$PLAYER" = "levyra" ]; then
          input keyevent KEYCODE_MEDIA_NEXT >/dev/null 2>&1
        else
          siguiente_playlist && parar
        fi ;;
      prev)    parar ;;
    esac
    say "  orden: $accion ${valor:-}"
  done <<EOF
$extraidos
EOF
}

estado_mpv() {  # imprime "pos|dur|pausa"
  local p d pa
  p="$(mpv_get time-pos)"; d="$(mpv_get duration)"; pa="$(mpv_get pause)"
  printf '%s|%s|%s\n' "${p:-}" "${d:-}" "${pa:-}"
}

parar() {
  if [ "$PLAYER" = "termux" ]; then
    if [ -f "$MPVPID" ]; then
      kill "$(cat "$MPVPID")" 2>/dev/null
      rm -f "$MPVPID"
    fi
    return 0
  fi
  abrir "$SERVER/mudo.mp3"
}

# ---------- cola ----------
leer_cola() { curl -sL -m 8 "$COLA" 2>/dev/null; }
campo() { printf '%s' "$1" | sed -n 's/.*"'"$2"'"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'; }

pendiente() {  # imprime "tipo|consulta|video_id|titulo|dur" o nada
  # Se parsea con python y NO con sed: los titulos traen comillas y acentos
  # ("Pathétique") y con sed el texto salia cortado -> no matcheaba al marcar
  # y el mismo tema se repetia para siempre.
  local r
  r="$(leer_cola)"
  [ -z "$r" ] && return 1
  printf '%s' "$r" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    raise SystemExit(1)
p = d.get("pendiente")
if not p:
    raise SystemExit(1)
limpio = lambda x: str(x or "").replace("|", "/").replace("\n", " ")
print("|".join([limpio(p.get("tipo") or "tema"), limpio(p.get("consulta")),
                limpio(p.get("video_id")), limpio(p.get("titulo")),
                str(int(p.get("dur") or 0))]))
' 2>/dev/null || return 1
}

marcar() { curl -sL -m 8 --get --data-urlencode "hecho=$1" "$COLA" >/dev/null 2>&1; }

atender() {
  local p t c v ti d url
  p="$(pendiente)" || return 1
  t="${p%%|*}"; p="${p#*|}"; c="${p%%|*}"; p="${p#*|}"
  v="${p%%|*}"; p="${p#*|}"; ti="${p%%|*}"; d="${p#*|}"
  case "$v" in dz:*) v="" ;; esac      # preview de Deezer: buscar por titulo
  if [ "$t" = "parar" ] || [ "$c" = "__parar__" ]; then
    parar; say "  silencio"; marcar "__parar__"
    curl -sL -m 6 -X POST -H 'Content-Type: application/json' \
      -d '{"estado":"parado","reproductor":"mpv","video_id":"","titulo":""}' \
      "$SERVER/ahora" >/dev/null 2>&1
    return 0
  fi
  say "  -> $c"
  # AVISO INMEDIATO: que la pantalla muestre el tema al toque, aunque la
  # resolucion de la URL tarde un par de segundos.
  curl -sL -m 4 -X POST -H 'Content-Type: application/json' \
    -d "{\"video_id\":\"$v\",\"titulo\":\"${ti:-$c}\",\"dur\":${d:-0},\"estado\":\"descargando\",\"reproductor\":\"mpv\"}" \
    "$SERVER/ahora" >/dev/null 2>&1
  # STREAM primero (lo que quiere Leandro). Si mpv no arranca con la URL,
  # cae solo a descargar y reproducir el archivo (asi nunca queda mudo).
  # --- MODO LEVYRA: intent directo, sin resolver nada ---
  if [ "$PLAYER" = "levyra" ] && [ -n "$v" ]; then
    if abrir_levyra "$v"; then
      say "  abierto en Levyra"
      printf '%s' "$v" > "$ACTUAL"
      printf '%s' "$(($(date +%s) + ${d:-0}))" > "$HOME/.vera_fin"
      curl -sL -m 6 -X POST -H 'Content-Type: application/json' \
        -d "{\"video_id\":\"$v\",\"titulo\":\"${ti:-$c}\",\"dur\":${d:-0},\"pos\":0,\"estado\":\"sonando\",\"reproductor\":\"levyra\",\"ts\":$(date +%s),\"inicio\":$(date +%s)}" \
        "$SERVER/ahora" >/dev/null 2>&1
      aviso play ok "$c (levyra)"
      marcar "$c"
      return 0
    fi
    say "  no pude abrir Levyra"
  fi
  url=""
  local ya
  ya="$(ya_bajado "$v")"
  if [ -n "$ya" ]; then
    say "  ya estaba bajado: $(basename "$ya")"
    if abrir "$ya"; then
      printf '%s' "$v" > "$ACTUAL"
      curl -sL -m 6 -X POST -H 'Content-Type: application/json' \
        -d "{\"video_id\":\"$v\",\"titulo\":\"${ti:-$c}\",\"dur\":${d:-0},\"pos\":0,\"estado\":\"sonando\",\"reproductor\":\"mpv\",\"inicio\":$(date +%s)}" \
        "$SERVER/ahora" >/dev/null 2>&1
      aviso play ok "$c (al toque)"
      marcar "$c"
      return 0
    fi
  fi
  if [ "$MODO" = "stream" ]; then
    url="$(buscar "$c" "$v")"
    if [ -n "$url" ]; then
      say "  abriendo el stream..."
      if abrir "$url"; then
        say "  sonando (stream)"
        printf '%s' "$v" > "$ACTUAL"
        precargar_siguiente "$v"
        aviso play ok "$c (stream)"
        curl -sL -m 6 -X POST -H 'Content-Type: application/json' \
          -d "{\"video_id\":\"$v\",\"titulo\":\"${ti:-$c}\",\"dur\":${d:-0},\"pos\":0,\"estado\":\"sonando\",\"reproductor\":\"mpv\",\"inicio\":$(date +%s)}" \
          "$SERVER/ahora" >/dev/null 2>&1
        marcar "$c"
        return 0
      fi
      say "  el stream no anduvo; bajo el archivo"
    fi
  fi
  say "  bajando..."
  curl -sL -m 6 -X POST -H 'Content-Type: application/json' \
    -d "{\"video_id\":\"$v\",\"titulo\":\"${ti:-$c}\",\"dur\":${d:-0},\"estado\":\"descargando\",\"reproductor\":\"mpv\"}" \
    "$SERVER/ahora" >/dev/null 2>&1
  url="$(descargar "$c" "$v")"
  if [ -n "$url" ]; then
    TAM=$(wc -c < "$url" 2>/dev/null | tr -d ' ')
    say "  archivo: $(basename "$url") ($(( ${TAM:-0} / 1024 )) KB)"
  fi
  if [ -z "$url" ]; then
    say "  no pude resolver: $(tail -2 "$ERR" 2>/dev/null | tr '\n' ' ')"
    aviso buscar error "no resolvio"
    marcar "$c"
    return 0
  fi
  if abrir "$url"; then
    say "  abierto en mpv: $(basename "$url" | cut -c1-40)"
    printf '%s' "$v" > "$ACTUAL"
    precargar_siguiente "$v"
    # avisar al servidor QUE esta sonando (el reproductor web lo muestra)
    EST="$(estado_mpv)"
    POS="${EST%%|*}"; RESTO="${EST#*|}"; DUR="${RESTO%%|*}"
    curl -sL -m 6 -X POST -H 'Content-Type: application/json' \
      -d "{\"video_id\":\"$v\",\"titulo\":\"${ti:-$c}\",\"dur\":${DUR:-${d:-0}},\"pos\":${POS:-0},\"estado\":\"sonando\",\"reproductor\":\"mpv\",\"inicio\":$(date +%s)}" \
      "$SERVER/ahora" >/dev/null 2>&1
    aviso play ok "$c"
  else
    say "  no pude abrir mpv (¿esta instalado is.xyz.mpv?)"
    aviso play error "mpv no abrio"
  fi
  marcar "$c"
  return 0
}

# ---------- modos ----------
case "${1:-}" in
  --diag)
    say "VER:    $VER"
    say "SERVER: $SERVER"
    say "cola:   $(curl -sL -m 8 -o /dev/null -w '%{http_code}' "$COLA" 2>/dev/null)"
    say "yt-dlp: $(hay yt-dlp && yt-dlp --version 2>/dev/null || echo NO)"
    say "deno:   $(hay deno && deno --version 2>/dev/null | head -1 || echo NO)"
    say "am:     $(hay am && echo si || echo NO)"
    say "curl:   $(hay curl && echo si || echo NO)"
    say "mpv:    $(pm list packages 2>/dev/null | grep -c "$MPV") (1 = instalado)"
    say "modo:   $MODO (descargar = baja y abre el archivo; stream = URL directa)"
    say "player: $PLAYER ($(hay mpv && mpv --version | head -1 || echo 'mpv de Termux NO'))"
    say "focus:  $FOCUS (levyra: pausa/reanuda mientras Vera habla)"
    exit 0
    ;;
  --kreate)
    say "Kreate no se usa (fallaba el audio focus). Para Levyra: --levyra"
    exit 1
    ;;
  --levyra)
    PLAYER="levyra"
    printf 'levyra' > "$HOME/.vera_player"
    say "modo: levyra guardado (intent directo a la app, sin yt-dlp)"; exit 0
    ;;
  --focus)
    FOCUS="auto"; printf 'auto' > "$HOME/.vera_focus"
    say "focus: auto (pausa/reanuda Levyra mientras Vera habla)"; exit 0
    ;;
  --sin-focus)
    FOCUS="0"; printf '0' > "$HOME/.vera_focus"
    say "focus: apagado"; exit 0
    ;;
  --play)
    EN_LLAMADA=0; FOCUS_PAUSADO=1
    focus_reanudar; say "play: Levyra reanudada"; exit 0
    ;;
  --pause)
    focus_pausar; say "pause: Levyra pausada"; exit 0
    ;;
  --descargar)
    MODO="descargar"; say "modo: descargar (baja el archivo y lo abre)"; exit 0
    ;;
  --stream)
    MODO="stream"; say "modo: stream (URL directa a mpv)"; exit 0
    ;;
  --estado)
    say "VER:      $VER"
    say "SERVER:   $SERVER"
    say "cola:     $(curl -sL -m 8 -o /dev/null -w '%{http_code}' "$COLA" 2>/dev/null)"
    if P="$(pendiente)"; then say "pendiente: ${P#*|}"; else say "pendiente: (nada)"; fi
    if [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; then
      say "bucle:    CORRIENDO (pid $(cat "$PIDF"))"
    else
      say "bucle:    PARADO -> arrancalo con: bash $0"
    fi
    exit 0
    ;;
  --una-vez)
    say "procesando una vez..."
    atender && say "listo" || say "no habia nada pendiente"
    exit 0
    ;;
  --probar)
    Q="${2:-the thrill is gone}"
    say "probando: $Q"
    if [ "$MODO" = "descargar" ]; then U="$(descargar "$Q" "")"; else U="$(buscar "$Q")"; fi
    if [ -z "$U" ]; then
      say "yt-dlp no devolvio nada. Motivo: $(tail -3 "$ERR" 2>/dev/null | tr '\n' ' ')"
      exit 1
    fi
    say "URL: $(printf '%s' "$U" | cut -c1-70)..."
    if abrir "$U"; then
      say "abri mpv"
      sleep 4
      input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1
      say "mande PLAY. Si no suena: subi el volumen del celu (o corre --volumen)"
    else
      say "no pude abrir mpv"
      exit 1
    fi
    exit 0
    ;;
  --volumen)
    # El volumen multimedia del celu puede haber quedado en 0 (nos paso con el
    # ducking). Esto lo sube 8 pasos y manda PLAY.
    for i in 1 2 3 4 5 6 7 8; do input keyevent KEYCODE_VOLUME_UP >/dev/null 2>&1; done
    input keyevent KEYCODE_MEDIA_PLAY >/dev/null 2>&1
    say "volumen subido 8 pasos + PLAY"
    exit 0
    ;;
  --parar)
    parar; say "silencio enviado"; exit 0
    ;;
esac

# ---------- bucle ----------
printf '%s' "$$" > "$PIDF"
say "VERA MUSICA $VER"
say "  server: $SERVER"
say "  mpv:    $MPV"
say "  (Ctrl+C para salir; deja Termux abierto o usa termux-wake-lock)"
siguiente_playlist() {
  local actual r sig vid tit
  actual="$(cat "$ACTUAL" 2>/dev/null)"
  [ -z "$actual" ] && return 1
  r="$(curl -sL -m 8 --get --data-urlencode "actual=$actual" "$SERVER/playlist/siguiente" 2>/dev/null)"
  case "$r" in *'"siguiente":null'*) return 1 ;; esac
  vid="$(printf '%s' "$r" | sed -n 's/.*"video_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
  tit="$(printf '%s' "$r" | sed -n 's/.*"titulo"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
  [ -z "$vid" ] && return 1
  say "  siguiente de la playlist: ${tit:-$vid}"
  # se encola para que el bucle lo tome en la proxima vuelta
  curl -sL -m 8 -X POST -H 'Content-Type: application/json' \
    -d "{\"tipo\":\"tema\",\"consulta\":\"${tit:-$vid}\",\"video_id\":\"$vid\",\"titulo\":\"${tit:-$vid}\"}" \
    "$SERVER/musica" >/dev/null 2>&1
  return 0
}

while true; do
  ordenes
  focus_auto
  atender_ring
  # AUTO-AVANCE: si mpv termino el tema y hay playlist, sigue con el proximo
  # Solo con el mpv de Termux sabemos si el tema termino (por el pid/socket).
  # LEVYRA: no hay pid; se avanza cuando paso la duracion del tema
  if [ "$PLAYER" = "levyra" ] && [ -f "$ACTUAL" ] && [ -s "$ACTUAL" ]; then
    fin="$(cat "$HOME/.vera_fin" 2>/dev/null)"
    if [ -n "$fin" ] && [ "$(date +%s)" -ge "$fin" ]; then
      siguiente_playlist && rm -f "$ACTUAL"
    fi
  fi
  if [ "$PLAYER" = "termux" ] && [ -f "$ACTUAL" ] && [ -s "$ACTUAL" ]; then
    if [ ! -f "$MPVPID" ] || ! kill -0 "$(cat "$MPVPID" 2>/dev/null)" 2>/dev/null; then
      siguiente_playlist && rm -f "$ACTUAL"
    fi
  fi
  atender || true
  # si esta sonando en el celu, mando la posicion REAL de mpv
  if [ "$PLAYER" = "termux" ] && [ -f "$MPVPID" ] && kill -0 "$(cat "$MPVPID")" 2>/dev/null; then
    EST="$(estado_mpv)"
    POS="${EST%%|*}"; RESTO="${EST#*|}"; DUR="${RESTO%%|*}"; PAU="${RESTO#*|}"
    if [ -n "$POS" ]; then
      ESTADO="sonando"
      case "$PAU" in true|True|TRUE|1) ESTADO="pausado" ;; esac
      curl -sL -m 5 -X POST -H 'Content-Type: application/json' \
        -d "{\"pos\":${POS:-0},\"dur\":${DUR:-0},\"estado\":\"$ESTADO\",\"reproductor\":\"mpv\",\"ts\":$(date +%s)}" \
        "$SERVER/ahora" >/dev/null 2>&1
    fi
  fi
  sleep 1
done
