#!/bin/bash
# REVIVIR TODO EL STACK (02/01): después de que el sandbox se recicla o se pausa,
# los procesos y el docker daemon se van. Esto lo levanta todo en orden:
#   1) docker daemon (sin él no hay Subwave ni Caddy en :12000)
#   2) los contenedores de Subwave (radio)
#   3) los servers de Vera (voz :12001, agenda :12010, bot, decidir, radio_vibe)
#
# Uso:  bash revivir.sh
# Es idempotente: si algo ya está arriba, no lo toca.
set -u
AQUI="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

echo "== 1) docker daemon"
if sudo -n docker info >/dev/null 2>&1; then
  echo "   ya estaba"
else
  # CONTAINERD ZOMBIE: después del reciclado queda un containerd viejo que no
  # arranca ("timeout waiting for containerd to start"). Se mata y se levanta
  # dockerd con setsid (si no, muere al cerrarse la shell).
  sudo -n pkill -x dockerd 2>/dev/null
  sudo -n pkill -x containerd 2>/dev/null
  sudo -n pkill -x containerd-shim 2>/dev/null
  sleep 3
  sudo -n setsid nohup dockerd >/tmp/dockerd.log 2>&1 < /dev/null &
  for i in $(seq 1 25); do
    sudo -n docker info >/dev/null 2>&1 && break
    sleep 1
  done
  sudo -n docker info >/dev/null 2>&1 && echo "   arriba" || echo "   NO arranco (ver /tmp/dockerd.log)"
fi

echo "== 2) Subwave (radio)"
if [ -f /workspace/subwave/docker-compose.yml ]; then
  ( cd /workspace/subwave && sudo -n docker compose up -d ) 2>&1 | tail -3
else
  echo "   no esta /workspace/subwave"
fi

echo "== 3) servers de Vera"
( cd "$AQUI" && setsid nohup bash arrancar.sh >> /tmp/arranque.out 2>&1 < /dev/null & )

echo "== esperando 35 s..."
sleep 35
echo -n "   voz   :12001 -> "; curl -s -m 8 -o /dev/null -w "%{http_code}\n" http://127.0.0.1:12001/salud
echo -n "   agenda:12000 -> "; curl -s -m 8 -o /dev/null -w "%{http_code}\n" http://127.0.0.1:12000/
echo "listo"
