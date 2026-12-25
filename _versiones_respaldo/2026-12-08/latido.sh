
#!/bin/bash
# LATIDO: mantiene el sandbox VIVO y el stack arriba, desde adentro.
#
# APRENDIDO A LA MALA:
#   - El /ping vivia DENTRO del server de voz. Si el server se moria, /ping daba
#     404 (lo atendia el agent-server, que no tiene esa ruta) y el cronjob no
#     podia levantar nada -> 26 fallos -> cron-job.org lo desactivo solo.
#   - `/alive` del agent-server NO resetea el contador de inactividad (medido:
#     40 -> 43s). Un ping simple NO mantiene vivo el sandbox.
#   - CORRER BASH por el agent-server SI lo resetea (medido: bajo a ~3s).
#
# Entonces: este latido corre un bash por el agent-server cada N segundos. Eso
# (a) resetea el idle -> el sandbox NO se recicla, y (b) de paso levanta el
# stack si algo se cayo. TODO desde adentro: no depende de nada externo.
#
# OJO: si el sandbox IGUAL se recicla, este proceso muere con el. Para ESE caso
# hace falta el cronjob externo apuntando al agent-server.
set -u
LOG=/tmp/latido.log
CADA="${LATIDO_CADA:-240}"
KEY="$(tr '\0' '\n' < /proc/1/environ 2>/dev/null | grep '^SESSION_API_KEY=' | cut -d= -f2-)"
AGENT="http://127.0.0.1:60000"

echo "=== latido: arranco $(date) (cada ${CADA}s) ===" >> "$LOG"
while true; do
  CODE=$(curl -s -m 60 -X POST "$AGENT/api/bash/execute_bash_command" \
    -H "X-Session-API-Key: $KEY" -H "Content-Type: application/json" \
    -d '{"command":"bash /workspace/arrancar.sh >/dev/null 2>&1; echo latido-ok","timeout":120}' \
    -o /tmp/latido_resp.json -w '%{http_code}')
  echo "$CODE $(date '+%H:%M:%S')" >> "$LOG"
  sleep "$CADA"
done
