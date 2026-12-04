#!/bin/bash
# Poda charlas VIEJAS para no llenar el disco ni los tokens.
# OJO: NO toca la charla actual (la que se pasa por parametro o la ultima).
# Deja los ultimos TOPE eventos de cada charla vieja.
TOPE="${1:-1500}"
# La charla actual es la ULTIMA modificada (no la toco).
ACTUAL="$(ls -td /workspace/conversations/*/ 2>/dev/null | head -1 | xargs basename 2>/dev/null)"
LOG=/tmp/podar.log
echo "=== poda $(date) actual=$ACTUAL ===" >> "$LOG"
for d in /workspace/conversations/*/events; do
  [ -d "$d" ] || continue
  cid="$(basename "$(dirname "$d")")"
  [ "$cid" = "$ACTUAL" ] && continue          # no toco la charla en curso
  n=$(ls "$d" 2>/dev/null | wc -l)
  if [ "$n" -gt "$TOPE" ]; then
    borrar=$((n - TOPE))
    ls "$d" | sort -t- -k2 -n | head -n "$borrar" | while read f; do rm -f "$d/$f"; done
    echo "$cid: $n -> $TOPE" >> "$LOG"
  fi
done
tail -3 "$LOG"
