#!/bin/bash
# VIGILANTE del stack: si agenda o voz dejan de contestar /salud, los levanta.
# Corre en loop cada 20 s. No hace pip install (eso es de arrancar.sh).
set -u
AQUI="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
LOG=/tmp/vigilar.log
CADA="${VIGILAR_CADA:-20}"

code() { curl -s -m 4 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$1/salud" 2>/dev/null; }

levantar_agenda() {
  ( cd "$AQUI/agenda" && setsid env PUERTO=12010 python3 servidor.py \
      >> /tmp/agenda.log 2>&1 < /dev/null & )
}

levantar_voz() {
  ( cd "$AQUI" && setsid env PUERTO=12001 python3 voz/servidor.py \
      >> /tmp/voz.log 2>&1 < /dev/null & )
}

echo "=== vigilar: arranco $(date) (cada ${CADA}s) ===" >> "$LOG"
while true; do
  if [ "$(code 12000)" != "200" ]; then
    echo "$(date '+%F %T') agenda caida -> levanto" >> "$LOG"
    levantar_agenda
  fi
  if [ "$(code 12001)" != "200" ]; then
    echo "$(date '+%F %T') voz caida -> levanto" >> "$LOG"
    levantar_voz
  fi
  # OJO: el proceso real es "python3 -u bot.py" (cwd tgbot). Antes se buscaba
  # "tgbot/bot.py", que NUNCA matcheaba -> el vigilante arrancaba un bot NUEVO
  # cada 20 s y todos peleaban por getUpdates ("Conflict"): el bot quedaba mudo.
  # DOS BOTS: llamada (token.txt) y mensajes (token_msg.txt). Cada uno con SU
  # token: dos instancias con tokens distintos NO chocan (el choque es con el
  # MISMO token). OJO: el proceso es "python3 -u bot.py", no "tgbot/bot.py".
  # RESPALDO automatico a GitHub: si se murio, se relanza.
  if ! pgrep -f "[r]espaldo.sh" >/dev/null 2>&1; then
    echo "$(date '+%F %T') respaldo caido -> lo levanto" >> "$LOG"
    ( setsid bash "$AQUI/respaldo.sh" >> /tmp/respaldo.log 2>&1 < /dev/null & )
  fi
  # LATIDO (mantiene el sandbox despierto).
  if ! pgrep -f "[l]atido.sh" >/dev/null 2>&1; then
    echo "$(date '+%F %T') latido caido -> lo levanto" >> "$LOG"
    ( setsid bash "$AQUI/latido.sh" >> /tmp/latido.log 2>&1 < /dev/null & )
  fi

  if ! pgrep -f "u bot.py" >/dev/null 2>&1; then
    echo "$(date '+%F %T') bot caido -> levanto" >> "$LOG"
    ( cd "$AQUI/tgbot" && setsid env TELEGRAM_TOKEN="$(cat token.txt)" \
        MINIAPP_URL="https://work-2-hnpniskyspmekcyb.prod-runtime.all-hands.dev" \
        python3 -u bot.py >> /tmp/tgbot.log 2>&1 < /dev/null & )
    if [ -s "$AQUI/tgbot/token_msg.txt" ]; then
      ( cd "$AQUI/tgbot" && setsid env TELEGRAM_TOKEN="$(cat token_msg.txt)" \
          MINIAPP_URL="https://work-2-hnpniskyspmekcyb.prod-runtime.all-hands.dev" \
          python3 -u bot.py >> /tmp/tgbot_msg.log 2>&1 < /dev/null & )
    fi
  fi
  # LLAMADAS: Vera decide sola si vale la pena llamar (y con que motivo).
  if ! pgrep -f "[d]ecidir.py --loop" >/dev/null 2>&1; then
    echo "$(date '+%F %T') decidir caido -> lo levanto" >> "$LOG"
    ( cd "$AQUI" && setsid python3 decidir.py --loop 30 \
        >> /tmp/llamadas.log 2>&1 < /dev/null & )
  fi
  # Llamada ESPONTANEA por lugar ("estoy en X"): busca algo de ese lugar.
  if ! pgrep -f "[l]lamada_espontanea" >/dev/null 2>&1; then
    echo "$(date '+%F %T') espontanea caida -> la levanto" >> "$LOG"
    ( cd "$AQUI/tgbot" && setsid python3 -c \
        "import llamada_espontanea as l; l.bucle()" \
        >> /tmp/llamadas.log 2>&1 < /dev/null & )
  fi

  # LLAMADAS PROGRAMADAS ("llamame a las 9"): dispara cuando llega la hora.
  if ! pgrep -f "[p]rogramadas.py" >/dev/null 2>&1; then
    echo "$(date '+%F %T') programadas caido -> lo levanto" >> "$LOG"
    ( cd "$AQUI/tgbot" && setsid python3 programadas.py \
        >> /tmp/llamadas.log 2>&1 < /dev/null & )
  fi

  sleep "$CADA"
done
