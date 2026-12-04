#!/bin/bash
# Baja los archivos del cliente de musica AL CELU (se corre en Termux) y avisa
# si el servidor no esta: un `curl -sL` con el sandbox dormido guarda una pagina
# "Bad Gateway" que Node despues no puede ejecutar (SyntaxError: Bad Gateway).
#
# Uso:  bash descargar.sh
set -u
S="${VERA_SERVER:-https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev}"

bajar() {
  _u="$1"; _f="$2"; _min="$3"
  for _i in 1 2 3 4 5; do
    if curl -sL -m 30 "$S/$_u" -o "$_f.nuevo" 2>/dev/null; then
      _n=$(wc -c < "$_f.nuevo" 2>/dev/null || echo 0)
      # Se valida el CONTENIDO, no el codigo: el 502 de un proxy puede venir
      # como 200 con HTML adentro.
      if [ "$_n" -ge "$_min" ] && ! head -c 300 "$_f.nuevo" | grep -qiE "bad gateway|gateway|502|<!DOCTYPE|<html"; then
        mv "$_f.nuevo" "$_f"
        echo "  OK  $_f ($_n bytes)"
        return 0
      fi
    fi
    rm -f "$_f.nuevo"
    echo "  ... servidor no responde bien (intento $_i/5), reintento en 10 s"
    sleep 10
  done
  echo "  FALLO $_f: el servidor no responde. Probá de nuevo en un minuto:"
  echo "         curl -s -m 10 \"$S/salud\""
  return 1
}

echo "== bajando el cliente desde $S =="
echo -n "  servidor: "; curl -s -m 15 -o /dev/null -w "HTTP %{http_code}\n" "$S/salud" || echo "sin respuesta"

bajar vera_musica.js    vera_musica.js    5000 || exit 1
bajar ver_resolver.py   ver_resolver.py   500  || exit 1
bajar ver_audio_url.py  ver_audio_url.py  300  || exit 1
bajar ver_bajar.py      ver_bajar.py      300  || exit 1
bajar corregir_temas.py corregir_temas.py 200  || exit 1
# El script de Termux (el que reproduce con mpv) y su resolutor de ID.
bajar termux_musica2.sh  termux_musica2.sh  3000 || exit 1
chmod +x termux_musica2.sh 2>/dev/null

echo
echo "listo. Para que suene en 2do plano:  bash termux_musica2.sh"
echo "       (necesita: pkg install mpv / pip install yt-dlp)"
head -20 vera_musica.js | grep -m1 "const VER" || true
