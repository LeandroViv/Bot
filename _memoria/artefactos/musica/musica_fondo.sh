#!/data/data/com.termux/files/usr/bin/bash
# ============================================================
#  VERA MUSICA EN SEGUNDO PLANO (Termux)
# ============================================================
# Que hace: cuando le pedis musica a Vera, ESTE script (en el celu) busca el
# tema, saca la URL del audio (con SU IP, por eso no da 403) y lo reproduce con
# mpv -> SUENA EN SEGUNDO PLANO (podes usar otras apps).
#
# Por que asi: la app de YouTube PAUSA al cambiar de app (salvo Premium). mpv en
# Termux no: sigue sonando con termux-wake-lock.
#
# LEGAL: usa yt-dlp para el stream publico (uso personal), no baja ni redistribuye.
#
# USO:
#   pkg install python mpv termux-api jq curl
#   pip install yt-dlp
#   bash musica_fondo.sh
# ============================================================
VERA_URL="${VERA_URL:-https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev}"
OPENHANDS_API_KEY="${OPENHANDS_API_KEY:-}"
CADA="${CADA:-5}"
set -u

echo "== VERA MUSICA (2do plano) =="
command -v mpv >/dev/null 2>&1 || { echo "falta mpv -> pkg install mpv"; exit 1; }
command -v yt-dlp >/dev/null 2>&1 || python3 -c "import yt_dlp" 2>/dev/null || \
  { echo "falta yt-dlp -> pip install yt-dlp"; exit 1; }
termux-wake-lock 2>/dev/null || true

url_actual() {
  [ -n "$OPENHANDS_API_KEY" ] || { echo ""; return; }
  curl -s -m 15 -H "Authorization: Bearer $OPENHANDS_API_KEY" \
    "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100" 2>/dev/null |
  jq -r '.items[]? | select(.status=="RUNNING") | .exposed_urls[]?
         | select(.name=="WORKER_2") | .url' 2>/dev/null | head -1
}

# Reproduce una consulta en 2do plano con mpv.
reproducir() {
  local Q="$1"
  echo "-> buscando: $Q"
  # Saca la URL directa del audio (con la IP del CELU -> sin 403).
  local U
  U=$(yt-dlp -f "bestaudio[ext=m4a]/bestaudio" -g "ytsearch1:$Q" 2>/dev/null | head -1)
  if [ -z "$U" ]; then
    echo "   (no encontre el audio)"
    return 1
  fi
  # Corta lo que estuviera sonando y arranca el nuevo (en 2do plano).
  pkill -f "mpv.*--no-video" 2>/dev/null
  sleep 0.5
  setsid mpv --no-video --really-quiet --force-window=no "$U" \
    >/dev/null 2>&1 < /dev/null &
  echo "   suena!"
}

echo "escuchando (cada ${CADA}s) | server: $VERA_URL"
while true; do
  R=$(curl -s -m 15 "${VERA_URL%/}/musica" 2>/dev/null)
  if [ -z "$R" ]; then
    N=$(url_actual); [ -n "$N" ] && VERA_URL="$N" && echo "URL nueva: $VERA_URL"
    sleep 8; continue
  fi
  echo "$R" | jq -r '.pendientes[]? | "\(.consulta)\t\(.comando)"' 2>/dev/null |
  while IFS=$'\t' read -r Q CMD; do
    [ -n "$Q" ] || continue
    if reproducir "$Q"; then
      ENC=$(jq -rn --arg s "$CMD" '$s|@uri')
      curl -s -m 12 "${VERA_URL%/}/musica?hecho=$ENC" >/dev/null 2>&1
    fi
  done
  sleep "$CADA"
done
