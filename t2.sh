
#!/bin/bash
set -u
log(){ echo "   [log] $*"; }
reportar(){ echo "   [reportar] $*"; }
HOME=/tmp/kt8/home
KREATE_PKG=""
KREATE_PKG_FILE="$HOME/.vera_kreate_pkg"
eval "$(sed -n '/^uri_mediastore() {/,/^}/p' /workspace/project/46f8fa06c9da45968718351458471c11/termux_musica2.sh)"
eval "$(sed -n '/^indexar() {/,/^}/p' /workspace/project/46f8fa06c9da45968718351458471c11/termux_musica2.sh)"
eval "$(sed -n '/^carpeta_publica() {/,/^}/p' /workspace/project/46f8fa06c9da45968718351458471c11/termux_musica2.sh)"
F="$(carpeta_publica)/vera_VID9.m4a"
echo "archivo: $F  existe=$([ -s "$F" ] && echo si || echo no)"
echo "uri: [$(uri_mediastore "$F")]"
indexar "$F" && echo "indexar OK" || echo "indexar FALLO"
echo "--- ahora con content ROTO (sin comando) ---"
mkdir -p /tmp/kt8/bin2; PATH=/tmp/kt8/bin2:/usr/bin:/bin
command -v content >/dev/null && echo "content presente" || echo "content ausente"
