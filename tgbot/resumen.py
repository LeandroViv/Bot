"""RESUMEN DEL MUNDO: NARRATIVO (texto) y GRAFICO (PNG con colores).

Genera, a pedido, un resumen del mundo de los goldfish:
- `narrativo()`: un texto que cuenta la historia/estado (lo escribe el modelo).
- `grafico()`: un PNG con barras por pais (PIB y estabilidad), COLOR por regimen.

El PNG se arma a mano (numpy + zlib, sin PIL ni matplotlib): barras de colores
sobre fondo claro. Se manda por Telegram (`bots.enviar_foto`).
"""
import os
import struct
import zlib

BASE = "/workspace/tgbot/memoria"
PNG = "/tmp/mundo_resumen.png"

# Color por regimen (R,G,B).
COLORES = {
    "monarquia": (155, 89, 182), "monarquía": (155, 89, 182),
    "democracia": (52, 152, 219), "republica": (46, 204, 113),
    "república": (46, 204, 113), "dictadura": (231, 76, 60),
    "teocracia": (241, 196, 15), "oligarquia": (230, 126, 34),
    "tribal": (149, 165, 166),
}
_DEF = (127, 140, 141)
FONDO = (245, 247, 250)
GRIS = (60, 66, 78)


def _color(regimen):
    r = (regimen or "").lower()
    for k, v in COLORES.items():
        if k in r:
            return v
    return _DEF


def _png(ancho, alto, pix):
    """Codifica una matriz (alto, ancho, 3) uint8 como PNG RGB. Devuelve bytes."""
    def chunk(tipo, datos):
        return (struct.pack(">I", len(datos)) + tipo + datos +
                struct.pack(">I", zlib.crc32(tipo + datos) & 0xffffffff))
    raw = bytearray()
    for y in range(alto):
        raw.append(0)                      # filtro 0 por fila
        raw.extend(pix[y].tobytes())
    ihdr = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def grafico(ancho=720, alto=420):
    """Genera el PNG con las barras de cada pais (PIB y estabilidad). Devuelve ruta."""
    import numpy as np
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import mundo as _m
    d = _m._leer()
    paises = d.get("paises") or {}
    img = np.zeros((alto, ancho, 3), dtype=np.uint8)
    img[:, :] = FONDO
    if not paises:
        return None
    # marco
    img[20:alto - 30, 40:ancho - 30] = (225, 229, 235)
    img[20:alto - 30, 40:ancho - 30][2:-2, 2:-2] = FONDO
    # eje y grilla (0..100)
    for v in range(0, 101, 25):
        y = int((alto - 40) - (v / 100.0) * (alto - 90))
        if 0 <= y < alto:
            img[y, 40:ancho - 30] = (210, 214, 220)
    items = list(paises.items())
    n = len(items)
    espacio = (ancho - 80) // max(1, n)
    bw = max(10, espacio // 3)
    for i, (nom, p) in enumerate(items):
        x0 = 50 + i * espacio
        col = _color(p.get("regimen"))
        # barra PIB (color del regimen)
        h1 = int((p.get("pib", 0) / 100.0) * (alto - 90))
        y1 = (alto - 40) - h1
        img[max(0, y1):alto - 40, x0:x0 + bw] = col
        # barra estabilidad (gris oscuro)
        h2 = int((p.get("estabilidad", 0) / 100.0) * (alto - 90))
        y2 = (alto - 40) - h2
        img[max(0, y2):alto - 40, x0 + bw + 2:x0 + 2 * bw] = GRIS
    datos = _png(ancho, alto, img)
    with open(PNG, "wb") as f:
        f.write(datos)
    return PNG


def narrativo():
    """Resumen narrativo del mundo (lo escribe el modelo). Devuelve str."""
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import mundo as _m
    import egm as _eg
    d = _m._leer()
    paises = d.get("paises") or {}
    if not paises:
        return "Todavia no hay mundo, che. Deci 'activa el mundo'."
    hist = d.get("historia") or []
    ult = hist[-6:]
    hechos = "\n".join(f"- Turno {h['turno']}: {h.get('cronica','')}" for h in ult)
    estado = _m._resumen_estado(paises)
    r = _eg._llm(
        "Sos un CRONISTA que cuenta como va un mundo de paises en 1-2 parrafos "
        "cortos, en rioplatense, con onda (quien gana, quien pierde, tensiones). "
        "No inventes: usa los datos. Sin markdown.",
        f"ESTADO ACTUAL:\n{estado}\n\nULTIMOS TURNOS:\n{hechos}",
        max_tokens=500)
    return (r or "El mundo sigue su curso, che.").strip()


def leyenda():
    """Texto de leyenda (que significa cada color)."""
    return ("Colores por regimen: 🟪 monarquia, 🟦 democracia, 🟩 republica, "
            "🟥 dictadura, 🟨 teocracia. La barra gris es la estabilidad.")


def enviar(tipo="ambos"):
    """Manda el resumen por Telegram. tipo: narrativo|grafico|ambos."""
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import bots as _b
    ok = []
    if tipo in ("narrativo", "ambos"):
        ok.append(bool(_b.escribir("🌍 " + narrativo())))
    if tipo in ("grafico", "ambos"):
        try:
            png = grafico()
            if png:
                ok.append(bool(_b.enviar_foto(png, leyenda())))
        except Exception:  # noqa: BLE001
            ok.append(False)
    return any(ok)
