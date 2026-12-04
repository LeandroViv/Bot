"""HORARIOS de metro y bus de Madrid (GTFS oficial del CRTM).

DE DONDE SALE EL GTFS (29/11, verificado): Mobility Database
(`MobilityData/mobility-database-catalogs`) tiene los feeds de Argentina:
  - Colectivos: https://cdn.buenosaires.gob.ar/datosabiertos/datasets/
                transporte-y-obras-publicas/colectivos-gtfs/colectivos-gtfs.zip
  - Subte:      https://cdn.buenosaires.gob.ar/datosabiertos/datasets/sbase/
                subte-gtfs/subte-gtfs-zip.zip
  - Trenes:     https://cdn.buenosaires.gob.ar/datosabiertos/datasets/
                trenes-gtfs/trenes-gtfs.zip
**SIN credenciales** (`authentication_type: 0`). El de colectivos son 209 MB
comprimidos y `stop_times.txt` son 1,4 GB (horarios minuto a minuto de 1052
rutas y ~50.000 viajes).

POR QUE NO SE CARGA EN MEMORIA: 1,4 GB no entra. Se construye un INDICE la
primera vez (una pasada) y despues se consulta por clave.

QUE SE GUARDA (compacto):
  - paradas:   stop_id -> (lat, lon, nombre)
  - horarios:  (ruta, direccion) -> {stop_id: [segundos desde las 00:00]}
    En vez de guardar 1,4 GB de filas, se guarda por parada la lista de horas
    de paso de cada ruta. Es lo que hace falta para "¿cuando pasa?".

LIMITE: el GTFS trae horarios PROGRAMADOS (no retrasos en vivo). Para tiempo
real esta `/colectivos/arribos` de la API de CABA (pide client_id gratis).
"""
import json
import os
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(BASE, "gtfs_madrid")
INDICE = os.path.join(DIR, "indice.json")
ZIP = os.path.join(DIR, "madrid.zip")

# CRTM: espejos estables de Mobility Database (sin credenciales).
URLS = {
    "metro": "https://storage.googleapis.com/storage/v1/b/mdb-latest/o/"
             "es-madrid-metro-de-madrid-gtfs-794.zip?alt=media",
    "bus": "https://storage.googleapis.com/storage/v1/b/mdb-latest/o/"
           "es-madrid-crtm-city-bus-gtfs-2820.zip?alt=media",
}
URLS["crtm"] = ("https://storage.googleapis.com/storage/v1/b/mdb-latest/o/"
                "es-madrid-consorcio-regional-de-transportes-de-madrid-gtfs-792.zip?alt=media")
URLS["emt"] = ("https://storage.googleapis.com/storage/v1/b/mdb-latest/o/"
               "es-madrid-empresa-municipal-de-transportes-de-madrid-emt-madrid-gtfs-793.zip?alt=media")
URL_COLECTIVOS = URLS["emt"]


def _seg(t):
    """'HH:MM:SS' -> segundos. Devuelve None si no se puede."""
    try:
        h, m, s = (t or "").split(":")
        return int(h) * 3600 + int(m) * 60 + int(s)
    except (ValueError, AttributeError):
        return None


def _sinac(x):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", x or "")
                   if unicodedata.category(c) != "Mn").lower()


