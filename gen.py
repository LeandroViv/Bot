
src = open('/workspace/project/46f8fa06c9da45968718351458471c11/termux_musica2.sh', encoding='utf-8').read()
partes = ['''log(){ echo "   [log] $*"; }
reportar(){ echo "   [reportar] $*"; }
_est_set(){ :; }
# carpeta_publica devuelve OTRA carpeta (la que NO tiene el archivo):
carpeta_publica(){ echo "/tmp/kt3/vacia"; }
mkdir -p /tmp/kt3/vacia
pm(){ echo "package:com.ebol.kreateapp"; }
timeout(){ [ -n "${1:-}" ] && shift; "$@"; }
monkey(){ :; }
cmd(){ :; }
_reanudar_riplay(){ echo "   [play]"; }
am(){ echo "   [am] $*"; }
dumpsys(){ echo "MediaSessionService:"; echo "  com.ebol.kreateapp"; echo "    state=PlaybackState {state=3, position=1}"; echo "    metadata: description=thrill is gone bb king"; }
KREATE_HTTP_PORT=8910
KREATE_HTTP_PID=""
indexar(){ return 0; }
HOME="/tmp/kt3"
''']
for n in ('buscar_archivo_bajado','_kreate_http_arrancar','kreate_abrir_url','_kreate_pkg','_pkg_tema_actual','_tema_coincide','_sinac_sh'):
    i = src.index(n + '() {'); j = src.index('\n}\n', i) + 3
    partes.append(src[i:j])
partes.append('''
echo "=== el archivo esta en /tmp/kt3/otra, la carpeta calculada es /tmp/kt3/vacia ==="
echo "  buscar_archivo_bajado: [$(buscar_archivo_bajado MP4TEST)]"
echo
echo "=== reproducir_kreate completo ==="
''')
i = src.index('reproducir_kreate() {'); j = src.index('\n}\n', i) + 3
partes.append(src[i:j])
partes.append('''
CONSULTA="thrill is gone bb king"
reproducir_kreate "$CONSULTA"
echo "  devolvio: $?"
kill $(cat /tmp/kt3/.vera_kreate_http.pid) 2>/dev/null
''')
open('/tmp/kt3/t.sh','w').write(''.join(partes))
print("generado")
