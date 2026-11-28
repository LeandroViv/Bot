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
    # Si el lugar YA trae la ciudad, no se le agrega la pista (sino queda
    # "aeropuerto madrid, Cordoba, Argentina" -> 0 resultados).
    _lp = (lugar or "").lower()
    _ya_tiene = any(c.split(",")[0].strip().lower() in _lp
                    for c in CIUDADES.values()) if pista else False
    consulta = lugar if (not pista or _ya_tiene) else f"{lugar}, {pista}"
    url = NOMINATIM + "?" + urllib.parse.urlencode(
        {"q": consulta, "format": "json", "limit": 1, "addressdetails": 0})
    try:
        _esperar()
        res = _get(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] geocoding fallo: {exc!r}")
        return None
    if not res:
        # REINTENTOS: los nombres largos con abreviaturas ("Ing. A. Taravella")
        # dan 0 resultados. Se prueban variantes mas cortas antes de rendirse.
        variantes = []
        if pista:
            variantes.append(lugar)          # sin la pista
        # sin articulos ni abreviaturas
        limpio = " ".join(w for w in lugar.split()
                          if w.lower() not in ("de", "la", "el", "los", "las", "ing.", "ing"))
        if limpio != lugar:
            variantes.append(limpio)
        # las 3 primeras palabras (suele alcanzar)
        pal = limpio.split()
        if len(pal) > 3:
            variantes.append(" ".join(pal[:3]))
        for v in variantes:
            if v and v.lower() != lugar.lower():
                r2 = geocodificar(v, "")
                if r2:
                    _cache_guardar(clave, r2)
                    return r2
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
    # OJO: el OSRM publico SOLO tiene "driving". Pedir "foot" devuelve el mismo
    # resultado que el auto (medido: 15.3 km / 21 min "a pie", imposible). Si no
    # hay perfil real, se DEVUELVE None en vez de mentir con un tiempo falso.
    perfil = {"driving": "driving", "auto": "driving", "taxi": "driving",
              "colectivo": "driving"}.get(medio)
    if perfil is None:
        return None
    # BATCH/CACHE: la misma ruta no se pide dos veces (OSRM publico tiene tope
    # de uso: 1 req/s y cortes por abuso). La clave incluye las coordenadas
    # redondeadas a 4 decimales (~11 m), suficiente para una ruta.
    _ck = "ruta:%s:%.4f,%.4f->%.4f,%.4f" % (
        perfil, origen["lat"], origen["lon"], destino["lat"], destino["lon"])
    _cache = _cache_leer(_ck)
    if _cache:
        return _cache
    # RESILIENCIA: si el OSRM publico topa (429) o se cae, se reintenta y se
    # prueba un espejo. Antes un tope dejaba la ruta sin calcular y Vera
    # contestaba sin numeros (o inventaba).
    _srv = (f"{OSRM}/{perfil}/{origen['lon']},{origen['lat']};"
            f"{destino['lon']},{destino['lat']}?overview=false")
    _espejo = ("https://routing.openstreetmap.de/routed-car/route/v1/driving/"
               f"{origen['lon']},{origen['lat']};"
               f"{destino['lon']},{destino['lat']}?overview=false")
    d = None
    for _u in (_srv, _espejo):
        try:
            import reintentar as _re
            _ok, _r = _re.con_reintentos(_get, _u, intentos=3)
            if _ok and isinstance(_r, dict):
                d = _r
                break
        except Exception as exc:  # noqa: BLE001
            print(f"  [mapas] ruta fallo: {exc!r}")
    if d is None:
        return None
    if d.get("code") != "Ok" or not d.get("routes"):
        return None
    r = d["routes"][0]
    km = r["distance"] / 1000.0
    minutos = r["duration"] / 60.0
    _res = {"km": round(km, 1), "min": int(round(minutos)),
            "resumen": f"{km:.1f} km, ~{int(round(minutos))} min"}
    _cache_guardar(_ck, _res)
    return _res


