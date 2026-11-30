#!/bin/bash
# GUARDIA RAPIDO: deja el stack arriba y vuelve enseguida (no bloquea).
#
# Lo llama el guardian EXTERNO (`guardia_externa.py`) por bash en el
# agent-server. NO espera a que arranque todo: si algo falta lanza `arrancar.sh`
# desprendido (setsid) y sale. El guardian vuelve a chequear en la proxima vuelta.
#
# POR QUE ASI: `arrancar.sh` hace pip installs y `tgbot/arrancar.sh` duerme 6+5 s.
# Si el guardian lo esperara, el run se comeria el timeout y el proximo chequeo
# llegaria tarde.
set -u
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# El script se manda a /tmp, asi que no siempre esta en la raiz del proyecto.
# Se busca el checkout real (el que tiene arrancar.sh y voz/servidor.py).
if [ ! -f "$AQUI/arrancar.sh" ]; then
  for _c in /workspace/project/*/; do
    if [ -f "${_c}arrancar.sh" ] && [ -d "${_c}voz" ]; then
      AQUI="${_c%/}"; break
    fi
  done
fi
LOG=/tmp/guardia.log

_code() { curl -s -m 4 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$1/salud" 2>/dev/null; }

VOZ="$(_code 12001)"
AGENDA="$(_code 12000)"
echo "$(date '+%F %T') voz=$VOZ agenda=$AGENDA" >> "$LOG"

# ARRANQUE COLGADO: `arrancar.sh` se queda esperando a un hijo (visto 30/11: dos
# procesos en do_wait por `ollama serve` y `python3 servidor.py`). Mientras
# exista, el `pgrep` de abajo dice "ya hay uno en curso" y NADA se recupera
# nunca. Si tiene mas de 10 min, es basura: se mata para poder reintentar.
for _p in $(pgrep -f '[a]rrancar\.sh' 2>/dev/null); do
  _edad=$(ps -o etimes= -p "$_p" 2>/dev/null | tr -d ' ')
  if [ -n "$_edad" ] && [ "$_edad" -gt 600 ]; then
    echo "arrancar.sh PID $_p colgado hace ${_edad}s -> lo mato"
    kill -9 "$_p" 2>/dev/null
  fi
done

if [ "$VOZ" != "200" ] || [ "$AGENDA" != "200" ]; then
  if pgrep -f '[a]rrancar\.sh' >/dev/null; then
    echo "arranque ya en curso"
  else
    echo "faltaba el stack -> lanzo arrancar.sh desprendido"
    setsid bash "$AQUI/arrancar.sh" >> "$LOG" 2>&1 < /dev/null &
  fi
  echo "levantando"
  exit 0
fi

# El LATIDO es lo que resetea el contador de inactividad desde adentro. Si murio
# (por ejemplo, se reciclo el sandbox y volvio), hay que rearmarlo o el sandbox
# se vuelve a pausar solo en ~20 min.
if ! pgrep -f '[l]atido\.sh' >/dev/null; then
  echo "latido no estaba -> lo rearmo"
  setsid bash "$AQUI/latido.sh" >> "$LOG" 2>&1 < /dev/null &
  echo "latido rearmado"
  exit 0
fi

echo "ok"
