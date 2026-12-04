"""HORARIOS POR FRECUENCIA del GTFS (metro/subte).

POR QUE EXISTE: el subte de BA y el metro de Madrid no traen horarios fijos,
traen `frequencies.txt` (cada cuanto pasa entre dos horas). El indice guardaba
los `stop_times` crudos, y en esos feeds hay UN viaje de muestra a las 12:00:
resultado, el subte nunca aparecia en "proximo pase" ni en las rutas.

QUE GUARDA EL INDICE (clave "frecuencias"):
    "linea|stop_id" -> [[inicio, fin, cada_cuantos_seg], ...]
Ya desplazado por parada (el offset de cada parada respecto de la primera del
viaje), asi el que consulta no tiene que recalcular nada.
"""
import bisect
import json
import os
import zipfile


def _seg(t):
    try:
        h, m, s = (t or "").split(":")
        return int(h) * 3600 + int(m) * 60 + int(s)
    except (ValueError, AttributeError):
        return None


def _leer(z, nombre):
    import csv
    import io
    if nombre not in z.namelist():
        return []
    with z.open(nombre) as fh:
        return list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")))


def frecuencias_de_zip(zip_path, pref):
    """Ventanas de frecuencia por (linea, parada) de un zip GTFS."""
    try:
        z = zipfile.ZipFile(zip_path)
    except Exception:  # noqa: BLE001
        return {}
    reglas = {}
    for x in _leer(z, "frequencies.txt"):
        a = _seg(x.get("start_time"))
        b = _seg(x.get("end_time"))
        try:
            h = int(x.get("headway_secs") or 0)
        except ValueError:
            h = 0
        if a is None or b is None or h <= 0 or b <= a:
            continue
        reglas.setdefault(x["trip_id"], []).append((a, b, h))
    if not reglas:
        return {}
    lineas = {(x.get("route_id")): ((x.get("route_short_name") or "").strip()
                                    or (x.get("route_id") or "")[:6])
              for x in _leer(z, "routes.txt")}
    viaje_linea = {}
    for x in _leer(z, "trips.txt"):
        lin = lineas.get(x.get("route_id"))
        if lin:
            viaje_linea[x["trip_id"]] = lin
    paradas_por_viaje = {}
    for x in _leer(z, "stop_times.txt"):
        tid = x.get("trip_id")
        if tid not in reglas:
            continue
        seg = _seg(x.get("departure_time") or x.get("arrival_time"))
        if seg is None:
            continue
        try:
            seq = int(x.get("stop_sequence") or 0)
        except ValueError:
            seq = 0
        paradas_por_viaje.setdefault(tid, []).append((seq, x["stop_id"], seg))
    out = {}
    for tid, pares in paradas_por_viaje.items():
        lin = viaje_linea.get(tid)
        if not lin:
            continue
        pares.sort()
        base = pares[0][2]
        for _seq, sid, seg in pares:
            off = seg - base
            for a, b, h in reglas[tid]:
                out.setdefault("%s|%s%s" % (lin, pref, sid), []).append(
                    [a + off, b + off, h])
    for k in out:
        out[k] = sorted({tuple(v) for v in out[k]})
        out[k] = [list(v) for v in out[k]]
    return out


def proximo(horas, frecs, seg):
    """Proxima salida (segundos desde las 00:00) o None."""
    mejor = None
    if horas:
        i = bisect.bisect_left(horas, seg)
        if i < len(horas):
            mejor = horas[i]
    for a, b, h in frecs or []:
        if seg > b or h <= 0:
            continue
        cand = a if seg <= a else a + ((seg - a + h - 1) // h) * h
        if cand <= b and (mejor is None or cand < mejor):
            mejor = cand
    return mejor


def parchear_indice(indice_path, zip_path, pref):
    """Cambia las paradas de un prefijo por sus horarios de frecuencia.

    Sirve para no reconstruir el indice entero (colectivos son 1,4 GB): se
    borran las horas viejas de ese prefijo y se agregan las frecuencias.
    Devuelve (claves_frecuencia, claves_borradas).
    """
    with open(indice_path, encoding="utf-8") as fh:
        ind = json.load(fh)
    frec = frecuencias_de_zip(zip_path, pref)
    if not frec:
        return 0, 0
    viejas = [k for k in ind.get("horarios", {}) if k.split("|", 1)[1].startswith(pref)]
    for k in viejas:
        ind["horarios"].pop(k, None)
    ind.setdefault("frecuencias", {})
    for k in list(ind["frecuencias"]):
        if k.split("|", 1)[1].startswith(pref):
            ind["frecuencias"].pop(k, None)
    ind["frecuencias"].update(frec)
    tmp = indice_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(ind, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, indice_path)
    return len(frec), len(viejas)


if __name__ == "__main__":
    import sys
    base = os.path.dirname(os.path.abspath(__file__))
    if len(sys.argv) > 1 and sys.argv[1] == "madrid":
        print(parchear_indice(os.path.join(base, "gtfs_madrid", "indice.json"),
                              os.path.join(base, "gtfs_madrid", "metro.zip"), "metro:"))
    else:
        print(parchear_indice(os.path.join(base, "gtfs", "indice.json"),
                              os.path.join(base, "gtfs", "subte_real.zip"), "subte:"))


def trayectos_por_feed(zip_path, pref):
    """{linea@feed: [paradas en orden]} del viaje mas largo de cada linea."""
    try:
        z = zipfile.ZipFile(zip_path)
    except Exception:  # noqa: BLE001
        return {}
    nombres = set(z.namelist())
    if "stop_times.txt" not in nombres or "trips.txt" not in nombres:
        return {}
    lineas = {x.get("route_id"): ((x.get("route_short_name") or "").strip()
                                  or (x.get("route_id") or "")[:6])
              for x in _leer(z, "routes.txt")}
    viaje_linea = {}
    for x in _leer(z, "trips.txt"):
        lin = lineas.get(x.get("route_id"))
        if lin:
            viaje_linea[x["trip_id"]] = lin
    por_viaje = {}
    for x in _leer(z, "stop_times.txt"):
        lin = viaje_linea.get(x.get("trip_id"))
        if not lin:
            continue
        try:
            seq = int(x.get("stop_sequence") or 0)
        except ValueError:
            seq = 0
        por_viaje.setdefault((lin, x["trip_id"]), []).append((seq, x["stop_id"]))
    out = {}
    for (lin, _t), pares in por_viaje.items():
        pares.sort()
        ids = [pref + sid for _s, sid in pares]
        lid = "%s@%s" % (lin, pref.rstrip(":"))
        if len(ids) > len(out.get(lid, [])):
            out[lid] = ids
    return out


def agregar_trayectos_feed(indice_path, zips):
    """Agrega 'trayectos_feed' al indice: la linea '8' del metro no es la 8 del
    bus, pero `trayectos` guarda una sola por nombre (ganaba la mas larga) y el
    mapa dibujaba la linea equivocada."""
    with open(indice_path, encoding="utf-8") as fh:
        ind = json.load(fh)
    feed = ind.get("trayectos_feed") or {}
    total = 0
    for zip_path, pref in zips:
        d = trayectos_por_feed(zip_path, pref)
        feed.update(d)
        total += len(d)
    ind["trayectos_feed"] = feed
    tmp = indice_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(ind, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, indice_path)
    return total
