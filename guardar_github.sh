#!/bin/bash
# RESPALDO DEL PROYECTO EN GITHUB — para que no se pierda si el sandbox muere.
#
# POR QUE: el sandbox se RECICLA (los procesos y /tmp se van, el repo queda) y
# ademas puede BORRARSE. El proyecto NO tiene remote: si el sandbox desaparece,
# se pierde todo. Este script lo empuja a LeandroViv/Bot, rama vera-backup.
#
# USO:
#   export GH_TOKEN=tu_token_con_permiso_de_escritura
#   bash guardar_github.sh
#
# OPCIONAL: REPO (default LeandroViv/Bot), RAMA (default vera-backup),
#           PROYECTO (default: el directorio de este script).
#
# TRES REGLAS QUE NO SE TOCAN:
#   1. NUNCA push --force. Se hace fetch de la rama y se commitea ENCIMA. El
#      script viejo creaba un repo nuevo y empujaba con --force: cada respaldo
#      borraba todos los commits anteriores.
#   2. FUSION, no reemplazo. Se parte del arbol de la rama y se encima el disco.
#      Lo que la rama tiene y el disco no, SE CONSERVA (el 04/12 se perdieron
#      politica.py, convocar.py y mirofish/ por respaldar desde otra copia).
#   3. El repo es PUBLICO: se borran .env*, tokens y se redactan claves.
set -u
AQUI_TOKEN="$(cd "$(dirname "$0")" && pwd)"
AQUI="${PROYECTO:-$AQUI_TOKEN}"

# El token que escribe es el GH_TOKEN (ghp_...) de /workspace/.env.voz, que
# esta fuera del proyecto y no se respalda. Ese token CADUCA: el 31/12 empezo a
# dar 401 y el respaldo quedo 131 intentos fallando en silencio. Por eso abajo
# se valida contra la API y, si no sirve, se usa el GITHUB_TOKEN del sandbox
# (verificado 02/01: tiene push sobre este repo).
for _env in "$AQUI_TOKEN/.env.voz" /workspace/.env.voz "$HOME/.config/vera/github.env"; do
  if [ -z "${GH_TOKEN:-}" ] && [ -f "$_env" ]; then
    GH_TOKEN="$(grep -m1 -E '^(export )?GH_TOKEN=' "$_env" | cut -d= -f2- | tr -d '"' )"
    export GH_TOKEN
  fi
done
REPO="${REPO:-LeandroViv/Bot}"
RAMA="${RAMA:-vera-backup}"

# El GH_TOKEN guardado en .env.voz se VENCE (paso el 31/12: 401 "Bad
# credentials" y el respaldo fallo en loop sin que nadie se enterara). Se
# prueba cada candidato contra la API y se usa el primero que pueda empujar.
sirve_token() {  # sirve_token <token>
  [ -z "$1" ] && return 1
  curl -s -o /dev/null -m 15 -H "Authorization: Bearer $1" \
    -w '%{http_code}' "https://api.github.com/repos/${REPO}" | grep -qx '200' || return 1
  curl -s -m 15 -H "Authorization: Bearer $1" "https://api.github.com/repos/${REPO}" \
    | grep -q '"push": *true'
}
TOKEN=""
for _t in "${GH_TOKEN:-}" "${GITHUB_TOKEN:-}"; do
  if sirve_token "$_t"; then TOKEN="$_t"; break; fi
done
if [ -z "$TOKEN" ]; then
  echo "ningun token sirve para empujar a $REPO (GH_TOKEN vencido y GITHUB_TOKEN sin push)"
  exit 1
fi
if [ -n "${GH_TOKEN:-}" ] && [ "$TOKEN" != "$GH_TOKEN" ]; then
  echo "  AVISO: GH_TOKEN de .env.voz no sirve; uso el token del sandbox (hay que renovar GH_TOKEN)"
fi
URL="https://x-access-token:${TOKEN}@github.com/${REPO}.git"

# Copia limpia: nada de ollama2 (6.9 GB), apks, GTFS, audios ni .git.
# Se usa tar con exclusiones explicitas; rsync puede no estar y el fallback de
# cp no respetaba los excludes (subia un zip de 199 MB y GitHub lo rechazaba).
# Las APK pesadas NO van; la de Vera (19 KB, la que sirve /vera.apk) SI.
copiar() {  # copiar <destino>
  tar -C "$AQUI" -cf - \
    --exclude=.git --exclude=__pycache__ --exclude='*.pyc' \
    --exclude=ollama2 --exclude=_otros --exclude=Bot/muestras_voz \
    --exclude=tgbot/gtfs --exclude=tgbot/gtfs_madrid --exclude=charlas \
    --exclude='*.zip' --exclude='*.mp3' --exclude='*.ogg' --exclude='*.wav' \
    --exclude='*.onnx' \
    --exclude='apk/levyra-vera.apk' --exclude='apk/riplay-foss.apk' \
    --exclude='apk/termux-x11*.apk' --exclude='voz/*.apk' \
    --exclude='*.AppImage' \
    --exclude='.env' --exclude='.env.*' --exclude='.env.voz' \
    --exclude='token.txt' --exclude='agente.key' \
    . | tar -C "$1" -xf -
}

