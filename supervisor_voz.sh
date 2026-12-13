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

# UN SOLO SUPERVISOR: si ya hay otro, este sale. Sin esto se apilan y el
# segundo hijo muere en loop por "Address already in use".
# OJO (29/11): `pgrep -f supervisor_voz.sh` se encuentra a SI MISMO (el comando
# con que lo lanzas tambien contiene el nombre) -> la guarda mataba al propio
# supervisor y la voz no arrancaba NUNCA. Se compara por el PID del padre real:
# un supervisor VIVO ya tiene un hijo `voz/servidor.py` corriendo.
# UN SOLO SUPERVISOR: PID file. Antes se miraba si habia un `voz/servidor.py`
# vivo, pero eso hacia que el supervisor NUEVO saliera cuando el server ya
# estaba arriba -> quedaba SIN supervisor (y si el server moria, nadie lo
# levantaba). Ahora el PID file es del SUPERVISOR, no del server.
_MI_PID=$$
_PIDFILE=/tmp/supervisor_voz.pid
if [ -f "$_PIDFILE" ]; then
  _OTRO=$(cat "$_PIDFILE" 2>/dev/null)
  if [ -n "$_OTRO" ] && kill -0 "$_OTRO" 2>/dev/null; then
    echo "=== supervisor: ya hay otro supervisor vivo (PID $_OTRO); salgo ===" >> "$LOG"
    exit 0
  fi
fi
echo "$_MI_PID" > "$_PIDFILE"
trap 'rm -f "$_PIDFILE"' EXIT

while true; do
  # Si el server YA CONTESTA, solo vigilo (no arranco un duplicado). Se mira
  # el PUERTO y no el nombre del proceso: el server puede haberse lanzado como
  # `python3 servidor.py` (cwd voz) y `pgrep -f voz/servidor.py` no lo veia ->
  # arrancaba un duplicado, fallaba el bind y "limpiaba huerfanos" matando el
  # server bueno.
  if curl -s -m 2 -o /dev/null http://127.0.0.1:12001/salud; then
    sleep 5
    continue
  fi
  echo "=== supervisor: arrancando voz $(date) ===" >> "$LOG"
  python3 /workspace/voz/servidor.py >> "$LOG" 2>&1
  _rc=$?
  echo "=== supervisor: la voz se cayo (exit $_rc), reinicio en 5s ===" >> "$LOG"
  # Si murio por puerto ocupado, esperar MAS (TIME_WAIT tarda ~15-20 s) y
  # matar cualquier hijo huerfano que haya quedado con el puerto tomado.
  if [ "$_rc" = "1" ] && tail -5 "$LOG" 2>/dev/null | grep -q "Address already in use"; then
    echo "=== supervisor: puerto ocupado; espero 20s y limpio huerfanos ===" >> "$LOG"
    _ocupado=$(pgrep -f "voz/servidor.py" | head -1)
    [ -n "$_ocupado" ] && kill "$_ocupado" 2>/dev/null
    sleep 20
  else
    sleep 5
  fi
done
