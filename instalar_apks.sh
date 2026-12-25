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
# EL SERVIDOR DE VERA PRIMERO: el celular no siempre resuelve github.com
# (red/DNS del momento) y el release pesa 64 MB. El server ya esta arriba y se
# alcanza por esta misma URL. GitHub queda como respaldo.
SRV="${VERA_SERVER:-https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev}"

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
  _info "bajando $arch"
  # 1) el SERVIDOR de Vera (rapido y no depende del DNS de GitHub)
  # 2) el release de GitHub (respaldo)
  if ! curl -fsSL --retry 1 -m 900 "${SRV}/${arch}" -o "${DEST}/${arch}" 2>/dev/null \
     || [ ! -s "${DEST}/${arch}" ]; then
    _info "  el server no lo tiene; pruebo GitHub"
    url="${BASE}/${tag}/${arch}"
    if ! curl -fsSL --retry 3 --retry-delay 3 -m 900 "$url" -o "${DEST}/${arch}"; then
      _err "no pude bajar $arch (ni del server ni de GitHub)"
      _err "  si dice 'Could not resolve host', es la RED del celu, no el archivo."
      _err "  proba: ping -c1 github.com  /  ping -c1 ${SRV#https://}"
      return 1
    fi
  else
    _ok "bajado del server de Vera"
  fi
  [ -s "${DEST}/${arch}" ] || { _err "$arch quedo vacio"; return 1; }

  # Verificar el sha256 que publica el release. Un APK corrupto se instala y
  # despues falla raro; mejor cortar aca.
  if curl -fsSL -m 60 "${SRV}/${arch}.sha256" -o "${DEST}/${arch}.sha256" 2>/dev/null \
     || curl -fsSL -m 60 "${BASE}/${tag}/${arch%.apk}.sha256" -o "${DEST}/${arch}.sha256" 2>/dev/null; then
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

_paquete_instalado() {  # _paquete_instalado <package> -> 1 si esta instalado
  local p="$1"
  # `pm list packages` puede estar roto en algunos Termux; si no contesta nada
  # se asume "no" y se le pide al usuario que confirme a mano.
  timeout 10 pm list packages 2>/dev/null | grep -qx "package:${p}"
}

instalar() {  # instalar <archivo> <package> <nombre lindo>
  local arch="$1" pkg="$2" nombre="${3:-$1}" i

  if _paquete_instalado "$pkg"; then
    _ok "$nombre ya esta instalada ($pkg)"
    return 0
  fi

  _info "abriendo el instalador de $nombre"
  # 1) termux-open (lo normal). 2) Si falla, el intent explicito con el MIME
  #    del APK: sin `-t` algunos Android dicen "error al analizar el paquete"
  #    porque no saben que es un APK.
  if ! termux-open "${DEST}/${arch}" 2>/dev/null; then
    _info "  termux-open no pudo; pruebo con el intent directo"
    timeout 15 am start -a android.intent.action.VIEW \
      -d "file://${DEST}/${arch}" \
      -t application/vnd.android.package-archive >/dev/null 2>&1 || {
      _err "no pude abrir el instalador. Copia el APK a Descargas y tocarlo:"
      _err "  cp ${DEST}/${arch} /sdcard/Download/"
      _err "  termux-open /sdcard/Download/${arch}"
      return 1
    }
  fi

  # ESPERAR: si se abren los DOS instaladores seguidos, el segundo pisa al
  # primero y no se instala ninguno. Se espera a que el paquete aparezca.
  _info "  acepta la instalacion en la pantalla."
  _info "  (espero hasta 3 minutos a que aparezca $pkg...)"
  for i in $(seq 1 90); do
    if _paquete_instalado "$pkg"; then
      _ok "$nombre INSTALADA"
      return 0
    fi
    sleep 2
  done
  # LOG REAL: el motivo exacto del rechazo queda en el logcat de Android.
  # Sin esto solo se puede adivinar ("problema al analizar el paquete" es el
  # cartel generico de MUCHAS causas distintas).
  _info "  sacando el motivo REAL del logcat..."
  timeout 10 logcat -d -t 400 2>/dev/null \
    | grep -iE "PackageParser|PackageManager|INSTALL_|parse.*fail|Bad|Exception" \
    | tail -12 | sed 's/^/    /'
  _err "no veo $pkg instalado. Si la pantalla dice 'no se puede instalar':"
  _err "  1) desinstala la version vieja a mano (Ajustes > Apps > $nombre)"
  _err "  2) volve a correr:  bash $0 $CASO"
  _err "  Si decia 'bloqueada por Play Protect', toca 'Instalar igual'."
  return 1
}

caso="${1:-todo}"
CASO="$caso"
rc=0

case "$caso" in
  levyra|todo)
    if bajar "levyra-vera" "levyra-vera.apk"; then
      instalar "levyra-vera.apk" "com.luc4n3x.levyra.debug" "Levyra" || rc=1
    else
      rc=1
    fi
    ;;
esac

case "$caso" in
  vera|todo)
    if bajar "vera-apk" "vera.apk"; then
      instalar "vera.apk" "com.vera.app" "Vera" || rc=1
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
  _ok "listo."
  _info "despues, para usar Levyra como reproductor:"
  _info "  bash ~/termux_musica2.sh --levyra"
else
  _err "algo fallo; mira los mensajes de arriba"
fi
exit "$rc"
