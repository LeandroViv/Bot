#!/bin/bash
# Arranca el "decididor": el bot decide solo si llamar (sin horario fijo).
# Vive en 2do plano, revisa cada N minutos (default 30).
INTERVALO="${1:-30}"
pkill -9 -f 'decidir.py --loop' 2>/dev/null
sleep 2
setsid python3 -u /workspace/tgbot/decidir.py --loop "$INTERVALO" --reflexion --automejora > /tmp/decidir.log 2>&1 < /dev/null &
sleep 3
echo "decididor arriba (el agente decide el proximo momento; base ${INTERVALO} min). log: /tmp/decidir.log"
tail -2 /tmp/decidir.log 2>/dev/null
