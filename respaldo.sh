#!/bin/bash
# RESPALDO AUTOMATICO: guarda el proyecto vivo en GitHub.
#
# COMO: cada RESPALDO_CADA segundos mira si cambio algo (huella de los archivos
# versionables). Si cambio Y ya pasaron RESPALDO_MINUTOS desde el ultimo push,
# corre guardar_github.sh. El piso de minutos es a proposito: el proyecto
# escribe logs y jsonl todo el tiempo, asi que la huella cambia casi siempre y
# sin piso empujaba un commit cada 15 minutos sin parar.
#
# QUE respalda: el proyecto VIVO (/workspace/project/<id>), no este script. El
# id se saca del symlink /workspace/voz, que arma arrancar.sh.
#
# El token sale de /workspace/.env.voz (GH_TOKEN). Ese archivo esta fuera del
# proyecto: no se respalda.
#
# SI ESTE PROCESO NO CORRE (sandbox perdido, OpenHands caido): el respaldo NO
# se pierde, lo hace el workflow de GitHub `.github/workflows/respaldo.yml`, que
# corre en la infra de GitHub. Este script es el camino corto (cada 2 h); el de
# GitHub es la red de seguridad (cada 6 h).
set -u
AQUI="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
CADA="${RESPALDO_CADA:-900}"        # chequeo: 15 min
MINUTOS="${RESPALDO_MINUTOS:-120}"  # push real: cada 2 h como minimo
# El log va al PROYECTO, no a /tmp: el reciclado del sandbox se lleva /tmp y
# entonces no queda rastro de por que dejo de respaldar. `.gitignore` ya
# excluye *.log, asi que no ensucia el repo.
LOG="$AQUI/respaldo.log"

PROYECTO="${PROYECTO:-}"
if [ -z "$PROYECTO" ] && [ -L /workspace/voz ]; then
  PROYECTO="$(dirname "$(readlink -f /workspace/voz)")"
fi
PROYECTO="${PROYECTO:-$AQUI}"

for _f in "$HOME/.config/vera/github.env" /workspace/.env.voz "$AQUI/.env.voz"; do
  if [ -f "$_f" ]; then
    set -a
    # shellcheck disable=SC1090
    . "$_f" 2>/dev/null
    set +a
  fi
done

if [ -z "${GH_TOKEN:-}" ]; then
  echo "$(date '+%F %T') sin GH_TOKEN: no puedo respaldar" >> "$LOG"
  exit 1
fi

huella() {
  ( cd "$PROYECTO" || exit 1
    find . \
      -path ./.git -prune -o \
      -path ./ollama2 -prune -o \
      -path ./_otros -prune -o \
      -path ./charlas -prune -o \
      -path ./tgbot/gtfs -prune -o \
      -path ./tgbot/gtfs_madrid -prune -o \
      -path ./__pycache__ -prune -o \
      -type f -size -2M -print0 2>/dev/null \
      | sort -z | xargs -0 sha1sum 2>/dev/null | sha1sum | cut -d' ' -f1 )
}

ULT=""
ULT_TS=0
echo "=== respaldo: arranco $(date '+%F %T') (chequeo ${CADA}s, push cada ${MINUTOS} min, proyecto $PROYECTO) ===" >> "$LOG"
while true; do
  HUELLA="$(huella)"
  AHORA="$(date +%s)"
  if [ -n "$HUELLA" ] && [ "$HUELLA" != "$ULT" ] \
     && [ $((AHORA - ULT_TS)) -ge $((MINUTOS * 60)) ]; then
    if ( cd "$AQUI" && PROYECTO="$PROYECTO" GH_TOKEN="$GH_TOKEN" \
         bash ./guardar_github.sh ) >> "$LOG" 2>&1; then
      ULT="$HUELLA"
      ULT_TS="$AHORA"
      echo "$(date '+%F %T') respaldado ($HUELLA)" >> "$LOG"
    else
      echo "$(date '+%F %T') fallo el respaldo; reintento en ${CADA}s" >> "$LOG"
    fi
  fi
  sleep "$CADA"
done
