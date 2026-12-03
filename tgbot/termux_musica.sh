#!/data/data/com.termux/files/usr/bin/bash
# Escucha los pedidos de musica que Vera manda por Telegram y los ABRE en el celu.
#
# COMO FUNCIONA:
#   1. El bot manda un mensaje con una linea 'TERMUX: <comando>'.
#   2. Este script lee esos mensajes y EJECUTA el comando (abre Spotify/VLC/etc).
#   3. Es LEGAL: solo abre la app con una busqueda. No baja musica.
#
# INSTALACION EN EL CELU (Termux, una vez):
#   pkg install curl jq termux-api
#   export TELEGRAM_TOKEN=...   # el token del bot
#   export CHAT_ID=7043094764   # tu chat
#   bash termux_musica.sh
#
# OJO: necesita termux-api + la app Termux:API (para termux-open-url).
set -u
TOKEN="${TELEGRAM_TOKEN:?falta TELEGRAM_TOKEN}"
CHAT="${CHAT_ID:?falta CHAT_ID}"
ULTIMO=0

echo "escuchando pedidos de musica de Vera (chat $CHAT)..."
while true; do
  R=$(curl -s -m 30 "https://api.telegram.org/bot$TOKEN/getUpdates?offset=$((ULTIMO+1))&timeout=20" 2>/dev/null)
  echo "$R" | jq -r '.result[]? | "\(.update_id) \(.message.chat.id) \(.message.text // "")"' 2>/dev/null |
  while read -r uid cid txt; do
    ULTIMO="$uid"
    [ "$cid" = "$CHAT" ] || continue
    case "$txt" in
      *TERMUX:*)
        CMD="${txt#*TERMUX: }"
        echo "-> ejecuto: $CMD"
        eval "$CMD" 2>/dev/null || am start -a android.intent.action.VIEW -d "${CMD#*\"}" 2>/dev/null
        ;;
    esac
  done
  sleep 2
done
