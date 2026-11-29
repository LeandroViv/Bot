#!/bin/bash
# Supervisor del server de VOZ: si se cae, lo levanta solo.
#
# POR QUE: el cronjob mantiene el sandbox vivo (no se recicla), pero si el
# proceso del server se MUERE por otra razon (una dependencia, un crash), el
# /ping da 502 y nadie lo levanta -> circulo vicioso. Este supervisor corre en
# loop: si el server se muere, lo vuelve a levantar en 5 segundos.
#
# OJO: el supervisor muere si el SANDBOX se recicla (se lleva los procesos).
# Para eso esta el cronjob (que evita el reciclado) + el workflow externo.
cd /workspace/voz || exit 1
LOG=/tmp/voz.log
export PUERTO="${PUERTO:-12001}"

# Carga las claves (NVIDIA/OpenRouter) si no vinieron por env. Asi el supervisor
# es autosuficiente: lo corras de donde lo corras, el server tiene sus claves.
if [ -f /workspace/.env.voz ]; then
  set -a
  # shellcheck disable=SC1091
  . /workspace/.env.voz
  set +a
fi

# KEY DEL AGENTE: la session_api_key CAMBIA cuando el sandbox se recicla y el
# agente empieza a dar 401 (la charla se queda muda). Se renueva sola aca, en
# CADA vuelta del supervisor, asi tambien se arregla si se recicla mientras
# corre. Si la key actual anda, el script no hace nada.
if [ -f /workspace/renovar_key.sh ]; then
  bash /workspace/renovar_key.sh >> "$LOG" 2>&1 || true
fi

# Reinstala las dependencias que el reciclado se lleva (una vez por arranque).
# Si no, el server muere al iniciar y el supervisor reiniciaria en loop.
python3 -c "import piper" 2>/dev/null || pip install --quiet piper-tts >> "$LOG" 2>&1
python3 -c "import faster_whisper" 2>/dev/null || pip install --quiet faster-whisper >> "$LOG" 2>&1
python3 -c "import soundfile" 2>/dev/null || pip install --quiet soundfile >> "$LOG" 2>&1
python3 -c "import edge_tts" 2>/dev/null || pip install --quiet edge-tts >> "$LOG" 2>&1

while true; do
  echo "=== supervisor: arrancando voz $(date) ===" >> "$LOG"
  python3 /workspace/voz/servidor.py >> "$LOG" 2>&1
  echo "=== supervisor: la voz se cayo (exit $?), reinicio en 5s ===" >> "$LOG"
  sleep 5
done
