#!/data/data/com.termux/files/usr/bin/bash
# TOCA EL BOTON PLAY de verdad: lee el arbol de la pantalla (uiautomator),
# busca el boton y toca su centro exacto. NO adivina coordenadas.
PKG="it.fast4x.riplay"
URL="${1:-https://music.youtube.com/watch?v=7DOzITFjq70}"

echo "### 1) abro el tema ###"
am force-stop "$PKG" >/dev/null 2>&1
sleep 2
am start -a android.intent.action.VIEW -d "$URL" -p "$PKG" >/dev/null 2>&1
sleep 5

echo "### 2) leo el arbol de la pantalla ###"
uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
if [ ! -s /sdcard/ui.xml ]; then
  echo "  FALLO uiautomator (¿permiso? proba: uiautomator dump)"
  exit 1
fi
echo "  arbol: $(wc -c < /sdcard/ui.xml) bytes"

echo "### 3) busco el boton de PLAY ###"
# Busco nodos que sean clickeables y tengan play/pause/reproducir en el texto
python3 - <<'PY'
import re, subprocess, sys
xml = open("/sdcard/ui.xml", encoding="utf-8", errors="replace").read()
# cada nodo: <node ... bounds="[x1,y1][x2,y2]" ...>
nodos = re.findall(r'<node[^>]*>', xml)
cands = []
for n in nodos:
    desc = re.search(r'content-desc="([^"]*)"', n)
    rid  = re.search(r'resource-id="([^"]*)"', n)
    txt  = re.search(r'text="([^"]*)"', n)
    clk  = 'clickable="true"' in n
    b    = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
    if not b:
        continue
    d = (desc.group(1) if desc else "")
    r = (rid.group(1) if rid else "")
    t = (txt.group(1) if txt else "")
    etiqueta = (d + " " + r + " " + t).lower()
    # play / pause / reproducir / resume
    if any(k in etiqueta for k in ("play", "pause", "reproduc", "resume", "pausa")):
        x1, y1, x2, y2 = map(int, b.groups())
        cands.append((x1, y1, x2, y2, d or r or t, clk))
if not cands:
    print("  NO encontre boton de play. Nodos clickeables en pantalla:")
    for n in nodos:
        if 'clickable="true"' in n:
            b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
            d = re.search(r'content-desc="([^"]*)"', n)
            if b and d and d.group(1):
                print("   ", d.group(1)[:40], b.group(0))
    sys.exit(1)
for x1, y1, x2, y2, et, clk in cands:
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    print(f"  candidato: {et[:40]!r} en ({cx},{cy}) clickeable={clk}")
    subprocess.run(["input", "tap", str(cx), str(cy)])
    print(f"  -> toque en ({cx},{cy})")
    import time; time.sleep(2)
    break
PY
echo ""
echo "### 4) verifico si arranco ###"
sleep 3
dumpsys media_session 2>/dev/null | grep -A 3 "playbackState" | head -6 || echo "  (no pude leer media_session)"
echo ""
echo "Si NO arranco, mandame esto:"
echo "  cp /sdcard/ui.xml /sdcard/p.png /sdcard/ 2>/dev/null"
echo "  y pasame el ui.xml (ahi estan los botones reales)"
