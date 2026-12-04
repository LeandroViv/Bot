#!/bin/bash
# Arranca los bots de Vera. Idempotente.
#
# Son DOS bots (ver bots.py): el de LLAMADA (manda el ring) y el de MENSAJE
# (aviso normal). El de mensaje es opcional: si existe token_msg.txt, se levanta.
# Los tokens van a archivos chmod 600 para que bots.py los lea aunque corra suelto.
#
# OJO: se arranca con RUTA COMPLETA (python3 -u /workspace/tgbot/bot.py) para que
# `pgrep -f tgbot/bot.py` lo encuentre. Si no, el proceso se llama "python3 -u
# bot.py" (sin ruta), el pgrep falla y se arrancan DUPLICADOS (pelean por getUpdates).
cd /workspace/tgbot
# OJO: el token NO va en el codigo (esto se respalda en un repo PUBLICO en GitHub).
# Sale de la env TELEGRAM_TOKEN o, si no, del archivo token.txt (chmod 600).
TOKEN_LLAMADA="${TELEGRAM_TOKEN:-$(cat /workspace/tgbot/token.txt 2>/dev/null)}"
if [ -z "$TOKEN_LLAMADA" ]; then
  echo "FALTA el token del bot: pone TELEGRAM_TOKEN en el env o en token.txt" >&2
  exit 1
fi
export TELEGRAM_TOKEN="$TOKEN_LLAMADA"
export MINIAPP_URL="${MINIAPP_URL:-https://work-2-${RUNTIME_ID:-cggskukbpfpfmajs}.prod-runtime.all-hands.dev/}"

umask 077
printf '%s' "$TOKEN_LLAMADA" > token.txt
chmod 600 token.txt

# Bot de LLAMADA
# OJO: el proceso puede llamarse "python3 -u bot.py" (SIN la ruta), segun
# desde donde se arranco. `pgrep -f tgbot/bot.py` no lo ve -> cada latido
# arrancaba OTRO y se peleaban por getUpdates (7903 "Conflict" medidos).
# Se mira el cmdline real, y se excluye bot_msg.py.
bot_arriba() {
  _p=$(pgrep -f 'bot\.py' 2>/dev/null)
  [ -z "$_p" ] && return 1
  for _x in $_p; do
    _c=$(tr '\0' ' ' < "/proc/$_x/cmdline" 2>/dev/null)
    case "$_c" in *bot_msg.py*) continue ;; esac
    case "$_c" in *bot.py*) return 0 ;; esac
  done
  return 1
}

if bot_arriba; then
  echo "bot de llamada: ya estaba arriba"
else
  # barro los zombis/duplicados ANTES de arrancar: dos instancias se pelean
  # por getUpdates y el bot queda sordo ("Conflict: terminated by other").
  pkill -9 -f 'bot\.py' 2>/dev/null; sleep 2
  setsid python3 -u /workspace/tgbot/bot.py >> /tmp/tgbot.log 2>&1 < /dev/null &
  sleep 6
  echo "bot de llamada: arrancado ($(pgrep -f 'bot\.py' | wc -l) proceso)"
fi

# Bot de MENSAJE (opcional): mismo codigo, otro token.
if [ -s token_msg.txt ]; then
  if pgrep -f 'tgbot/bot_msg\.py' >/dev/null; then
    echo "bot de mensaje: ya estaba arriba"
  else
    setsid env TELEGRAM_TOKEN="$(cat token_msg.txt)" \
      python3 -u /workspace/tgbot/bot_msg.py >> /tmp/tgbot_msg.log 2>&1 < /dev/null &
    sleep 5
    echo "bot de mensaje: arrancado ($(pgrep -f 'tgbot/bot_msg\.py' | wc -l) proceso)"
  fi
else
  echo "bot de mensaje: no configurado (manda /config <token> al bot de llamada)"
fi