# Lugares que el usuario nombra seguido -> no hace falta geocodificar cada vez.
# OJO: los nombres LARGOS con abreviaturas ("Ing. A. Taravella") dan 0
# resultados en Nominatim (medido). Las consultas cortas si andan.
# SOLO el nombre base, SIN ciudad: la ciudad la pone `resolver_lugar` segun lo
# que diga el texto. Antes decia "aeropuerto internacional cordoba" fijo, y un
# pedido sobre Madrid devolvia el aeropuerto de Cordoba (bug real).
# AEROPUERTOS CONOCIDOS -> (consulta, ciudad real). Sin la ciudad real, el
# buscador devuelve homonimos de OTRO pais: "ezeiza" con la pista de Cordoba
# devolvio un aeropuerto de Andalucia (bug real).
AEROPUERTOS = {
    "barajas": ("aeropuerto barajas", "Madrid, España"),
    "ezeiza": ("aeropuerto ezeiza", "Buenos Aires, Argentina"),
    "aeroparque": ("aeroparque jorge newbery", "Buenos Aires, Argentina"),
    "el prat": ("aeropuerto el prat", "Barcelona, España"),
    "congonhas": ("aeropuerto congonhas", "Sao Paulo, Brasil"),
    "guarulhos": ("aeropuerto guarulhos", "Sao Paulo, Brasil"),
    "jorge chavez": ("aeropuerto jorge chavez", "Lima, Perú"),
    "arturo merino": ("aeropuerto arturo merino benitez", "Santiago, Chile"),
    "carrasco": ("aeropuerto carrasco", "Montevideo, Uruguay"),
    "benito juarez": ("aeropuerto benito juarez", "Ciudad de México, México"),
    "el dorado": ("aeropuerto el dorado", "Bogotá, Colombia"),
    "charles de gaulle": ("aeropuerto charles de gaulle", "Paris, Francia"),
    "orly": ("aeropuerto orly", "Paris, Francia"),
    "heathrow": ("aeropuerto heathrow", "London, Reino Unido"),
    "gatwick": ("aeropuerto gatwick", "London, Reino Unido"),
    "fiumicino": ("aeropuerto fiumicino", "Roma, Italia"),
    "malpensa": ("aeropuerto malpensa", "Milan, Italia"),
    "schiphol": ("aeropuerto schiphol", "Amsterdam, Países Bajos"),
    "frankfurt": ("aeropuerto frankfurt", "Frankfurt, Alemania"),
    "barajas madrid": ("aeropuerto barajas", "Madrid, España"),
    "ezeiza buenos aires": ("aeropuerto ezeiza", "Buenos Aires, Argentina"),
}

CONOCIDOS = {
    "aeropuerto": "aeropuerto internacional",
    "barajas": "aeropuerto barajas",
    "aeropuerto de barajas": "aeropuerto barajas",
    "ezeiza": "aeropuerto ezeiza",
    "aeroparque": "aeroparque jorge newbery",
    "aeropuerto taravella": "aeropuerto taravella",
    "terminal": "terminal de omnibus",
    "terminal de omnibus": "terminal de omnibus",
    "centro": "centro",
}


# Ciudades que el usuario puede nombrar. Si aparece una, ESA manda: antes se
# usaba siempre "Cordoba, Argentina" como pista y un pedido sobre Madrid
# devolvia el aeropuerto de Cordoba (bug real: Vera contesto Cordoba cuando el
# usuario hablaba de Madrid).
CIUDADES = {
    "madrid": "Madrid, España",
    "barajas": "Madrid, España",
    "barcelona": "Barcelona, España",
    "buenos aires": "Buenos Aires, Argentina",
    "caba": "Ciudad Autónoma de Buenos Aires, Argentina",
    "cordoba": "Cordoba, Argentina",
    "córdoba": "Cordoba, Argentina",
    "rosario": "Rosario, Santa Fe, Argentina",
    "mendoza": "Mendoza, Argentina",
    "santiago": "Santiago, Chile",
    "montevideo": "Montevideo, Uruguay",
    "lima": "Lima, Perú",
    "bogota": "Bogotá, Colombia",
    "bogotá": "Bogotá, Colombia",
    "mexico": "Ciudad de México, México",
    "méxico": "Ciudad de México, México",
    "paris": "Paris, Francia",
    "parís": "Paris, Francia",
    "roma": "Roma, Italia",
    "londres": "London, Reino Unido",
    "nueva york": "New York, USA",
    "miami": "Miami, USA",
}


def ciudad_del_texto(texto, defecto="Cordoba, Argentina"):
    """La ciudad que nombra el texto (o la de defecto)."""
    t = " " + (texto or "").lower() + " "
    # AEROPUERTO conocido -> su ciudad real (si no, "ezeiza" caia en Cordoba).
    for _k, (_q, _ciudad_real) in AEROPUERTOS.items():
        if " " + _k in t or _k + " " in t:
            return _ciudad_real
    for clave, ciudad in CIUDADES.items():
        if " " + clave in t or clave + " " in t:
            return ciudad
    return defecto


def resolver_lugar(texto, contexto_ciudad=None):
    """Resuelve un lugar nombrado en lenguaje natural."""
    t = (texto or "").strip().lower()
    # AEROPUERTO CONOCIDO: manda su ciudad REAL (no la pista del contexto).
    for _k, (_q, _ciudad_real) in AEROPUERTOS.items():
        if _k in t:
            _r = geocodificar(_q, _ciudad_real)
            if _r:
                return _r
    # Si el texto nombra una ciudad, esa gana sobre la pista.
    ciudad = ciudad_del_texto(texto, contexto_ciudad or "Cordoba, Argentina")
    # "centro" a secas es AMBIGUO: Nominatim devolvio "Centro" de San Nicolas
    # de los Arroyos para Buenos Aires (258 km de ruta, absurdo). Cuando el
    # lugar es el centro, se usa LA CIUDAD como destino.
    if t.strip() in ("centro", "el centro", "microcentro"):
        return geocodificar(ciudad, "") or geocodificar(texto, ciudad)
    for k, v in CONOCIDOS.items():
        if k in t:
            # Los lugares GENERICOS (terminal, aeropuerto) necesitan la ciudad
            # en la consulta: sin eso Nominatim devuelve el homonimo de un
            # pueblo (medido: "terminal de omnibus" -> Tio Pujio, 135 km).
            r = geocodificar(f"{v} {ciudad.split(',')[0]}", "")
            if r:
                return r
            return geocodificar(v, ciudad)
    return geocodificar(texto, ciudad)


