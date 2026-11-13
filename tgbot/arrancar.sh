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
export MINIAPP_URL="${MINIAPP_URL:-https://work-2-aswrhciktrzuaris.prod-runtime.all-hands.dev/}"

umask 077
printf '%s' "$TOKEN_LLAMADA" > token.txt
chmod 600 token.txt

# Bot de LLAMADA
if pgrep -f 'tgbot/bot\.py' >/dev/null; then
  echo "bot de llamada: ya estaba arriba"
else
  setsid python3 -u /workspace/tgbot/bot.py >> /tmp/tgbot.log 2>&1 < /dev/null &
  sleep 6
  echo "bot de llamada: arrancado ($(pgrep -f 'tgbot/bot\.py' | wc -l) proceso)"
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
