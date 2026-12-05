#!/usr/bin/env bash
# INSTALA LAS APKs DE VERA EN EL CELU — desde Termux, sin cable y sin adb.
#
# POR QUE NO `adb`: `adb` sirve para manejar OTRO dispositivo desde una
# computadora. Si lo corres en Termux, adb busca un device por USB/red y
# contesta "no devices/emulators found": el telefono donde corre Termux no se
# puede conectar a si mismo. La forma correcta desde el mismo celu es
# `termux-open`, que abre el instalador de Android con el APK.
#
# QUE HACE
#   1. Baja los dos APK del release de GitHub.
#   2. Verifica el sha256 (si no coincide, no instala).
#   3. Abre el instalador de Android con cada uno.
#
# OJO CON EL ORDEN: instalar una APK con OTRA FIRMA falla. Si tenias la version
# vieja (la del navegador host, o un Levyra de otra firma), primero hay que
# desinstalarla A MANO: Ajustes > Apps > (Vera / Levyra) > Desinstalar.
#
# NO DEPENDE DEL SERVIDOR DE VERA: baja directo de GitHub. Asi funciona aunque
# el sandbox este caido (era el error 502: el server no estaba levantado).
#
# USO:
#   bash instalar_apks.sh            # las dos
#   bash instalar_apks.sh levyra     # solo Levyra
#   bash instalar_apks.sh vera       # solo Vera
set -u

REPO="LeandroViv/Bot"
BASE="https://github.com/${REPO}/releases/download"
DEST="${HOME}/apk-vera"

_ok()   { printf '\033[32m  OK  \033[0m%s\n' "$*"; }
_info() { printf '\033[36m  ..  \033[0m%s\n' "$*"; }
_err()  { printf '\033[31m  ERR \033[0m%s\n' "$*"; }

command -v termux-open >/dev/null 2>&1 || {
  _err "falta termux-open. Instala la app Termux:API y despues: pkg install termux-api"
  exit 1
}

mkdir -p "$DEST" || exit 1

bajar() {  # bajar <tag> <archivo>
  local tag="$1" arch="$2" url sha_esp sha_real
  url="${BASE}/${tag}/${arch}"
  _info "bajando $arch"
  if ! curl -fsSL --retry 2 -m 600 "$url" -o "${DEST}/${arch}"; then
    _err "no pude bajar $url"
    return 1
  fi

  # Verificar el sha256 que publica el release. Un APK corrupto se instala y
  # despues falla raro; mejor cortar aca.
  if curl -fsSL -m 60 "${BASE}/${tag}/${arch%.apk}.sha256" -o "${DEST}/${arch}.sha256" 2>/dev/null; then
    sha_esp="$(cut -d' ' -f1 < "${DEST}/${arch}.sha256" | head -1)"
    sha_real="$(sha256sum "${DEST}/${arch}" | cut -d' ' -f1)"
    if [ -n "$sha_esp" ] && [ "$sha_esp" != "$sha_real" ]; then
      _err "sha256 NO coincide en $arch"
      _err "  esperado: $sha_esp"
      _err "  bajado:   $sha_real"
      rm -f "${DEST}/${arch}"
      return 1
    fi
    _ok "$arch ($(du -h "${DEST}/${arch}" | cut -f1)) sha256 ok"
  else
    _info "$arch bajado (sin .sha256 para comparar)"
  fi
  return 0
}

instalar() {  # instalar <archivo>
  local arch="$1"
  _info "abriendo el instalador para $arch"
  _info "  -> si Android dice 'no se puede instalar', desinstala la version"
  _info "     vieja a mano (Ajustes > Apps) y volve a correr esto."
  termux-open "${DEST}/${arch}" 2>/dev/null || {
    _err "termux-open fallo. Proba a mano:"
    _err "  am start -a android.intent.action.VIEW -d file://${DEST}/${arch} -t application/vnd.android.package-archive"
    return 1
  }
}

caso="${1:-todo}"
rc=0

case "$caso" in
  levyra|todo)
    if bajar "levyra-vera" "levyra-vera.apk"; then
      instalar "levyra-vera.apk" || rc=1
    else
      rc=1
    fi
    ;;
esac

case "$caso" in
  vera|todo)
    if bajar "vera-apk" "vera.apk"; then
      instalar "vera.apk" || rc=1
    else
      rc=1
    fi
    ;;
esac

case "$caso" in
  levyra|vera|todo) ;;
  *) _err "uso: bash $0 [levyra|vera|todo]"; exit 2 ;;
esac

echo
if [ "$rc" -eq 0 ]; then
  _ok "listo. Acepta la instalacion en la pantalla y repeti con la otra APK."
  _info "despues, para usar Levyra como reproductor:"
  _info "  bash ~/termux_musica2.sh --levyra"
else
  _err "algo fallo; mira los mensajes de arriba"
fi
exit "$rc"
