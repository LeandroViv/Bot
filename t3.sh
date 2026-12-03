
#!/bin/bash
set -u
log(){ echo "   [log] $*"; }
reportar(){ echo "   [reportar] $*"; }
_est_set(){ :; }
HOME=/tmp/kt8/home
SERVER=http://x
CONSULTA=""
VID=""
VID_ACTUAL=""
KREATE_PKG=""
KREATE_PKG_FILE="$HOME/.vera_kreate_pkg"
KREATE_NOMBRES="me.knighthat.kreate me.knighthat.kreate3"
APP=""
MPV_SOCK=/tmp/kt8/nope.sock
R=/workspace/project/46f8fa06c9da45968718351458471c11/termux_musica2.sh
for fn in _sinac_sh _tema_coincide _pkg_tema_actual _pkg_sonando _reanudar_riplay; do
  eval "$(sed -n "/^$fn() {/,/^}/p" $R)"
done
eval "$(sed -n '/^_kreate_pkg_guardar() {/,/^}/p' $R)"
eval "$(sed -n '/^_kreate_pkg() {/,/^}/p' $R)"
eval "$(sed -n '/^_kreate_pkg_por_intent() {/,/^}/p' $R)"
eval "$(sed -n '/^_verificar_tema() {/,/^}/p' $R)"
eval "$(sed -n '/^kreate_abrir_url() {/,/^}/p' $R)"
eval "$(sed -n '/^kreate_abrir() {/,/^}/p' $R)"
eval "$(sed -n '/^uri_mediastore() {/,/^}/p' $R)"
eval "$(sed -n '/^indexar() {/,/^}/p' $R)"
eval "$(sed -n '/^buscar_archivo_bajado() {/,/^}/p' $R)"
eval "$(sed -n '/^carpeta_publica() {/,/^}/p' $R)"
eval "$(sed -n '/^_bajar_y_abrir_archivo() {/,/^}/p' $R)"
eval "$(sed -n '/^reproducir_kreate() {/,/^}/p' $R)"
resolver_id(){ echo "P_Qw4KgqpYI"; }
descargar_async(){ return 0; }
listar_apps_audio(){ :; }

echo "=== A) Kreate v2 (link) ==="
reproducir_kreate "The Thrill Is Gone - B.B. King"
echo "   exit=$?"
echo "--- am.log ---"; cat /tmp/kt8/am.log 2>/dev/null | sed 's/^/     /'

echo
echo "=== B) Kreate3 (archivo) ==="
rm -f "$KREATE_PKG_FILE"
printf 'me.knighthat.kreate3\n' > "$KREATE_PKG_FILE"
KREATE_PKG=""
: > /tmp/kt8/am.log
cp /tmp/kt8/sdcard/Music/vera_VID9.m4a /tmp/kt8/sdcard/Music/vera_P_Qw4KgqpYI.m4a
reproducir_kreate "The Thrill Is Gone"
echo "   exit=$?"
echo "--- am.log ---"; cat /tmp/kt8/am.log 2>/dev/null | sed 's/^/     /'