limpiar_secretos() {  # limpiar_secretos <dir>
  find "$1" -type f \( -name 'token*.txt' -o -name 'agente.key' \
       -o -name '.env*' -o -name '*.env' \) -delete 2>/dev/null
  # OJO: se excluye .git. Ahi vive el remote con el token; si se redacta,
  # git pide usuario/contrasena y el push se cuelga esperando por stdin.
  grep -rlE --exclude-dir=.git '[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}|sk-or-v1-[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}' "$1" 2>/dev/null | while read -r _f; do
    sed -i -E \
      -e 's/[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}/<TOKEN-BORRADO>/g' \
      -e 's/sk-or-v1-[A-Za-z0-9]{20,}/<KEY-BORRADA>/g' \
      -e 's/nvapi-[A-Za-z0-9_-]{20,}/<KEY-BORRADA>/g' \
      -e 's/ghp_[A-Za-z0-9]{30,}/<TOKEN-BORRADO>/g' "$_f"
  done
  _leak=$(grep -rlE --exclude-dir=.git 'nvapi-[A-Za-z0-9_-]{20,}|sk-or-v1-[A-Za-z0-9]{20,}|[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}|ghp_[A-Za-z0-9]{30,}' "$1" 2>/dev/null | head -3)
  if [ -n "$_leak" ]; then
    echo "  ABORTADO: todavia hay claves en:"
    echo "$_leak" | sed 's/^/    /'
    return 1
  fi
}

export GIT_TERMINAL_PROMPT=0   # sin prompt: si el token falla, falla claro
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "== armando la copia =="
cd "$TMP" || exit 1
git init -q
# El sandbox tiene un credential.helper GLOBAL (el de OpenHands) que contesta
# por github.com con el token de SOLO LECTURA. Si no se apaga, git ignora el
# token de la URL y el push falla con "Invalid username or token".
git config --local credential.helper ""
git remote add origin "$URL"

if git fetch -q origin "$RAMA" 2>/dev/null; then
  # --hard deja HEAD en el commit de la rama (con su historia). Despues se
  # encima el disco SIN borrar nada: los archivos que solo estan en la rama
  # siguen ahi. Con `checkout -- .` el commit nuevo quedaba sin padre.
  git reset -q --hard FETCH_HEAD
  echo "  base: $RAMA ($(git rev-list --count HEAD) commits)"
else
  echo "  $RAMA todavia no existe: primer respaldo"
fi

copiar "$TMP"
echo "  encimado: $AQUI"

# RESUCITAR: si un archivo existio alguna vez en la rama y hoy no esta en el
# disco, se trae del ultimo commit que lo tuvo. Sin esto, un respaldo hecho
# desde OTRA copia del proyecto borra del repo lo que esa copia no tenia (paso
# el 04/12: se fueron politica.py, convocar.py, conducta.py, cuantica.py,
# mirofish/ y mas, que vivian en /workspace/project/210c...).
if git rev-parse -q --verify FETCH_HEAD >/dev/null 2>&1; then
  git log --diff-filter=D --name-only --pretty=format: FETCH_HEAD 2>/dev/null \
    | sed '/^$/d' | sort -u > "$TMP/.borrados"
  RESUC=0
  while IFS= read -r _f; do
    [ -z "$_f" ] && continue
    [ -e "$TMP/$_f" ] && continue
    # rev-list devuelve el commit que BORRO el archivo: ahi ya no existe.
    # El contenido esta en su padre.
    _c="$(git rev-list -n1 FETCH_HEAD -- "$_f" 2>/dev/null)"
    [ -z "$_c" ] && continue
    _c="$(git rev-parse -q --verify "${_c}^" 2>/dev/null)" || continue
    git checkout -q "$_c" -- "$_f" 2>/dev/null && RESUC=$((RESUC + 1))
  done < "$TMP/.borrados"
  rm -f "$TMP/.borrados"
  [ "$RESUC" -gt 0 ] && echo "  resucitados del historial: $RESUC archivos"
fi
echo "== verificando que no queden claves =="
limpiar_secretos "$TMP" || exit 1
echo "  limpio"

git add -A
FECHA="$(TZ=America/Argentina/Buenos_Aires date '+%Y-%m-%d %H:%M')"
if git diff --cached --quiet 2>/dev/null; then
  echo "sin cambios respecto de $RAMA: no hay nada que commitear"
else
  git -c user.email="openhands@all-hands.dev" -c user.name="openhands" \
      commit -q -m "Respaldo Vera $FECHA" || exit 1
fi

if _salida="$(git push origin "HEAD:${RAMA}" 2>&1)"; then
  echo "LISTO: https://github.com/${REPO}/tree/${RAMA} ($(git rev-list --count HEAD) commits)"
else
  echo "$_salida" | tail -20
  echo "FALLO el push. Motivo arriba."
  exit 1
fi
