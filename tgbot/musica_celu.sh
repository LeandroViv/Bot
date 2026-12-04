#!/data/data/com.termux/files/usr/bin/bash
# ============================================================
#  VERA MUSICA — para Termux (SIN python, liviano)
# ============================================================
# Le pedis musica a Vera (por voz o Telegram) y este script la abre en el celu:
# Spotify / Deezer / YouTube Music / VLC.
# LEGAL: solo ABRE la app con una busqueda. No baja musica.
#
# USO:
#   1. pkg install curl jq termux-api
#   2. chmod +x musica.sh && ./musica.sh
# ============================================================
VERA_URL="${VERA_URL:-https://work-2-${RUNTIME_ID:-cggskukbpfpfmajs}.prod-runtime.all-hands.dev}"
OPENHANDS_API_KEY="${OPENHANDS_API_KEY:-}"
CADA="${CADA:-5}"
set -u

echo "== VERA MUSICA =="
command -v curl >/dev/null 2>&1 || { echo "falta curl -> pkg install curl"; exit 1; }
command -v jq   >/dev/null 2>&1 || { echo "falta jq -> pkg install jq"; exit 1; }
command -v termux-open-url >/dev/null 2>&1 || echo "OJO: falta termux-api (pkg install termux-api + app Termux:API)"
termux-wake-lock 2>/dev/null || true

# URL del server, sacada sola de la API (si hay key).
url_actual() {
  [ -n "$OPENHANDS_API_KEY" ] || { echo ""; return; }
  curl -s -m 15 -H "Authorization: Bearer $OPENHANDS_API_KEY" \
    "https://app.all-hands.dev/api/v1/sandboxes/search?limit=100" 2>/dev/null |
  jq -r '.items[]? | select(.status=="RUNNING") | .exposed_urls[]?
         | select(.name=="WORKER_2") | .url' 2>/dev/null | head -1
}

# Abre un comando (termux-open-url, o am start de respaldo).
abrir() {
  local CMD="$1" URL
  if echo "$CMD" | grep -q termux-open-url; then
    eval "$CMD" 2>/dev/null && return 0
  fi
  URL=$(echo "$CMD" | sed -n 's/.*-d "\(.*\)"/\1/p')
  [ -n "$URL" ] || URL=$(echo "$CMD" | sed -n 's/.*termux-open-url "\(.*\)"/\1/p')
  if [ -n "$URL" ]; then
    am start -a android.intent.action.VIEW -d "$URL" 2>/dev/null && return 0
    termux-open-url "$URL" 2>/dev/null && return 0
  fi
  return 1
}

echo "escuchando (cada ${CADA}s) | server: $VERA_URL"
while true; do
  R=$(curl -s -m 15 "${VERA_URL%/}/musica" 2>/dev/null)
  if [ -z "$R" ]; then
    N=$(url_actual); [ -n "$N" ] && VERA_URL="$N" && echo "URL nueva: $VERA_URL"
    sleep 8; continue
  fi
  echo "$R" | jq -r '.pendientes[]?.comando' 2>/dev/null | while read -r CMD; do
    [ -n "$CMD" ] || continue
    if abrir "$CMD"; then
      # Codifico con jq (sin python) y aviso que ya lo hice.
      ENC=$(jq -rn --arg s "$CMD" '$s|@uri')
      curl -s -m 12 "${VERA_URL%/}/musica?hecho=$ENC" >/dev/null 2>&1
      echo "listo!"
    fi
  done
  sleep "$CADA"
done
