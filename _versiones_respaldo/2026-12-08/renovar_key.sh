
#!/bin/bash
# RENUEVA LA KEY DEL AGENTE sin intervencion.
#
# POR QUE: `agenda/agente.key` es la `session_api_key` del sandbox y CAMBIA
# cada vez que el sandbox se recicla. Cuando cambia, el agente contesta 401 y
# la charla se queda muda ("me falla en contestar"). Antes habia que sacarla a
# mano con curl; ahora se renueva sola al arrancar.
#
# Uso:
#   bash renovar_key.sh           (renueva si hace falta)
#   bash renovar_key.sh --forzar  (renueva siempre)
set -u
AQUI="$(cd "$(dirname "$0")" && pwd)"
KEYFILE="$AQUI/agenda/agente.key"
CONV="${AGENTE_CONV:-8f2acca2ab424db1b2a1ba7ddb3a06dc}"
BASE="${AGENTE_BASE:-https://cggskukbpfpfmajs.prod-runtime.all-hands.dev}"
API="https://app.all-hands.dev/api/v1/app-conversations"

# 0) TOKEN DE OPENHANDS. OJO: la variable NO llega sola a los procesos que se
#    lanzan con `setsid ... &` desde un script (el reciclado del sandbox deja el
#    entorno pelado y el supervisor no la hereda). Se busca en orden y, si no
#    esta, el script sale sin romper nada (usa la key que ya haya).
if [ -z "${OPENHANDS_API_KEY:-}" ]; then
  for _f in /workspace/.env.voz "$HOME/.config/vera/openhands.env"; do
    if [ -f "$_f" ] && grep -q OPENHANDS_API_KEY "$_f" 2>/dev/null; then
      # shellcheck disable=SC1090
      . "$_f" 2>/dev/null || true
      break
    fi
  done
fi

# 1) Sin token de OpenHands no se puede renovar: se sale sin romper nada.
[ -z "${OPENHANDS_API_KEY:-}" ] && {
  echo "  [key] sin OPENHANDS_API_KEY: no renuevo (uso la que haya)"
  exit 0
}

# 2) Si la key actual YA anda, no se toca (evita pedidos de mas).
if [ "${1:-}" != "--forzar" ] && [ -s "$KEYFILE" ]; then
  _k="$(cat "$KEYFILE")"
  _c="$(curl -s -m 12 -o /dev/null -w '%{http_code}' \
        -H "X-Session-API-Key: $_k" \
        "$BASE/api/conversations/$CONV" 2>/dev/null)"
  if [ "$_c" = "200" ]; then
    echo "  [key] la del agente sigue viva (200)"
    exit 0
  fi
  echo "  [key] la del agente NO anda ($_c): la renuevo"
fi

# 3) Traer la session_api_key de ESTE sandbox.
_nueva="$(curl -s -m 25 -H "Authorization: Bearer $OPENHANDS_API_KEY" \
          "$API?ids=$CONV" 2>/dev/null \
          | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print((d[0] or {}).get('session_api_key') or '')
except Exception:
    print('')
" 2>/dev/null)"

if [ -z "$_nueva" ]; then
  # Plan B: buscarla en el listado (a veces ?ids= no la trae).
  _nueva="$(curl -s -m 25 -H "Authorization: Bearer $OPENHANDS_API_KEY" \
            "$API/search?limit=10" 2>/dev/null \
            | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    for it in d.get('items') or []:
        if it.get('id') == '$CONV':
            print(it.get('session_api_key') or '')
            break
except Exception:
    print('')
" 2>/dev/null)"
fi

if [ -z "$_nueva" ]; then
  echo "  [key] NO pude traer la key nueva (sigo con la vieja)"
  exit 0
fi

# 4) Guardar (600) y verificar de verdad.
printf '%s' "$_nueva" > "$KEYFILE"
chmod 600 "$KEYFILE"
_c="$(curl -s -m 12 -o /dev/null -w '%{http_code}' \
      -H "X-Session-API-Key: $_nueva" \
      "$BASE/api/conversations/$CONV" 2>/dev/null)"
if [ "$_c" = "200" ]; then
  echo "  [key] renovada y VERIFICADA (200)"
else
  echo "  [key] guardada pero la verificacion dio $_c"
fi
