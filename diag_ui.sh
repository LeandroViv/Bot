#!/data/data/com.termux/files/usr/bin/bash
# Por que falla uiautomator y que alternativa hay.
echo "=== 1) uiautomator dump a /sdcard ==="
uiautomator dump /sdcard/ui.xml 2>&1 | head -3
ls -la /sdcard/ui.xml 2>&1 | head -1

echo
echo "=== 2) sin ruta (va a /sdcard/window_dump.xml) ==="
uiautomator dump 2>&1 | head -3

echo
echo "=== 3) a /data/local/tmp (no necesita permiso de storage) ==="
uiautomator dump /data/local/tmp/ui.xml 2>&1 | head -3
ls -la /data/local/tmp/ui.xml 2>&1 | head -1
head -c 150 /data/local/tmp/ui.xml 2>/dev/null

echo
echo "=== 4) compressed ==="
uiautomator dump --compressed /data/local/tmp/ui2.xml 2>&1 | head -3
ls -la /data/local/tmp/ui2.xml 2>&1 | head -1

echo
echo "=== 5) dumpsys window (no necesita permisos) ==="
dumpsys window 2>/dev/null | grep -iE "mCurrentFocus|mFocusedApp" | head -3

echo
echo "=== 6) tamano de pantalla (para calcular coordenadas) ==="
wm size 2>/dev/null || dumpsys display 2>/dev/null | grep -oE "real [0-9]+ x [0-9]+" | head -2

echo
echo "=== 7) dumpsys activity (ver si RiPlay esta al frente) ==="
dumpsys activity activities 2>/dev/null | grep -iE "mResumedActivity" | head -2

echo
echo "=== 8) capacidad de input tap ==="
input tap 540 1200 2>&1 | head -2 && echo "  input tap: OK"