def _olvidar_cache_geo():
    """INVALIDA la cache de geocoding SIN borrar el archivo.

    ANTES hacia `os.remove(CACHE)` -> borraba TODO (rutas ya calculadas, todas
    las direcciones, los puntos de ruta). Leandro: "la boludez tuya de borrar
    evitala". Ahora:
      1. Se vacia la copia en memoria (para que esta corrida no use lo viejo).
      2. El archivo se RENOMBRA a `.viejo` en vez de borrarse: si algo hacia
         falta, esta ahi.
      3. Los datos NUEVOS se vuelven a escribir normalmente.
    """
    global _mem
    _mem = {}
    try:
        if os.path.exists(CACHE):
            _respaldo = CACHE + ".viejo"
            try:
                if os.path.exists(_respaldo):
                    os.remove(_respaldo)   # solo el respaldo anterior
            except OSError:
                pass
            os.rename(CACHE, _respaldo)
            print("  [mapas] cache invalidada (respaldo en %s)" % _respaldo)
    except OSError as exc:
        print("  [mapas] no pude invalidar la cache: %r" % (exc,))


def _verificar_datos(origen, destino, r):
    """VERIFICA con codigo los numeros de la ruta (idea de jcode: no confiar en
    el dato, CORRERLO). Devuelve (ok, motivo).

    Controles concretos (todos medibles):
      - el destino no puede ser el MISMO lugar que el origen (daba 0.0 km)
      - la distancia tiene que ser > 0 y < 500 km (una ciudad)
      - la velocidad implicita (km/h) tiene que ser plausible en auto: 5..130
    """
    try:
        if not (origen and destino and r):
            return False, "faltan datos"
        # mismo lugar -> la API devolvio una ruta nula
        if (abs(origen["lat"] - destino["lat"]) < 1e-5
                and abs(origen["lon"] - destino["lon"]) < 1e-5):
            return False, "origen y destino son el mismo lugar"
        km, mn = float(r.get("km") or 0), float(r.get("min") or 0)
        if km <= 0:
            return False, "distancia 0"
        if km > 500:
            return False, f"distancia fuera de rango ({km} km)"
        if mn <= 0:
            return False, "tiempo 0"
        vel = km / (mn / 60.0)
        if vel < 5 or vel > 130:
            return False, f"velocidad implicita rara ({vel:.0f} km/h)"
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, f"no se pudo verificar: {exc!r}"


def puntos_ruta(origen, destino, perfil="driving"):
    """La ruta como LISTA de [lat,lon] para dibujarla en un mapa (Leaflet).

    Usa OSRM con overview=full + geometria GeoJSON. Devuelve [] si falla.
    """
    if not origen or not destino:
        return []
    _ck = "pts:%.4f,%.4f->%.4f,%.4f" % (origen["lat"], origen["lon"],
                                        destino["lat"], destino["lon"])
    _c = _cache_leer(_ck)
    if _c:
        return _c
    url = (f"{OSRM}/{perfil}/{origen['lon']},{origen['lat']};"
           f"{destino['lon']},{destino['lat']}?overview=full&geometries=geojson")
    try:
        d = _get(url)
        pts = d["routes"][0]["geometry"]["coordinates"]
        # GeoJSON viene [lon,lat] -> Leaflet quiere [lat,lon]
        salida = [[round(p[1], 6), round(p[0], 6)] for p in pts]
        # se simplifica: con ~200 puntos alcanza para dibujar
        if len(salida) > 200:
            paso = max(1, len(salida) // 200)
            salida = salida[::paso]
        _cache_guardar(_ck, salida)
        return salida
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] puntos_ruta fallo: {exc!r}")
        return []


# ─────────────── HERRAMIENTAS DE DIRECCION ───────────────
# Pedido de Leandro: "agregale todas las herramientas de direccion".
# Nominatim resuelve direcciones exactas ("Calle Alcalá 100, Madrid" OK), asi
# que lo que faltaba era la CAPA que las usa bien.

NOMINATIM_REVERSE = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_SEARCH = "https://nominatim.openstreetmap.org/search"


def direccion(texto, ciudad=None):
    """Geocodifica una DIRECCION EXACTA ("Calle Alcalá 100, Madrid").

    Devuelve {"lat","lon","nombre","tipo"} o None. Es distinto de
    `resolver_lugar` (que resuelve lugares genericos): aca NO se agrega ciudad
    si el texto ya la trae, y se pide `addressdetails` para saber si es calle,
    numero, barrio o ciudad.
    """
    t = (texto or "").strip()
    if len(t) < 4:
        return None
    _ck = "dir:" + t.lower()
    _c = _cache_leer(_ck)
    if _c:
        return _c
    _ciudad = ciudad or ciudad_del_texto(t, "")
    _q = t
    if _ciudad:
        _primera = _ciudad.split(",")[0].strip().lower()
        if _primera and _primera not in t.lower():
            _q = f"{t}, {_ciudad}"
    url = NOMINATIM_SEARCH + "?" + urllib.parse.urlencode(
        {"q": _q, "format": "json", "limit": 1, "addressdetails": 1})
    try:
        _esperar()
        res = _get(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] direccion fallo: {exc!r}")
        return None
    if not res:
        return None
    r = res[0]
    out = {"lat": float(r["lat"]), "lon": float(r["lon"]),
           "nombre": r.get("display_name", t)[:180],
           "tipo": r.get("type") or "",
           "clase": r.get("class") or ""}
    _cache_guardar(_ck, out)
    return out


