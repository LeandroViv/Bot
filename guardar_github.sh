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
TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
[ -z "$TOKEN" ] && { echo "falta GH_TOKEN (token con permiso de escritura)"; exit 1; }
REPO="${REPO:-LeandroViv/Bot}"
RAMA="${RAMA:-vera-backup}"
AQUI="$(cd "$(dirname "$0")" && pwd)"

echo "== copiando el repo (sin binarios pesados) =="
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Se copia SOLO lo versionable, con TAR (rsync NO esta instalado en el
# sandbox: usar rsync hacia que la copia quedara en 4 KB sin avisar).
tar -C "$AQUI" -cf - \
    --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='ollama2' --exclude='apk/*.AppImage' --exclude='apk/*.apk' \
    --exclude='riplay_ma/data' --exclude='*.env' --exclude='.env*' \
    . 2>/dev/null | tar -C "$TMP" -xf - 2>/dev/null
if [ -z "$(ls -A "$TMP" 2>/dev/null)" ]; then
  echo "  la copia quedo VACIA: aborto (mejor no pushear nada)"
  exit 1
fi

# ¡¡SEGURIDAD!!: el repo es PUBLICO. Nada de secretos.
# (29/11) Se agregan los TOKENS DEL BOT: estaban versionados y este script los
# copiaba igual. Ahora se borran SIEMPRE del respaldo, y al final se verifica
# que no quedo ninguno (si quedo, se aborta: mejor no respaldar que filtrar).
find "$TMP" -type f \( -name 'token*.txt' -o -name 'agente.key' \
     -o -name '*.key' -o -name '.env*' -o -name '*.env' \) -delete 2>/dev/null
find "$TMP" -type d \( -name 'riplay_ma' -o -name 'data' \) -prune \
     -exec rm -rf {} + 2>/dev/null
echo "== verificando que no queden credenciales =="
_leakc=$(find "$TMP" -type f \( -name 'token*.txt' -o -name '*.key' \
          -o -name '.env*' -o -name '*.env' \) 2>/dev/null | head -3)
if [ -n "$_leakc" ]; then
  echo "  ABORTADO: quedaron credenciales:"; echo "$_leakc" | sed 's/^/    /'
  exit 1
fi
# Redacto cualquier secreto que haya quedado escrito en codigo o docs.
grep -rlE '[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}|sk-or-v1-[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}' "$TMP" 2>/dev/null | while read -r _f; do
  sed -i -E \
    -e 's/[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}/<TOKEN-BORRADO>/g' \
    -e 's/sk-or-v1-[A-Za-z0-9]{20,}/<KEY-BORRADA>/g' \
    -e 's/nvapi-[A-Za-z0-9_-]{20,}/<KEY-BORRADA>/g' "$_f"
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
# AUTENTICACION (29/11): con un token de GitHub APP, poner el token PELADO en
# la URL da 403 ("Permission ... denied"), aunque la API diga push:true. Git
# exige el usuario `x-access-token` para tokens de App. Con un PAT clasico
# tambien funciona esta forma, asi que se usa siempre.
git remote add origin "https://x-access-token:${TOKEN}@github.com/${REPO}.git"
# OJO (29/11): antes era `if git push ... | tail -3`. El exit status de un
# pipeline es el del ULTIMO comando (`tail`), que siempre sale 0 -> decia
# "LISTO" aunque el push fallara con 403. Se captura el codigo REAL con
# PIPESTATUS.
git push origin "HEAD:${RAMA}" --force 2>&1 | tail -3
_rc="${PIPESTATUS[0]}"
if [ "$_rc" -eq 0 ]; then
  echo "LISTO: https://github.com/${REPO}/tree/${RAMA}"
else
  echo "FALLO el push (codigo $_rc): el token no tiene permiso de ESCRITURA"
  echo "  en ${REPO}, o la rama esta protegida."
  # DIAGNOSTICO REAL (29/11): el token de la App de este entorno dice
  # push:true en la API pero devuelve 403 "Resource not accessible by
  # integration" al escribir. O sea: LEE repos, pero no tiene el permiso
  # Contents: Read and write. Se explica como arreglarlo, sin adivinar.
  echo ""
  echo "  CAUSA MAS PROBABLE: el token es de una GitHub App sin 'Contents: write'."
  echo "  OPCIONES:"
  echo "    1) En la App: Settings > Permissions > Repository permissions >"
  echo "       Contents = Read and write, y reinstalarla en el repo."
  echo "    2) Usar un PAT clasico con scope 'repo':"
  echo "         export GH_TOKEN=ghp_...   && bash $0"
  exit 1
fi
