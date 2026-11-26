#!/data/data/com.termux/files/usr/bin/bash
# ============================================================
#  VERA MUSICA EN SEGUNDO PLANO (Termux)
# ============================================================
# El sandbox busca el video (rapido) y guarda su ID. El celu BAJA el audio y lo
# reproduce con termux-media-player -> SUENA EN 2do PLANO, sin abrir YouTube.
#
# USO:
#   pkg install python termux-api jq curl
#   pip install -U yt-dlp
#   bash fondo.sh
#
# Diagnostico:  bash fondo.sh --probar <video_id>
# ============================================================
VERA_URL="${VERA_URL:-https://work-2-${RUNTIME_ID:-cggskukbpfpfmajs}.prod-runtime.all-hands.dev}"
OPENHANDS_API_KEY="${OPENHANDS_API_KEY:-}"
CADA="${CADA:-5}"
LOG="${TMPDIR:-.}/vera_musica.log"
set -u

# ---------- FUNCIONES (van ANTES de usarlas) ----------
bajar() {
  # Descarga el audio probando VARIOS clientes de YouTube (uno va a andar).
  local ID="$1" OUT="$2" cl RUNTIME=()
  command -v node >/dev/null 2>&1 && RUNTIME=(--js-runtimes node)
  for cl in android web_safari tv ios default; do
    echo "   cliente: $cl" >>"$LOG"
    if timeout 90 yt-dlp "${RUNTIME[@]}" \
         -f "bestaudio[ext=m4a]/bestaudio/best" \
         --extractor-args "youtube:player_client=$cl" \
         --hls-prefer-native --no-part --no-check-certificates \
         --retries 5 --fragment-retries 5 --concurrent-fragments 4 \
         -o "$OUT" --force-overwrites \
         "https://www.youtube.com/watch?v=$ID" >>"$LOG" 2>&1; then
      [ -s "$OUT" ] && return 0
    fi
  done
  return 1
}

reproducir() {
  local ID="$1" ARCH
  [ -n "$ID" ] || { echo "   (sin video_id)"; return 1; }
  ARCH="${TMPDIR:-.}/vera_musica.m4a"
  echo "-> bajo el audio del video $ID"
  if bajar "$ID" "$ARCH"; then
    termux-volume music 15 2>/dev/null
    termux-media-player stop 2>/dev/null
    if command -v termux-media-player >/dev/null 2>&1; then
      termux-media-player play "$ARCH" 2>>"$LOG"
      sleep 1; echo "   suena!"; return 0
    fi
  fi
  echo "   no pude bajar/reproducir. Log:"; tail -4 "$LOG"
  return 1
}

url_actual() {
  [ -n "$OPENHANDS_API_KEY" ] || { echo ""; return; }
  curl -s -m 15 -H "Authorization: Bearer $OPENHANDS_API_KEY" \
    "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100" 2>/dev/null |
  jq -r '.items[]? | select(.status=="RUNNING") | .exposed_urls[]?
         | select(.name=="WORKER_2") | .url' 2>/dev/null | head -1
}

# ---------- ARRANQUE ----------
echo "== VERA MUSICA (2do plano) =="
FALTA=0
for c in curl jq; do
  command -v "$c" >/dev/null 2>&1 || { echo "FALTA: $c  ->  pkg install $c"; FALTA=1; }
done
command -v termux-media-player >/dev/null 2>&1 || { echo "FALTA: termux-api  ->  pkg install termux-api"; FALTA=1; }
command -v yt-dlp >/dev/null 2>&1 || python3 -c "import yt_dlp" 2>/dev/null || \
  { echo "FALTA: yt-dlp  ->  pip install -U yt-dlp"; FALTA=1; }
[ "$FALTA" = 1 ] && { echo "instala lo de arriba y volve"; exit 1; }
command -v ffmpeg >/dev/null 2>&1 || echo "AVISO: falta ffmpeg -> pkg install ffmpeg"
echo "dependencias OK"
termux-wake-lock 2>/dev/null || true

# ---------- MODO PRUEBA ----------
if [ "${1:-}" = "--probar" ]; then
  ID="${2:-}"
  [ -n "$ID" ] || { echo "uso: bash fondo.sh --probar <video_id>"; exit 1; }
  ARCH="${TMPDIR:-.}/vera_prueba.m4a"
  echo "1) bajo el audio ($ID)..."
  if bajar "$ID" "$ARCH"; then
    echo "   OK ($(du -h "$ARCH" 2>/dev/null | cut -f1))"
  else
    echo "   FALLO. Log:"; tail -8 "$LOG"; exit 1
  fi
  echo "2) subo volumen y reproduzco 10s..."
  termux-volume music 15 2>/dev/null
  termux-media-player play "$ARCH"; sleep 10; termux-media-player stop
  echo "   si no escuchaste: subile el volumen MULTIMEDIA a Android."
  exit 0
fi

# ---------- LOOP ----------
echo "escuchando (cada ${CADA}s) | server: $VERA_URL"
while true; do
  R=$(curl -s -m 15 "${VERA_URL%/}/musica" 2>/dev/null)
  if [ -z "$R" ]; then
    N=$(url_actual); [ -n "$N" ] && VERA_URL="$N" && echo "URL nueva: $VERA_URL"
    sleep 8; continue
  fi
  echo "$R" | jq -r '.pendientes[]? | "\(.video_id // "")\t\(.comando)"' 2>/dev/null |
  while IFS=$'\t' read -r ID CMD; do
    if reproducir "$ID"; then
      ENC=$(jq -rn --arg s "$CMD" '$s|@uri')
      curl -s -m 12 "${VERA_URL%/}/musica?hecho=$ENC" >/dev/null 2>&1
    fi
  done
  sleep "$CADA"
done