def que_hay_en(lat, lon):
    """INVERSA: coordenadas -> direccion legible. Devuelve str o ''."""
    if lat is None or lon is None:
        return ""
    _ck = "rev:%.5f,%.5f" % (float(lat), float(lon))
    _c = _cache_leer(_ck)
    if _c:
        return _c
    url = NOMINATIM_REVERSE + "?" + urllib.parse.urlencode(
        {"lat": lat, "lon": lon, "format": "json", "zoom": 18})
    try:
        _esperar()
        d = _get(url)
        nom = str(d.get("display_name") or "")
        if nom:
            _cache_guardar(_ck, nom)
        return nom
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] inversa fallo: {exc!r}")
        return ""


def buscar_direcciones(consulta, ciudad=None, n=5):
    """VARIAS coincidencias para una direccion (para desambiguar).

    Devuelve lista de {"lat","lon","nombre","tipo"}. Util cuando "Calle Alcalá"
    existe en varias ciudades: se muestran las opciones en vez de elegir mal.
    """
    t = (consulta or "").strip()
    if len(t) < 4:
        return []
    _ciudad = ciudad or ciudad_del_texto(t, "")
    _q = t
    if _ciudad:
        _primera = _ciudad.split(",")[0].strip().lower()
        if _primera and _primera not in t.lower():
            _q = f"{t}, {_ciudad}"
    url = NOMINATIM_SEARCH + "?" + urllib.parse.urlencode(
        {"q": _q, "format": "json", "limit": n, "addressdetails": 1})
    try:
        _esperar()
        res = _get(url)
    except Exception:  # noqa: BLE001
        return []
    salida = []
    for r in res or []:
        salida.append({"lat": float(r["lat"]), "lon": float(r["lon"]),
                       "nombre": str(r.get("display_name") or "")[:180],
                       "tipo": r.get("type") or ""})
    return salida


def ruta_entre_direcciones(origen_txt, destino_txt, ciudad=None):
    """RUTA entre dos DIRECCIONES (no entre lugares genericos).

    Es la herramienta que faltaba: el agente elige un hotel, tiene la
    direccion, y esto calcula la ruta DE VERDAD hasta esa direccion.
    Devuelve {"km","min","origen","destino"} o None.
    """
    o = direccion(origen_txt, ciudad)
    d = direccion(destino_txt, ciudad)
    if not o or not d:
        return None
    r = ruta(o, d, "driving")
    if not r:
        return None
    ok, motivo = _verificar_datos(o, d, r)
    if not ok:
        print(f"  [mapas] ruta entre direcciones descartada: {motivo}")
        return None
    return {"km": r["km"], "min": r["min"],
            "origen": o["nombre"][:120], "destino": d["nombre"][:120]}


def parece_consulta_direccion(texto):
    """True si el pedido menciona una DIRECCION (calle + numero, av/avda...)."""
    import re as _re
    t = (texto or "").lower()
    if _re.search(r"\b(calle|av\.?|avenida|pasaje|boulevard|bulevar|"
                  r"paseo|ruta|km|numero|nro|n°)\b", t):
        return True
    # "algo 123" (numero de puerta)
    return bool(_re.search(r"\b[a-záéíóúñ]{4,}\s+\d{1,4}\b", t))


def parece_consulta_hotel(texto):
    """True si pide hotel/alojamiento (para buscar en la web y medir la ruta)."""
    t = (texto or "").lower()
    return any(k in t for k in ("hotel", "hostel", "alojamiento", "alojarme",
                                "donde dormir", "donde quedarme", "hospedaje",
                                "airbnb", "posada", "hostal"))


def parece_consulta_precio(texto):
    """True si pide precios/tarifas/cuanto sale."""
    t = (texto or "").lower()
    return any(k in t for k in ("precio", "cuanto sale", "cuánto sale", "tarifa",
                                "cuanto cuesta", "cuánto cuesta", "barato",
                                "economico", "económico", "presupuesto"))


