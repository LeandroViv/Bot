
"""Prueba REAL del panel de transporte: que se pueda ARRASTRAR y que no tape.
Usa chromium headless + CDP (mismo metodo que quedo documentado en memoria).
"""
import json, subprocess, time, urllib.request, socket

proc = subprocess.Popen(
    ["chromium", "--headless=new", "--no-sandbox", "--disable-gpu",
     "--remote-debugging-port=9333", "--remote-allow-origins=*",
     "--window-size=420,900",
     "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev/mapa.html"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(6)

def cdp_targets():
    with urllib.request.urlopen("http://127.0.0.1:9333/json") as r:
        return json.load(r)

t = [x for x in cdp_targets() if x["type"] == "page"][0]
ws = socket.create_connection(("127.0.0.1", 9333))
# handshake websocket manual (sin dependencias)
import base64, os, struct
key = base64.b64encode(os.urandom(16)).decode()
path = t["webSocketDebuggerUrl"].split("9333")[1]
ws.send(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:9333\r\nUpgrade: websocket\r\n"
         "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
         "Sec-WebSocket-Version: 13\r\n\r\n" % (path, key)).encode())
ws.recv(4096)
_id = [0]
def cmd(method, params=None):
    _id[0] += 1
    msg = json.dumps({"id": _id[0], "method": method, "params": params or {}})
    b = msg.encode()
    hdr = bytearray([0x81])
    n = len(b)
    if n < 126: hdr.append(0x80 | n)
    else: hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
    mask = os.urandom(4)
    hdr += mask
    ws.send(bytes(hdr) + bytes(bytearray(c ^ mask[i % 4] for i, c in enumerate(b))))
    while True:
        h = ws.recv(2)
        ln = h[1] & 0x7f
        if ln == 126: ln = struct.unpack(">H", ws.recv(2))[0]
        elif ln == 127: ln = struct.unpack(">Q", ws.recv(8))[0]
        data = b""
        while len(data) < ln: data += ws.recv(ln - len(data))
        m = json.loads(data)
        if m.get("id") == _id[0]: return m

cmd("Runtime.enable")
time.sleep(2)
# Abrir el panel de transporte sin GPS: se simula el fetch con el origen fijo.
js = """
(async () => {
  _yo = {lat:-34.6037, lon:-58.3816, nombre:'Obelisco'};
  document.getElementById('q').value = 'Aeroparque';
  await verTransporte('Aeroparque');
  const el = document.getElementById('info');
  const r = el.getBoundingClientRect();
  return JSON.stringify({
    visible: el.style.display,
    altoPropio: el.dataset.altoPropio || '',
    tieneAsa: !!document.getElementById('asaFlotante'),
    top: Math.round(r.top), left: Math.round(r.left),
    w: Math.round(r.width), h: Math.round(r.height),
    vh: window.innerHeight
  });
})()
"""
r = cmd("Runtime.evaluate", {"expression": js, "awaitPromise": True,
                             "returnByValue": True})
print("ANTES:", r["result"]["result"]["value"])
estado = json.loads(r["result"]["result"]["value"])

# ARRASTRE REAL con eventos de puntero sobre el asa.
js2 = """
(async () => {
  const asa = document.getElementById('asaFlotante');
  const r = asa.getBoundingClientRect();
  const x0 = r.left + 30, y0 = r.top + r.height/2;
  const mk = (t, x, y) => new PointerEvent(t, {clientX:x, clientY:y,
      bubbles:true, cancelable:true, pointerId:1, isPrimary:true});
  asa.dispatchEvent(mk('pointerdown', x0, y0));
  asa.dispatchEvent(mk('pointermove', x0+20, y0-200));
  asa.dispatchEvent(mk('pointerup', x0+20, y0-200));
  await new Promise(z=>setTimeout(z,250));
  const el = document.getElementById('info');
  const r2 = el.getBoundingClientRect();
  return JSON.stringify({top: Math.round(r2.top), left: Math.round(r2.left)});
})()
"""
r2 = cmd("Runtime.evaluate", {"expression": js2, "awaitPromise": True,
                              "returnByValue": True})
print("DESPUES:", r2["result"]["result"]["value"])
desp = json.loads(r2["result"]["result"]["value"])

print()
print("=== VEREDICTO ===")
print("  panel visible   :", estado["visible"] == "block")
print("  tiene asa ⠿     :", estado["tieneAsa"])
print("  alto propio     :", estado["altoPropio"] == "1")
print("  alto no tapa    :", estado["h"] <= estado["vh"] * 0.45,
      "(%d px de %d)" % (estado["h"], estado["vh"]))
movido = abs(desp["top"] - estado["top"]) > 50
print("  SE MUEVE        :", movido,
      "(top %d -> %d)" % (estado["top"], desp["top"]))
proc.terminate()