def construir_indice(zip_path=None, salida=None):
    """Lee el GTFS y arma el indice. Una pasada, ~1-2 minutos.

    Devuelve la cantidad de paradas indexadas.
    """
    import csv
    import io
    zp = zip_path or ZIP
    out = salida or INDICE
    z = zipfile.ZipFile(zp)

    # 1) PARADAS
    paradas = {}
    with z.open("stops.txt") as f:
        for x in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            try:
                paradas[x["stop_id"]] = [float(x["stop_lat"]),
                                         float(x["stop_lon"]),
                                         (x.get("stop_name") or "")[:60]]
            except (KeyError, ValueError):
                continue

    # 2) RUTAS: route_id -> (numero visible, nombre)
    rutas = {}
    with z.open("routes.txt") as f:
        for x in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            _n = (x.get("route_short_name") or "").strip()
            import re
            m = re.match(r"^(\d{1,3})", _n)
            rutas[x["route_id"]] = {
                "linea": m.group(1) if m else _n[:6],
                "ramal": _n,
                "nombre": (x.get("route_long_name") or "")[:60],
            }

    # 3) VIAJES: trip_id -> (linea, direccion)
    viajes = {}
    with z.open("trips.txt") as f:
        for x in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            r = rutas.get(x.get("route_id"))
            if not r:
                continue
            viajes[x["trip_id"]] = (r["linea"], x.get("direction_id") or "0")

    # 4) HORARIOS: por (linea, parada) la lista de horas de paso.
    #    Se descarta la direccion para ahorrar: al usuario le importa "a que
    #    hora pasa el 45 por esta parada", no hacia donde va.
    horarios = {}
    with z.open("stop_times.txt") as f:
        for x in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            v = viajes.get(x.get("trip_id"))
            if not v:
                continue
            s = _seg(x.get("departure_time") or x.get("arrival_time"))
            if s is None:
                continue
            k = v[0] + "|" + x["stop_id"]
            horarios.setdefault(k, []).append(s)

    # Se ordenan y se dejan solo las horas (sin duplicados exactos).
    for k in horarios:
        horarios[k] = sorted(set(horarios[k]))

    datos = {"paradas": paradas, "rutas": rutas, "horarios": horarios,
             "viajes": len(viajes)}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    return len(paradas)


_IND = None


def _indice():
    global _IND
    if _IND is None:
        try:
            with open(INDICE, encoding="utf-8") as f:
                _IND = json.load(f)
        except (OSError, ValueError):
            _IND = {"paradas": {}, "rutas": {}, "horarios": {}}
    return _IND


def hay_datos():
    return os.path.isfile(INDICE)


def _cerca(lat, lon, radio_m=400, limite=6):
    """Paradas del indice a menos de `radio_m` (plana, alcanza)."""
    import math
    ind = _indice()
    out = []
    cl = math.cos(lat * 0.0174533)
    for sid, (la, lo, nom) in ind["paradas"].items():
        dy = (la - lat) * 111320.0
        dx = (lo - lon) * 111320.0 * cl
        d = math.hypot(dx, dy)
        if d <= radio_m:
            out.append((d, sid, nom))
    out.sort()
    return out[:limite]