def ruta_desde_aeropuerto(texto, ciudad=None):
    """Del aeropuerto de `ciudad` al punto que se mencione (o al centro).

    Devuelve el bloque de datos o "" si no aplica.
    """
    ciudad = ciudad or ciudad_del_texto(texto)
    aer = geocodificar(f"aeropuerto {ciudad.split(',')[0]}", "")
    if not aer:
        return ""
    # destino: lo que sigue a "hasta/al/a" que NO sea el aeropuerto
    t = " " + (texto or "").lower() + " "
    destino = None
    for m in (" hasta el ", " hasta la ", " hasta ", " al ", " a la ",
              " hacia el ", " hacia la ", " hacia "):
        if m in t:
            resto = t.split(m, 1)[1]
            for corte in (",", " y ", " que ", " para ", "?"):
                resto = resto.split(corte)[0]
            resto = resto.strip(" .?!")
            if len(resto) < 3 or "aeropuerto" in resto:
                continue
            destino = resolver_lugar(resto, ciudad)
            if destino:
                break
    if not destino:
        destino = geocodificar(ciudad, "")
    if not destino:
        return ""
    r = ruta(aer, destino, "driving")
    ok, motivo = _verificar_datos(aer, destino, r)
    if r and not ok:
        print(f"  [mapas] ruta descartada: {motivo}")
        r = None
    partes = [f"AEROPUERTO: {aer['nombre'][:90]}",
              f"DESTINO: {destino['nombre'][:90]}"]
    if r:
        partes.append(f"EN AUTO/TAXI: {r['resumen']} (verificado)")
    return "\n".join(partes)


def parece_consulta_quehacer(texto):
    """True si pregunta QUE HACER / QUE VISITAR en un lugar.

    NO hay lista de ciudades ni de atracciones hardcodeada: la respuesta sale de
    la web. Funciona para cualquier lugar que el usuario nombre.
    """
    t = (texto or "").lower()
    claves = ("que puedo visitar", "que visitar", "que ver", "que hacer",
              "que me conviene hacer", "lugares para", "lugares para ir",
              "no me puedo perder", "imperdible", "atractivo", "excursion",
              "paseo", "que hay para hacer", "que me recomendas hacer",
              "donde salir", "donde comer", "vida nocturna", "museos",
              "que conocer", "vale la pena conocer")
    return any(k in t for k in claves)


def recordar_destino(texto, nombre="", lat=None, lon=None, ciudad=""):
    """Guarda el ultimo destino concreto resuelto (hotel, direccion, etc.).

    Sirve para los pedidos DEICTICOS: "abrime el mapa hasta ese hotel" no
    nombra el lugar, pero se refiere al que se acaba de elegir.
    """
    # GENERICOS: "hotel" a secas geocodifica a un hotel cualquiera (medido:
    # "Hotel, 11, Calle de Valencia"), asi que nunca se guarda ni se usa.
    _genericos = {"hotel", "hostel", "hostal", "alojamiento", "lugar",
                  "destino", "centro", "el centro", "ahi", "alli", "aca"}
    if not texto or texto.strip().lower() in _genericos:
        return
    try:
        _f = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "memoria", "ultimo_destino.json")
        os.makedirs(os.path.dirname(_f), exist_ok=True)
        with open(_f, "w", encoding="utf-8") as fh:
            json.dump({"texto": texto, "nombre": nombre or texto,
                       "lat": lat, "lon": lon, "ciudad": ciudad,
                       "t": time.time()}, fh, ensure_ascii=False)
    except OSError:
        pass


def ultimo_destino_datos(max_horas=48):
    """El ultimo destino recordado CON sus coordenadas. {} si no hay."""
    try:
        _f = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "memoria", "ultimo_destino.json")
        with open(_f, encoding="utf-8") as fh:
            d = json.load(fh)
        if time.time() - float(d.get("t") or 0) > max_horas * 3600:
            return {}
        return d if (d.get("texto") or "").strip() else {}
    except (OSError, ValueError):
        return {}


def ultimo_destino(max_horas=48):
    """El ultimo destino recordado (solo el texto). "" si no hay."""
    return (ultimo_destino_datos(max_horas).get("texto") or "").strip()


# Referencias genericas: no son un lugar, apuntan al que se eligio antes.
_GENERICOS_LUGAR = {"hotel", "hostel", "hostal", "alojamiento", "lugar",
                    "destino", "ahi", "alli", "aca", "ese hotel", "este hotel"}


def _dist_km(a, b):
    """Distancia en km entre dos puntos {"lat","lon"} (haversine)."""
    import math
    try:
        la1, lo1, la2, lo2 = (float(a["lat"]), float(a["lon"]),
                              float(b["lat"]), float(b["lon"]))
    except (KeyError, TypeError, ValueError):
        return 9e9
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def geocodificar_en(lugar, ciudad, radio_km=35):
    """Geocodifica `lugar` asegurando que caiga cerca de `ciudad`.

    Nominatim devuelve "Ibis Budget Alcala de Henares" para "ibis budget calle
    alcala" (Alcala de Henares, a 30 km de Madrid): el nombre de la cadena ya
    contiene "Alcala" y gana por texto. Se prueba el nombre solo y con la
    ciudad, y se acepta el primero que caiga dentro del radio.
    """
    lugar = (lugar or "").strip()
    if not lugar:
        return None
    _corto = (ciudad or "").split(",")[0].strip()
    if not _corto:
        return geocodificar(lugar, "")
    clave = "geoen:%s|%s|%d" % (lugar.lower(), _corto.lower(), radio_km)
    _c = _cache_leer(clave)
    if _c:
        return _c
    centro = geocodificar(ciudad, "")
    if not centro:
        return geocodificar(lugar, "")
    mejor, mejor_d = None, 9e9
    _pal = lugar.split()
    # La cadena va primero ("ibis budget ..."): insertar la ciudad justo
    # despues del nombre de la cadena es lo que desambigua el "Alcala" del
    # hotel de Madrid de la ciudad de Alcala de Henares (medido: 32 km vs 7 km).
    _insertado = (" ".join(_pal[:2] + [_corto] + _pal[2:])
                  if len(_pal) > 2 else "")
    # Se prueban TODAS las variantes y gana la mas cercana: cortar en la
    # primera que entre en el radio dejaba pasar Alcala de Henares (32 km).
    for cand in (lugar, _insertado, f"{lugar} {_corto}", f"hotel {lugar} {_corto}"):
        if not cand:
            continue
        g = geocodificar(cand, "")
        if not g:
            continue
        d = _dist_km(centro, g)
        if d < mejor_d:
            mejor, mejor_d = g, d
    if mejor and mejor_d <= radio_km:
        _cache_guardar(clave, mejor)
        return mejor
    return mejor or geocodificar(lugar, "")


