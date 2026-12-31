"""GTFS: trazado de lineas de transporte con el feed oficial.

QUE HACE: lee un feed GTFS (zip o carpeta) y, dados dos puntos, encuentra una
linea que una una parada cercana al origen con una cercana al destino y devuelve
la GEOMETRIA de esa linea (`shapes.txt`) para dibujarla en el mapa.

POR QUE GTFS Y NO OSM: Overpass da relaciones sin horarios y suele fallar (504).
GTFS es el feed que publican los operadores: paradas, viajes y trazas exactas.

USO:
    g = Gtfs("/ruta/al/feed.zip")          # o una carpeta descomprimida
    pts, nombre = g.trazar(lat1, lon1, lat2, lon2)

CONFIG: `mapas.puntos_transporte` lo usa solo si existe `GTFS_FEED` (variable de
entorno) o el archivo `_gtfs/feed.zip` al lado del proyecto.
"""
import csv
import io
import math
import os
import zipfile


def nombre_corto(nombre):
    """Nombre de linea para mostrar: 'From A to B' -> '-> B'."""
    n = (nombre or "").strip()
    if " to " in n:
        return "\u2192 " + n.rsplit(" to ", 1)[1].strip()
    return n or "linea"


def _dist_km(la1, lo1, la2, lo2):
    r = 6371.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp = p2 - p1
    dl = math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class Gtfs:
    def __init__(self, ruta):
        self.ruta = ruta
        self._zip = zipfile.ZipFile(ruta) if ruta.endswith(".zip") else None
        self._dir = None if self._zip else ruta
        self.stops = {}
        self.routes = {}
        self.route_corto = {}
        self.trips = {}
        self.shapes = {}
        self.stop_routes = {}
        self._leer_stops()
        self._leer_routes()
        self._leer_trips()
        self._leer_shapes()
        self._st_listo = False

    # -- lectura ---------------------------------------------------------
    def _abrir(self, nombre):
        if self._zip is not None:
            try:
                return io.TextIOWrapper(self._zip.open(nombre), encoding="utf-8-sig")
            except KeyError:
                return None
        p = os.path.join(self._dir, nombre)
        return open(p, encoding="utf-8-sig") if os.path.exists(p) else None

    def _filas(self, nombre):
        f = self._abrir(nombre)
        if f is None:
            return []
        with f:
            return list(csv.DictReader(f))

    def _leer_stops(self):
        for r in self._filas("stops.txt"):
            try:
                self.stops[r["stop_id"]] = (float(r["stop_lat"]), float(r["stop_lon"]),
                                            (r.get("stop_name") or "").strip())
            except (KeyError, ValueError):
                continue

    def _leer_routes(self):
        for r in self._filas("routes.txt"):
            nombre = (r.get("route_short_name") or "").strip()
            largo = (r.get("route_long_name") or "").strip()
            rid = r.get("route_id")
            self.routes[rid] = (nombre + " " + largo).strip() or "linea"
            self.route_corto[rid] = nombre or largo or "linea"

    def _leer_trips(self):
        for r in self._filas("trips.txt"):
            self.trips[r.get("trip_id")] = {"route": r.get("route_id"),
                                            "shape": r.get("shape_id"),
                                            "paradas": []}

    def _leer_shapes(self):
        for r in self._filas("shapes.txt"):
            try:
                seq = int(float(r["shape_pt_sequence"]))
                la, lo = float(r["shape_pt_lat"]), float(r["shape_pt_lon"])
            except (KeyError, ValueError):
                continue
            self.shapes.setdefault(r.get("shape_id"), []).append((seq, la, lo))

    def _leer_stop_times(self):
        # stop_id -> set(nombres de linea) para poder decir QUE pasa por cada
        # parada sin volver a leer los 565k stop_times en cada pedido.
        sr = self.stop_routes
        for r in self._filas("stop_times.txt"):
            t = self.trips.get(r.get("trip_id"))
            if t is None:
                continue
            try:
                seq = int(float(r["stop_sequence"]))
            except (KeyError, ValueError):
                continue
            sid = r.get("stop_id")
            t["paradas"].append((seq, sid))
            if sid is not None:
                sr.setdefault(sid, set()).add(
                    self.route_corto.get(t["route"])
                    or self.routes.get(t["route"]) or "linea")
        for t in self.trips.values():
            t["paradas"].sort()

    def _st(self):
        """Carga stop_times la PRIMERA vez que hace falta (trazar).

        565k viajes: el modo 'paradas cerca' no lo necesita, asi el
        panel contesta al instante apenas arranca el server.
        `_st_listo` pasa a True RECIEN al terminar: mientras carga, los
        pedidos NO leen `stop_routes` a medio armar (evita el set mutando
        durante la iteracion).
        """
        if getattr(self, '_st_listo', False):
            return
        with _LOCK_ST:
            if getattr(self, '_st_listo', False):
                return
            self._leer_stop_times()
            self._st_listo = True

    # -- busqueda --------------------------------------------------------
    def _parada_cerca(self, lat, lon, radio_km=5.0):
        mejor, dist = None, radio_km
        for sid, (la, lo, nom) in self.stops.items():
            d = _dist_km(lat, lon, la, lo)
            if d < dist:
                mejor, dist = (sid, nom, d), d
        return mejor

    def trazar(self, lat1, lon1, lat2, lon2, radio_km=5.0, tope_s=6.0):
        import time as _t
        _t0 = _t.time()
        a = self._parada_cerca(lat1, lon1, radio_km)
        b = self._parada_cerca(lat2, lon2, radio_km)
        if not a or not b or a[0] == b[0]:
            return [], ""
        for tid, t in self.trips.items():
            if tope_s and (_t.time() - _t0) > tope_s:
                break
            ids = [s for _, s in t["paradas"]]
            if a[0] in ids and b[0] in ids and ids.index(a[0]) < ids.index(b[0]):
                pts = [(la, lo) for _, la, lo in
                       sorted(self.shapes.get(t["shape"], []))]
                if len(pts) >= 2:
                    # RECORTAR al tramo origen->destino (30/12): antes
                    # devolvia TODO el recorrido del viaje (Edimburgo->Glasgow
                    # dibujaba hasta Fort William). Se corta entre los puntos
                    # de la traza mas cercanos al origen y al destino.
                    def _cerca_idx(_la, _lo):
                        _bi, _bd = 0, None
                        for _i, (_pla, _plo) in enumerate(pts):
                            _dd = _dist_km(_la, _lo, _pla, _plo)
                            if _bd is None or _dd < _bd:
                                _bd, _bi = _dd, _i
                        return _bi
                    _i0 = _cerca_idx(lat1, lon1)
                    _i1 = _cerca_idx(lat2, lon2)
                    if _i1 > _i0 + 1:
                        pts = pts[_i0:_i1 + 1]
                    nombre = self.routes.get(t["route"], "linea")
                    print("  [gtfs] %r: %s -> %s (%d puntos de traza)"
                          % (nombre[:40], a[1][:24], b[1][:24], len(pts)), flush=True)
                    return pts, nombre
        return [], ""