def horarios_en_parada(lat, lon, linea=None, radio_m=400, limite=6):
    """PROXIMOS PASES reales (programados) en las paradas cerca de un punto.

    Devuelve [{parada, dist_m, linea, minutos, hora}] ordenado por minutos.
    `linea` filtra por numero ("45"); si es None, todas.
    """
    import time as _t
    try:
        import gtfs_frec as _fr
    except Exception:  # noqa: BLE001
        _fr = None
    ind = _indice()
    if not ind.get("horarios") and not ind.get("frecuencias"):
        return []
    ahora = _t.localtime()
    # GTFS usa hora LOCAL y los segundos pueden pasar de 24 h (viajes que
    # terminan despues de medianoche). Se compara contra la hora actual.
    seg_ahora = ahora.tm_hour * 3600 + ahora.tm_min * 60 + ahora.tm_sec
    frecs = ind.get("frecuencias") or {}
    # Indice parada -> [(linea, clave)] una sola vez por pedido.
    por_parada = {}
    for fuente in (ind["horarios"], frecs):
        for k in fuente:
            lin, sid_k = k.split("|", 1)
            if linea and lin != linea:
                continue
            por_parada.setdefault(sid_k, []).append((lin, k))
    out = []
    for dist, sid, nom in _cerca(lat, lon, radio_m, limite):
        for lin, k in por_parada.get(sid, ()):
            horas = ind["horarios"].get(k) or []
            if _fr is not None:
                prox = _fr.proximo(horas, frecs.get(k), seg_ahora)
            else:
                prox = next((h for h in horas if h >= seg_ahora), None)
            if prox is None:
                # sin pases hoy: el primero de manana (fijo)
                futuro = [h for h in horas] or [a for a, _b, _h in (frecs.get(k) or [])]
                if futuro:
                    prox = min(futuro) + 86400
            if prox is not None:
                _la, _lo, _ = ind["paradas"].get(sid, (None, None, ""))
                out.append({"parada": nom, "dist_m": int(dist),
                            "linea": lin, "tipo": sid.split(":", 1)[0],
                            "seg": prox - seg_ahora,
                            "minutos": int((prox - seg_ahora) // 60),
                            "lat": _la, "lon": _lo,
                            "hora": "%02d:%02d" % (prox // 3600 % 24,
                                                   (prox % 3600) // 60)})
    out.sort(key=lambda x: x["seg"])
    return out


def decir_horarios(lat, lon, linea=None, radio_m=400, limite=5):
    """Texto para la VOZ: "el 45 pasa en 6 minutos en Av. X y Y"."""
    hs = horarios_en_parada(lat, lon, linea, radio_m, limite)
    if not hs:
        return ""
    partes = []
    vistos = set()
    for h in hs:
        k = (h["linea"], h["parada"])
        if k in vistos:
            continue
        vistos.add(k)
        _m = h["seg"] // 60
        _c = ("ahora" if _m < 1 else
              ("en %d minuto" % _m if _m == 1 else "en %d minutos" % _m))
        partes.append("el %s %s en %s" % (h["linea"], _c, h["parada"]))
        if len(partes) >= limite:
            break
    return "Proximos: " + "; ".join(partes) + "."


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--construir":
        n = construir_indice()
        print("indice listo: %d paradas" % n)
    elif len(sys.argv) > 1 and sys.argv[1] == "--probar":
        lat, lon = float(sys.argv[2]), float(sys.argv[3])
        print(decir_horarios(lat, lon, sys.argv[4] if len(sys.argv) > 4
                             else None))


def descargar(url=None, destino=None):
    """Baja el zip del GTFS (sin credenciales) al directorio del modulo."""
    import urllib.request
    url = url or URL_COLECTIVOS
    destino = destino or ZIP
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    urllib.request.urlretrieve(url, destino)
    return destino


def construir_indice_varios(zips):
    """Fusiona varios GTFS de Madrid (EMT + metro + CRTM) en UN indice."""
    import csv
    import io
    paradas, rutas, viajes, horarios, trayectos = {}, {}, {}, {}, {}
    for nombre, zip_path in zips:
        try:
            z = zipfile.ZipFile(zip_path)
            nombres = set(z.namelist())
        except Exception:  # noqa: BLE001
            continue
        if "stops.txt" not in nombres:
            continue
        pref = nombre + ":"
        with z.open("stops.txt") as fh:
            for x in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                try:
                    paradas[pref + x["stop_id"]] = [float(x["stop_lat"]),
                                                    float(x["stop_lon"]),
                                                    (x.get("stop_name") or "")[:60]]
                except (KeyError, ValueError):
                    continue
        rutas_z = {}
        with z.open("routes.txt") as fh:
            for x in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                n = (x.get("route_short_name") or "").strip() or (x.get("route_id") or "")[:6]
                rutas_z[x["route_id"]] = n
                rutas[pref + x["route_id"]] = {"linea": n, "ramal": n,
                                               "nombre": (x.get("route_long_name") or "")[:60]}
        with z.open("trips.txt") as fh:
            for x in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                r = rutas_z.get(x.get("route_id"))
                if r:
                    viajes[pref + x["trip_id"]] = (r, x.get("direction_id") or "0")
        por_viaje = {}
        with z.open("stop_times.txt") as fh:
            for x in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                v = viajes.get(pref + x.get("trip_id"))
                if not v:
                    continue
                seg = _seg(x.get("departure_time") or x.get("arrival_time"))
                if seg is None:
                    continue
                horarios.setdefault(v[0] + "|" + pref + x["stop_id"], []).append(seg)
                try:
                    seq = int(x.get("stop_sequence") or 0)
                except ValueError:
                    seq = 0
                por_viaje.setdefault((v[0], x.get("trip_id")), []).append(
                    (seq, pref + x["stop_id"]))
        for (lin, _t), pares in por_viaje.items():
            pares.sort()
            ids = [sid for _s, sid in pares]
            if len(ids) > len(trayectos.get(lin, [])):
                trayectos[lin] = ids
    for k in horarios:
        horarios[k] = sorted(set(horarios[k]))
    os.makedirs(os.path.dirname(INDICE), exist_ok=True)
    with open(INDICE, "w", encoding="utf-8") as f:
        json.dump({"paradas": paradas, "rutas": rutas, "horarios": horarios,
                   "trayectos": trayectos, "viajes": len(viajes)},
                  f, ensure_ascii=False, separators=(",", ":"))
    return len(paradas)