def destino_especifico(texto, ciudad=None):
    """El lugar concreto al que se va ("al hotel X", "hasta la calle Y").

    Devuelve (texto_del_lugar, nombre_resuelto) o None. Se descartan el
    aeropuerto y la ciudad sola: si el pedido dice "del aeropuerto al ibis
    budget calle alcala", el destino es el hotel, NO Madrid.
    """
    t = " " + (texto or "").lower() + " "
    c = ciudad or ciudad_del_texto(texto, "")
    _ciudad_corta = (c or "").split(",")[0].strip().lower()
    for m in (" hasta el ", " hasta la ", " hasta ", " hacia el ", " hacia la ",
              " hacia ", " al ", " a la "):
        if m not in t:
            continue
        resto = t.split(m, 1)[1]
        for corte in (",", " y ", " que ", " para ", "?", " en dos",
                      " este ", " esta "):
            resto = resto.split(corte)[0]
        resto = resto.strip(" .?!")
        if len(resto) < 3 or "aeropuerto" in resto or "barajas" in resto:
            continue
        # GENERICOS ("hasta el hotel"): no son un lugar, son una referencia al
        # que se eligio antes. Geocodificarlos da un hotel cualquiera.
        _sin_art = re.sub(r"^(el|la|los|las|un|una|ese|este|esa|esta)\s+",
                          "", resto).strip()
        if resto in _GENERICOS_LUGAR or _sin_art in _GENERICOS_LUGAR:
            continue
        # "centro (de la ciudad)" es la ciudad: lo resuelve el camino de antes.
        if resto in ("centro", "el centro", "microcentro") or resto.startswith(
                ("centro de", "el centro de")):
            continue
        if _ciudad_corta and resto.strip() == _ciudad_corta:
            continue
        geo = geocodificar_en(resto, c or "")
        if geo:
            return resto, geo.get("nombre", resto)
    return None


def lugar_del_texto(texto, ciudad=None):
    """Saca el LUGAR que el usuario nombro (ciudad o punto de interes).

    No usa listas fijas: primero mira si nombro una ciudad conocida; si no,
    toma lo que sigue a "en/para/de" y lo resuelve contra el geocodificador.
    """
    t = " " + (texto or "").lower() + " "
    c = ciudad or ciudad_del_texto(texto, "")
    # DESTINO CONCRETO primero: nombrar la ciudad NO alcanza. Antes, "del
    # aeropuerto al ibis budget calle alcala" devolvia "Madrid" y el mapa
    # dibujaba aeropuerto->centro (22.2 km) en vez de aeropuerto->hotel (8.8 km).
    esp = destino_especifico(texto, c)
    if esp:
        return esp
    if c:
        return c.split(",")[0], c
    for m in (" en ", " para ", " de ", " a "):
        if m in t:
            resto = t.split(m, 1)[1]
            for corte in (",", " y ", " que ", " para ", "?", " en dos",
                          " este ", " esta "):
                resto = resto.split(corte)[0]
            resto = resto.strip(" .?!")
            if 3 <= len(resto) <= 40:
                geo = geocodificar(resto, "")
                if geo:
                    return resto, geo.get("nombre", resto)
    return "", ""


def que_hacer(texto):
    """Cosas para hacer en el lugar que el usuario nombre (WEB, no hardcode).

    Devuelve el bloque de datos o "" si no aplica / no hay resultados.
    """
    if not parece_consulta_quehacer(texto):
        return ""
    nombre, completo = lugar_del_texto(texto)
    if not nombre:
        return ""
    try:
        import cerebro as _cer
        # Se le pasa el LUGAR REAL (el que resolvio el geocodificador si lo
        # hubo) y el pedido concreto. Sin listas fijas de atracciones.
        _q = f"que hacer y que visitar en {nombre} {texto.strip()[:80]}"
        _w = _cer.buscar_web(_q)
        if not _w:
            return ""
        return ("\n\nCOSAS PARA HACER EN " + nombre.upper() +
                " (datos de la web, de hoy; usalos y nombra los lugares):\n"
                + _w[:1000])
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] quehacer fallo: {exc!r}")
        return ""


