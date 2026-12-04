
SERVER="http://127.0.0.1:12001"
CONSULTA="thrill is gone de bb king"
log() { if [ "${1:-}" = "-n" ]; then shift; printf '%s' "$*"; else printf '%s\n' "$*"; fi; }
reportar() { curl -s -m 8 --get --data-urlencode "que=$1" --data-urlencode "ok=$2" --data-urlencode "detalle=${3:-}" "$SERVER/reporte" >/dev/null 2>&1; }
url_audio() { python3 /workspace/ver_audio_url.py "$1" 2>/dev/null; }
