#!/bin/bash
# RESPALDO AUTOMÁTICO: guarda TODO en GitHub sin que haya que pushear a mano.
#
# Cómo: cada RESPALDO_CADA segundos mira si cambió algo del proyecto (huella de
# los archivos versionables) y, si cambió, corre `guardar_github.sh`, que hace
# commit y push a la rama `vera-backup` de LeandroViv/Bot.
#
# El token sale de ~/.config/vera/github.env o de .env.voz (GH_TOKEN).
# No sube binarios: zips de GTFS, audios, modelos ni .env.
set -u
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CADA="${RESPALDO_CADA:-900}"     # 15 min
LOG=/tmp/respaldo.log

for _f in "$HOME/.config/vera/github.env" "$AQUI/.env.voz"; do
  if [ -f "$_f" ]; then
    set -a
    # shellcheck disable=SC1090
    . "$_f"
    set +a
  fi
done

if [ -z "${GH_TOKEN:-}" ]; then
  echo "$(date '+%F %T') sin GH_TOKEN: no puedo respaldar" >> "$LOG"
  exit 1
fi

huella() {
  ( cd "$AQUI" || exit 1
    find . \
      -path ./.git -prune -o \
      -path ./ollama2 -prune -o \
      -path ./_otros -prune -o \
      -path ./tgbot/gtfs -prune -o \
      -path ./tgbot/gtfs_madrid -prune -o \
      -path ./__pycache__ -prune -o \
      -type f -size -2M -print0 2>/dev/null \
      | sort -z | xargs -0 sha1sum 2>/dev/null | sha1sum | cut -d' ' -f1 )
}

ULT=""
echo "=== respaldo: arranco $(date '+%F %T') (cada ${CADA}s) ===" >> "$LOG"
while true; do
  HUELLA="$(huella)"
  if [ -n "$HUELLA" ] && [ "$HUELLA" != "$ULT" ]; then
    if ( cd "$AQUI" && GH_TOKEN="$GH_TOKEN" bash ./guardar_github.sh ) >> "$LOG" 2>&1; then
      ULT="$HUELLA"
      echo "$(date '+%F %T') respaldado ($HUELLA)" >> "$LOG"
    else
      echo "$(date '+%F %T') fallo el respaldo; reintento en ${CADA}s" >> "$LOG"
    fi
  fi
  sleep "$CADA"
done
