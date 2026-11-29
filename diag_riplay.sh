#!/data/data/com.termux/files/usr/bin/bash
# DIAGNOSTICO DE RIPLAY — muestra TODO, no oculta errores.
# Copiá la salida y pegala.
PKG="it.fast4x.riplay"
URL="https://music.youtube.com/watch?v=-pJS2krClCg"

echo "=== 1) esta instalado? ==="
pm list packages 2>&1 | grep -i "riplay\|rimusic\|fast4x" || echo "  (ninguno)"

echo
echo "=== 2) termux-api instalado? ==="
command -v am && am --version 2>&1 | head -1 || echo "  FALTA am (pkg install termux-api)"

echo
echo "=== 3) ABRIR SIN OCULTAR EL ERROR ==="
am start -a android.intent.action.VIEW -d "$URL" -p "$PKG"
echo "  exit code: $?"

echo
echo "=== 4) con la activity explicita ==="
am start -n "$PKG/.MainActivity" -a android.intent.action.VIEW -d "$URL"
echo "  exit code: $?"

echo
echo "=== 5) permiso 'Mostrar sobre otras apps' ==="
appops get com.termux SYSTEM_ALERT_WINDOW 2>&1 | head -3 || echo "  no pude leerlo"

echo
echo "=== 6) actividad principal de RiPlay ==="
cmd package resolve-activity --brief "$PKG" 2>&1 | tail -2

echo
echo "=== 7) despues de todo esto, RiPlay esta abierto? ==="
dumpsys activity activities 2>/dev/null | grep -i "riplay" | head -3 || echo "  (no pude leer dumpsys)"
