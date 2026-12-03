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

# Fuente bitmap 5x7 (0-9, A-Z, algunos signos).
_FONT = {
    " ": [0, 0, 0, 0, 0, 0, 0],
    "0": [0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E],
    "1": [0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E],
    "2": [0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F],
    "3": [0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E],
    "4": [0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02],
    "5": [0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E],
    "6": [0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E],
    "7": [0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08],
    "8": [0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E],
    "9": [0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C],
    "A": [0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11],
    "B": [0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E],
    "C": [0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E],
    "D": [0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E],
    "E": [0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F],
    "F": [0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10],
    "G": [0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F],
    "H": [0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11],
    "I": [0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E],
    "J": [0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C],
    "K": [0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11],
    "L": [0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F],
    "M": [0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11],
    "N": [0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11],
    "O": [0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
    "P": [0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10],
    "Q": [0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D],
    "R": [0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11],
    "S": [0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E],
    "T": [0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04],
    "U": [0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
    "V": [0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04],
    "W": [0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11],
    "X": [0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11],
    "Y": [0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04],
    "Z": [0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F],
    ".": [0, 0, 0, 0, 0, 0x0C, 0x0C],
    ",": [0, 0, 0, 0, 0x0C, 0x04, 0x08],
    ":": [0, 0x0C, 0x0C, 0, 0x0C, 0x0C, 0],
    "%": [0x11, 0x02, 0x02, 0x04, 0x08, 0x08, 0x11],
    "-": [0, 0, 0, 0x1F, 0, 0, 0],
    "/": [0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10],
}


def _texto(img, x, y, txt, color=GRIS, esc=2):
    """Dibuja texto (fuente 5x7) en la imagen numpy, con escala `esc`."""
    txt = (txt or "").upper()
    cx = x
    for ch in txt:
        gl = _FONT.get(ch, _FONT[" "])
        for ry, bits in enumerate(gl):
            for rx in range(5):
                if bits & (1 << (4 - rx)):
                    y0, x0 = y + ry * esc, cx + rx * esc
                    img[y0:y0 + esc, x0:x0 + esc] = color
        cx += 6 * esc
    return cx


def _barra(img, x, y, ancho, alto, frac, color):
    """Dibuja una barra horizontal (0..1)."""
    frac = max(0.0, min(1.0, frac))
    img[y:y + alto, x:x + ancho] = (225, 229, 235)
    img[y:y + alto, x:x + int(ancho * frac)] = color
    return x + ancho


def _pagina_grafico(paises, ancho=900, alto=520):
    """Pagina 1: barras PIB (color por regimen) + estabilidad (gris)."""
    import numpy as np
    img = np.zeros((alto, ancho, 3), dtype=np.uint8)
    img[:, :] = FONDO
    _texto(img, 30, 20, "MUNDO GOLDFISH - PODER POR PAIS", GRIS, 3)
    _texto(img, 30, 55, "COLOR = PIB (SEGUN REGIMEN)   GRIS = ESTABILIDAD",
           (120, 126, 136), 2)
    items = list(paises.items())
    n = max(1, len(items))
    espacio = (ancho - 80) // n
    bw = max(12, espacio // 3)
    base = alto - 40
    for i, (nom, p) in enumerate(items):
        x0 = 50 + i * espacio
        col = _color(p.get("regimen"))
        h1 = int((p.get("pib", 0) / 100.0) * (alto - 160))
        img[base - h1:base, x0:x0 + bw] = col
        h2 = int((p.get("estabilidad", 0) / 100.0) * (alto - 160))
        img[base - h2:base, x0 + bw + 3:x0 + 2 * bw] = GRIS
        _texto(img, x0, base + 8, nom[:11], GRIS, 2)
    return img


def _pagina_pais(p, nom, turno):
    """Una pagina con la DATA de un pais."""
    import numpy as np
    ancho, alto = 900, 520
    img = np.zeros((alto, ancho, 3), dtype=np.uint8)
    img[:, :] = FONDO
    col = _color(p.get("regimen"))
    img[0:14, :] = col
    _texto(img, 30, 40, nom[:26], col, 4)
    _texto(img, 30, 90, f"REGIMEN: {p.get('regimen','')[:24]}", GRIS, 2)
    _texto(img, 30, 115, f"LIDER: {p.get('lider','')[:24]}", GRIS, 2)
    _texto(img, 30, 140, f"TURNO: {turno}", (120, 126, 136), 2)
    filas = [("PIB", p.get("pib", 0), 100, col),
             ("ESTABILIDAD", p.get("estabilidad", 0), 100, GRIS),
             ("MILITAR", p.get("militar", 0), 100, (192, 57, 43)),
             ("INFLACION", p.get("inflacion", 0), 60, (230, 126, 34)),
             ("POBLACION", p.get("poblacion", 0), 100, (52, 152, 219))]
    y = 190
    for etiqueta, val, tope, c in filas:
        _texto(img, 30, y, etiqueta, GRIS, 2)
        _barra(img, 30, y + 20, 500, 16, (val or 0) / float(tope), c)
        _texto(img, 545, y + 16, f"{val}", c, 2)
        y += 60
    return img


def _pagina_tabla(paises, turno, ancho=900, alto=520):
    """Pagina resumen: tabla de todos los paises."""
    import numpy as np
    img = np.zeros((alto, ancho, 3), dtype=np.uint8)
    img[:, :] = FONDO
    _texto(img, 30, 20, f"MUNDO GOLDFISH - DATA (TURNO {turno})", GRIS, 3)
    _texto(img, 30, 60, "PAIS      REGIMEN       PIB  EST  MIL  INF  POB",
           (120, 126, 136), 2)
    y = 95
    for nom, p in list(paises.items())[:7]:
        col = _color(p.get("regimen"))
        img[y:y + 6, 30:44] = col
        _texto(img, 55, y - 2, nom[:9], GRIS, 2)
        _texto(img, 175, y - 2, str(p.get("regimen", ""))[:11], col, 2)
        _texto(img, 350, y - 2, f"{int(p.get('pib',0))}", GRIS, 2)
        _texto(img, 420, y - 2, f"{int(p.get('estabilidad',0))}", GRIS, 2)
        _texto(img, 490, y - 2, f"{int(p.get('militar',0))}", GRIS, 2)
        _texto(img, 560, y - 2, f"{int(p.get('inflacion',0))}", GRIS, 2)
        _texto(img, 630, y - 2, f"{int(p.get('poblacion',0))}", GRIS, 2)
        y += 55
    return img


def paginas():
    """Genera el REPORTE multi-pagina (PNG por pagina). Devuelve lista de rutas."""
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import mundo as _m
    d = _m._leer()
    paises = d.get("paises") or {}
    if not paises:
        return []
    turno = d.get("turno", 0)
    rutas = []
    p1 = "/tmp/mundo_p1.png"
    open(p1, "wb").write(_png(900, 520, _pagina_grafico(paises)))
    rutas.append(p1)
    p2 = "/tmp/mundo_p2.png"
    open(p2, "wb").write(_png(900, 520, _pagina_tabla(paises, turno)))
    rutas.append(p2)
    for i, (nom, p) in enumerate(list(paises.items())[:6]):
        pi = f"/tmp/mundo_p{i+3}.png"
        open(pi, "wb").write(_png(900, 520, _pagina_pais(p, nom, turno)))
        rutas.append(pi)
    return rutas


def enviar_paginas():
    """Manda todas las paginas del reporte por Telegram. Devuelve cuantas."""
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import bots as _b
    n = 0
    for ruta in paginas():
        try:
            if _b.enviar_foto(ruta, ""):
                n += 1
        except Exception:  # noqa: BLE001
            pass
    return n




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
    """Resumen NARRATIVO EN PROSA del mundo (parrafos, no bullets). Devuelve str."""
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
        "Sos un CRONISTA. Escribi el resumen del mundo EN PROSA, en 2 o 3 PARRAFOS "
        "CORRIDOS (nada de listas, ni bullets, ni titulos), en rioplatense y con "
        "onda de cronica. Conta quien gana, quien pierde, las tensiones, la economia "
        "y como van los regimenes. Usa SOLO los datos. Empeza con una frase que "
        "enganche.",
        f"ESTADO ACTUAL:\n{estado}\n\nULTIMOS TURNOS:\n{hechos}",
        max_tokens=700)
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
