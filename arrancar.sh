#!/bin/bash
# Levanta TODO el stack. Idempotente.
#
# OJO: el repo vive en /workspace/project/<id>/ y NO en /workspace. Los scripts
# se referencian entre si como /workspace/<algo> (asi estaban escritos cuando el
# repo vivia en /workspace). Si esos caminos no existen, `arrancar.sh` "andaba"
# pero vigilante.sh y latido.sh NUNCA arrancaban: el sandbox se reciclaba y todo
# se caia. Se recrean los symlinks al arranque.
AQUI="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
for _n in agenda tgbot voz vigilante.sh latido.sh supervisor_voz.sh arrancar.sh \
          urls.sh podar_charlas.sh reiniciar_voz.sh ver_resolver.py vera_musica.js \
          termux_musica2.sh ollama2 ver_audio_url.py descargar.sh \
          radio_vibe.py radio_vibe_loop.py radio_vibe.sh; do
  if [ -e "$AQUI/$_n" ] && [ ! -e "/workspace/$_n" ]; then
    ln -s "$AQUI/$_n" "/workspace/$_n" 2>/dev/null
  fi
done

LOG=/tmp/arranque.log
echo "=== arranque $(date) ===" > "$LOG"

# 0) KEY DEL AGENTE: la session_api_key CAMBIA cuando el sandbox se recicla.
#    Si no se renueva, el agente da 401 y la charla se queda muda. Se renueva
#    sola (y si la que hay anda, no se toca).
#    OJO (medido 28/11): `OPENHANDS_API_KEY` NO llega a este script cuando el
#    sandbox se recicla (el entorno arranca pelado y los procesos salen con
#    `setsid ... &`). Sin el token, `renovar_key.sh` sale sin hacer nada y el
#    agente queda en 401. Por eso se busca en los archivos de claves.
for _f in /workspace/.env.voz "$HOME/.config/vera/openhands.env"; do
    if [ -z "${OPENHANDS_API_KEY:-}" ] && [ -f "$_f" ] \
       && grep -q OPENHANDS_API_KEY "$_f" 2>/dev/null; then
        # shellcheck disable=SC1090
        . "$_f" 2>/dev/null || true
    fi
done
if [ -f "$AQUI/renovar_key.sh" ]; then
    bash "$AQUI/renovar_key.sh" || true
fi

# 0b) ROTACION DE LA CONVERSACION DEL AGENTE: DESACTIVADA (08/12).
# Leandro: "los automatizados tuyos generan sandboxes, borra automatizacion".
# Esta llamada hace `POST /app-conversations`, y si el `sandbox_id` no es
# valido OpenHands CREA UN SANDBOX NUEVO. Como `arrancar.sh` corre cada 5 min
# por el /ping, era una fabrica de sandboxes (y consume la cuota de 20/dia).
# Si algun dia se quiere reactivar, tiene que ser A MANO y con el sandbox_id
# verificado: no automatico.
# if [ -f "$AQUI/tgbot/agente_conv.py" ]; then
#     ( cd "$AQUI/tgbot" && python3 -c "import agente_conv as a; print('  [conv] activa:', a.rotar_si_hace_falta())" ) \
#         >> "$LOG" 2>&1 || true
# fi

# 1) dependencias que el reciclado se lleva
python3 -c "import piper" 2>/dev/null || pip install --quiet piper-tts >> "$LOG" 2>&1
python3 -c "import faster_whisper" 2>/dev/null || pip install --quiet faster-whisper >> "$LOG" 2>&1
python3 -c "import ddgs" 2>/dev/null || pip install --quiet ddgs >> "$LOG" 2>&1
# yt-dlp: SIN ESTO el server no puede resolver el video_id y el CELU
# tiene que buscar en YouTube antes de sonar -> mpv tarda 10-20 s en
# arrancar (Leandro: "antes era instantaneo"). El reciclado se lo lleva.
python3 -c "import yt_dlp" 2>/dev/null || pip install --quiet yt-dlp >> "$LOG" 2>&1
python3 -c "import telegram" 2>/dev/null || pip install --quiet python-telegram-bot >> "$LOG" 2>&1

# 2) Ollama (cerebro local, sin topes)
if ! curl -s -m 3 http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  echo "levantando ollama…" >> "$LOG"
  (cd /workspace/ollama2 && setsid env OLLAMA_MODELS=/workspace/ollama2/models OLLAMA_HOST=0.0.0.0:11434 ./bin/ollama serve >> "$LOG" 2>&1 < /dev/null &)
fi

