#!/bin/bash
# Levanta todo el stack: agenda (12000) + voz con Piper (12001).
# Idempotente: si algo ya corre, no lo duplica. Reinstala lo que el reciclado se llevo.

LOG=/tmp/arranque.log
echo "=== arranque $(date) ===" > "$LOG"

# --- 1) dependencias (el reciclado se lleva los paquetes pip) ---
python3 -c "import piper" 2>/dev/null || {
  echo "instalando piper-tts…" | tee -a "$LOG"
  pip install --quiet piper-tts >> "$LOG" 2>&1
}

# --- 2) agenda (12000) ---
if ! curl -s -m 3 http://127.0.0.1:12000/salud >/dev/null 2>&1; then
  echo "levantando agenda…" | tee -a "$LOG"
  (cd /workspace/agenda && nohup python3 servidor.py >> "$LOG" 2>&1 &)
else
  echo "agenda ya estaba arriba" | tee -a "$LOG"
fi

# --- 3) voz con Piper (12001) ---
if ! curl -s -m 3 http://127.0.0.1:12001/salud >/dev/null 2>&1; then
  echo "levantando voz…" | tee -a "$LOG"
  (cd /workspace/voz && nohup env \
     OPENROUTER_API_KEY="${OPENROUTER_API_KEY}" \
     PUERTO=12001 python3 servidor.py >> "$LOG" 2>&1 &)
else
  echo "voz ya estaba arriba" | tee -a "$LOG"
fi

sleep 6
echo "--- estado ---" | tee -a "$LOG"
echo -n "agenda: " | tee -a "$LOG"; curl -s -m 5 http://127.0.0.1:12000/salud | tee -a "$LOG"; echo | tee -a "$LOG"
echo -n "voz:    " | tee -a "$LOG"; curl -s -m 5 http://127.0.0.1:12001/salud | tee -a "$LOG"; echo | tee -a "$LOG"
echo "listo. log en $LOG"
