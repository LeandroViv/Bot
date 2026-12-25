"""HORARIOS REALES de colectivos de Buenos Aires (GTFS oficial).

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
# Distancia maxima CAMINANDO entre estaciones de dos lineas para considerarlas
# combinables. B->C: Carlos Pellegrini -> Diagonal Norte = 231 m. Antes solo se
# aceptaba el MISMO nombre de estacion, asi que B y C nunca combinaban
# (Leandro: "combinar B con C, esa era la que decia").
TRANSB_CAMINA_M = 600
import os
import re
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
# El GTFS puede estar en `tgbot/gtfs/` o en la raiz del proyecto (`../gtfs/`).
_DIRS = [os.path.join(BASE, "gtfs"),
         os.path.join(os.path.dirname(BASE), "gtfs")]
DIR = next((d for d in _DIRS if os.path.isdir(d)), _DIRS[0])

# MULTI-CIUDAD (30/11): el modulo sirve para Buenos Aires y para Madrid. Cada
# ciudad tiene su carpeta y su indice; se elige con GTFS_CIUDAD ("ba"|"madrid").
CIUDADES = {
    "ba": {
        "dir": DIR,
        # SUBTE incluido (08/12). Leandro: "descarga gtfs subte y metro".
        # OJO con la URL: la vieja (`transporte-y-obras-publicas/subte-gtfs/
        # subte-gtfs-zip.zip`) da **404**. La buena es `sbase/subte-gtfs/...`
        # (la saque de data.buenosaires.gob.ar/api/3/action/package_show?id=
        # subte-gtfs). Y el zip trae OTRO zip adentro (`subte_gtfs`): hay que
        # desanidarlo o el lector no encuentra los .txt.
        "zips": ["colectivos-gtfs.zip", "subte-gtfs.zip"],
        "urls": [
            "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
            "transporte-y-obras-publicas/colectivos-gtfs/"
            "colectivos-gtfs.zip",
            "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
            "sbase/subte-gtfs/subte-gtfs-zip.zip",
        ],
    },
    "madrid": {
        # OJO: DIR ya es `<proyecto>/gtfs` -> Madrid va en `gtfs/madrid`.
        "dir": os.path.join(DIR, "madrid"),
        # METRO (incluye frecuencias) + EMT (colectivos urbanos).
        "zips": ["metro.zip", "emt.zip"],
        "urls": [
            "https://crtm.maps.arcgis.com/sharing/rest/content/items/"
            "5c7f2951962540d69ffe8f640d94c246/data",
            "https://servicios.emtmadrid.es:8443/gtfs/transitemt.zip",
        ],
    },
}


def _ciudad():
    return os.environ.get("GTFS_CIUDAD", "ba").strip().lower()


def _cfg():
    return CIUDADES.get(_ciudad(), CIUDADES["ba"])


def _ruta_indice():
    c = _cfg()
    return os.path.join(c["dir"], "indice.json")


INDICE = _ruta_indice()
ZIP = os.path.join(DIR, "colectivos-gtfs.zip")

URL_COLECTIVOS = ("https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
                  "transporte-y-obras-publicas/colectivos-gtfs/"
                  "colectivos-gtfs.zip")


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
    if zip_path:
        zips = [zip_path] if isinstance(zip_path, str) else list(zip_path)
    else:
        _c = _cfg()
        zips = [os.path.join(_c["dir"], n) for n in _c["zips"]]
        zips = [z for z in zips if os.path.isfile(z)]
    out = salida or _ruta_indice()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    return _construir_de_zips(zips, out)


def _construir_de_zips(zips, out):
    """Arma el indice leyendo UNO O VARIOS zips (Madrid = metro + EMT)."""
    import csv
    import io
    if not zips:
        return 0
    z = zipfile.ZipFile(zips[0])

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
            _rt = str(x.get("route_type") or "").strip()
            rutas[x["route_id"]] = {
                "linea": m.group(1) if m else _n[:6],
                "ramal": _n,
                "nombre": (x.get("route_long_name") or "")[:60],
                # 1 = subte/metro, 2 = tren, 3 = colectivo (estandar GTFS).
                # En Madrid el metro (1,5 MB) es el PRIMER zip: sin esto todas
                # las lineas quedaban como "bus" y Vera decia "el colectivo 5"
                # para el metro.
                "tipo": {"1": "subway", "2": "train",
                         "3": "bus"}.get(_rt, "bus"),
            }

    # 3) VIAJES: trip_id -> (linea, direccion) y trip_id -> shape_id
    viajes = {}
    trip_shape = {}
    with z.open("trips.txt") as f:
        for x in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            r = rutas.get(x.get("route_id"))
            if not r:
                continue
            viajes[x["trip_id"]] = (r["linea"], x.get("direction_id") or "0")
            if x.get("shape_id"):
                trip_shape[x["trip_id"]] = x["shape_id"]

    # 3b) FORMA (geometria) de cada shape: es el RECORRIDO dibujable.
    #     Se guarda solo para los shapes que usa alguna linea (todos).
    formas = {}
    with z.open("shapes.txt") as f:
        for x in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
            try:
                formas.setdefault(x["shape_id"], []).append(
                    (int(x["shape_pt_sequence"]), float(x["shape_pt_lat"]),
                     float(x["shape_pt_lon"])))
            except (KeyError, ValueError):
                continue
    # ordenar por secuencia y dejar solo [lat, lon] con 5 decimales
    for k in formas:
        formas[k].sort()
        formas[k] = [[round(p[1], 5), round(p[2], 5)] for p in formas[k]]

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

    # FREQUENCIES (08/12): el SUBTE no trae horarios en stop_times; trae UNA
    # corrida de ejemplo (todo a las 12:00) y las FRECUENCIAS reales en
    # frequencies.txt (cada 327 s, 420 s...). Sin esto el subte tenia UN solo
    # pase falso y "Obelisco -> Retiro" nunca lo ofrecia.
    # Se expande: para cada trip con frecuencia, se generan los pases entre
    # start_time y end_time cada headway_secs, y se suman a las paradas de ese
    # trip (con el desfase de cada parada respecto de la primera).
    try:
        with z.open("frequencies.txt") as f:
            _freq = list(csv.DictReader(io.TextIOWrapper(f,
                                                         encoding="utf-8-sig")))
    except (KeyError, OSError):
        _freq = []
    if _freq:
        # trip_id -> [(stop_id, offset_seg)] con el desfase desde la 1ra parada
        _paradas_de_trip = {}
        for k, horas in list(horarios.items()):
            pass
        with z.open("stop_times.txt") as f:
            for x in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
                v = viajes.get(x.get("trip_id"))
                if not v:
                    continue
                _s = _seg(x.get("departure_time") or x.get("arrival_time"))
                if _s is None:
                    continue
                _paradas_de_trip.setdefault(x["trip_id"], []).append(
                    (x["stop_id"], _s, v[0]))
        for fr in _freq:
            _tid = fr.get("trip_id")
            _ini = _seg(fr.get("start_time"))
            _fin = _seg(fr.get("end_time"))
            try:
                _hw = int(float(fr.get("headway_secs") or 0))
            except (TypeError, ValueError):
                _hw = 0
            if not _tid or _ini is None or _fin is None or _hw <= 0:
                continue
            _pl = _paradas_de_trip.get(_tid)
            if not _pl:
                continue
            _base = min(p[1] for p in _pl)   # hora de la 1ra parada del trip
            _t = _ini
            while _t <= _fin:
                for _sid, _s0, _lin in _pl:
                    _paso = _t + (_s0 - _base)
                    horarios.setdefault(_lin + "|" + _sid, []).append(_paso)
                _t += _hw

    # Se ordenan y se dejan solo las horas (sin duplicados exactos).
    for k in horarios:
        horarios[k] = sorted(set(horarios[k]))

    # Que shape usar para dibujar: por linea, el primero de cada sentido.
    forma_de_linea = {}
    for tid, (lin, dirn) in viajes.items():
        sh = trip_shape.get(tid)
        if not sh or sh not in formas:
            continue
        forma_de_linea.setdefault(lin, {})
        forma_de_linea[lin].setdefault(dirn, sh)

    # SEGUNDO ZIP (y siguientes): se SUMAN paradas, horarios y formas.
    # En Madrid el metro y los colectivos vienen en feeds SEPARADOS.
    for _zp in zips[1:]:
        try:
            _z2 = zipfile.ZipFile(_zp)
        except (OSError, zipfile.BadZipFile):
            continue
        try:
            with _z2.open("stops.txt") as f:
                for x in csv.DictReader(io.TextIOWrapper(f,
                                                         encoding="utf-8-sig")):
                    try:
                        paradas[x["stop_id"]] = [float(x["stop_lat"]),
                                                 float(x["stop_lon"]),
                                                 (x.get("stop_name") or "")[:60]]
                    except (KeyError, ValueError):
                        continue
            _r2 = {}
            with _z2.open("routes.txt") as f:
                for x in csv.DictReader(io.TextIOWrapper(f,
                                                         encoding="utf-8-sig")):
                    _n = (x.get("route_short_name") or "").strip()
                    _mm = re.match(r"^(\d{1,3}[A-Za-z]?)", _n)
                    _rt = str(x.get("route_type") or "").strip()
                    _r2[x["route_id"]] = {
                        "linea": _mm.group(1) if _mm else _n[:6],
                        "ramal": _n, "nombre": (x.get("route_long_name")
                                                or "")[:60],
                        # 1 = subte/metro, 2 = tren, 3 = colectivo (estandar GTFS)
                        "tipo": {"1": "subway", "2": "train",
                                 "3": "bus"}.get(_rt, "bus")}
            _v2, _ts2 = {}, {}
            with _z2.open("trips.txt") as f:
                for x in csv.DictReader(io.TextIOWrapper(f,
                                                         encoding="utf-8-sig")):
                    _rr = _r2.get(x.get("route_id"))
                    if not _rr:
                        continue
                    _v2[x["trip_id"]] = _rr["linea"]
                    if x.get("shape_id"):
                        _ts2[x["trip_id"]] = x["shape_id"]
            with _z2.open("shapes.txt") as f:
                for x in csv.DictReader(io.TextIOWrapper(f,
                                                         encoding="utf-8-sig")):
                    try:
                        formas.setdefault(x["shape_id"], []).append(
                            (int(x["shape_pt_sequence"]),
                             float(x["shape_pt_lat"]),
                             float(x["shape_pt_lon"])))
                    except (KeyError, ValueError):
                        continue
            _st2 = []
            with _z2.open("stop_times.txt") as f:
                for x in csv.DictReader(io.TextIOWrapper(f,
                                                         encoding="utf-8-sig")):
                    _lin = _v2.get(x.get("trip_id"))
                    if not _lin:
                        continue
                    _sg = _seg(x.get("departure_time") or x.get("arrival_time"))
                    if _sg is None:
                        continue
                    _st2.append((x["trip_id"], x["stop_id"], _sg, _lin))
                    horarios.setdefault(_lin + "|" + x["stop_id"],
                                        []).append(_sg)
            # FREQUENCIES del 2do zip (08/12): el SUBTE de CABA viene aca y
            # trae UNA corrida de ejemplo en stop_times + las frecuencias
            # reales en frequencies.txt. Sin expandirlas, el subte tenia UN
            # solo pase (12:00) y "Obelisto -> Retiro" nunca lo ofrecia.
            try:
                with _z2.open("frequencies.txt") as f:
                    _f2 = list(csv.DictReader(io.TextIOWrapper(
                        f, encoding="utf-8-sig")))
            except (KeyError, OSError):
                _f2 = []
            if _f2:
                _por_trip2 = {}
                for _tid2, _sid2, _sg2, _lin2 in _st2:
                    _por_trip2.setdefault(_tid2, []).append((_sid2, _sg2, _lin2))
                for fr in _f2:
                    _t2 = fr.get("trip_id")
                    _i2 = _seg(fr.get("start_time"))
                    _e2 = _seg(fr.get("end_time"))
                    try:
                        _hw2 = int(float(fr.get("headway_secs") or 0))
                    except (TypeError, ValueError):
                        _hw2 = 0
                    _pl2 = _por_trip2.get(_t2)
                    if not _pl2 or _i2 is None or _e2 is None or _hw2 <= 0:
                        continue
                    _base2 = min(p[1] for p in _pl2)
                    _tt = _i2
                    while _tt <= _e2:
                        for _sid2, _sg2, _lin2 in _pl2:
                            horarios.setdefault(_lin2 + "|" + _sid2,
                                                []).append(_tt + (_sg2 - _base2))
                        _tt += _hw2
            # BUG (30/11): `_r2` (las rutas del 2do zip) NUNCA se sumaba a
            # `rutas`. Se usaba solo para los viajes, asi que el indice de
            # Madrid quedaba con 13 rutas (solo metro) y 238 lineas en los
            # horarios: las de la EMT aparecian SIN tipo y `lineas_directas`
            # no las encontraba bien.
            rutas.update(_r2)
            viajes.update(_v2)
            # Las formas de ESTE zip tambien sirven para dibujar.
            for _tid2, _sh2 in _ts2.items():
                _vv = _v2.get(_tid2)
                if not _vv or not _sh2 or _sh2 not in formas:
                    continue
                _dir2 = "0"
                forma_de_linea.setdefault(_vv, {})
                forma_de_linea[_vv].setdefault(_dir2, _sh2)
        except (KeyError, OSError):
            continue

    # OJO: en el primer zip las formas YA se ordenaron y quedaron [lat,lon]
    # (2 elementos). Solo hay que normalizar las que agregaron los otros zips
    # (3 elementos: seq, lat, lon).
    for k in formas:
        if formas[k] and len(formas[k][0]) == 3:
            formas[k].sort()
            formas[k] = [[round(q[1], 5), round(q[2], 5)] for q in formas[k]]
    for k in horarios:
        horarios[k] = sorted(set(horarios[k]))

    datos = {"paradas": paradas, "rutas": rutas, "horarios": horarios,
             "formas": formas, "forma_de_linea": forma_de_linea,
             "viajes": len(viajes)}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    return len(paradas)


# Cache compartido con `mapas` (mismo archivo jsonl): asi no hay dos caches.
try:
    from mapas import _cache_leer, _cache_guardar
except Exception:  # noqa: BLE001
    def _cache_leer(_k):
        return None

    def _cache_guardar(_k, _v):
        return None


_IND = None


_IND_CIUDAD = [None, None]


# Recuadros de cada ciudad: (lat_min, lat_max, lon_min, lon_max).
# Pedido de Leandro: *"le pedí viaje de Madrid y me tiró bondis de acá"*. Con
# esto la ciudad se deduce de las coordenadas, sin depender de una variable de
# entorno que nadie setea.
RECUADROS = {
    "ba": (-35.05, -34.30, -58.90, -58.05),      # CABA + GBA cercano
    "madrid": (39.90, 40.75, -4.10, -3.30),      # Madrid capital + corona
}


def ciudad_de(lat, lon):
    """Que ciudad del GTFS corresponde a esas coordenadas ('ba'/'madrid'/None)."""
    try:
        _la, _lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    for _c, (_a1, _a2, _o1, _o2) in RECUADROS.items():
        if _a1 <= _la <= _a2 and _o1 <= _lo <= _o2:
            return _c
    return None


def _hay_datos_de(c):
    _cfg_c = CIUDADES.get(c)
    if not _cfg_c:
        return False
    return os.path.isfile(os.path.join(_cfg_c["dir"], "indice.json"))


def _ruta_indice_de(c):
    return os.path.join(CIUDADES[c]["dir"], "indice.json")


# Un indice por ciudad: cambiar de ciudad NO tiene que volver a leer 123 MB.
# (Antes habia un solo slot y pasar de BA a Madrid y volver recargaba el JSON
# entero cada vez -> ~2 s por consulta.)
_IND_CACHE = {}


def _indice(ciudad=None):
    """Carga el indice de la ciudad pedida (o la elegida por entorno)."""
    _c = (ciudad or _ciudad()).strip().lower()
    if _c not in CIUDADES:
        _c = "ba"
    if _c not in _IND_CACHE:
        try:
            with open(_ruta_indice_de(_c), encoding="utf-8") as f:
                _IND_CACHE[_c] = json.load(f)
        except (OSError, ValueError):
            _IND_CACHE[_c] = {"paradas": {}, "rutas": {}, "horarios": {}}
    _IND_CIUDAD[0] = _c
    _IND_CIUDAD[1] = _IND_CACHE[_c]
    return _IND_CACHE[_c]


def hay_datos(ciudad=None):
    if ciudad:
        return _hay_datos_de(ciudad)
    return os.path.isfile(_ruta_indice())


def _cerca(lat, lon, radio_m=400, limite=6, ciudad=None):
    """Paradas del indice a menos de `radio_m` (plana, alcanza)."""
    import math
    ind = _indice(ciudad)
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


# ZONA HORARIA POR CIUDAD (30/11): el GTFS esta en la hora LOCAL de su ciudad.
# Madrid y Buenos Aires NO comparten hora: usar la argentina para Madrid daba
# horarios vacios o corridos 5 horas.
ZONAS = {
    "ba": ("America/Argentina/Buenos_Aires", -3),
    "madrid": ("Europe/Madrid", 1),
}

_TZ_CACHE = {}


def _ahora_de(ciudad=None):
    """struct_time con la hora LOCAL de la ciudad del GTFS."""
    _c = (ciudad or _ciudad()).strip().lower()
    _nombre, _off = ZONAS.get(_c, ZONAS["ba"])
    if _nombre not in _TZ_CACHE:
        try:
            from zoneinfo import ZoneInfo
            _TZ_CACHE[_nombre] = ZoneInfo(_nombre)
        except Exception:  # noqa: BLE001
            _TZ_CACHE[_nombre] = False
    import time as _t
    _tz = _TZ_CACHE[_nombre]
    if _tz:
        from datetime import datetime
        return datetime.now(_tz).timetuple()
    # Sin tzdata: offset fijo (Buenos Aires UTC-3, Madrid UTC+1).
    return _t.gmtime(_t.time() + _off * 3600)


def _ahora_ba():
    """Compatibilidad: la hora de Buenos Aires."""
    return _ahora_de("ba")


def horarios_en_parada(lat, lon, linea=None, radio_m=400, limite=6,
                       ciudad=None):
    """PROXIMOS PASES reales (programados) en las paradas cerca de un punto.

    Devuelve [{parada, dist_m, linea, minutos, hora}] ordenado por minutos.
    `linea` filtra por numero ("45"); si es None, todas.
    """
    import time as _t
    ind = _indice(ciudad)
    if not ind.get("horarios"):
        return []
    ahora = _ahora_de(ciudad)
    # GTFS usa hora LOCAL de Buenos Aires y los segundos pueden pasar de 24 h
    # (viajes que terminan despues de medianoche). Se compara contra la hora
    # ACTUAL DE BUENOS AIRES, no la del contenedor: el sandbox corre en UTC y a
    # las 03:50 UTC (00:50 en CABA) decia "pasa en 3 minutos" con el colectivo
    # ya terminado. Leandro: *"que diga horarios los reales"*.
    seg_ahora = ahora.tm_hour * 3600 + ahora.tm_min * 60 + ahora.tm_sec
    out = []
    # OJO (29/11): antes se miraban solo las `limite` paradas MAS CERCANAS y
    # con `limite=6` la parada de la linea buscada quedaba afuera (la 45 esta
    # a 289 m, pero habia 6 paradas mas cerca). Ahora se recorren TODAS las
    # del radio; el `limite` se aplica al final, a los resultados.
    # OJO (08/12): el SUBTE duplica las paradas con sufijo de sentido
    # (`1099` y `1099E` en las MISMAS coordenadas), pero los horarios solo
    # estan bajo el sufijado. `_cerca` devuelve primero `1099` -> la linea C
    # nunca encontraba horarios y "Obelisco -> Retiro" no ofrecia el subte.
    # Se acepta la parada exacta O la misma con sufijo E/O.
    for dist, sid, nom in _cerca(lat, lon, radio_m, 999, ciudad):
        _variantes = (sid, sid + "E", sid + "O", sid + "N", sid + "S")
        for k, horas in ind["horarios"].items():
            lin, sid_k = k.split("|", 1)
            if sid_k not in _variantes:
                continue
            if linea and lin != linea:
                continue
            # el proximo pase despues de ahora
            # OJO (08/12): si la linea YA NO CIRCULA hoy (subte a las 2 de la
            # mañana), el primer pase es el de MAÑANA y la resta daba 197-198
            # minutos. Leandro: *"confunde metros con minutos"*. Eso no es una
            # espera util: se DESCARTA (mejor no ofrecer esa linea que decir un
            # numero absurdo). Tope: 90 min, que cubre frecuencias nocturnas
            # reales de colectivo.
            for h in horas:
                if h >= seg_ahora:
                    _espera = h - seg_ahora
                    if _espera > 90 * 60:
                        break
                    out.append({"parada": nom, "dist_m": int(dist),
                                "linea": lin, "seg": _espera,
                                "hora": "%02d:%02d" % (h // 3600 % 24,
                                                       (h % 3600) // 60)})
                    break
    out.sort(key=lambda x: x["seg"])
    return out[:max(limite, 1) * 3]


def parada_mas_cercana(lat, lon, linea, radio_m=900, ciudad=None, nombre=""):
    """La parada de ESA linea mas cercana al punto. Instantaneo (sin Overpass).

    Devuelve {"lat","lon","nombre","dist_m"} o None.
    Sirve para decir DONDE subir sin depender del servidor de mapas.

    `nombre`: si se pasa, se PREFIEREN las paradas cuyo nombre se parezca al
    destino. Caso real (30/11): al aeropuerto T4 de Madrid, la parada mas
    cercana de la linea 8 es "BARAJAS" (cercanias, 417 m) pero la buena es
    "AEROPUERTO T-4" (2,4 km). Sin esto te bajaba en el pueblo de Barajas.
    """
    import math
    ind = _indice(ciudad)
    cl = math.cos(lat * 0.0174533)
    mejor = None
    _obj = _norm_est(nombre) if nombre else ""
    _mejor_coinc = None
    pref = linea + "|"
    for k in ind["horarios"]:
        if not k.startswith(pref):
            continue
        sid = k.split("|", 1)[1]
        p = ind["paradas"].get(sid)
        if not p:
            continue
        dy = (p[0] - lat) * 111320.0
        dx = (p[1] - lon) * 111320.0 * cl
        d = math.hypot(dx, dy)
        _cand = {"lat": p[0], "lon": p[1], "nombre": p[2],
                 "dist_m": int(d), "stop_id": sid}
        # 1) PRIORIDAD: nombre que coincida con el destino (aunque este mas
        #    lejos, siempre dentro de un margen).
        if _obj:
            _nn = _norm_est(p[2])
            # Solo las palabras SIGNIFICATIVAS: "Aeropuerto Madrid-Barajas T4"
            # trae "madrid" y "barajas" que NO estan en "AEROPUERTO T-4" y
            # hacian fallar el match. Se ignoran las palabras de relleno.
            _RELLENO = {"madrid", "barajas", "buenos", "aires", "ciudad",
                        "autonoma", "comunidad", "espana", "argentina",
                        "terminal", "aeropuerto", "estacion", "de", "del",
                        "la", "las", "los", "el", "y"}
            _pal = [w for w in _obj.split()
                    if len(w) > 1 and w not in _RELLENO]
            if not _pal:
                _pal = [w for w in _obj.split() if len(w) > 1]
            # Se compara SIN espacios: `_norm_est` convierte "T4" en "t4" y
            # "T-4" en "t 4"; sin esto "t4" nunca encuentra "t 4".
            _nn_sin = _nn.replace(" ", "")
            _hits = sum(1 for w in _pal
                        if (w in _nn) or (w.replace(" ", "") in _nn_sin))
            # Los NUMEROS DE TERMINAL tienen que coincidir: "AEROPUERTO T4" no
            # puede matchear "AEROPUERTO T1-T2-T3" (medido: elegia T1-T2-T3).
            # Los numeros salen del nombre ORIGINAL: `_norm_est` convierte
            # "T4" en "t4" y "T-4" en "t 4" (los separa), asi que despues no
            # matchean. Se comparan los digitos tal cual vienen.
            _nums_obj = set(re.findall(r"\d", (nombre or "")))
            _nums_par = set(re.findall(r"\d", p[2] or ""))
            _num_ok = (not _nums_obj) or bool(_nums_obj & _nums_par)
            # Margen 5x: la estacion "AEROPUERTO T-4" esta a 2,4 km del punto
            # que devuelve el geocoder, y con 3x (2,1 km) quedaba afuera.
            if _pal and _hits == len(_pal) and _num_ok and d <= radio_m * 5:
                if _mejor_coinc is None or d < _mejor_coinc["dist_m"]:
                    _mejor_coinc = _cand
                continue
        if d <= radio_m and (mejor is None or d < mejor["dist_m"]):
            mejor = _cand
    if _mejor_coinc:
        return _mejor_coinc
    return mejor


def lineas_que_pasan(lat, lon, radio_m=400, ciudad=None):
    """Numeros de linea que pasan cerca de un punto (del GTFS, instantaneo)."""
    ind = _indice(ciudad)
    cerca = {sid for _d, sid, _n in _cerca(lat, lon, radio_m, 999, ciudad)}
    out = set()
    for k in ind["horarios"]:
        lin, sid = k.split("|", 1)
        if sid in cerca:
            out.add(lin)
    return sorted(out, key=lambda x: (len(x), x))


def _dist(a, b):
    import math
    dy = (a[0] - b[0]) * 111320.0
    dx = (a[1] - b[1]) * 111320.0 * math.cos(a[0] * 0.0174533)
    return math.hypot(dx, dy)


def recorrido(linea, origen, destino, radio_m=1200, ciudad=None,
              nombre_destino=""):
    """RECORRIDO de una linea desde donde subis hasta donde bajas (del GTFS).

    Usa `shapes.txt` (la geometria real del recorrido) y recorta el tramo entre
    la parada mas cercana al origen y la mas cercana al destino.
    Es INSTANTANEO: no consulta ningun servidor.

    Devuelve {"puntos", "sube", "baja", "km", "linea"} o None.
    """
    ind = _indice(ciudad)
    fd = (ind.get("forma_de_linea") or {}).get(linea) or {}
    if not fd:
        return None
    # La parada de subida/bajada mas cercana de ESA linea.
    sube = parada_mas_cercana(origen["lat"], origen["lon"], linea, radio_m,
                              ciudad)
    baja = parada_mas_cercana(destino["lat"], destino["lon"], linea, radio_m,
                              ciudad, nombre_destino)
    # SEGUNDO INTENTO CON MAS RADIO (08/12). Leandro: *"que dibuje si o si"*.
    # La parada de subida salia None (a mas de 700 m del punto que devolvio el
    # paso) -> `recorrido` devolvia None -> el tramo quedaba SIN geometria y el
    # mapa no dibujaba nada. Con 3 km de radio SIEMPRE encuentra la parada de
    # esa linea, y el shape se dibuja igual.
    if not sube:
        sube = parada_mas_cercana(origen["lat"], origen["lon"], linea,
                                  max(radio_m, 3000), ciudad)
    if not baja:
        baja = parada_mas_cercana(destino["lat"], destino["lon"], linea,
                                  max(radio_m, 3000), ciudad, nombre_destino)
    if not sube or not baja or sube["stop_id"] == baja["stop_id"]:
        return None
    # Se elige el sentido cuyo shape pase mas cerca de las dos puntas.
    # OJO (09/12): el shape tiene que PASAR POR LAS PARADAS. En el GTFS hay
    # lineas con el shape de OTRO ramal: la 57 tiene shapes que pasan a 4,5 km
    # de sus propias paradas. Antes se usaba igual -> el mapa dibujaba un
    # "recorrido" que daba una vuelta rara por Villa Crespo/Flores, lejisimos
    # del viaje real (Leandro: *"da un rodeo rarisimo en el dibujo"*).
    # Si NINGUN shape pasa cerca (150 m) de las dos paradas, se devuelve None:
    # el mapa NO dibuja el tramo (mejor sin linea que con una mentira).
    mejor = None
    for _dirn, sh in fd.items():
        pts = (ind.get("formas") or {}).get(sh)
        if not pts or len(pts) < 10:
            continue
        _ds = _dist_min(pts, sube)
        _db = _dist_min(pts, baja)
        if _ds > 150 or _db > 150:
            continue
        _d = _ds + _db
        if mejor is None or _d < mejor[0]:
            mejor = (_d, pts)
    if not mejor:
        print("  [gtfs] shape de %s no pasa por las paradas (%.0f/%.0f m): "
              "no dibujo el tramo" % (linea,
                                      _dist_min_mejor(fd, ind, sube),
                                      _dist_min_mejor(fd, ind, baja)))
        return None
    pts = mejor[1]
    # Recortar entre las dos paradas.
    i_s = _idx_min(pts, sube)
    i_b = _idx_min(pts, baja)
    if i_s == i_b:
        # MISMO PUNTO DEL SHAPE (08/12). Leandro: *"revisa el dibujo de la
        # linea"*. Cuando las dos paradas caian en el mismo indice, esto
        # devolvia None -> el paso quedaba SIN geometria y el mapa dibujaba una
        # RECTA entre las paradas (el "trayecto ridiculo"). Ahora se busca el
        # segundo punto mas cercano y se recorta aunque sea corto: mejor un
        # tramo corto real que una recta inventada.
        if len(pts) > 2:
            _orden = sorted(range(len(pts)),
                            key=lambda i: _dist(pts[i], (baja["lat"], baja["lon"])))
            for _i in _orden:
                if _i != i_s:
                    i_b = _i
                    break
        if i_s == i_b:
            return None
    a, b = (i_s, i_b) if i_s < i_b else (i_b, i_s)
    trozo = pts[a:b + 1]
    if i_s > i_b:
        trozo = list(reversed(trozo))
    # Recorte por tamano (no mandar 3000 puntos al navegador).
    if len(trozo) > 400:
        paso = len(trozo) / 400.0
        trozo = [trozo[int(i * paso)] for i in range(399)] + [trozo[-1]]
    km = sum(_dist(trozo[i], trozo[i + 1])
             for i in range(len(trozo) - 1)) / 1000.0
    return {"puntos": trozo, "linea": linea, "km": round(km, 1),
            "sube": {"lat": sube["lat"], "lon": sube["lon"],
                     "dist_m": sube["dist_m"], "nombre": sube["nombre"],
                     "donde": sube["nombre"]},
            "baja": {"lat": baja["lat"], "lon": baja["lon"],
                     "dist_m": baja["dist_m"], "nombre": baja["nombre"],
                     "donde": baja["nombre"]}}


def _dist_min_mejor(fd, ind, p):
    """La menor distancia entre una parada y CUALQUIER shape de la linea."""
    _m = 9e9
    for _sh in (fd or {}).values():
        _pts = (ind.get("formas") or {}).get(_sh)
        if _pts:
            _m = min(_m, _dist_min(_pts, p))
    return _m


def _idx_min(pts, p):
    return min(range(len(pts)),
               key=lambda i: _dist(pts[i], (p["lat"], p["lon"])))


def _dist_min(pts, p):
    return _dist(pts[_idx_min(pts, p)], (p["lat"], p["lon"]))


def lineas_directas(origen, destino, radio_m=700, limite=6, ciudad=None):
    """LINEAS que te llevan de origen a destino SIN transbordo (del GTFS).

    Reemplaza la version de Overpass (29/11): el GTFS ya tiene las paradas de
    cada linea, asi que es INSTANTANEO y no depende de un servidor que se cae.
    """
    ind = _indice(ciudad)
    if not ind.get("horarios"):
        return []
    _ck = "gtfsdir:%s:%.3f,%.3f->%.3f,%.3f" % (
        (ciudad or _ciudad()), round(origen["lat"], 3), round(origen["lon"], 3),
        round(destino["lat"], 3), round(destino["lon"], 3))
    _c = _cache_leer(_ck) if "_cache_leer" in globals() else None
    if _c is not None:
        return _c
    # Paradas del origen y del destino (una sola pasada sobre el indice).
    o_sids = {sid for _d, sid, _n in _cerca(origen["lat"], origen["lon"],
                                            radio_m, 999, ciudad)}
    d_sids = {sid for _d, sid, _n in _cerca(destino["lat"], destino["lon"],
                                            radio_m, 999, ciudad)}
    if not o_sids or not d_sids:
        return []
    # Una linea sirve si tiene parada en el origen Y en el destino.
    # OJO (08/12): el SUBTE guarda las paradas con sufijo de sentido
    # (`1102E`/`1102O`) y `_cerca` devuelve el id PELADO (`1102`). Comparando
    # literal, NINGUNA linea de subte matcheaba: "Obelisco -> Retiro" solo
    # ofrecia colectivos. Se compara sin el sufijo final E/O/N/S.
    def _sin_sufijo(_sid):
        if len(_sid) > 1 and _sid[-1] in "EONSeons" and _sid[-2].isdigit():
            return _sid[:-1]
        return _sid

    _o_base = {_sin_sufijo(x) for x in o_sids}
    _d_base = {_sin_sufijo(x) for x in d_sids}
    por_linea = {}
    for k in ind["horarios"]:
        lin, sid = k.split("|", 1)
        _b = _sin_sufijo(sid)
        if sid in o_sids or _b in _o_base:
            por_linea.setdefault(lin, set()).add("o")
        if sid in d_sids or _b in _d_base:
            por_linea.setdefault(lin, set()).add("d")
    out = []
    _rutas = ind.get("rutas") or {}
    for lin, lados in por_linea.items():
        if lados != {"o", "d"}:
            continue
        # TIPO real (30/11): en Madrid el metro y la EMT comparten el indice.
        # Se deduce de la ruta: la clave interna empieza con "4__" (metro) o
        # "3__" (bus EMT). En Buenos Aires todo es bus.
        _tipo = "bus"
        for _r in _rutas.values():
            if (_r.get("linea") or "") != lin:
                continue
            _t = _r.get("tipo") or "bus"
            # Si hay una subway y una bus con el mismo numero, gana el metro.
            if _t in ("subway", "train"):
                _tipo = _t
                break
            _tipo = _t
        out.append({"linea": lin, "tipo": _tipo, "nombre": "Linea " + lin,
                    "ramal": ""})
    out.sort(key=lambda x: (len(x["linea"]), x["linea"]))
    out = out[:limite]
    _cache_guardar(_ck, out)
    return out


def _nombres_de_linea(ind, linea, radio_m=None):
    """{stop_id: nombre} de una linea (del indice ya cargado)."""
    out = {}
    pref = linea + "|"
    for k in ind["horarios"]:
        if not k.startswith(pref):
            continue
        sid = k.split("|", 1)[1]
        p = ind["paradas"].get(sid)
        if p:
            out[sid] = p[2]
    return out


def _norm_est(x):
    return _sinac((x or "")).replace("-", " ").replace(".", " ").strip()


def lineas_con_transbordo(origen, destino, radio_m=700, limite=6,
                          ciudad=None, max_espera_s=3 * 3600):
    """Viajes de DOS tramos (con trasbordo) cuando no hay linea directa.

    Pedido de Leandro: *"si es subte que me muestre dónde combinar líneas si
    requiere"*. Ejemplo real: Sol -> Aeropuerto T4 (no hay directa; hay que
    hacer linea 10 + linea 8 en Nuevos Ministerios).

    Devuelve [{linea1, linea2, transbordo, espera2_min, min_total, tipo1,
    tipo2}] ordenado por duracion. Todo del GTFS local, instantaneo.
    """
    import time as _t
    ind = _indice(ciudad)
    if not ind.get("horarios"):
        return []
    _ck = "transb:%s:%.3f,%.3f->%.3f,%.3f" % (
        (ciudad or _ciudad()), round(origen["lat"], 3), round(origen["lon"], 3),
        round(destino["lat"], 3), round(destino["lon"], 3))
    _c = _cache_leer(_ck)
    if _c is not None:
        return _c
    o_sids = {sid for _d, sid, _n in _cerca(origen["lat"], origen["lon"],
                                            radio_m, 999, ciudad)}
    d_sids = {sid for _d, sid, _n in _cerca(destino["lat"], destino["lon"],
                                            radio_m, 999, ciudad)}
    if not o_sids or not d_sids:
        return []
    # Lineas que pasan por el origen y lineas que pasan por el destino.
    # OJO (08/12): MISMO bug del sufijo E/O que en las otras dos funciones. El
    # SUBTE guarda `1083S`/`1083N` y `_cerca` devuelve `1083` pelado -> ninguna
    # linea de subte entraba en el transbordo. "Castillo 15 -> Retiro" no
    # ofrecia la linea B (Angel Gallardo esta a 297 m del origen).
    def _sin_sufijo(_sid):
        if len(_sid) > 1 and _sid[-1] in "EONSeons" and _sid[-2].isdigit():
            return _sid[:-1]
        return _sid

    _o_base = {_sin_sufijo(x) for x in o_sids}
    _d_base = {_sin_sufijo(x) for x in d_sids}
    lin_o, lin_d = {}, {}
    for k in ind["horarios"]:
        lin, sid = k.split("|", 1)
        _b = _sin_sufijo(sid)
        if sid in o_sids or _b in _o_base:
            lin_o.setdefault(lin, sid)
        if sid in d_sids or _b in _d_base:
            lin_d.setdefault(lin, sid)
    # Una misma linea en las dos puntas ya la resuelve `lineas_directas`.
    comunes = set(lin_o) & set(lin_d)
    lin_o = {k: v for k, v in lin_o.items() if k not in comunes}
    lin_d = {k: v for k, v in lin_d.items() if k not in comunes}
    if not lin_o or not lin_d:
        return []
    _rutas = ind.get("rutas") or {}

    def _tipo_de(lin):
        for _r in _rutas.values():
            if (_r.get("linea") or "") == lin:
                return _r.get("tipo") or "bus"
        return "bus"

    # Paradas por NOMBRE de cada linea candidata (una vez por linea).
    _cache_par = {}
    def _par(lin):
        if lin not in _cache_par:
            _cache_par[lin] = _nombres_de_linea(ind, lin)
        return _cache_par[lin]

    ahora = _ahora_de(ciudad)
    seg_ahora = ahora.tm_hour * 3600 + ahora.tm_min * 60 + ahora.tm_sec
    out = []
    # Se prueban los pares (linea que tomo, linea que me deja).
    for l1, s1 in lin_o.items():
        p1 = _par(l1)
        for l2, s2 in lin_d.items():
            if l1 == l2:
                continue
            p2 = _par(l2)
            # TRANSBORDO: mismo nombre O estaciones CERCANAS.
            # OJO (08/12): antes solo se aceptaba el MISMO nombre. La B y la C
            # no comparten ninguna estacion, pero Carlos Pellegrini (B) y
            # Diagonal Norte (C) estan a 231 m caminando. Leandro:
            # "combinar B con C, esa era la que decia". Ahora tambien vale
            # caminar hasta TRANSB_CAMINA_M entre estaciones.
            nombres2 = {}
            for _sid2, _nom2 in p2.items():
                nombres2.setdefault(_norm_est(_nom2), _sid2)
            _inter = [(sid1, nombres2[_norm_est(nom1)])
                      for sid1, nom1 in p1.items()
                      if _norm_est(nom1) in nombres2]
            if not _inter:
                # Cercania: cualquier par de estaciones (una de cada linea)
                # a menos de TRANSB_CAMINA_M. Se toma la mas cercana.
                _cercanas = []
                for sid1 in p1:
                    _q1 = ind["paradas"].get(sid1)
                    if not _q1:
                        continue
                    for sid2 in p2:
                        _q2 = ind["paradas"].get(sid2)
                        if not _q2:
                            continue
                        _dm = _dist((_q1[0], _q1[1]), (_q2[0], _q2[1]))
                        if _dm <= TRANSB_CAMINA_M:
                            _cercanas.append((_dm, sid1, sid2))
                if not _cercanas:
                    continue
                _cercanas.sort()
                _inter = [(c[1], c[2]) for c in _cercanas[:2]]
                _transb_caminando = _cercanas[0][0]
            else:
                _transb_caminando = 0
            # La estacion de transbordo mas cercana al destino (menos tramo).
            _mejor = None
            for sid1, sid2 in _inter:
                _pp = ind["paradas"].get(sid1)
                if not _pp:
                    continue
                _dd = _dist((_pp[0], _pp[1]), (destino["lat"], destino["lon"]))
                if _mejor is None or _dd < _mejor[0]:
                    _mejor = (_dd, sid1, sid2, _pp)
            if not _mejor:
                continue
            _dd, sid1, sid2, _pp = _mejor
            # Horario del 2do tramo en la estacion de transbordo.
            # OJO (08/12): se buscaba EXACTO `l2|sid2`. El subte guarda sus
            # paradas con sufijo (`...E`/`...O`) y el id que devuelve `_cerca`
            # puede ser el pelado -> no encontraba horario y el viaje se
            # descartaba o quedaba sin espera. Se prueban las variantes.
            _hs2 = []
            for _cut in (sid2, sid2 + "E", sid2 + "O", sid2 + "N",
                         sid2 + "S", _sin_sufijo(sid2)):
                _hs2 = ind["horarios"].get(l2 + "|" + _cut) or []
                if _hs2:
                    break
            _espera2 = None
            for h in _hs2:
                if h >= seg_ahora:
                    _espera2 = h - seg_ahora
                    break
            if _espera2 is not None and _espera2 > max_espera_s:
                continue
            # Minutos: se estiman con la distancia (18 km/h) + caminata.
            _q1 = ind["paradas"].get(s1) or _pp
            _m1 = int(round(_dist((_q1[0], _q1[1]), (_pp[0], _pp[1]))
                            / 1000.0 / 18.0 * 60))
            _m2 = int(round(_dd / 1000.0 / 18.0 * 60))
            # ESPERA DEL SEGUNDO TRAMO (08/12). OJO: si la linea NO CIRCULA
            # ahora (subte a las 2:30), el primer pase es el de MAÑANA y la
            # espera daba 167-198 min. Eso inflaba `min_total` a 180 y la
            # combinacion se caia del filtro "mejor que la directa": Leandro
            # pedia Congreso->Retiro y NUNCA veia combinar A con C.
            # Si la espera es absurda, se usa la FRECUENCIA TIPICA (6 min) para
            # estimar el viaje; el texto aparte avisa que esta fuera de servicio.
            _espera_min = (None if _espera2 is None else _espera2 // 60)
            _fuera_servicio = _espera_min is not None and _espera_min > 90
            # HORA EN QUE ABRE (08/12): Leandro: *"que avise cuando abre la
            # linea de subte"*. Si esta fuera de servicio, se calcula a que hora
            # arranca el primer servicio (GTFS: 05:30) y se muestra eso en vez
            # de un numero de minutos absurdo.
            _abre = ""
            if _fuera_servicio:
                try:
                    _primeros = []
                    for _kk, _hh in ind["horarios"].items():
                        if _kk.split("|", 1)[0] == l2 and _hh:
                            _primeros.append(min(_hh))
                    if _primeros:
                        _p = min(_primeros)
                        _abre = "%02d:%02d" % (_p // 3600 % 24, (_p % 3600) // 60)
                except Exception:  # noqa: BLE001
                    _abre = ""
            _espera_para_total = 6 if _fuera_servicio else (_espera_min or 0)
            _tot = _m1 + _m2 + _espera_para_total + 5  # 5 min de enlace
            out.append({
                "linea1": l1, "linea2": l2,
                "tipo1": _tipo_de(l1), "tipo2": _tipo_de(l2),
                "transbordo": _pp[2],
                "transbordo_lat": _pp[0], "transbordo_lon": _pp[1],
                "espera2_min": _espera_min,
                "fuera_servicio": _fuera_servicio,
                "abre": _abre,
                "min_total": _tot,
            })
    # ORDEN POR TIEMPO (como siempre), pero SIN PERDER EL SUBTE.
    # POR QUE (08/12): con solo colectivos en el top, las combinaciones de
    # subte nunca entraban. Ejemplo real: "Castillo 15 -> Retiro" tiene B+C en
    # 25 min, pero hay 25 pares de colectivos de 21-22 min -> quedaba afuera.
    # Se reservan 2 lugares para los mejores viajes CON SUBTE. El orden dentro
    # de la lista NO cambia: sigue mandando el tiempo.
    out.sort(key=lambda x: x["min_total"])
    def _es_subte(x):
        return ("subway" in (x.get("tipo1") or "")
                or "subway" in (x.get("tipo2") or ""))
    def _dos_subtes(x):
        return ("subway" in (x.get("tipo1") or "")
                and "subway" in (x.get("tipo2") or ""))
    _subs = [x for x in out if _es_subte(x)]
    # Prioridad de la reserva: primero las de SUBTE+SUBTE (se combinan en el
    # anden), despues las de un solo tramo en subte.
    _subs.sort(key=lambda x: (0 if _dos_subtes(x) else 1,
                              x["min_total"]))
    _cabeza = out[:limite]
    for _s in _subs[:3]:
        if _s not in _cabeza:
            _cabeza.append(_s)
    _cabeza.sort(key=lambda x: x["min_total"])
    out = _cabeza
    _cache_guardar(_ck, out)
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


def bajar_y_construir():
    """Baja el GTFS oficial de la ciudad elegida y arma el indice.

    Buenos Aires: 209 MB + ~90 s. Madrid: metro 1,5 MB + EMT 17,6 MB.
    """
    import urllib.request
    c = _cfg()
    os.makedirs(c["dir"], exist_ok=True)
    for url, nom in zip(c["urls"], c["zips"]):
        dest = os.path.join(c["dir"], nom)
        if os.path.isfile(dest) and os.path.getsize(dest) > 10000:
            print("%s ya esta (%d MB)" % (nom, os.path.getsize(dest) // 1000000))
            continue
        print("bajando %s..." % nom)
        urllib.request.urlretrieve(url, dest)
    print("armando indice de %s..." % _ciudad())
    n = construir_indice()
    print("indice: %d paradas" % n)
    return n


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--bajar":
        bajar_y_construir()
    elif len(sys.argv) > 1 and sys.argv[1] == "--construir":
        n = construir_indice()
        print("indice listo: %d paradas" % n)
    elif len(sys.argv) > 1 and sys.argv[1] == "--probar":
        lat, lon = float(sys.argv[2]), float(sys.argv[3])
        print(decir_horarios(lat, lon, sys.argv[4] if len(sys.argv) > 4
                             else None))
