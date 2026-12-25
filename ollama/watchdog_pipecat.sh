
#!/usr/bin/env bash
# Watchdog de Pipecat. Si el bot de voz se cae (y el sandbox sigue vivo), lo
# levanta. Singleton: si ya hay otro, sale.
set -u
PIDFILE=/workspace/ollama/.watchdog_pipecat.pid
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "ya hay un watchdog de pipecat (pid $(cat "$PIDFILE"))"; exit 0
fi
echo $$ > "$PIDFILE"; trap 'rm -f "$PIDFILE"' EXIT
while true; do
  if ! pgrep -f "bot_pipeca[t]" >/dev/null; then
    echo "[$(date +%H:%M)] pipecat caido, levantando" >> /workspace/ollama/logs/pipecat.log
    bash /workspace/Bot/start_pipecat.sh >> /workspace/ollama/logs/pipecat.log 2>&1
  fi
  sleep 30
done
