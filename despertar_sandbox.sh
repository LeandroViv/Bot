#!/bin/bash
# DESPERTADOR DEL SANDBOX — lo UNICO que revive un sandbox PAUSADO.
#
# POR QUE (medido 29/11): el cronjob le pegaba a `/ping` cada 5 minutos
# RELIGIOSAMENTE (pings.log: 08:10, 08:15, 08:20, 08:25, 08:30, 08:35) y a las
# 08:35 se CORTO. El container arranco recien a las 10:09. O sea:
#
#   `/ping` solo funciona CON EL SANDBOX DESPIERTO.
#
# Cuando se pausa, la URL publica devuelve 502 y NINGUN proceso de adentro puede
# hacer nada (estan todos muertos). Hace falta pegarle a la API DE OPENHANDS,
# que si puede mandar el `resume` al runtime.
#
# QUE HACE ESTE SCRIPT:
#   1) pregunta el estado del sandbox por API
#   2) si esta PAUSED -> POST /resume (tarda ~40 s)
#   3) espera a que este RUNNING
#   4) recien ahi le pega a `/ping`, que levanta el stack (voz, agenda, ollama)
#   5) deja constancia en despertador.log
#
# USO (desde CUALQUIER maquina con internet y el token):
#   OPENHANDS_API_KEY=... bash despertar_sandbox.sh
#
# Para el cron externo (cron-job.org no puede correr scripts, pero SI puede
# pegarle a una URL): ver `reinstalar/cron_ping.md`.
set -u
AQUI="$(cd "$(dirname "$0")" && pwd)"
SANDBOX="${SANDBOX_ID:-35CpDXuFywkAhCicgP9sSs}"
RID="${RUNTIME_ID:-cggskukbpfpfmajs}"
API="https://app.all-hands.dev/api/v1/sandboxes"
VOZ="https://work-2-${RID}.prod-runtime.all-hands.dev"
LOG="$AQUI/despertador.log"

_log() { echo "$(TZ=America/Argentina/Buenos_Aires date '+%Y-%m-%d %H:%M:%S')  $*" | tee -a "$LOG"; }

[ -z "${OPENHANDS_API_KEY:-}" ] && {
  _log "sin OPENHANDS_API_KEY: no puedo despertar nada"
  exit 1
}

_estado() {
  curl -s -m 25 -H "Authorization: Bearer $OPENHANDS_API_KEY" \
       "$API/search?limit=20" 2>/dev/null \
    | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
except Exception:
    print('?'); raise SystemExit
for x in d.get('items') or []:
    if x.get('id') == '$SANDBOX':
        print(x.get('status') or '?'); raise SystemExit
print('NO_EXISTE')
" 2>/dev/null
}

E="$(_estado)"
_log "estado: $E"

case "$E" in
  RUNNING)
    _log "ya esta despierto"
    ;;
  PAUSED|STARTING)
    if [ "$E" = "PAUSED" ]; then
      _log "PAUSADO -> mando resume (tarda ~40 s)"
      curl -s -m 90 -X POST -H "Authorization: Bearer $OPENHANDS_API_KEY" \
           "$API/$SANDBOX/resume" >/dev/null 2>&1
    fi
    # Esperar a RUNNING (hasta 3 min).
    for i in $(seq 1 36); do
      sleep 5
      E2="$(_estado)"
      [ "$E2" = "RUNNING" ] && { _log "despierto tras $((i*5))s"; E="RUNNING"; break; }
    done
    [ "$E" != "RUNNING" ] && { _log "no desperto (estado $E2)"; exit 1; }
    ;;
  NO_EXISTE)
    _log "el sandbox $SANDBOX no existe (¿cambio el ID?)"
    exit 1
    ;;
  *)
    _log "estado raro ($E): igual pruebo /ping"
    ;;
esac

# Ahora SI: el stack de adentro.
# El sandbox recien despierto puede tardar en tener el server arriba.
for i in $(seq 1 20); do
  _c="$(curl -s -m 20 -o /dev/null -w '%{http_code}' "$VOZ/salud" 2>/dev/null)"
  [ "$_c" = "200" ] && { _log "/salud 200 (listo)"; break; }
  [ "$i" = "20" ] && _log "/salud devuelve $_c: el stack no esta arriba"
  sleep 6
done

# /ping levanta lo que falte (ollama, agenda, supervisor, bot).
_p="$(curl -s -m 40 -o /dev/null -w '%{http_code}' "$VOZ/ping" 2>/dev/null)"
_log "/ping -> $_p"

# Verificacion final honesta.
sleep 8
_v="$(curl -s -m 20 -o /dev/null -w '%{http_code}' "$VOZ/salud" 2>/dev/null)"
_a="$(curl -s -m 20 -o /dev/null -w '%{http_code}' "https://work-1-${RID}.prod-runtime.all-hands.dev/salud" 2>/dev/null)"
_log "FINAL: voz $_v | agenda $_a"
[ "$_v" = "200" ] && [ "$_a" = "200" ] && exit 0
exit 1
