
#!/bin/bash
# Levanta TODO el stack. Idempotente.
#
# OJO: el repo vive en /workspace/project/<id>/ y NO en /workspace. Los scripts
# se referencian entre si como /workspace/<algo> (asi estaban escritos cuando el
# repo vivia en /workspace). Si esos caminos no existen, `arrancar.sh` "andaba"
# pero vigilante.sh y latido.sh NUNCA arrancaban: el sandbox se reciclaba y todo
# se caia. Se recrean los symlinks al arranque.
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for _n in agenda tgbot voz vigilante.sh latido.sh supervisor_voz.sh arrancar.sh \
          urls.sh podar_charlas.sh reiniciar_voz.sh; do
  if [ -e "$AQUI/$_n" ] && [ ! -e "/workspace/$_n" ]; then
    ln -s "$AQUI/$_n" "/workspace/$_n" 2>/dev/null
  fi
done

LOG=/tmp/arranque.log
echo "=== arranque $(date) ===" > "$LOG"

# 1) dependencias que el reciclado se lleva
python3 -c "import piper" 2>/dev/null || pip install --quiet piper-tts >> "$LOG" 2>&1
python3 -c "import faster_whisper" 2>/dev/null || pip install --quiet faster-whisper >> "$LOG" 2>&1
python3 -c "import ddgs" 2>/dev/null || pip install --quiet ddgs >> "$LOG" 2>&1
python3 -c "import yt_dlp" 2>/dev/null || pip install --quiet yt-dlp >> "$LOG" 2>&1
python3 -c "import edge_tts" 2>/dev/null || pip install --quiet edge-tts >> "$LOG" 2>&1
python3 -c "import telegram" 2>/dev/null || pip install --quiet python-telegram-bot >> "$LOG" 2>&1

# 1b) JCODE (vibecoding): vive en ~/.local/bin, que el RECICLADO SE LLEVA.
#     Sin jcode, la verificacion de leyes/logica/agenda no corre. Se reinstala solo.
if [ ! -x "$HOME/.local/bin/jcode" ]; then
  echo "reinstalando jcode…" >> "$LOG"
  DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1 curl -fsSL https://jcode.sh/install 2>>"$LOG" | bash >> "$LOG" 2>&1
fi

# 2) Ollama (cerebro local, sin topes)
if ! curl -s -m 3 http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  echo "levantando ollama…" >> "$LOG"
  (cd /workspace/ollama2 && setsid env OLLAMA_MODELS=/workspace/ollama2/models OLLAMA_HOST=127.0.0.1:11434 ./bin/ollama serve >> "$LOG" 2>&1 < /dev/null &)
fi

# 3) Agenda (12000)
if ! curl -s -m 3 http://127.0.0.1:12000/salud >/dev/null 2>&1; then
  echo "levantando agenda…" >> "$LOG"
  # $AQUI y no /workspace/agenda: ese symlink puede quedar apuntando a un
  # directorio vacio y entonces el server no arranca (daba 502 en work-1).
  (cd "$AQUI/agenda" && setsid env PUERTO=12000 python3 servidor.py \
     >> "$LOG" 2>&1 < /dev/null &)
fi

# 4) Voz (12001) — via SUPERVISOR, que la revive sola si se cae.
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

# 5) Bot de Telegram (lo levanta vigilar.sh, que es el que sabe los tokens)
if ! pgrep -f 'u bot.py' >/dev/null; then
  echo "levantando vigilar (bots)…" >> "$LOG"
  setsid bash /workspace/vigilar.sh >> "$LOG" 2>&1 < /dev/null &
fi

# 6) LATIDO: corre bash por el agent-server cada 4 min. Eso RESETEA el contador
#    de inactividad (el sandbox NO se recicla) y levanta lo que falte.
if ! pgrep -f 'latido.sh' >/dev/null; then
  echo "levantando latido…" >> "$LOG"
  setsid bash /workspace/latido.sh >> "$LOG" 2>&1 < /dev/null &
fi

sleep 8
echo "--- estado ---" >> "$LOG"
curl -s -m 5 http://127.0.0.1:12000/salud >> "$LOG"; echo >> "$LOG"
curl -s -m 5 http://127.0.0.1:12001/salud >> "$LOG"; echo >> "$LOG"
echo "listo. log: $LOG"