def parece_consulta_mapa(texto):
    """True si el pedido es de ubicacion/distancias/traslados."""
    t = (texto or "").lower()
    # AEROPUERTO nombrado (aunque no diga "como llego"): el usuario quiere la
    # ruta. Bug real: "aeropuerto de ezeiza" daba False -> /mapa vacio -> la
    # webapp mostraba "sin datos".
    for _k in AEROPUERTOS:
        if _k in t:
            return True
    if "aeropuerto" in t:
        return True

    claves = ("como llego", "como voy", "cuanto tardo", "cuanto se tarda",
              "distancia", "estoy en", "estoy por", "desde el aeropuerto", "hasta ",
              "que me tomo", "que tomo para ir", "que me conviene tomar",
              "como me muevo", "cuanto sale el viaje", "a donde voy", "me llevas",
              "cuanto hay de", "km hay", "para ir de", "para ir a", "voy a la",
              "voy al", "ir al", "ir a la", "cuanto tarda", "cuanto se tarda en",
              "en taxi", "en colectivo", "en remis",
              "ir del", "ir de", "ir al", "viajo", "me voy de")
    return any(c in t for c in claves)


def tramo(texto, ciudad=None):
    """ORIGEN y DESTINO reales del pedido, con la ruta medida.

    Es la UNICA fuente de verdad: la usan `pistas()` (lo que dice Vera) y el
    endpoint /geo (lo que dibuja el mapa). Antes cada uno resolvia los lugares
    a su manera y daban numeros distintos para el mismo viaje.
    Devuelve {"origen","destino","km","min"} con las claves que existan.
    """
    t = " " + (texto or "").lower().strip() + " "
    _ciudad = ciudad or ciudad_del_texto(texto)

    def _limpia(x):
        for corte in (",", " y ", " que ", " para ", "?", "!", "."):
            x = x.split(corte)[0]
        return x.strip(" .?!")

    # LUGARES CONOCIDOS primero: se buscan como TOKENS en el texto (no como
    # "lo que sigue a una marca"), porque el lugar puede estar al principio o
    # al final ("del centro al aeropuerto" / "al aeropuerto desde el centro").
    hallados = []
    for clave in CONOCIDOS:
        idx = t.find(" " + clave)
        if idx >= 0:
            hallados.append((idx, -len(clave), clave))
    hallados.sort()
    # misma posicion -> queda solo la clave MAS LARGA ("terminal de omnibus"
    # gana sobre "terminal"). Sin esto, la ruta daba 0.0 km.
    _vistos = set()
    _limpio = []
    for _pos, _neg, _cl in hallados:
        if _pos in _vistos:
            continue
        _vistos.add(_pos)
        _limpio.append((_pos, _cl))
    hallados = _limpio

    _dest_marcas = (" al ", " a la ", " hasta ", " hacia ", " para ir a ",
                    " para ir al ", " para ir a la ", " voy a ", " voy al ",
                    " ir a ", " ir al ", " llegar a ", " llegar al ",
                    " tardo a ", " tardo al ")
    _orig_marcas = (" desde ", " del ", " de la ", " estoy en ", " estoy por ",
                    " salgo de ", " salgo del ", " vengo de ", " vengo del ",
                    " ir del ", " ir de ", " viajo desde ", " viajo de ",
                    " me voy de ", " arranco en ")

    def _marca_antes_de(pos):
        previo = t[:pos]
        for m in _dest_marcas:
            if previo.rstrip().endswith(m.strip()):
                return "dest"
        for m in _orig_marcas:
            if previo.rstrip().endswith(m.strip()):
                return "orig"
        return ""

    origen = destino = None
    for pos, clave in hallados:
        rol = _marca_antes_de(pos)
        loc = resolver_lugar(clave, _ciudad)
        if not loc:
            continue
        # MISMO LUGAR DOS VECES: "aeropuerto de barajas" matchea "aeropuerto"
        # y "barajas" -> el segundo quedaba como destino y la ruta daba 0 km.
        if origen and abs(loc["lat"] - origen["lat"]) < 0.005 \
                and abs(loc["lon"] - origen["lon"]) < 0.005:
            continue
        if rol == "dest" and not destino:
            destino = loc
        elif rol == "orig" and not origen:
            origen = loc
        elif not origen:
            origen = loc
        elif not destino:
            destino = loc

    # DESTINO CONCRETO que no esta en CONOCIDOS ("al ibis budget calle alcala"):
    # nombrar la ciudad no alcanza; antes el destino quedaba en "Madrid".
    if not destino:
        _esp = destino_especifico(t, _ciudad)
        if _esp:
            _geo_esp = geocodificar_en(_esp[0], _ciudad or "")
            if _geo_esp:
                destino = _geo_esp
                try:
                    recordar_destino(_esp[0], destino.get("nombre", ""),
                                 destino.get("lat"), destino.get("lon"),
                                 _ciudad or "")
                except Exception:  # noqa: BLE001
                    pass

    # DESTINO POR DEFECTO: SOLO si pidio un RECORRIDO ("como voy del
    # aeropuerto al centro") y no dijo a donde. Si solo nombro el lugar
    # ("abrime el mapa del aeropuerto de ezeiza"), se muestra ESE punto: antes
    # se inventaba el centro de la ciudad y el mapa dibujaba una ruta de 30 km
    # que nadie pidio.
    _pide_ruta = any(k in t for k in (
        " al ", " a la ", " hasta ", " hacia ", "como voy", "como llego",
        "como me muevo", "ir al", "ir a la", "ir del", "ir de", "cuanto tardo",
        "cuanto se tarda", "distancia", "que me tomo"))
    if origen and not destino and _pide_ruta:
        _c = geocodificar(_ciudad, "")
        if _c:
            destino = _c
            print("  [mapas] destino por defecto: %s" % _ciudad)

    # Si no hay lugares conocidos, se intenta con las marcas clasicas.
    if not (origen or destino):
        for m in (" estoy en ", " desde ", " salgo de ", " del "):
            pos = t.find(m)
            if pos >= 0:
                resto = _limpia(t[pos + len(m):])
                if len(resto) >= 3:
                    origen = resolver_lugar(resto, _ciudad)
                    if origen:
                        break

    out = {}
    if origen:
        out["origen"] = origen
    if destino:
        out["destino"] = destino
    if origen and destino:
        r = ruta(origen, destino, "driving")
        # VERIFICACION: si los numeros no cierran, NO se devuelven
        # (preferible decir "no pude calcular" que dar un dato falso).
        _ok, _motivo = _verificar_datos(origen, destino, r)
        if r and not _ok:
            print(f"  [mapas] dato descartado: {_motivo}")
            r = None
        if r:
            out["km"] = r["km"]
            out["min"] = r["min"]
    return out


