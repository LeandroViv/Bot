
#!/bin/bash
# RESPALDO DEL PROYECTO EN GITHUB — para que no se pierda si el sandbox muere.
#
# POR QUE: el sandbox se RECICLA (los procesos y /tmp se van, el repo queda) y
# ademas puede BORRARSE. El repo no tiene remote: si el sandbox desaparece, se
# pierde todo. Este script lo empuja a un repo de GitHub.
#
# USO:
#   export GH_TOKEN=tu_token_con_permiso_de_escritura
#   bash guardar_github.sh
#
# OPCIONAL: REPO (default LeandroViv/Bot), RAMA (default vera-backup).
set -u
AQUI_TOKEN="$(cd "$(dirname "$0")" && pwd)"
# TRAMPA: el GITHUB_TOKEN del sandbox es un token OAuth de la app de OpenHands
# (ghu_...) y es de SOLO LECTURA: con ese, el push da 403. El que escribe es el
# GH_TOKEN de .env.voz (ghp_...). Se carga de ahi si no vino por entorno.
if [ -z "${GH_TOKEN:-}" ] && [ -f "$AQUI_TOKEN/.env.voz" ]; then
  GH_TOKEN="$(grep -m1 -E '^(export )?GH_TOKEN=' "$AQUI_TOKEN/.env.voz" | cut -d= -f2- | tr -d '"' )"
  export GH_TOKEN
fi
TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
[ -z "$TOKEN" ] && { echo "falta GH_TOKEN (token con permiso de escritura)"; exit 1; }
REPO="${REPO:-LeandroViv/Bot}"
RAMA="${RAMA:-vera-backup}"
AQUI="$(cd "$(dirname "$0")" && pwd)"

echo "== copiando el repo (sin binarios pesados) =="
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Se copia SOLO lo versionable: nada de ollama2 (6.9 GB), apks, GTFS ni .git.
# Se usa tar (siempre esta) con exclusiones explicitas; rsync puede no estar y
# el fallback de cp NO respetaba los excludes -> subia el zip de 199 MB y
# GitHub rechazaba el push (limite 100 MB).
tar -C "$AQUI" -cf - \
  --exclude=.git --exclude=__pycache__ --exclude='*.pyc' \
  --exclude=ollama2 --exclude=_otros --exclude=Bot/muestras_voz \
  --exclude=tgbot/gtfs --exclude=tgbot/gtfs_madrid \
  --exclude='*.zip' --exclude='*.mp3' --exclude='*.ogg' --exclude='*.wav' \
  --exclude='*.onnx' --exclude='*.apk' --exclude='*.AppImage' \
  --exclude='.env' --exclude='.env.*' --exclude='.env.voz' \
  --exclude='token.txt' --exclude='agente.key' \
  . | tar -C "$TMP" -xf -

# ¡¡SEGURIDAD!!: el repo es PUBLICO. Nada de secretos.
find "$TMP" -type f \( -name 'token*.txt' -o -name 'agente.key' \
     -o -name '.env*' -o -name '*.env' \) -delete 2>/dev/null
# Redacto cualquier secreto que haya quedado escrito en codigo o docs.
grep -rlE '[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}|sk-or-v1-[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}' "$TMP" 2>/dev/null | while read -r _f; do
  sed -i -E \
    -e 's/[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}/<TOKEN-BORRADO>/g' \
    -e 's/sk-or-v1-[A-Za-z0-9]{20,}/<KEY-BORRADA>/g' \
    -e 's/nvapi-[A-Za-z0-9_-]{20,}/<KEY-BORRADA>/g' \
    -e 's/ghp_[A-Za-z0-9]{30,}/<TOKEN-BORRADO>/g' "$_f"
done
echo "== verificando que no queden claves =="
_leak=$(grep -rlE 'nvapi-[A-Za-z0-9_-]{20,}|sk-or-v1-[A-Za-z0-9]{20,}|[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}' "$TMP" 2>/dev/null | head -3)
if [ -n "$_leak" ]; then
  echo "  ABORTADO: todavia hay claves en:"; echo "$_leak" | sed 's/^/    /'
  exit 1
fi
echo "  limpio"

cd "$TMP" || exit 1
git init -q
git add -A
git -c user.email="openhands@all-hands.dev" -c user.name="openhands" \
    commit -q -m "Respaldo Vera $(TZ=America/Argentina/Buenos_Aires date '+%Y-%m-%d %H:%M')" || true
git remote add origin "https://${TOKEN}@github.com/${REPO}.git"
_salida="$(git push origin "HEAD:${RAMA}" --force 2>&1)"
_rc=$?
echo "$_salida" | tail -20
if [ "$_rc" -eq 0 ]; then
  echo "LISTO: https://github.com/${REPO}/tree/${RAMA}"
else
  echo "FALLO el push (rc=$_rc). Motivo completo arriba."
  exit 1
fi
