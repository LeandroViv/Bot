#!/bin/bash
# PODA DE CHARLAS — DESACTIVADA. NO CORRER.
#
# POR QUE: este script BORRA eventos de las conversaciones (deja solo los
# ultimos TOPE). Los eventos son el unico registro de lo que se hablo: podarlos
# es borrar charlas. Se saco del vigilante el 04/12.
#
# Si algun dia hay que ahorrar espacio, NO borrar: archivar con
# tools/traer_charlas.py (baja la charla entera a disco y a markdown).
#
# Para correrlo igual, a mano y a sabiendas:  bash podar_charlas.sh 1500 --si
if [ "${2:-}" != "--si" ]; then
  echo "podar_charlas esta DESACTIVADA (borra charlas). Si es a proposito: bash $0 $1 --si"
  exit 1
fi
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
