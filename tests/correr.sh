#!/bin/bash
# Corre los tests del encolado. Uso:  bash tests/correr.sh
cd "$(dirname "$0")/.." || exit 1
rc=0
echo "== logica del encolado (sin celular) =="
python3 tests/test_encolado.py || rc=1
echo
echo "== comandos de voz (sin celular, sin modelo) =="
python3 tests/test_comandos_voz.py || rc=1
echo
echo "== contrato HTTP del server =="
python3 tests/test_servidor.py || rc=1
echo
[ $rc = 0 ] && echo "TODO OK" || echo "HAY FALLAS"
exit $rc
