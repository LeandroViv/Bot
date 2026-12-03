
"""MAPAS: ubicacion, distancias y tiempos de viaje. Gratis, sin API key.

POR QUE NO GOOGLE MAPS: la Directions API y el Geocoding de Google piden
tarjeta y tienen cuota. OpenStreetMap + OSRM dan lo mismo que necesita Vera
("cuanto tardo del aeropuerto a casa") sin credenciales y sin limite practico.

QUE HACE:
  - geocodificar("aeropuerto cordoba")  -> lat/lon + nombre completo
  - ruta(origen, destino, medio)        -> distancia, minutos, instrucciones
  - desde_aqui("a donde voy si estoy en el aeropuerto")  -> resuelve el origen
    desde un lugar conocido ("estoy en el aeropuerto") y calcula al destino.

USO RESPONSABLE (politica de Nominatim): 1 request por segundo y User-Agent
propio. Se respeta con un lock y una espera.
"""
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OSRM = "https://router.project-osrm.org/route/v1"
UA = "vera-asistente-personal/1.0 (uso propio)"
BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memoria")
CACHE = os.path.join(BASE, "mapas.jsonl")

_lock = threading.Lock()
_ultimo = [0.0]
_mem = {}


def _esperar():
    """Nominatim pide max 1 req/s. Se respeta de verdad."""
    with _lock:
        falta = 1.0 - (time.time() - _ultimo[0])
        if falta > 0:
            time.sleep(falta)
        _ultimo[0] = time.time()


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def _cache_leer(clave):
    try:
        if not _mem:
            for l in open(CACHE, encoding="utf-8"):
                if l.strip():
                    d = json.loads(l)
                    _mem[d.get("k")] = d.get("v")
    except (OSError, ValueError):
        pass
    return _mem.get(clave)


def _cache_guardar(clave, valor):
    _mem[clave] = valor
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(CACHE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"k": clave, "v": valor, "t": time.time()},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def geocodificar(lugar, pista=""):
    """Lugar -> {"lat","lon","nombre"} o None. Usa cache (los lugares no cambian)."""
    lugar = (lugar or "").strip()
    if len(lugar) < 3:
        return None
    clave = "geo:" + (lugar + "|" + pista).lower()
    cacheado = _cache_leer(clave)
    if cacheado:
        return cacheado
    consulta = lugar if not pista else f"{lugar}, {pista}"
    url = NOMINATIM + "?" + urllib.parse.urlencode(
        {"q": consulta, "format": "json", "limit": 1, "addressdetails": 0})
    try:
        _esperar()
        res = _get(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] geocoding fallo: {exc!r}")
        return None
    if not res:
        # segundo intento sin la pista (a veces la provincia confunde)
        if pista:
            return geocodificar(lugar, "")
        return None
    r = res[0]
    out = {"lat": float(r["lat"]), "lon": float(r["lon"]),
           "nombre": r.get("display_name", lugar)[:180]}
    _cache_guardar(clave, out)
    return out


def ruta(origen, destino, medio="driving"):
    """Distancia y tiempo entre dos puntos ya geocodificados.

    medio: driving | walking | cycling
    Devuelve {"km","min","resumen"} o None.
    """
    if not origen or not destino:
        return None
    perfil = {"driving": "driving", "walking": "foot",
              "cycling": "bike", "a pie": "foot", "caminando": "foot",
              "auto": "driving", "colectivo": "driving"}.get(medio, "driving")
    url = (f"{OSRM}/{perfil}/{origen['lon']},{origen['lat']};"
           f"{destino['lon']},{destino['lat']}?overview=false")
    try:
        d = _get(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] ruta fallo: {exc!r}")
        return None
    if d.get("code") != "Ok" or not d.get("routes"):
        return None
    r = d["routes"][0]
    km = r["distance"] / 1000.0
    minutos = r["duration"] / 60.0
    return {"km": round(km, 1), "min": int(round(minutos)),
            "resumen": f"{km:.1f} km, ~{int(round(minutos))} min"}


# Lugares que el usuario nombra seguido -> no hace falta geocodificar cada vez.
CONOCIDOS = {
    "aeropuerto": "Aeropuerto Internacional Ing. A. Taravella, Cordoba, Argentina",
    "aeropuerto cordoba": "Aeropuerto Internacional Ing. A. Taravella, Cordoba, Argentina",
    "terminal": "Terminal de Omnibus Cordoba, Argentina",
    "centro": "Centro, Cordoba, Argentina",
}


def resolver_lugar(texto, contexto_ciudad="Cordoba, Argentina"):
    """Resuelve un lugar nombrado en lenguaje natural."""
    t = (texto or "").strip().lower()
    for k, v in CONOCIDOS.items():
        if k in t:
            return geocodificar(v)
    return geocodificar(texto, contexto_ciudad)


def parece_consulta_mapa(texto):
    """True si el pedido es de ubicacion/distancias/traslados."""
    t = (texto or "").lower()
    claves = ("como llego", "como voy", "cuanto tardo", "cuanto se tarda",
              "distancia", "estoy en", "desde el aeropuerto", "hasta ",
              "que me tomo", "que tomo para ir", "como me muevo", "cuanto sale el viaje",
              "a donde voy", "me llevas", "cuanto hay de", "km hay")
    return any(c in t for c in claves)


