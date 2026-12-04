#!/data/data/com.termux/files/usr/bin/bash
# ============================================================
#  VERA MUSICA con VLC ANDROID (streaming, 2do plano)
# ============================================================
# Igual que en Windows: NO se baja el audio. Se saca la URL del stream y se la
# pasa a VLC, que la reproduce EN VIVO y EN SEGUNDO PLANO.
#
# Por que asi: bajar el audio en Termux se cuelga (falta ffmpeg para los
# pedacitos HLS). Sacar solo la URL (-g) NO necesita ffmpeg. Y VLC Android
# SI reproduce una URL de stream.
#
# REQUISITOS (en el celu):
#   pkg install python nodejs termux-api jq curl
#   pip install -U yt-dlp
#   + la app VLC Android (org.videolan.vlc)
#
# USO:  bash musica_vlc.sh
#       bash musica_vlc.sh --probar <video_id>
# ============================================================
VERA_URL="${VERA_URL:-https://work-2-${RUNTIME_ID:-cggskukbpfpfmajs}.prod-runtime.all-hands.dev}"
OPENHANDS_API_KEY="${OPENHANDS_API_KEY:-}"
CADA="${CADA:-5}"
LOG="${TMPDIR:-.}/vera_vlc.log"
set -u

# --- saca la URL del stream (rapido, sin bajar, sin ffmpeg) ---
url_stream() {
  local ID="$1" R=()
  command -v node >/dev/null 2>&1 && R=(--js-runtimes node)
  timeout 45 yt-dlp "${R[@]}" -g -f "bestaudio/best" \
    "https://www.youtube.com/watch?v=$ID" 2>>"$LOG" | grep "^http" | head -1
}

# --- reproduce una URL con VLC Android (2do plano) ---
vlc_play() {
  local U="$1"
  [ -n "$U" ] || return 1
  # Intent DIRECTO a VLC (no al navegador).
  if am start -a android.intent.action.VIEW -d "$U" \
       -n org.videolan.vlc/.StartActivity >/dev/null 2>&1; then
    return 0
  fi
  # Si no tiene el paquete exacto, intento generico (el sistema elige VLC).
  am start -a android.intent.action.VIEW -d "$U" -t "audio/*" >/dev/null 2>&1
}

url_actual() {
  [ -n "$OPENHANDS_API_KEY" ] || { echo ""; return; }
  curl -s -m 15 -H "Authorization: Bearer $OPENHANDS_API_KEY" \
    "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100" 2>/dev/null |
  jq -r '.items[]? | select(.status=="RUNNING") | .exposed_urls[]?
         | select(.name=="WORKER_2") | .url' 2>/dev/null | head -1
}

echo "== VERA MUSICA (VLC Android) =="
for c in curl jq; do
  command -v "$c" >/dev/null 2>&1 || { echo "FALTA: $c -> pkg install $c"; exit 1; }
done
command -v yt-dlp >/dev/null 2>&1 || python3 -c "import yt_dlp" 2>/dev/null || \
  { echo "FALTA: yt-dlp -> pip install -U yt-dlp"; exit 1; }
command -v node >/dev/null 2>&1 || echo "AVISO: falta node -> pkg install nodejs"
# ¿esta VLC instalado?
if ! pm list packages 2>/dev/null | grep -q videolan; then
  echo "AVISO: no veo VLC Android. Instalalo (Play Store / F-Droid)."
fi
termux-wake-lock 2>/dev/null || true

if [ "${1:-}" = "--probar" ]; then
  ID="${2:-}"
  [ -n "$ID" ] || { echo "uso: bash musica_vlc.sh --probar <video_id>"; exit 1; }
  echo "1) saco la URL del stream..."
  U=$(url_stream "$ID")
  [ -n "$U" ] || { echo "   FALLO (log: $LOG)"; tail -5 "$LOG"; exit 1; }
  echo "   OK: $(echo "$U" | cut -c1-55)..."
  echo "2) la mando a VLC..."
  if vlc_play "$U"; then echo "   VLC deberia estar sonando."; else echo "   no pude abrir VLC"; fi
  exit 0
fi

echo "escuchando (cada ${CADA}s) | server: $VERA_URL"
while true; do
  R=$(curl -s -m 15 "${VERA_URL%/}/musica" 2>/dev/null)
  if [ -z "$R" ]; then
    N=$(url_actual); [ -n "$N" ] && VERA_URL="$N" && echo "URL nueva: $VERA_URL"
    sleep 8; continue
  fi
  echo "$R" | jq -r '.pendientes[]? | "\(.video_id // "")\t\(.comando)"' 2>/dev/null |
  while IFS=$'\t' read -r ID CMD; do
    [ -n "$ID" ] || continue
    echo "-> tema $ID"
    U=$(url_stream "$ID")
    if vlc_play "$U"; then
      ENC=$(jq -rn --arg s "$CMD" '$s|@uri')
      curl -s -m 12 "${VERA_URL%/}/musica?hecho=$ENC" >/dev/null 2>&1
      echo "   mandado a VLC"
    else
      echo "   fallo (log: $LOG)"
    fi
  done
  sleep "$CADA"
done
