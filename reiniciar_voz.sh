#!/bin/bash
# Reinicia SOLO el servidor de voz (12001), sin tocar la agenda.
#
# TRAMPA: los dos servidores se llaman `servidor.py`. Un `pkill -f servidor.py`
# mata los DOS. Por eso aca se mata por PUERTO (fuser), no por nombre.
set -u
LOG=/tmp/voz.log
echo "=== reinicio voz $(date) ===" > "$LOG"

# Dependencias que el reciclado se lleva.
python3 -c "import piper" 2>/dev/null || pip install --quiet piper-tts >> "$LOG" 2>&1
python3 -c "import faster_whisper" 2>/dev/null || pip install --quiet faster-whisper >> "$LOG" 2>&1
python3 -c "import ddgs" 2>/dev/null || pip install --quiet ddgs >> "$LOG" 2>&1
python3 -c "import edge_tts" 2>/dev/null || pip install --quiet edge-tts >> "$LOG" 2>&1

# Mata solo lo que escucha en 12001 (fuser puede no estar instalado).
matar_puerto() {
  local puerto="$1"
  local pids
  pids=$(python3 - "$puerto" <<'PY'
import os, sys, glob, socket, struct, re
puerto = int(sys.argv[1])
# Busco el inode del socket que escucha en ese puerto (TCP, LISTEN).
inodos = set()
for ruta in ("/proc/net/tcp", "/proc/net/tcp6"):
    try:
        for ln in open(ruta).read().splitlines()[1:]:
            f = ln.split()
            if len(f) < 10:
                continue
            local = f[1]
            estado = f[3]
            inode = f[9]
            if estado == "0A":  # LISTEN
                p = int(local.split(":")[1], 16)
                if p == puerto:
                    inodos.add(inode)
    except OSError:
        pass
# Busco los procesos duenos de esos inodos.
for fd in glob.glob("/proc/[0-9]*/fd/*"):
    try:
        link = os.readlink(fd)
    except OSError:
        continue
    m = re.match(r"socket:\[(\d+)\]", link)
    if m and m.group(1) in inodos:
        pid = fd.split("/")[2]
        print(pid)
PY
)
  for pid in $pids; do kill -9 "$pid" 2>/dev/null; done
}
matar_puerto 12001
sleep 3

[ -f /workspace/.env.voz ] && set -a && . /workspace/.env.voz && set +a
cd /workspace/voz
setsid env PUERTO=12001 \
  OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-}" \
  NVIDIA_API_KEY="${NVIDIA_API_KEY:-}" \
  VOZ_RONCA="${VOZ_RONCA:-1}" \
  python3 servidor.py >> "$LOG" 2>&1 < /dev/null &

sleep 16
echo "--- salud ---"
curl -s -m 8 http://127.0.0.1:12001/salud
echo
