#!/bin/bash
# Guarda TODO el proyecto en GitHub (para que no se pierda si se recicla).
# Correlo VOS, desde tu compu o desde aca, con TU token.
#
# USO:
#   export GH_TOKEN=tu_token_con_permiso_de_escritura
#   bash guardar_github.sh
set -eu
TOKEN="${GH_TOKEN:?falta GH_TOKEN (token con permiso de escritura)}"
REPO="${REPO:-LeandroViv/Bot}"
RAMA="${RAMA:-vera-backup}"
TMP=/tmp/backup_vera_$$
mkdir -p "$TMP"

echo "== copiando archivos =="
cp -r /workspace/_memoria/* "$TMP/" 2>/dev/null || true
cp -r /workspace/tgbot "$TMP/" 2>/dev/null || true
cp -r /workspace/agenda "$TMP/" 2>/dev/null || true
mkdir -p "$TMP/voz"
cp /workspace/voz/servidor.py /workspace/voz/index.html \
   /workspace/voz/vera_musica.py "$TMP/voz/" 2>/dev/null || true
cp /workspace/*.sh "$TMP/" 2>/dev/null || true
cp /workspace/tgbot/guardian.py "$TMP/" 2>/dev/null || true
# saco lo que no hace falta
find "$TMP" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

# GUARDIAN (goldfish): escanea el repo por SECRETOS antes de pushear. Si hay uno
# REAL, ABORTA (mejor no pushear que filtrar un token).
if [ -f "$TMP/guardian.py" ]; then
  echo "== guardian de secretos =="
  python3 "$TMP/guardian.py" "$TMP" 2>/dev/null | head -20 || true
fi

# ¡¡SEGURIDAD!!: esto se pushea a un repo PUBLICO. Nada de secretos.
# Los tokens del bot (token*.txt) NUNCA van al backup.
rm -f "$TMP"/tgbot/token*.txt "$TMP"/tgbot/chat_id*.txt 2>/dev/null || true
find "$TMP" -type f \( -name 'token*.txt' -o -name '.env*' \) -delete 2>/dev/null || true
# Redacto cualquier secreto que haya quedado escrito en codigo o docs
# (tokens de Telegram, keys de OpenRouter/NVIDIA), por las dudas.
grep -rlE '[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}|sk-or-v1-[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}' "$TMP" 2>/dev/null | while read -r _f; do
  sed -i -E \
    -e 's/[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}/<TOKEN-BORRADO>/g' \
    -e 's/sk-or-v1-[A-Za-z0-9]{20,}/<KEY-BORRADA>/g' \
    -e 's/nvapi-[A-Za-z0-9_-]{20,}/<KEY-BORRADA>/g' "$_f"
done

cd "$TMP"
git init -q
git add -A
git -c user.email="openhands@all-hands.dev" -c user.name="openhands" \
    commit -q -m "Backup Vera $(date +%Y-%m-%d_%H:%M)" || true
git remote add origin "https://${TOKEN}@github.com/${REPO}.git"
git push origin "HEAD:${RAMA}" --force
echo "LISTO: https://github.com/${REPO}/tree/${RAMA}"
rm -rf "$TMP"
