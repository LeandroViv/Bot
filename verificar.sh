
#!/data/data/com.termux/files/usr/bin/bash
# Verifica, DESDE LA COMPU, que el bridge de RiPlay responda.
# Uso: bash verificar.sh 192.168.1.10 8765 <token>
set -u
HOST="${1:-}"
PUERTO="${2:-8765}"
TOKEN="${3:-}"
if [ -z "$HOST" ]; then
  echo "uso: bash verificar.sh <ip-del-celu> [puerto] [token]"
  exit 2
fi
BASE="http://$HOST:$PUERTO/api/v1"
echo "== 1) /ping (no pide token)"
curl -s -m 8 "$BASE/ping" && echo || { echo "   FALLO: el bridge no responde en $BASE"; exit 1; }
if [ -n "$TOKEN" ]; then
  echo "== 2) /health (con token)"
  curl -s -m 8 -H "Authorization: Bearer $TOKEN" "$BASE/health" && echo
  echo "== 3) /library/tracks?limit=3"
  curl -s -m 8 -H "Authorization: Bearer $TOKEN" "$BASE/library/tracks?limit=3" && echo
fi
echo "== listo"
