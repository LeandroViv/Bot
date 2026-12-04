#!/data/data/com.termux/files/usr/bin/bash
# Cual de TODAS las formas de mandar PLAY le llega a RiPlay.
# Anota en cual arranco la musica.
PKG="it.fast4x.riplay"
URL="https://music.youtube.com/watch?v=7DOzITFjq70"

probar() {
  echo ""
  echo "=========================================="
  echo "  $1"
  echo "=========================================="
  echo "  (fijate si arranco la musica...)"
  eval "$2"
  sleep 4
}

echo "### ABRO EL TEMA ###"
am force-stop "$PKG" >/dev/null 2>&1
sleep 2
am start -a android.intent.action.VIEW -d "$URL" -p "$PKG" 2>&1
sleep 4

probar "1) keyevent 126 (MEDIA_PLAY)" 'input keyevent 126'
probar "2) keyevent 85 (PLAY_PAUSE)" 'input keyevent 85'
probar "3) keyevent 85 otra vez" 'input keyevent 85'
probar "4) broadcast MEDIA_BUTTON 126" 'am broadcast -a android.intent.action.MEDIA_BUTTON --es command 126'
probar "5) broadcast MEDIA_BUTTON 85" 'am broadcast -a android.intent.action.MEDIA_BUTTON --es command 85'
probar "6) keyevent 127 (PAUSE) y 126" 'input keyevent 127; sleep 1; input keyevent 126'
probar "7) toque en el centro-abajo (play)" 'input tap 540 1900'
probar "8) toque mas arriba" 'input tap 540 1700'
probar "9) am start con autoplay extra" "am start -a android.intent.action.VIEW -d \"$URL\" -p \"$PKG\" --ez autoplay true"
probar "10) monkey launcher" "monkey -p \"$PKG\" -c android.intent.category.LAUNCHER 1"

echo ""
echo "=== FIN ==="
echo "Decime EN CUAL NUMERO arranco (o 'ninguno')."
echo "Si ninguno: mandame una captura:"
echo "  screencap -p /sdcard/p.png"
