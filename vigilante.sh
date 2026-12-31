#!/bin/bash
# Vigilante: revisa que todo este arriba y levanta lo que falte.
# Pensado para correr en loop (o por cron). Idempotente.
AQUI="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
LOG=/tmp/vigilante.log
# CANDADO: arrancar.sh lo lanza desde varios lados (el latido, el guardian, un
# reinicio a mano, el propio server) y cada uno veia "no hay vigilante" -> se
# apilaban 4-5 copias y todas hacian pip install a la vez.
# OJO: NO sirve `flock` con un fd: los HIJOS heredan el descriptor y el candado
# queda tomado aunque el script termine (quedaba un vigilante "zombi" esperando).
# `mkdir` es atomico y no se hereda. Si el duenio murio, el candado se limpia.
CANDADO=/tmp/vigilante.candado
if ! mkdir "$CANDADO" 2>/dev/null; then
  # OJO: el nombre de la variable NO puede llevar Ñ (bash no la acepta como
  # identificador: `DUEÑO=3757: command not found`).
  DUENIO="$(cat "$CANDADO/pid" 2>/dev/null)"
  if [ -n "$DUENIO" ] && [ -d "/proc/$DUENIO" ]; then
    echo "=== $(date) ya hay un vigilante corriendo (pid $DUENIO): salgo ===" >> "$LOG"
    exit 0
  fi
  # candado viejo (el proceso murio sin limpiar): lo tomo yo.
  rm -rf "$CANDADO"
  mkdir "$CANDADO" 2>/dev/null || { echo "=== $(date) no pude tomar el candado: salgo ===" >> "$LOG"; exit 0; }
fi
# El pid se escribe ANTES de cualquier otra cosa: si el proceso muere entre el
# mkdir y esto, el candado quedaria sin duenio y se limpia en la proxima vuelta.
echo $$ > "$CANDADO/pid"
trap 'rm -rf "$CANDADO"' EXIT
echo "=== $(date) ===" >> "$LOG"

# 1) dependencias (el reciclado se las lleva)
python3 -c "import piper" 2>/dev/null || pip install --quiet piper-tts >> "$LOG" 2>&1
python3 -c "import faster_whisper" 2>/dev/null || pip install --quiet faster-whisper >> "$LOG" 2>&1
python3 -c "import ddgs" 2>/dev/null || pip install --quiet ddgs >> "$LOG" 2>&1
python3 -c "import telegram" 2>/dev/null || pip install --quiet python-telegram-bot >> "$LOG" 2>&1

# 2) Ollama
if ! curl -s -m 3 http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  echo "levanto ollama" >> "$LOG"
  (cd /workspace/ollama2 && setsid env OLLAMA_MODELS=/workspace/ollama2/models OLLAMA_HOST=0.0.0.0:11434 ./bin/ollama serve >> "$LOG" 2>&1 < /dev/null &)
fi

# 3) Agenda (12000 = work-1 publico)
# OJO con los puertos: los publicos son 12000 (work-1) y 12001 (work-2).
# La agenda escucha en 12010 (INTERNO). En 12000 ahora esta Caddy de
# SUB/WAVE, que le pasa /salud a la agenda para que work-1 siga dando 200.
if ! curl -s -m 3 http://127.0.0.1:12010/salud >/dev/null 2>&1; then
  echo "levanto agenda" >> "$LOG"
  (cd /workspace/agenda && setsid env PUERTO=12010 python3 servidor.py >> "$LOG" 2>&1 < /dev/null &)
fi

# 3b) RADIO (SUB/WAVE) en work-1: si el daemon de Docker o los contenedores
#     no estan (el reciclado del sandbox se los lleva), los levanta.
#     Docker NO arranca solo: hay que `sudo dockerd` y liberar el socket.
_radio() {
  if ! docker info >/dev/null 2>&1; then
    echo "levanto dockerd" >> "$LOG"
    sudo -n rm -f /var/run/docker.pid 2>/dev/null
    (sudo -n setsid dockerd > /tmp/dockerd.log 2>&1 < /dev/null &)
    sleep 12
    sudo -n chmod 666 /var/run/docker.sock 2>/dev/null
  fi
  if ! docker ps --format '{{.Names}}' 2>/dev/null | grep -q '^sub-wave-caddy$'; then
    echo "levanto SUB/WAVE" >> "$LOG"
    ( cd /workspace/subwave && docker compose \
        -f docker-compose.yml -f docker-compose.navidrome.yml up -d \
        >> /tmp/subwave-up.log 2>&1 )
  fi
}
_radio &

# 4) Voz (12001) — via SUPERVISOR, que la revive sola si se cae.
if ! curl -s -m 3 http://127.0.0.1:12001/salud >/dev/null 2>&1; then
  if ! pgrep -f 'supervisor_voz.sh' >/dev/null; then
    echo "levanto supervisor de voz" >> "$LOG"
    [ -f /workspace/.env.voz ] && set -a && . /workspace/.env.voz && set +a
    setsid env PUERTO=12001 \
       OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-}" \
       NVIDIA_API_KEY="${NVIDIA_API_KEY:-}" \
       bash /workspace/supervisor_voz.sh >> "$LOG" 2>&1 < /dev/null &
  fi
fi

