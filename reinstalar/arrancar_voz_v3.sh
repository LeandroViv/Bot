#!/bin/bash
# Arranca el servidor de voz (12001) y VERIFICA que responda.
# Idempotente: si ya responde, lo reinicia igual (para tomar codigo nuevo).
set -u
P="/workspace/project/46f8fa06c9da45968718351458471c11"
RID="${RUNTIME_ID:-cggskukbpfpfmajs}"
URL_PUB="https://work-2-${RID}.prod-runtime.all-hands.dev"

# La key vive FUERA del repo (~/.config/vera/nvidia.env, chmod 600).
# NUNCA imprimir su valor: se filtra al log y al historial de la conversacion.
if [ -f "$HOME/.config/vera/nvidia.env" ]; then
  # shellcheck disable=SC1090
  . "$HOME/.config/vera/nvidia.env"
fi
if [ -n "${NVIDIA_API_KEY:-}" ]; then
  echo "NVIDIA_API_KEY: cargada"
else
  echo "AVISO: falta ~/.config/vera/nvidia.env (la cascada cae a Ollama)"
fi

pkill -9 -f "voz/servidor.py" 2>/dev/null
sleep 3

cd "$P" || exit 1
nohup setsid env PUERTO=12001 \
  URL_PUBLICA="$URL_PUB" \
  NVIDIA_API_KEY="${NVIDIA_API_KEY:-}" \
  OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-}" \
  python3 voz/servidor.py > /tmp/voz.log 2>&1 < /dev/null &

for i in $(seq 1 20); do
  sleep 2
  if curl -s -m 4 -o /dev/null "http://127.0.0.1:12001/salud"; then
    echo "arrancado en $((i * 2))s"
    break
  fi
done

PID=$(pgrep -f "[v]oz/servidor.py" | head -1)
echo "--- PID $PID ---"
if [ -n "$PID" ]; then
  echo -n "  cwd: "; readlink "/proc/$PID/cwd"
  echo -n "  key en el proceso: "
  tr '\0' '\n' < "/proc/$PID/environ" 2>/dev/null | grep -c '^NVIDIA_API_KEY=.\+'
fi

echo "--- endpoints ---"
for u in /salud / /termux_musica2.sh /musica /musica2 "/radio?estado=1"; do
  printf "  %-22s " "$u"
  curl -s -m 8 -o /dev/null -w "HTTP %{http_code}\n" "http://127.0.0.1:12001$u"
done

echo "--- salud ---"
curl -s -m 12 "http://127.0.0.1:12001/salud" | python3 -c "
import json,sys
d=json.load(sys.stdin)
print('  cerebro:', d.get('cerebro'), '| modelo:', d.get('agente_cerebro'))
print('  voz:', d.get('voz'), '| motor:', d.get('voz_motor'))
" 2>/dev/null || echo "  no pude leer /salud"
