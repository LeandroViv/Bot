"""Fuente METRO MADRID (linea 3) de respaldo.

POR QUE EXISTE: el GTFS del CRTM (metro.zip) trae las lineas 1,2,4..12 pero
**NO trae los viajes de la linea 3** (0 trips en trips.txt). Por eso el
navegador no podia ofrecer "Plaza Espana -> Sol" en metro y mandaba a caminar
a Noviciado (linea 2). Esta lista real de estaciones permite armar el tramo
de la linea 3 (Plaza Espana <-> Sol y el resto del recorrido) sin depender
del GTFS incompleto.
"""

L3 = [
    ("Moncloa", 40.43502, -3.71945),
    ("Argüelles", 40.43066, -3.71596),
    ("Ventura Rodríguez", 40.42709, -3.71341),
    ("Plaza de España", 40.42342, -3.71120),
    ("Callao", 40.42014, -3.70566),
    ("Sol", 40.41688, -3.70326),
    ("Lavapiés", 40.40851, -3.70090),
    ("Embajadores", 40.40513, -3.70268),
    ("Palos de la Frontera", 40.40307, -3.69423),
    ("Delicias", 40.39990, -3.69420),
    ("Legazpi", 40.39116, -3.69511),
    ("Almendrales", 40.38409, -3.69788),
    ("Hospital 12 de Octubre", 40.37503, -3.69585),
    ("San Fermín-Orcasur", 40.36999, -3.69418),
    ("Ciudad de los Ángeles", 40.35959, -3.69363),
    ("Villaverde Bajo-Cruce", 40.35089, -3.69265),
    ("San Cristóbal", 40.34154, -3.69318),
    ("Villaverde Alto", 40.34123, -3.71199),
]


def _dist_m(lat1, lon1, lat2, lon2):
    import math
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (math.sin(dp / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def _cerca(p, radio_m):
    """(dist, indice, nombre, lat, lon) de la estacion L3 mas cercana."""
    best = None
    for i, (nom, la, lo) in enumerate(L3):
        d = _dist_m(p["lat"], p["lon"], la, lo)
        if d <= radio_m and (best is None or d < best[0]):
            best = (d, i, nom, la, lo)
    return best


def tramo_l3(origen, destino, radio_m=1000):
    """Viaje por la linea 3 entre las estaciones cercanas a origen/destino."""
    try:
        import mapas as _mp
    except Exception:  # noqa: BLE001
        return None
    o = _cerca(origen, radio_m)
    d = _cerca(destino, radio_m)
    if not o or not d or o[1] == d[1]:
        return None
    sube = {"lat": o[3], "lon": o[4], "nombre": o[2]}
    baja = {"lat": d[3], "lon": d[4], "nombre": d[2]}
    w1 = []
    w2 = []
    try:
        w1 = _mp._caminata(origen, sube) or []
    except Exception:  # noqa: BLE001
        w1 = []
    try:
        w2 = _mp._caminata(baja, destino) or []
    except Exception:  # noqa: BLE001
        w2 = []
    m1 = max(1, int(round(o[0] / 80.0)))
    m2 = max(1, int(round(d[0] / 80.0)))
    nm = abs(d[1] - o[1])
    mm = max(2, int(round(nm * 2.0)))
    lo, hi = sorted((o[1], d[1]))
    forma = [[L3[i][1], L3[i][2]] for i in range(lo, hi + 1)]
    pasos = [
        {"n": 1, "tipo": "caminar",
         "texto": "Caminá %d m hasta %s (%d min a pie)" % (
             int(round(o[0])), o[2], m1),
         "dist": "%d m" % int(round(o[0])), "lat": sube["lat"],
         "lon": sube["lon"], "ruta": w1, "min": m1},
        {"n": 2, "tipo": "bondi", "linea": "3",
         "texto": "Tomá el metro 3 en %s y bajate en %s (%d min de viaje)" % (
             o[2], d[2], mm),
         "dist": "", "lat": sube["lat"], "lon": sube["lon"],
         "ruta": forma, "min": mm},
        {"n": 3, "tipo": "caminar",
         "texto": "Caminá %d m desde %s hasta el destino (%d min a pie)" % (
             int(round(d[0])), d[2], m2),
         "dist": "%d m" % int(round(d[0])), "lat": baja["lat"],
         "lon": baja["lon"], "ruta": w2, "min": m2},
    ]
    total = m1 + mm + m2
    ruta = list(w1) + forma + list(w2)
    return {
        "pasos": pasos,
        "viajes": [{"linea": "3", "min": total, "min_total": total,
                    "pasos": pasos}],
        "linea": "3",
        "min_total": total,
        "ciudad": "madrid",
        "km": round((o[0] + d[0] + nm * 800) / 1000.0, 1),
        "resumen": "%d min en total (linea 3)" % total,
        "ruta": ruta,
        "aviso": "",
    }
