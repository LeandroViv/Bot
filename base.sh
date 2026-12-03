
log(){ echo "   [log] $*"; }
carpeta_publica(){ echo "/tmp/kv/mus"; }
pm(){ echo "package:com.ebol.kreateapp"; }
timeout(){ [ -n "${1:-}" ] && shift; "$@"; }
_reanudar_riplay(){ echo "   [play] refuerzo enviado"; }
dumpsys(){ echo "MediaSessionService:"; echo "  com.ebol.kreateapp"; echo "    state=PlaybackState {state=3, position=1000}"; }
am(){ echo "   [am] $*"; }
monkey(){ echo "   [monkey] $*"; }
indexar(){ return 0; }
KREATE_HTTP_PORT=8899
KREATE_HTTP_PID=""