def _desde_env_voz():
    """GTFS_FEED desde /workspace/.env.voz (el server no hereda ese entorno)."""
    try:
        with open("/workspace/.env.voz", encoding="utf-8", errors="replace") as f:
            for linea in f:
                linea = linea.strip()
                if linea.startswith("GTFS_FEED="):
                    return linea.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return ""


_CACHE = {}
_LOCK_CARGA = __import__('threading').Lock()
_LOCK_ST = __import__('threading').Lock()


def cargar(ruta=None):
    """Carga (y cachea) el feed. Devuelve None si no hay feed configurado."""
    ruta = ruta or os.environ.get("GTFS_FEED") or _desde_env_voz()
    if not ruta:
        return None
    if ruta in _CACHE:
        return _CACHE[ruta]
    with _LOCK_CARGA:
        if ruta in _CACHE:
            return _CACHE[ruta]
    try:
        g = Gtfs(ruta)
        print("  [gtfs] feed cargado: %d paradas, %d viajes, %d trazas"
              % (len(g.stops), len(g.trips), len(g.shapes)), flush=True)
    except Exception as exc:  # noqa: BLE001
        print("  [gtfs] no pude cargar %r: %r" % (ruta, exc), flush=True)
        g = None
    _CACHE[ruta] = g
    return g
