#!/usr/bin/env bash
# Instala Music Assistant + el provider de RiPlay, listo para el celu.
#
# POR QUE ASI: el provider "riplay" 0.2.0 del catalogo comunitario NO trae
# setup_flow.py, y Music Assistant 2.11 solo deja agregar un provider por el
# setup flow. Por eso el provider va en ./provider (modo dev) con el setup_flow
# que falta; sin eso el boton "Add" del Marketplace falla con
# "Configuration is invalid: bridge_host is required".
set -eu

AQUI="$(cd "$(dirname "$0")" && pwd)"
cd "$AQUI"

echo "== Music Assistant + bridge de RiPlay =="

if ! command -v docker >/dev/null 2>&1; then
  echo "FALTA docker. Instalalo y volve a correr esto."
  exit 1
fi

if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  DC="docker-compose"
else
  echo "FALTA docker compose (plugin o docker-compose)."
  exit 1
fi

mkdir -p data provider musica

echo "-- bajando la imagen (la primera vez tarda)"
$DC pull

echo "-- levantando"
$DC up -d

echo
echo "LISTO. Abri  http://localhost:8095"
echo
echo "PRIMERA VEZ (5 pasos):"
echo "  1. Crear el usuario administrador."
echo "  2. En el celu: instalar la APK FOSS de RiPlay:"
echo "       http://<ip-de-esta-compu>:<puerto>/riplay-foss.apk"
echo "     (o bajala del release v0.8.8-rc.4; la 0.8.7 NO tiene el bridge)"
echo "  3. En RiPlay: Ajustes -> servidor de streaming -> prenderlo"
echo "     y prender 'Music Assistant library bridge'. Ahi mismo estan la"
echo "     IP, el puerto (8765) y el token."
echo "  4. Verificar desde aca:  bash verificar.sh <ip-del-celu> 8765 <token>"
echo "  5. En Music Assistant: Ajustes -> Marketplace -> Music sources -> RiPlay -> Add"
echo "     y cargar host, puerto y token."
echo
echo "El celu y esta compu tienen que estar en la MISMA red (Wi-Fi)."
echo
echo "Temas de YouTube sin Premium: NO van por ytmusic (exige cuenta paga)."
echo "  En el celu:  REPRODUCTOR=descarga bash termux_musica2.sh"
echo "  y despues sumas ./musica al server (provider Local files)."
