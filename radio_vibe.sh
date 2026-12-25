#!/bin/bash
# Generador continuo de musica IA para la radio (SUB/WAVE).
#   bash radio_vibe.sh start|stop|estado
# Variables: CADA_SEG (default 300), TOPE_TEMAS (default 40).
set -u
PID=/tmp/radio_vibe.pid
LOG=/tmp/radio_vibe.log
case "${1:-estado}" in
  start)
    echo "sacado: la playlist local ya no se genera (la arma radio_levyra)"; exit 0
    if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
      echo "ya anda (pid $(cat "$PID"))"; exit 0
    fi
    cd /workspace || exit 1
    # Claves del cerebro (NVIDIA/OpenRouter) para que la IA escriba la receta.
    if [ -f /workspace/.env.voz ]; then
      set -a; . /workspace/.env.voz; set +a
    fi
    setsid python3 /workspace/radio_vibe_loop.py >> "$LOG" 2>&1 < /dev/null &
    echo $! > "$PID"
    echo "andando (pid $(cat "$PID")); log $LOG"
    ;;
  stop)
    if [ -f "$PID" ]; then kill "$(cat "$PID")" 2>/dev/null; rm -f "$PID"; fi
    echo "parado"
    ;;
  estado)
    if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
      echo "andando (pid $(cat "$PID"))"
    else
      echo "parado"
    fi
    tail -6 "$LOG" 2>/dev/null
    ;;
  *)
    echo "uso: $0 start|stop|estado";;
esac
