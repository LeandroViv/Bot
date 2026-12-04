#!/bin/bash
# Canta las URLs publicas del sandbox ACTUAL, sin usar la API.
#
# Por que sirve: el sandbox lleva su propio ID en el entorno (RUNTIME_ID), y los
# puertos publicos vienen en WORKER_1/WORKER_2. Con eso se arma la URL. Asi, si
# el sandbox se recicla, correr esto de nuevo da las URLs nuevas al toque.
#
# Uso:  bash /workspace/urls.sh
set -u
RID="${RUNTIME_ID:-$(hostname | sed 's/^runtime-\([^-]*\)-.*/\1/')}"
P1="${WORKER_1:-12000}"
P2="${WORKER_2:-12001}"
BASE="prod-runtime.all-hands.dev"
W1="https://work-1-${RID}.${BASE}"
W2="https://work-2-${RID}.${BASE}"

echo "RUNTIME_ID = $RID"
echo
echo "AGENDA  (work-1, puerto $P1): $W1"
echo "VOZ     (work-2, puerto $P2): $W2"
echo
echo "--- URLs para cron-job.org ---"
echo "PING (mantiene vivo + levanta lo caido):"
echo "  $W2/ping"
echo "SALUD voz:"
echo "  $W2/salud"
echo "SALUD agenda:"
echo "  $W1/salud"
echo
echo "--- probando ---"
for u in "$W2/ping" "$W2/salud" "$W1/salud" "$W1/calendar"; do
  printf "  %-70s -> " "$u"
  curl -s -m 12 -o /dev/null -w "%{http_code}\n" "$u" 2>/dev/null || echo "sin respuesta"
done
