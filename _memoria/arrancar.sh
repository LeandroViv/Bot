#!/bin/bash
# Levanta TODO el stack. Idempotente.
LOG=/tmp/arranque.log
echo "=== arranque $(date) ===" > "$LOG"

# 1) dependencias que el reciclado se lleva
python3 -c "import piper" 2>/dev/null || pip install --quiet piper-tts >> "$LOG" 2>&1

# 2) Ollama (cerebro local, sin topes)
if ! curl -s -m 3 http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  echo "levantando ollama…" >> "$LOG"
  (cd /workspace/ollama2 && setsid env OLLAMA_MODELS=/workspace/ollama2/models OLLAMA_HOST=127.0.0.1:11434 ./bin/ollama serve >> "$LOG" 2>&1 < /dev/null &)
fi

# 3) Agenda (12000)
if ! curl -s -m 3 http://127.0.0.1:12000/salud >/dev/null 2>&1; then
  echo "levantando agenda…" >> "$LOG"
  (cd /workspace/agenda && setsid python3 servidor.py >> "$LOG" 2>&1 < /dev/null &)
fi

# 4) Voz (12001)
if ! curl -s -m 3 http://127.0.0.1:12001/salud >/dev/null 2>&1; then
  echo "levantando voz…" >> "$LOG"
  (cd /workspace/voz && setsid env PUERTO=12001 \
     OVH_KEY="${OVH_KEY}" \
     OPENROUTER_API_KEY="${OPENROUTER_API_KEY}" \
     python3 servidor.py >> "$LOG" 2>&1 < /dev/null &)
fi

# 5) Bot de Telegram (matar duplicados primero)
if ! pgrep -f 'tgbot/bot.py' >/dev/null; then
  pkill -9 -f 'bot\.py' 2>/dev/null; sleep 2
  echo "levantando bot…" >> "$LOG"
  bash /workspace/tgbot/arrancar.sh >> "$LOG" 2>&1
fi

sleep 8
echo "--- estado ---" >> "$LOG"
curl -s -m 5 http://127.0.0.1:12000/salud >> "$LOG"; echo >> "$LOG"
curl -s -m 5 http://127.0.0.1:12001/salud >> "$LOG"; echo >> "$LOG"
echo "listo. log: $LOG"
