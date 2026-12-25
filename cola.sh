
#!/bin/bash
# Simula GET /musica con un pendiente, y el "hecho".
case "$1" in
  pend) cat <<'J'
{"pendientes":[{"t":111,"consulta":"The Thrill Is Gone - B.B. King","titulo":"x","comando":"__cmd1__"}]}
J
  ;;
esac