def pistas(texto):
    """Bloque de contexto con datos REALES de mapas para el pedido.

    Esto es lo que se le inyecta al modelo (voz/agenda/bot) para que asesore
    con numeros en vez de inventar. Devuelve "" si no aplica o no hay datos.
    """
    # "que hacer/visitar" TAMBIEN entra (no solo traslados): antes salia aca y
    # una consulta de "que visitar en Lisboa" no recibia nada.
    if not (parece_consulta_mapa(texto) or parece_consulta_hotel(texto)
            or parece_consulta_precio(texto)
            or parece_consulta_quehacer(texto)):
        return ""
    _ciudad = ciudad_del_texto(texto)

    _tr = tramo(texto, _ciudad)
    origen = _tr.get("origen")
    destino = _tr.get("destino")

    partes = []
    if origen:
        partes.append(f"ORIGEN (real): {origen['nombre']} "
                      f"({origen['lat']:.4f},{origen['lon']:.4f})")
    if destino:
        partes.append(f"DESTINO (real): {destino['nombre']} "
                      f"({destino['lat']:.4f},{destino['lon']:.4f})")
    if _tr.get("km"):
        partes.append(f"EN AUTO/TAXI: {_tr['km']} km, ~{_tr['min']} min "
                      f"(verificado)")
        # A pie se estima a 4.5 km/h SOLO sobre la distancia real de calle
        # (OSRM no calcula peaton). Se dice que es una estimacion.
        min_pie = int(round(_tr["km"] / 4.5 * 60))
        partes.append(f"A PIE (estimado a 4.5 km/h): ~{min_pie} min")

    # ---- QUE HACER / QUE VISITAR: busqueda web REAL, para CUALQUIER lugar
    # (sin listas hardcodeadas). Antes no habia nada y el modelo inventaba o
    # derivaba a Google.
    try:
        _qh = que_hacer(texto)
        if _qh:
            partes.append(_qh)
    except Exception as _eqh:  # noqa: BLE001
        print(f"  [mapas] quehacer: {_eqh!r}")

    # ---- HOTELES Y PRECIOS: busqueda web REAL (antes Vera decia "no busco
    # hoteles ni precios": era mentira, tiene la busqueda web).
    if parece_consulta_hotel(texto) or parece_consulta_precio(texto):
        try:
            import cerebro as _cer
            _q = texto.strip()[:120]
            _ciudad_txt = _ciudad.split(",")[0]
            if _ciudad_txt.lower() not in _q.lower():
                _q = f"{_q} {_ciudad_txt}"
            _w = _cer.buscar_web(_q)
            if _w:
                partes.append("DATOS DE LA WEB (reales, de hoy):\n" + _w[:900])
        except Exception as _exc:  # noqa: BLE001
            print(f"  [mapas] web hotel fallo: {_exc!r}")
        # Si pidio tiempo desde el aeropuerto, se agrega la ruta medida.
        if "aeropuerto" in (texto or "").lower():
            _r2 = ruta_desde_aeropuerto(texto, _ciudad)
            if _r2:
                partes.append(_r2)

    if not partes:
        return ""
    return ("\n\n=== DATOS REALES DE MAPAS (VERIFICADOS con codigo) ===\n"
            "OBLIGATORIO: si contestas algo de tiempos o distancias, USA ESTOS "
            "NUMEROS TAL CUAL. NO los estimes ni los redondees a ojo: ya estan "
            "calculados sobre calles reales (OpenStreetMap + OSRM). Si agregas "
            "otra opcion (bus, metro), aclara que el numero de arriba es el del "
            "auto.\n" + "\n".join(partes) + "\n=== FIN DATOS DE MAPAS ===")
