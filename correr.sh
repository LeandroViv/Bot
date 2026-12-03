
SERVER="http://127.0.0.1:12001"
VER="test"
log() { printf '%s\n' "$*"; }
reportar() { echo "  [reporte] $1 ok=$2 $3"; }
resolver_id() { echo "TESTVID123"; }
url_audio() { python3 ./url_audio.py; }
termux_despertar() { :; }
parar_reproduccion() { :; }