# 5) Bot de Telegram
# `pgrep -f tgbot/bot.py` NO matchea "python3 -u bot.py" (sin ruta) -> arrancaba
# duplicados que se peleaban por getUpdates. Se mira el cmdline real.
if ! pgrep -f 'bot\.py' >/dev/null 2>&1; then
  echo "levanto bot" >> "$LOG"
  pkill -9 -f 'bot\.py' 2>/dev/null; sleep 2
  bash /workspace/tgbot/arrancar.sh >> "$LOG" 2>&1
fi

# 6) Razonador (el bot que decide llamarte)
if ! pgrep -f 'decidir.py --loop' >/dev/null; then
  echo "levanto razonador" >> "$LOG"
  bash /workspace/tgbot/arrancar_llamador.sh 30 >> "$LOG" 2>&1
fi
# 7) Recordatorios (llamadas diferidas)
if ! pgrep -f 'recordatorios.py --loop' >/dev/null; then
  echo "levanto recordatorios" >> "$LOG"
  setsid python3 /workspace/tgbot/recordatorios.py --loop 20 >> "$LOG" 2>&1 < /dev/null &
fi

# PODA DE CHARLAS: DESACTIVADA a proposito (04/12).
# podar_charlas.sh borraba los eventos viejos de cada conversacion (dejaba
# solo los ultimos 1500). Eso es BORRAR CHARLAS: las de antes del recorte
# quedaban sin historia, y como los eventos son el unico registro de lo que se
# hablo, se perdia el trabajo. El disco no es el problema (16 GB libres); si
# algun dia hace falta, se archiva (tools/traer_charlas.py) en vez de borrar.
# bash /workspace/podar_charlas.sh 1500 >> "$LOG" 2>&1

# RESPALDO AUTOMATICO: si el proceso se murio (reciclado, crash), se relanza.
# Sin esto el respaldo dependia de que nadie lo matara.
if ! pgrep -f "[r]espaldo.sh" >/dev/null; then
  echo "levanto respaldo" >> "$LOG"
  ( setsid bash "$AQUI/respaldo.sh" >> "$AQUI/respaldo.log" 2>&1 < /dev/null & )
fi

# ARCHIVO DE CHARLAS: baja las conversaciones a charlas/ para no depender de
# la nube. NO borra nada (lo contrario de podar_charlas). Es incremental
# (--solo-faltantes): si ya esta, no la vuelve a bajar. El log va al proyecto y
# no a /tmp, que el reciclado se lleva.
if ! pgrep -f "[t]raer_charlas.py" >/dev/null; then
  if [ -n "${OPENHANDS_API_KEY:-}" ] || [ -f /workspace/.env.voz ]; then
    ( cd "$AQUI" && set -a && . /workspace/.env.voz 2>/dev/null; set +a; \
      setsid python3 tools/traer_charlas.py --solo-faltantes \
        >> "$AQUI/charlas.log" 2>&1 < /dev/null & )
  fi
fi

# AUTO-MEJORA (solo REPORTE): los goldfish leen los logs y dejan las propuestas.
# NO aplica nada solo (el usuario decide con /automejora aplicar).
if [ -f /workspace/tgbot/automejora.py ]; then
  python3 -c "import sys;sys.path.insert(0,'/workspace/tgbot');import automejora;print(automejora.render(automejora.correr(False)))" >> "$LOG" 2>&1 || true
fi

# 8) UNIVERSIDAD DE LOS GOLDFISH: si esta ACTIVA, estudia un tema nuevo cada
#    tanto (el modo se prende/apaga por voz). Aprende de a poco, no de golpe.
if [ -f /workspace/tgbot/universidad.py ]; then
  python3 - <<'PY' >> "$LOG" 2>&1
import sys
sys.path.insert(0, "/workspace/tgbot")
try:
    import universidad as u
    r = u.estudiar_si_toca(1200)   # cada 20 min
    if r:
        print(f"universidad: estudie {r.get('tema')} ({len(r.get('hechos', []))} hechos)")
    # MUNDO: si esta activo, avanza un turno solo (y saca lecciones).
    import mundo as _m
    rm = _m.avanzar_si_toca(1800)   # cada 30 min
    if rm:
        print(f"mundo: turno {rm.get('turno')} - {rm.get('cronica','')[:120]}")
        _m.enviar_cronica(rm)       # manda la cronica por Telegram
    # HISTORIA: si el alimentador esta activo, aprende un tema real de la web.
    import historia as _h
    rh = _h.alimentar_si_toca(3600)   # cada 1 h
    if rh:
        print(f"historia: alimente '{rh.get('tema')}' ({len(rh.get('reglas', []))} reglas)")
except Exception as e:
    print(f"universidad fallo: {e!r}")
PY
fi

sleep 6
echo "--- estado ---" >> "$LOG"
for p in 12000 12001; do printf "%s " "$p"; curl -s -m 3 -o /dev/null -w "%{http_code}\n" http://127.0.0.1:$p/salud >> "$LOG"; done
pgrep -f bot.py >/dev/null && echo "tgbot OK" >> "$LOG" || echo "tgbot NO" >> "$LOG"
pgrep -f "decidir.py --loop" >/dev/null && echo "razonador OK" >> "$LOG" || echo "razonador NO" >> "$LOG"
