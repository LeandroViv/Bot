"""Lector TransXChange (TXC): horarios y trazado del bus oficial (BODS).

QUE ES: BODS (data.bus-data.dft.gov.uk) no entrega GTFS: entrega **TXC** (XML).
Aca se lee ese formato y se saca lo que necesita el mapa: paradas con
coordenadas, viajes (JourneyPattern) y la geometria de la linea (RouteLink/Track).

USO:
    t = Txc("/ruta/dataset.zip")           # o una carpeta con .xml
    pts, nombre = t.trazar(lat1, lon1, lat2, lon2)

No usa librerias: xml.etree + zipfile.
"""
import math
import os
import xml.etree.ElementTree as ET
import zipfile


def _dist_km(la1, lo1, la2, lo2):
    r = 6371.0
    p1, p2 = math.radians(la1), math.radians(la2)
    dp = p2 - p1
    dl = math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _tag(el):
    return el.tag.split("}")[-1]


def _hijos(el, nombre):
    return [h for h in el.iter() if _tag(h) == nombre]


def _num(el, nombre):
    for h in el.iter():
        if _tag(h) == nombre and (h.text or "").strip():
            try:
                return float(h.text)
            except ValueError:
                return None
    return None


class Txc:
    def __init__(self, ruta, max_xml=400):
        self.paradas = {}      # id -> (lat, lon, nombre)
        self.lineas = {}       # id -> nombre de la linea
        self.viajes = []       # [{"linea": str, "paradas": [ids], "puntos": [(lat,lon)]}]
        self._leer(ruta, max_xml)

    def _xmls(self, ruta, max_xml):
        if ruta.endswith(".zip") and os.path.isfile(ruta):
            z = zipfile.ZipFile(ruta)
            nombres = [n for n in z.namelist() if n.lower().endswith(".xml")][:max_xml]
            for n in nombres:
                yield z.read(n)
        elif os.path.isdir(ruta):
            for n in sorted(os.listdir(ruta))[:max_xml]:
                if n.lower().endswith(".xml"):
                    with open(os.path.join(ruta, n), "rb") as f:
                        yield f.read()
        elif os.path.isfile(ruta):
            with open(ruta, "rb") as f:
                yield f.read()

    def _leer(self, ruta, max_xml):
        for crudo in self._xmls(ruta, max_xml):
            try:
                raiz = ET.fromstring(crudo)
            except ET.ParseError:
                continue
            self._leer_paradas(raiz)
            self._leer_lineas(raiz)
            self._leer_viajes(raiz)

    def _leer_paradas(self, raiz):
        for sp in _hijos(raiz, "StopPoint"):
            sid = sp.get("id") or ""
            la, lo = _num(sp, "Latitude"), _num(sp, "Longitude")
            nom = ""
            for h in sp.iter():
                if _tag(h) == "CommonName" and (h.text or "").strip():
                    nom = h.text.strip()
                    break
            if la is not None and lo is not None:
                self.paradas[sid] = (la, lo, nom)

    def _leer_lineas(self, raiz):
        for ln in _hijos(raiz, "Line"):
            lid = ln.get("id") or ""
            nom = ""
            for h in ln.iter():
                if _tag(h) == "LineName" and (h.text or "").strip():
                    nom = h.text.strip()
                    break
            if lid:
                self.lineas[lid] = nom or lid

    def _leer_viajes(self, raiz):
        # RouteLink -> geometria (Track/Mapping/Location con lat/lon)
        tramos = {}
        for rl in _hijos(raiz, "RouteLink"):
            rid = rl.get("id") or ""
            pts = []
            for loc in rl.iter():
                if _tag(loc) == "Location":
                    la, lo = _num(loc, "Latitude"), _num(loc, "Longitude")
                    if la is not None and lo is not None:
                        pts.append((la, lo))
            if pts:
                tramos[rid] = pts
        # JourneyPattern -> lista ordenada de RouteLink
        patrones = {}
        for jp in _hijos(raiz, "JourneyPattern"):
            jid = jp.get("id") or ""
            refs = [h.text.strip() for h in jp.iter()
                    if _tag(h) == "RouteLinkRef" and (h.text or "").strip()]
            linea = ""
            for h in jp.iter():
                if _tag(h) == "LineRef" and (h.text or "").strip():
                    linea = h.text.strip()
                    break
            if refs:
                patrones[jid] = (linea, refs)
        # VehicleJourney -> JourneyPatternRef + paradas (StopPointRef ordenadas)
        for vj in _hijos(raiz, "VehicleJourney"):
            jref = ""
            for h in vj.iter():
                if _tag(h) == "JourneyPatternRef" and (h.text or "").strip():
                    jref = h.text.strip()
                    break
            stops = []
            for h in vj.iter():
                if _tag(h) == "StopPointRef" and (h.text or "").strip():
                    stops.append(h.text.strip())
            linea, refs = patrones.get(jref, ("", []))
            pts = []
            for r in refs:
                pts.extend(tramos.get(r, []))
            if stops and len(pts) >= 2:
                self.viajes.append({"linea": self.lineas.get(linea, linea or "bus"),
                                    "paradas": stops, "puntos": pts})

    def _parada_cerca(self, lat, lon, radio_km=6.0):
        mejor, dist = None, radio_km
        for sid, (la, lo, nom) in self.paradas.items():
            d = _dist_km(lat, lon, la, lo)
            if d < dist:
                mejor, dist = (sid, nom, d), d
        return mejor

    def trazar(self, lat1, lon1, lat2, lon2, radio_km=6.0):
        a = self._parada_cerca(lat1, lon1, radio_km)
        b = self._parada_cerca(lat2, lon2, radio_km)
        if not a or not b or a[0] == b[0]:
            return [], ""
        for v in self.viajes:
            if a[0] in v["paradas"] and b[0] in v["paradas"] and \
                    v["paradas"].index(a[0]) < v["paradas"].index(b[0]):
                print("  [txc] %r: %s -> %s (%d puntos de trazado)"
                      % (v["linea"][:40], a[1][:24], b[1][:24], len(v["puntos"])),
                      flush=True)
                return v["puntos"], v["linea"]
        return [], ""


_CACHE = {}


def cargar(ruta=None):
    """Carga (y cachea) el dataset TXC. None si no hay nada configurado."""
    ruta = ruta or os.environ.get("TXC_FEED") or ""
    if not ruta:
        return None
    if ruta in _CACHE:
        return _CACHE[ruta]
    try:
        t = Txc(ruta)
        print("  [txc] dataset cargado: %d paradas, %d viajes con trazado"
              % (len(t.paradas), len(t.viajes)), flush=True)
    except Exception as exc:  # noqa: BLE001
        print("  [txc] no pude cargar %r: %r" % (ruta, exc), flush=True)
        t = None
    _CACHE[ruta] = t
    return t