def pistas(texto):
    """Bloque de contexto con datos REALES de mapas para el pedido.

    Esto es lo que se le inyecta al modelo (voz/agenda/bot) para que asesore
    con numeros en vez de inventar. Devuelve "" si no aplica o no hay datos.
    """
    if not parece_consulta_mapa(texto):
        return ""
    t = (texto or "").lower()
    # 1) "estoy en X" -> el origen es X
    origen = None
    for marca in ("estoy en ", "estoy por ", "salgo de ", "desde "):
        if marca in t:
            resto = t.split(marca, 1)[1]
            for corte in (" y ", ",", " hasta ", " a ", " para "):
                resto = resto.split(corte)[0]
            origen = resolver_lugar(resto.strip())
            if origen:
                break
    # 2) destino: lo que sigue a "hasta/a/para ir a"
    destino = None
    for marca in ("hasta ", "ir a ", "voy a ", "para ir a ", "llegar a "):
        if marca in t:
            resto = t.split(marca, 1)[1].strip(" .?")
            destino = resolver_lugar(resto)
            if destino:
                break
    partes = []
    if origen:
        partes.append(f"ORIGEN (real): {origen['nombre']} "
                      f"({origen['lat']:.4f},{origen['lon']:.4f})")
    if destino:
        partes.append(f"DESTINO (real): {destino['nombre']} "
                      f"({destino['lat']:.4f},{destino['lon']:.4f})")
    if origen and destino:
        for medio, etiqueta in (("driving", "auto/taxi"), ("walking", "a pie")):
            r = ruta(origen, destino, medio)
            if r:
                partes.append(f"EN {etiqueta}: {r['resumen']}")
    if not partes:
        return ""
    return ("\n\nDATOS REALES DE MAPAS (OpenStreetMap; usalos y citalos, no "
            "inventes distancias ni tiempos):\n" + "\n".join(partes))


# --------------------------------------------------------------- navegacion
_MANI = {
    "depart": "Salí", "turn": "Doblá", "continue": "Seguí", "merge": "Incorporate",
    "on ramp": "Tomá la subida", "off ramp": "Tomá la bajada", "fork": "Seguí",
    "roundabout": "Entrá a la rotonda", "rotary": "Entrá a la rotonda",
    "roundabout turn": "En la rotonda", "arrive": "Llegaste",
    "end of road": "Al final de la calle", "new name": "Seguí",
    "use lane": "Ubicate en el carril", "notification": "Ojo",
}
_MODIF = {
    "left": "a la izquierda", "right": "a la derecha", "slight left": "levemente a la izquierda",
    "slight right": "levemente a la derecha", "sharp left": "cerrado a la izquierda",
    "sharp right": "cerrado a la derecha", "straight": "derecho", "uturn": "media vuelta",
}


def _paso_texto(paso):
    m = paso.get("maneuver") or {}
    tipo = _MANI.get(m.get("type") or "", "Seguí")
    mod = _MODIF.get(m.get("modifier") or "", "")
    calle = (paso.get("name") or "").strip()
    if m.get("type") == "arrive":
        return "Llegaste al destino"
    if m.get("type") == "depart":
        return ("Salí" + (" por " + calle if calle else ""))
    texto = tipo + ((" " + mod) if mod else "")
    if calle:
        texto += " por " + calle
    return texto


def ruta_pasos(origen, destino, medio="driving"):
    """Ruta CON los pasos y la geometria (para navegar en el mapa).

    Devuelve {"km","min","pasos":[{texto,m,indice}],"geom":[[lat,lon],...]} o None.
    """
    if not origen or not destino:
        return None
    perfil = {"driving": "driving", "walking": "foot", "cycling": "bike",
              "a pie": "foot", "caminando": "foot", "auto": "driving"}.get(medio, "driving")
    url = (f"{OSRM}/{perfil}/{origen['lon']},{origen['lat']};"
           f"{destino['lon']},{destino['lat']}?overview=full&geometries=geojson"
           f"&steps=true&annotations=false")
    try:
        d = _get(url, timeout=20)
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] ruta_pasos fallo: {exc!r}")
        return None
    if d.get("code") != "Ok" or not d.get("routes"):
        return None
    r = d["routes"][0]
    pasos = []
    for leg in r.get("legs") or []:
        for paso in leg.get("steps") or []:
            _m = paso.get("maneuver") or {}
            _loc = _m.get("location") or [None, None]
            pasos.append({"texto": _paso_texto(paso),
                          "m": int(round(paso.get("distance") or 0)),
                          "tipo": _m.get("type") or "",
                          "mod": _m.get("modifier") or "",
                          "loc": ([_loc[1], _loc[0]] if _loc[0] is not None else None)})
    geom = [[c[1], c[0]] for c in (r.get("geometry") or {}).get("coordinates") or []]
    return {"km": round(r["distance"] / 1000.0, 2),
            "min": int(round(r["duration"] / 60.0)),
            "pasos": pasos, "geom": geom,
            "origen": origen.get("nombre") or origen.get("display_name") or "",
            "destino": destino.get("nombre") or destino.get("display_name") or ""}


def inversa(lat, lon):
    """Coordenada -> direccion (Nominatim /reverse)."""
    url = ("https://nominatim.openstreetmap.org/reverse?format=jsonv2"
           f"&lat={lat}&lon={lon}&accept-language=es")
    try:
        d = _get(url, timeout=15)
        return {"nombre": d.get("display_name") or "",
                "lat": float(d.get("lat") or lat), "lon": float(d.get("lon") or lon)}
    except Exception:  # noqa: BLE001
        return {"nombre": "", "lat": lat, "lon": lon}