# 3) Agenda (12000)
if ! curl -s -m 3 http://127.0.0.1:12000/salud >/dev/null 2>&1; then
  echo "levantando agenda…" >> "$LOG"
  (cd /workspace/agenda && setsid env PUERTO=12010 python3 servidor.py >> "$LOG" 2>&1 < /dev/null &)
fi

# 4) Voz (12001) — via SUPERVISOR, que la revive sola si se cae.
#    NOTA: si el sandbox se PAUSA (Bad Gateway / 502), no hay proceso adentro
#    que pueda hacer nada: hace falta el cronjob EXTERNO pegandole a /ping.
#    Ver `reinstalar/cron_ping.md`.
if ! curl -s -m 3 http://127.0.0.1:12001/salud >/dev/null 2>&1; then
  if ! pgrep -f 'supervisor_voz.sh' >/dev/null; then
    echo "levantando supervisor de voz…" >> "$LOG"
    [ -f /workspace/.env.voz ] && set -a && . /workspace/.env.voz && set +a
    setsid env PUERTO=12001 \
       OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-}" \
       NVIDIA_API_KEY="${NVIDIA_API_KEY:-}" \
       bash /workspace/supervisor_voz.sh >> "$LOG" 2>&1 < /dev/null &
  fi
fi

# 5) Bot de Telegram (matar duplicados primero)
# `pgrep -f tgbot/bot.py` NO matchea "python3 -u bot.py" (sin ruta): arrancaba
# un duplicado en cada latido y se peleaban por getUpdates.
if ! pgrep -f 'bot\.py' >/dev/null 2>&1; then
  pkill -9 -f 'bot\.py' 2>/dev/null; sleep 2
  echo "levantando bot…" >> "$LOG"
  bash /workspace/tgbot/arrancar.sh >> "$LOG" 2>&1
fi

# 5b) RAZONADOR: el bot que DECIDE llamarte (razona, sin horario fijo).
#     ESTABA CAIDO HACE DIAS: arrancar.sh no lo levantaba y el vigilante (que si
#     lo sabe levantar) tampoco corria. Ahora el latido lo mantiene vivo.
if ! pgrep -f 'decidir.py --loop' >/dev/null; then
  echo "levantando razonador (llamador)…" >> "$LOG"
  bash /workspace/tgbot/arrancar_llamador.sh 30 >> "$LOG" 2>&1
fi

# 5c) RECORDATORIOS: llamadas diferidas ("llamame en 5 minutos").
if ! pgrep -f 'recordatorios.py --loop' >/dev/null; then
  echo "levantando recordatorios…" >> "$LOG"
  setsid python3 /workspace/tgbot/recordatorios.py --loop 20 >> "$LOG" 2>&1 < /dev/null &
fi

# 5d) VIGILANTE: revisa que TODO este arriba y levanta lo que falte (incluye el
#     razonador, los recordatorios, la universidad y el mundo de los goldfish).
#     NADIE lo arrancaba: era el eslabon que faltaba de la cadena.
if ! pgrep -f 'vigilante.sh' >/dev/null; then
  echo "levantando vigilante…" >> "$LOG"
  setsid bash -c 'while true; do bash /workspace/vigilante.sh; sleep 300; done' >> "$LOG" 2>&1 < /dev/null &
fi

# 6) LATIDO: corre bash por el agent-server cada 4 min. Eso RESETEA el contador
#    de inactividad (el sandbox NO se recicla) y levanta lo que falte.
if ! pgrep -f 'latido.sh' >/dev/null; then
  echo "levantando latido…" >> "$LOG"
  setsid bash /workspace/latido.sh >> "$LOG" 2>&1 < /dev/null &
fi

# 5e) GENERADOR CONTINUO DE MUSICA IA (cada 5 min, sin presets).
#     Si el sandbox se recicla, los procesos mueren: el latido vuelve a correr
#     arrancar.sh y esto lo levanta. `radio_vibe.sh start` es idempotente.
if [ -f /workspace/radio_vibe.sh ]; then
  bash /workspace/radio_vibe.sh start >> "$LOG" 2>&1 || true
fi

sleep 8
echo "--- estado ---" >> "$LOG"
curl -s -m 5 http://127.0.0.1:12000/salud >> "$LOG"; echo >> "$LOG"
curl -s -m 5 http://127.0.0.1:12001/salud >> "$LOG"; echo >> "$LOG"
echo "listo. log: $LOG"
# VIGIA DE LA PLAYLIST (27/12): reintenta el agregado si la app no lo toma.
if ! pgrep -f "[v]igia_playlist.py" >/dev/null; then
  (setsid nohup python3 /workspace/project/46f8fa06c9da45968718351458471c11/vigia_playlist.py >> /tmp/vigia.log 2>&1 < /dev/null &)
fi
