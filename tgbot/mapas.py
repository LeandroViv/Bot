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
# Espejos de Overpass, en orden de confiabilidad MEDIDA (29/11): mail.ru
# responde en <1 s y tiene CABA; api.de da 502; kumi queda colgado.
# SOLO el que funciona (29/11, medido): `overpass-api.de` da **Connection
# refused** y `kumi.systems` hace **timeout SIEMPRE**. Tenerlos en la lista
# costaba 2 timeouts por consulta (~40 s) y era la causa de que el mapa
# "colgara buscando transporte".
OVERPASS_MIRRORES = (
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    # 29/12: respaldos. El principal devuelve 504 seguido y sin esto el
    # transporte publico no se trazaba (quedaba en 0 puntos).
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
)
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


def _get_geo(url, timeout=4):
    """Igual que `_get` pero con tope CORTO para geocoding.

    Nominatim a veces tarda 1-4 s (medido: "Caballito" 1,26 s, "Museo del
    Prado" 4,5 s en un pico). Leandro: *"el asunto es que muestre rapido"*.
    Con 4 s de tope, si el servidor esta lento se sigue sin ese dato en vez de
    dejar al usuario esperando.
    """
    return _get(url, timeout=timeout)


def _cache_leer(clave):
    """Lee del cache. Devuelve None si no esta.

    OJO (29/11): antes solo leia el ARCHIVO si `_mem` estaba vacio. Una vez
    cargado en memoria, **nunca volvia a mirar el archivo** -> lo que otro
    proceso (o el hilo de trazado) acababa de guardar NO se veia, y cada pedido
    volvia a consultar Overpass (20 s). Ahora, si la clave no esta en memoria,
    se relee el archivo (es chico: unas miles de lineas).
    """
    if clave in _mem:
        return _mem[clave]
    try:
        with open(CACHE, encoding="utf-8") as _f:
            for l in _f:
                if not l.strip():
                    continue
                try:
                    d = json.loads(l)
                except ValueError:
                    continue
                _mem[d.get("k")] = d.get("v")
    except OSError:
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


def _lugar_fijo(lugar, pista=""):
    """Coordenada EXACTA de un lugar conocido, si lo es. None si no.

    Se aplica en `geocodificar()` (la base de TODO: voz, mapa, navegar,
    transporte) para que el arreglo valga en cualquier trayecto de Buenos Aires
    o Madrid. Leandro: *"que aplique a todo lo que corregís"*.

    Si la pista pide OTRA ciudad (p.ej. "retiro" con pista Madrid), NO se usa la
    ficha de Buenos Aires: se deja resolver a Nominatim con esa ciudad.
    """
    t = (lugar or "").strip().lower()
    t = re.sub(r"^(el|la|los|las|al|del)\s+", "", t).strip(" .!?,")
    # CLAVE COMPUESTA "lugar, ciudad" (08/12). Muchos caminos llaman
    # `geocodificar("Congreso, Buenos Aires, Argentina")`: con la clave exacta
    # "congreso" NO matcheaba y se volvia a preguntar a Nominatim (que devuelve
    # Congreso, Belgrano). Se prueba la clave sola, quitando la ciudad.
    _pista_l = (pista or "").lower() or t
    if t not in LUGARES_FIJOS and "," in t:
        _solo = t.split(",")[0].strip()
        if _solo in LUGARES_FIJOS:
            # La ciudad que viene en el texto manda para desambiguar.
            _pista_l = t
            t = _solo
    # "retiro" es ambiguo entre CIUDADES: en Buenos Aires es la estacion, en
    # Madrid es el PARQUE. Se resuelve por la pista de ciudad.
    if t == "retiro" and "madrid" in _pista_l:
        t = "parque del retiro"
    if t not in LUGARES_FIJOS:
        return None
    lat, lon, nombre, ciudad = LUGARES_FIJOS[t]
    # Respeto de ciudad: si la pista nombra otra ciudad distinta, no aplico.
    _p = (pista or "").lower()
    if _p:
        _otra = False
        for _c in ("madrid", "barcelona", "buenos aires", "cordoba", "rosario"):
            if _c in _p and _c not in ciudad.lower():
                _otra = True
                break
        if _otra:
            return None
    return {"lat": lat, "lon": lon, "nombre": nombre + ", " + ciudad}


def geocodificar(lugar, pista=""):
    """Lugar -> {"lat","lon","nombre"} o None. Usa cache (los lugares no cambian)."""
    lugar = (lugar or "").strip()
    if len(lugar) < 3:
        return None
    # LUGAR CONOCIDO: coordenada FIJA, sin consultar a Nominatim. Evita TODOS
    # los homonimos (Congreso->Belgrano, Saavedra->Nunez, Congreso->Tucuman).
    _fijo = _lugar_fijo(lugar, pista)
    if _fijo:
        return _fijo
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
        res = _get_geo(url)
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


# ═══ LUGARES CON COORDENADA FIJA ═══
# POR QUE (08/12): Nominatim se equivoca con varios lugares conocidos y el
# error se propaga a TODOS los caminos (voz, mapa, navegar, transporte):
#   - "Congreso" -> Congreso, BELGRANO (una calle, 9 km al norte)
#   - "Puente Saavedra" -> NUNEZ (3 km al sur del puente real)
#   - "Palacio del Congreso de la Nacion, Buenos Aires" -> SAN MIGUEL DE TUCUMAN
# Leandro: *"que aplique a todo lo que corregis, a cualquier trayecto de Buenos
# Aires o Madrid"*. Por eso la tabla se aplica en `geocodificar()`, que es la
# BASE que usan todas las funciones (resolver_lugar, direccion,
# geocodificar_cerca, tramo, navegacion...). Con la coordenada fija NO hay
# ambiguedad posible, ni siquiera con homonimos de otro pais.
# Formato: clave -> (lat, lon, nombre para mostrar, ciudad a la que pertenece)
LUGARES_FIJOS = {
    # ── BUENOS AIRES ──
    "congreso": (-34.60978, -58.39248, "Congreso de la Nación", "Buenos Aires"),
    "congreso nacional": (-34.60978, -58.39248, "Congreso de la Nación", "Buenos Aires"),
    "el congreso": (-34.60978, -58.39248, "Congreso de la Nación", "Buenos Aires"),
    "puente saavedra": (-34.5417, -58.4739, "Puente Saavedra", "Buenos Aires"),
    "saavedra": (-34.5417, -58.4739, "Puente Saavedra", "Buenos Aires"),
    "obelisco": (-34.60371, -58.38157, "Obelisco", "Buenos Aires"),
    "retiro": (-34.59115, -58.37468, "Retiro", "Buenos Aires"),
    "plaza de mayo": (-34.60826, -58.37128, "Plaza de Mayo", "Buenos Aires"),
    "cabildo": (-34.60853, -58.37361, "Cabildo de Buenos Aires", "Buenos Aires"),
    "la boca": (-34.63424, -58.36362, "La Boca", "Buenos Aires"),
    "caminito": (-34.63806, -58.36278, "Caminito", "Buenos Aires"),
    "recoleta": (-34.58742, -58.39324, "Recoleta", "Buenos Aires"),
    "palermo": (-34.57935, -58.42471, "Palermo", "Buenos Aires"),
    "belgrano": (-34.56269, -58.45829, "Belgrano", "Buenos Aires"),
    "san telmo": (-34.62126, -58.37328, "San Telmo", "Buenos Aires"),
    "puerto madero": (-34.61185, -58.36261, "Puerto Madero", "Buenos Aires"),
    "once": (-34.60872, -58.41067, "Once", "Buenos Aires"),
    "flores": (-34.62785, -58.46319, "Flores", "Buenos Aires"),
    "caballito": (-34.61870, -58.44221, "Caballito", "Buenos Aires"),
    "chacarita": (-34.58779, -58.45575, "Chacarita", "Buenos Aires"),
    "colegiales": (-34.57079, -58.44917, "Colegiales", "Buenos Aires"),
    "nuñez": (-34.54930, -58.46476, "Núñez", "Buenos Aires"),
    "nunez": (-34.54930, -58.46476, "Núñez", "Buenos Aires"),
    "villa crespo": (-34.59618, -58.43972, "Villa Crespo", "Buenos Aires"),
    "constitución": (-34.62756, -58.38140, "Constitución", "Buenos Aires"),
    "constitucion": (-34.62756, -58.38140, "Constitución", "Buenos Aires"),
    "microcentro": (-34.60608, -58.37850, "Microcentro", "Buenos Aires"),
    "ezeiza": (-34.82222, -58.53583, "Aeropuerto de Ezeiza", "Buenos Aires"),
    "aeropuerto de ezeiza": (-34.82222, -58.53583, "Aeropuerto de Ezeiza", "Buenos Aires"),
    "aeroparque": (-34.55917, -58.41556, "Aeroparque Jorge Newbery", "Buenos Aires"),
    "aeroparque jorge newbery": (-34.55917, -58.41556, "Aeroparque Jorge Newbery", "Buenos Aires"),
    "tigre": (-34.42603, -58.57962, "Tigre", "Buenos Aires"),
    "san isidro": (-34.47077, -58.51253, "San Isidro", "Buenos Aires"),
    "vicente lopez": (-34.52631, -58.47825, "Vicente López", "Buenos Aires"),
    "vicente lópez": (-34.52631, -58.47825, "Vicente López", "Buenos Aires"),
    "quilmes": (-34.72056, -58.25472, "Quilmes", "Buenos Aires"),
    "avellaneda": (-34.66255, -58.36735, "Avellaneda", "Buenos Aires"),
    "lanus": (-34.70361, -58.39639, "Lanús", "Buenos Aires"),
    "lanús": (-34.70361, -58.39639, "Lanús", "Buenos Aires"),
    "moron": (-34.65083, -58.61972, "Morón", "Buenos Aires"),
    "morón": (-34.65083, -58.61972, "Morón", "Buenos Aires"),
    "lomas de zamora": (-34.76000, -58.40333, "Lomas de Zamora", "Buenos Aires"),
    "la plata": (-34.92145, -57.95453, "La Plata", "La Plata"),
    # ── MADRID ──
    "sol": (40.41678, -3.70379, "Puerta del Sol", "Madrid"),
    "puerta del sol": (40.41678, -3.70379, "Puerta del Sol", "Madrid"),
    "atocha": (40.40657, -3.68964, "Atocha", "Madrid"),
    "callao": (40.41996, -3.70577, "Callao", "Madrid"),
    "gran via": (40.42016, -3.70666, "Gran Vía", "Madrid"),
    "gran vía": (40.42016, -3.70666, "Gran Vía", "Madrid"),
    "plaza mayor": (40.41551, -3.70740, "Plaza Mayor", "Madrid"),
    "plaza españa": (40.42389, -3.71222, "Plaza de España", "Madrid"),
    "plaza de españa": (40.42389, -3.71222, "Plaza de España", "Madrid"),
    "retiro madrid": (40.42028, -3.68972, "Parque del Retiro", "Madrid"),
    "el retiro": (40.42028, -3.68972, "Parque del Retiro", "Madrid"),
    "parque del retiro": (40.42028, -3.68972, "Parque del Retiro", "Madrid"),
    "prado": (40.41378, -3.69213, "Museo del Prado", "Madrid"),
    "museo del prado": (40.41378, -3.69213, "Museo del Prado", "Madrid"),
    "reina sofia": (40.40889, -3.69472, "Museo Reina Sofía", "Madrid"),
    "reina sofía": (40.40889, -3.69472, "Museo Reina Sofía", "Madrid"),
    "santiago bernabeu": (40.45306, -3.68835, "Santiago Bernabéu", "Madrid"),
    "bernabeu": (40.45306, -3.68835, "Santiago Bernabéu", "Madrid"),
    "barajas": (40.47193, -3.56264, "Aeropuerto de Barajas", "Madrid"),
    "aeropuerto de barajas": (40.47193, -3.56264, "Aeropuerto de Barajas", "Madrid"),
    "aeropuerto madrid": (40.47193, -3.56264, "Aeropuerto de Barajas", "Madrid"),
    "nuevos ministerios": (40.44631, -3.69329, "Nuevos Ministerios", "Madrid"),
    "chamartin": (40.47222, -3.68278, "Chamartín", "Madrid"),
    "chamartín": (40.47222, -3.68278, "Chamartín", "Madrid"),
    "azca": (40.44944, -3.69278, "AZCA", "Madrid"),
    "cuatro caminos": (40.44694, -3.70389, "Cuatro Caminos", "Madrid"),
    "moncloa": (40.43528, -3.71889, "Moncloa", "Madrid"),
    "arguelles": (40.42833, -3.71750, "Argüelles", "Madrid"),
    "argüelles": (40.42833, -3.71750, "Argüelles", "Madrid"),
    "malasaña": (40.42667, -3.70333, "Malasaña", "Madrid"),
    "malasana": (40.42667, -3.70333, "Malasaña", "Madrid"),
    "chueca": (40.42278, -3.69722, "Chueca", "Madrid"),
    "lavapies": (40.40917, -3.70111, "Lavapiés", "Madrid"),
    "lavapiés": (40.40917, -3.70111, "Lavapiés", "Madrid"),
    "la latina": (40.41028, -3.71028, "La Latina", "Madrid"),
    "tetuan": (40.45944, -3.69722, "Tetuán", "Madrid"),
    "tetuán": (40.45944, -3.69722, "Tetuán", "Madrid"),
}


CONOCIDOS = {
    # LUGARES DE CABA QUE NOMINATIM CONFUNDE (08/12). "Congreso" resolvia a
    # "Congreso, Belgrano" (una CALLE del barrio de Belgrano, a 9 km) en vez del
    # CONGRESO NACIONAL, que es donde esta la estacion de subte. Leandro:
    # "subte de congreso a obelisco" le daba un viaje por Belgrano.
    # Se resuelve con la DIRECCION real para que no haya ambiguedad.
    # CONGRESO es el UNICO ambiguo de verdad: "Congreso" resuelve a
    # "Congreso, Belgrano" (una calle del barrio de Belgrano, a 9 km) y
    # "Palacio del Congreso de la Nacion, Buenos Aires" se iba a SAN MIGUEL DE
    # TUCUMAN. La direccion exacta no deja dudas.
    # OJO: NO poner aca "obelisco"/"retiro": ya resuelven bien solos, y al
    # agregarles direccion + ciudad duplicada se iban a la PATAGONIA
    # ("Avenida 9 de Julio 100, Buenos Aires Buenos Aires" -> Gdor. Gregores).
    # PUENTE SAAVEDRA mal geocodificado (08/12): Nominatim lo pone en NUNEZ
    # (-34.5383,-58.4761), 3 km al SUR del puente real, que esta junto a la
    # estacion Juramento del subte D (Belgrano). Por eso no ofrecia el subte.
    "puente saavedra": "Avenida Cabildo 4700, Buenos Aires, Argentina",
    "saavedra": "Avenida Cabildo 4700, Buenos Aires, Argentina",
    "congreso": "Avenida Rivadavia 1864, Buenos Aires, Argentina",
    "congreso nacional": "Avenida Rivadavia 1864, Buenos Aires, Argentina",
    "el congreso": "Avenida Rivadavia 1864, Buenos Aires, Argentina",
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


# Lugares que SOLO existen en Buenos Aires: si aparecen, la ciudad es CABA.
# POR QUE (29/11): el defecto era **Cordoba** y "estoy en la cancha de velez"
# (o "obelisco", "palermo", "retiro") caia en Cordoba o, peor, en Italia
# (Villafranca di Verona) -> el viaje daba 2410 km. Leandro es de Buenos Aires.
_SOLO_CABA = ("obelisco", "velez", "palermo", "retiro", "recoleta", "belgrano",
              "caballito", "flores", "once", "congreso", "la boca", "san telmo",
              "microcentro", "puerto madero", "chacarita", "colegiales",
              "nuñez", "nunez", "devoto", "liniers", "mataderos", "barracas",
              "avellaneda", "lanus", "moron", "san isidro", "vicente lopez",
              "tigre", "quilmes", "banfield", "temperley", "lomas de zamora")


def ciudad_del_texto(texto, defecto="Buenos Aires, Argentina"):
    """La ciudad que nombra el texto (o la de defecto).

    El DEFECTO es Buenos Aires: es donde vive y viaja el usuario. Antes era
    Cordoba y cualquier lugar de CABA se geocodificaba mal (o en Italia).
    """
    t = " " + (texto or "").lower() + " "
    # AEROPUERTO conocido -> su ciudad real (si no, "ezeiza" caia en Cordoba).
    for _k, (_q, _ciudad_real) in AEROPUERTOS.items():
        if " " + _k in t or _k + " " in t:
            return _ciudad_real
    for clave, ciudad in CIUDADES.items():
        if " " + clave in t or clave + " " in t:
            return ciudad
    # Barrios y lugares que solo existen en CABA/GBA.
    for _b in _SOLO_CABA:
        if _b in t:
            return "Buenos Aires, Argentina"
    return defecto


def _en_caba(r, ciudad=""):
    """True si el resultado cae en la zona de la ciudad pedida (o si no se pudo
    verificar). Evita mandar a la Patagonia por un geocoding ambiguo."""
    try:
        if "buenos aires" not in (ciudad or "").lower():
            return True
        lat = float(r.get("lat"))
        lon = float(r.get("lon"))
        # CABA + GBA: caja generosa.
        return (-35.2 <= lat <= -34.2) and (-59.2 <= lon <= -58.0)
    except Exception:  # noqa: BLE001
        return True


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
    # DEFECTO = Buenos Aires (08/12). Antes decia "Cordoba, Argentina": cuando
    # el agente llamaba sin contexto de ciudad, CUALQUIER lugar se geocodificaba
    # contra Cordoba -> "obelisco a retiro" abria el mapa de CORDOBA (bug real
    # que reporto Leandro). Leandro vive y viaja en Buenos Aires.
    ciudad = ciudad_del_texto(texto, contexto_ciudad or "Buenos Aires, Argentina")
    # "centro" a secas es AMBIGUO: Nominatim devolvio "Centro" de San Nicolas
    # de los Arroyos para Buenos Aires (258 km de ruta, absurdo). Cuando el
    # lugar es el centro, se usa LA CIUDAD como destino.
    if t.strip() in ("centro", "el centro", "microcentro"):
        return geocodificar(ciudad, "") or geocodificar(texto, ciudad)
    # COINCIDENCIA EXACTA PRIMERO (08/12). Con `if k in t` (substring), al
    # agregar "congreso" la clave matcheaba dentro de CUALQUIER frase y ademas
    # "congreso de tucuman" resolvia a San Miguel de Tucuman.
    # 1) el texto ES la clave (o la clave con "el/la/los/las" adelante).
    _limpio = re.sub(r"^(el|la|los|las|al|del)\s+", "", t.strip()).strip(" .!?,")
    if _limpio in CONOCIDOS:
        _v = CONOCIDOS[_limpio]
        # Si la clave YA trae la ciudad en la consulta, no se la vuelve a pegar
        # (quedaba "..., Buenos Aires Buenos Aires" y se iba a la Patagonia).
        _cons = _v if ("buenos aires" in _v.lower() or "," in _v) else \
            f"{_v} {ciudad.split(',')[0]}"
        r = geocodificar(_cons, ciudad if "buenos aires" not in _cons.lower() else "")
        if r and _en_caba(r, ciudad):
            return r
        r2 = geocodificar(_v, ciudad)
        if r2 and _en_caba(r2, ciudad):
            return r2
    # 2) si no, substring SOLO para las claves GENERICAS (aeropuerto, terminal):
    #    son las que necesitan que la ciudad desambigue.
    for k, v in CONOCIDOS.items():
        if len(k) >= 8 and k in t:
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


def _auditar_puntos(pts, origen, destino, tope=3.0):
    """Devuelve la geometria si es RAZONABLE, o None si da un rodeo absurdo.

    Leandro: *"cualquier dibujo mal armado en el lugar que sea"*. Una ruta en
    auto/pie no puede medir mas del triple de la distancia recta (salvo que
    haya un rio/estuario de por medio: se deja 3x + 2 km de margen).
    """
    if not pts or len(pts) < 2:
        return pts
    try:
        _recta = _dist_km(origen, destino) or 0.001
        _largo = sum(_dist_km({"lat": pts[i][0], "lon": pts[i][1]},
                              {"lat": pts[i + 1][0], "lon": pts[i + 1][1]})
                     for i in range(len(pts) - 1))
        if _largo > _recta * tope + 2.0:
            print("  [geo-audit] ruta de %.1f km para %.1f km recta -> descarto"
                  % (_largo, _recta))
            return None
    except Exception:  # noqa: BLE001
        pass
    return pts


_TR_CACHE = {}   # 29/12: Overpass tarda 30-40 s y el proxy corta el pedido


def puntos_transporte(origen, destino, medios=("train", "bus"), max_puntos=600):
    """Con CACHE: el trazado se pide una vez y se repite al instante.

    Por que: Overpass tarda 30-40 s y el proxy del celular corta el pedido,
    asi que en la app la linea no se dibujaba nunca (en curl si andaba).
    """
    # 30/12: la fuente va en la clave. Si no, el cache devolvia lo de Overpass
    # y nunca se probaba GTFS.
    clave = (str(origen), str(destino), bool(os.environ.get("GTFS_FEED")))
    c = _TR_CACHE.get(clave)
    if c and time.time() - c[0] < 21600:
        return c[1], c[2]
    pts, nom = _puntos_transporte_calc(origen, destino, medios, max_puntos)
    if pts:
        _TR_CACHE[clave] = (time.time(), pts, nom)
    return pts, nom


def _puntos_transporte_calc(origen, destino, medios=("train", "bus"), max_puntos=600):
    """TRAZA la linea de transporte publico entre origen y destino.

    Pide a OSM (Overpass) las relaciones `route=train|bus` que pasan cerca de
    los DOS extremos y devuelve su geometria como [[lat, lon], ...], para
    dibujarla en el mapa ademas de nombrarla.
    Devuelve (puntos, nombre_de_la_linea).
    """
    import json as _js
    import urllib.parse as _up
    import urllib.request as _ur

    o = geocodificar(origen) if isinstance(origen, str) else origen
    d = geocodificar(destino) if isinstance(destino, str) else destino
    if not o or not d:
        return [], ""

    # 30/12: GTFS PRIMERO (trazas y horarios reales del operador). Si no hay
    # feed configurado o no encuentra la linea, sigue con Overpass.
    try:
        import gtfs as _gtfs
        _feed = _gtfs.cargar()
        if _feed:
            _gp, _gn = _feed.trazar(o["lat"], o["lon"], d["lat"], d["lon"])
            if _gp:
                return _gp, _gn
    except Exception as _egt:  # noqa: BLE001
        print("  [gtfs] fallo: %r" % (_egt,), flush=True)
    for medio in medios:
        consulta = (
            '[out:json][timeout:45];'
            'relation["route"="%s"](around:3000,%.6f,%.6f)->.a;'
            'relation.a(around:6000,%.6f,%.6f);out geom;'
            % (medio, o["lat"], o["lon"], d["lat"], d["lon"]))
        for url in OVERPASS_MIRRORES:
            try:
                req = _ur.Request(url, data=_up.urlencode({"data": consulta}).encode(),
                                  headers={"User-Agent": UA})
                with _ur.urlopen(req, timeout=60) as r:
                    data = _js.load(r)
                rels = [e for e in (data.get("elements") or [])
                        if e.get("type") == "relation" and e.get("members")]
                if not rels:
                    continue
                mejor = (None, 1e18, None)
                for rel in rels[:8]:
                    pts = []
                    for m in rel["members"]:
                        for p in (m.get("geometry") or []):
                            if p and p.get("lat") is not None:
                                pts.append([p["lat"], p["lon"]])
                    if len(pts) < 2:
                        continue
                    lats = [p[0] for p in pts]
                    lons = [p[1] for p in pts]
                    extension = _dist_km({"lat": min(lats), "lon": min(lons)},
                                         {"lat": max(lats), "lon": max(lons)})
                    if extension < mejor[1]:
                        mejor = (pts, extension, rel)
                pts, extension, rel = mejor
                if not pts:
                    continue
                if len(pts) > max_puntos:
                    paso = max(1, len(pts) // max_puntos)
                    pts = pts[::paso] + [pts[-1]]
                nom = (rel.get("tags") or {}).get("name") or medio
                print("  [mapas] transporte: %r (%.0f km, %d puntos trazados)"
                      % (nom[:40], extension, len(pts)), flush=True)
                return pts, nom
            except Exception as exc:  # noqa: BLE001
                print("  [mapas] transporte fallo (%s): %r" % (url[:28], exc),
                      flush=True)
    return [], ""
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
        # AUDITAR: si OSRM devuelve un rodeo absurdo (mal snapping del punto a
        # una calle equivocada), no se dibuja: se usa la recta.
        _ok = _auditar_puntos(salida, origen, destino)
        if not _ok:
            _ok = [[float(origen["lat"]), float(origen["lon"])],
                   [float(destino["lat"]), float(destino["lon"])]]
        _cache_guardar(_ck, _ok)
        return _ok
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] puntos_ruta fallo: {exc!r}")
        return []


# ─────────────── NAVEGACION: INSTRUCCIONES DE GIRO ───────────────
# Pedido de Leandro: *"agregale navegar en el mapa con el GPS, ir hacia un lugar
# tipo Google Maps a traves de la voz y el buscador"*.
# OSRM ya devuelve los pasos (`steps=true`), GRATIS y sin API key: aca se traducen
# al espanol y se agrupan por maniobra para poder leerlos/decirlos.

# Codigos de maniobra de OSRM. Los nombres son los de `maneuver.type`.
_GIROS = {
    "depart": "Salí",
    "arrive": "Llegaste",
    "turn": "Girá",
    "new name": "Seguí",
    "continue": "Seguí",
    "merge": "Incorporáte",
    "on ramp": "Tomá la subida",
    "off ramp": "Tomá la bajada",
    "fork": "En la bifurcación",
    "end of road": "Al final de la calle",
    "roundabout": "En la rotonda",
    "rotary": "En la rotonda",
    "roundabout turn": "En la rotonda",
    "exit roundabout": "Salí de la rotonda",
    "exit rotary": "Salí de la rotonda",
    "use lane": "Usá el carril",
    "notification": "Atención",
    "roundabout": "En la rotonda",
}

_MODS = {
    "uturn": "dando la vuelta",
    "sharp right": "cerrado a la derecha",
    "right": "a la derecha",
    "slight right": " leve a la derecha",
    "straight": "derecho",
    "slight left": "leve a la izquierda",
    "left": "a la izquierda",
    "sharp left": "cerrado a la izquierda",
}


def _fmt_dist(m):
    """Metros -> '120 m' o '1,4 km' (como se dice en la calle)."""
    try:
        m = float(m or 0)
    except (TypeError, ValueError):
        return ""
    if m < 1000:
        return "%d m" % int(round(m / 10.0) * 10)
    km = m / 1000.0
    return ("%.1f km" % km).replace(".", ",")


def _fmt_tiempo(seg):
    try:
        seg = float(seg or 0)
    except (TypeError, ValueError):
        return ""
    if seg < 60:
        return "%d seg" % int(seg)
    if seg < 3600:
        return "%d min" % int(round(seg / 60.0))
    h = int(seg // 3600)
    m = int(round((seg % 3600) / 60.0))
    return "%d h %d min" % (h, m) if m else "%d h" % h


def _frase_paso(paso):
    """Un paso de OSRM -> frase corta para leer o decir en voz alta."""
    man = paso.get("maneuver") or {}
    tipo = str(man.get("type") or "")
    modo = str(man.get("modifier") or "")
    via = ""
    for n in (man.get("name") or "", paso.get("name") or ""):
        if n:
            via = n
            break
    dist = _fmt_dist(paso.get("distance"))
    if tipo == "arrive":
        return "Llegaste al destino" + (" (%s)" % via if via else "")
    if tipo == "depart":
        base = "Salí" + (" por " + via if via else "")
        return (base + " y seguí %s" % dist) if dist else base
    verbo = _GIROS.get(tipo, "Seguí")
    mod = _MODS.get(modo, modo if modo else "")
    if tipo in ("roundabout", "rotary", "roundabout turn", "exit roundabout",
                "exit rotary"):
        exit_n = man.get("exit")
        base = "En la rotonda"
        if exit_n:
            base += ", tomá la salida %d" % int(exit_n)
        if via:
            base += " por " + via
        return base
    partes = [verbo]
    if mod:
        partes.append(mod)
    if via:
        partes.append("por " + via)
    frase = " ".join(partes)
    if dist:
        frase += " y seguí " + dist
    return frase


# Perfiles REALES de OpenStreetMap (routing.openstreetmap.de sirve los tres).
# El OSRM publico (router.project-osrm.org) solo tiene auto: pedirle "foot"
# devuelve el MISMO que el auto (medido: 15.3 km "a pie" para 15 km en auto).
_TRAMOS_WEB = "https://routing.openstreetmap.de/routed-%s/route/v1/%s/"


def tiempos_transporte(origen, destino):
    """Cuanto se tarda en AUTO, A PIE y EN BICI, con datos REALES.

    Pedido de Leandro: *"el transporte tambien que me muestre lineas y ir a pie y
    cuanto demoraria cada cosa actualizado"*.

    Devuelve {"auto": {...}, "pie": {...}, "bici": {...}} con km/min de cada uno.
    Solo incluye los que se pudieron calcular (nunca inventa).
    """
    if not origen or not destino:
        return {}
    _ck = "trans:%.4f,%.4f->%.4f,%.4f" % (origen["lat"], origen["lon"],
                                          destino["lat"], destino["lon"])
    _c = _cache_leer(_ck)
    if _c:
        return _c
    perfiles = (("auto", "car", "driving"), ("pie", "foot", "foot"),
                ("bici", "bike", "bike"))
    out = {}
    for clave, ruta_tipo, perfil in perfiles:
        # openstreetmap.de (los tres perfiles de verdad)
        _u = (_TRAMOS_WEB % (ruta_tipo, perfil)
              + "%s,%s;%s,%s?overview=false"
              % (origen["lon"], origen["lat"], destino["lon"], destino["lat"]))
        d = None
        try:
            d = _get(_u, timeout=18)
        except Exception:  # noqa: BLE001
            d = None
        if not (d and d.get("routes")):
            # Respaldo: el OSRM publico, SOLO para auto (los otros mienten).
            if clave == "auto":
                try:
                    d = _get("%s/driving/%s,%s;%s,%s?overview=false"
                             % (OSRM, origen["lon"], origen["lat"],
                                destino["lon"], destino["lat"]), timeout=18)
                except Exception:  # noqa: BLE001
                    d = None
            if not (d and d.get("routes")):
                continue
        r0 = d["routes"][0]
        km = round((r0.get("distance") or 0) / 1000.0, 1)
        seg = float(r0.get("duration") or 0)
        out[clave] = {"km": km, "min": int(round(seg / 60.0)),
                      "tiempo": _fmt_tiempo(seg)}
    if out:
        _cache_guardar(_ck, out)
    return out


# VELOCIDAD POR MEDIO (08/12). Antes TODO se calculaba a 18 km/h fijos, asi que
# el colectivo "tardaba" lo mismo con transito fluido o pesado. Medido:
# Castillo 15 -> Retiro da **13 km/h** (congestionado). Con 18 la comparacion
# contra el subte era injusta: el subte no sufre transito.
#   - bondi: la velocidad REAL del ruteador (transito()), entre 8 y 30 km/h.
#   - subte: 30 km/h (commercial average con paradas; no hay transito).
#   - tren: 45 km/h.
VEL_MEDIO_KMH = {"subway": 30.0, "train": 45.0}
VEL_BONDI_MIN = 8.0
VEL_BONDI_MAX = 30.0


def vel_del_medio(medio, origen=None, destino=None, kmh_transito=None):
    """km/h a usar para estimar el tramo, segun el MEDIO.

    El subte/metro no sufre transito: usa su velocidad comercial. El bondi usa
    la velocidad REAL medida (si se paso) acotada a un rango creible.
    """
    m = (medio or "").lower()
    if m in VEL_MEDIO_KMH:
        return VEL_MEDIO_KMH[m]
    if kmh_transito is None and origen and destino:
        try:
            kmh_transito = (transito(origen, destino) or {}).get("kmh")
        except Exception:  # noqa: BLE001
            kmh_transito = None
    if kmh_transito:
        return max(VEL_BONDI_MIN, min(VEL_BONDI_MAX, float(kmh_transito)))
    return 18.0   # sin dato: el valor de siempre


def transito(origen, destino):
    """TRANSITO REAL: velocidad tramo por tramo que calcula el ruteador.

    Pedido de Leandro: *"que detecte cuanto transito hay tambien"*.

    OSRM devuelve `annotations.speed` por tramo (km/h). Con eso se detecta
    cuánto tráfico hay: si la media real esta muy por debajo de la velocidad de
    la via, hay congestión. NO es trafico en vivo de Google (eso es pago), pero
    sale de los datos de la via y del calculo del ruteador, actualizado en cada
    pedido.

    Devuelve {"km","min","kmh","nivel","detalle"} o {}.
    """
    if not origen or not destino:
        return {}
    _ck = "transito:%.4f,%.4f->%.4f,%.4f" % (origen["lat"], origen["lon"],
                                             destino["lat"], destino["lon"])
    _c = _cache_leer(_ck)
    if _c:
        return _c
    _u = ("https://routing.openstreetmap.de/routed-car/route/v1/driving/"
          "%s,%s;%s,%s?overview=false&annotations=true"
          % (origen["lon"], origen["lat"], destino["lon"], destino["lat"]))
    d = None
    try:
        d = _get(_u, timeout=25)
    except Exception:  # noqa: BLE001
        d = None
    if not (d and d.get("routes")):
        try:
            d = _get("%s/driving/%s,%s;%s,%s?overview=false&annotations=true"
                     % (OSRM, origen["lon"], origen["lat"],
                        destino["lon"], destino["lat"]), timeout=25)
        except Exception:  # noqa: BLE001
            return {}
    if not (d and d.get("routes")):
        return {}
    r0 = d["routes"][0]
    an = ((r0.get("legs") or [{}])[0].get("annotation") or {})
    sp = [x for x in (an.get("speed") or []) if x is not None]
    if not sp:
        return {}
    media = sum(sp) / len(sp)
    km = round((r0.get("distance") or 0) / 1000.0, 1)
    seg = float(r0.get("duration") or 0)
    # Niveles: en ciudad lo normal es 25-40 km/h. Debajo de 18 hay trafico.
    if media >= 35:
        nivel, detalle = "fluido", "se circula bien"
    elif media >= 22:
        nivel, detalle = "normal", "trafico normal"
    elif media >= 14:
        nivel, detalle = "denso", "bastante trafico"
    else:
        nivel, detalle = "congestionado", "trafico pesado"
    # Cuantos tramos estan por debajo de 10 km/h (semáforos/atasco).
    lentos = sum(1 for x in sp if x < 10)
    out = {"km": km, "min": int(round(seg / 60.0)),
           "kmh": round(media), "nivel": nivel, "detalle": detalle,
           "tramos": len(sp), "lentos": lentos}
    _cache_guardar(_ck, out)
    return out


def alternativas(origen, destino, nombre_destino="", _paradas=None,
                 _directas=None, _tt=None, _tr=None):
    """ALTERNATIVAS de transporte para el trayecto, ordenadas por conveniencia.

    Pedido de Leandro: *"que me muestre distintas alternativas de transporte en
    cada trayecto pedido"*.

    Combina lo que SABEMOS calcular gratis y lo devuelve como opciones:
      - A pie (si es < 45 min, si no se avisa que es largo)
      - En bici
      - En auto/taxi
      - Transporte publico: se estima con la distancia real, a 18 km/h de media
        en ciudad (incluye esperas), y se marcan las LINEAS que hay cerca.
    Cada opcion lleva: medio, km, min, texto y `conviene` (ranking).
    """
    if not origen or not destino:
        return []
    # TODO se reusa si viene calculado (29/11): cada consulta repetida cuesta
    # 1-20 s y se sumaban ("cuelga en el buscando transporte").
    tt = _tt if _tt is not None else (tiempos_transporte(origen, destino) or {})
    tr = _tr if _tr is not None else (transito(origen, destino) or {})
    if _paradas is not None:
        paradas = _paradas
    else:
        paradas = (lineas_transporte(origen) or {}).get("paradas") or []
    opciones = []

    def _t(d):
        return d["tiempo"] if d else ""

    pie = tt.get("pie")
    if pie:
        _largo = pie["min"] > 45
        opciones.append({
            "medio": "pie", "icono": "🚶", "km": pie["km"], "min": pie["min"],
            "texto": "A pie: %s km, %s%s"
                     % (str(pie["km"]).replace(".", ","), pie["tiempo"],
                        " (es largo)" if _largo else ""),
            "conviene": 4 if _largo else 2,
        })
    bici = tt.get("bici")
    if bici:
        opciones.append({
            "medio": "bici", "icono": "🚲", "km": bici["km"], "min": bici["min"],
            "texto": "En bici: %s km, %s"
                     % (str(bici["km"]).replace(".", ","), bici["tiempo"]),
            "conviene": 2,
        })
    auto = tt.get("auto")
    if auto:
        _tr_txt = ""
        if tr:
            _tr_txt = " (%s)" % tr["detalle"]
        opciones.append({
            "medio": "auto", "icono": "🚗", "km": auto["km"], "min": auto["min"],
            "texto": "En auto o taxi: %s km, %s%s"
                     % (str(auto["km"]).replace(".", ","), auto["tiempo"],
                        _tr_txt),
            "conviene": 1,
        })
    # TRANSPORTE PUBLICO. El tiempo sigue siendo ESTIMADO (no hay horarios
    # gratis en Argentina: Transitous/GTFS no tiene feed de CABA, verificado
    # 29/11), pero **QUE COLECTIVO TOMAR ya no es estimado**: sale de las
    # relaciones `route=bus` de OSM (lineas_directas), que es el dato real.
    # Pedido de Leandro: *"me dice cuanto demora pero sin mostrarme cuales son"*.
    if auto:
        _km_pub = round(auto["km"] * 1.15, 1)      # el bondi no va derecho
        _min_pub = int(round(_km_pub / 18.0 * 60))  # 18 km/h con esperas
        _directas = (_directas if _directas is not None
                     else (lineas_directas(origen, destino) or []))
        _nums = [x["linea"] for x in _directas]
        if _nums:
            # Con linea directa se puede estimar mejor: no hay trasbordo.
            _ltxt = " (linea %s directa)" % ", ".join(_nums[:4])
            _conv = 2
        else:
            _cerca = _con_limite(lambda: lineas_en_paradas(origen), 12, []) or []
            _ltxt = ""
            if _cerca:
                _ltxt = ". En la parada: %s" % ", ".join(
                    x["linea"] for x in _cerca[:6])
            _conv = 3 if pie and pie["min"] > 45 else 2
        opciones.append({
            "medio": "publico", "icono": "🚌", "km": _km_pub, "min": _min_pub,
            "texto": ("En colectivo/subte: unos %d min%s"
                      % (_min_pub, _ltxt)),
            "conviene": _conv,
            "estimado": True,
            # El dato DURO, separado del texto, para que el mapa lo muestre
            # como numero grande y no perdido en una frase.
            "lineas": [{"linea": x["linea"], "tipo": x["tipo"],
                        "ramal": x.get("ramal") or ""} for x in _directas],
            "lineas_directas": bool(_nums),
        })
    opciones.sort(key=lambda o: (o["conviene"], o["min"]))
    return opciones


def _paradas_nominatim(lat, lon, radio_km=0.4, limite=10):
    """PARADAS DE TRANSPORTE con NOMINATIM (rapido y casi nunca cae).

    POR QUE (29/11): **Overpass se cae** (502 "at capacity" / timeout de 20-40 s)
    y con el el mapa se quedaba SIN subtes ni colectivos. Leandro: *"el mapa
    continua sin darme transporte publico"*.
    Nominatim es el mismo OSM pero por su API de busqueda: responde en **<1 s** y
    encuentra las paradas con nombre ("Subte H", "Estacion Once", "Colectivo 29").

    Se hacen busquedas acotadas a un VIEWBOX alrededor del punto y se queda lo
    que este a menos de `radio_km`. Devuelve la misma forma que
    `lineas_transporte`.
    """
    import urllib.parse as _up
    import urllib.request as _ur
    import json as _js
    try:
        lat = float(lat); lon = float(lon)
    except (TypeError, ValueError):
        return []
    d_lat = radio_km / 111.0
    d_lon = radio_km / (111.0 * max(0.2, abs(__import__("math").cos(lat * 0.0174533))))
    _vb = "%.5f,%.5f,%.5f,%.5f" % (lon - d_lon, lat + d_lat, lon + d_lon, lat - d_lat)
    _consultas = ("subte", "metro", "estacion", "colectivo", "parada de colectivo",
                  "tren")
    vistos, out = set(), []
    for _q in _consultas:
        try:
            url = ("https://nominatim.openstreetmap.org/search?" +
                   _up.urlencode({"q": _q, "format": "json", "limit": 6,
                                  "lat": lat, "lon": lon, "bounded": 1,
                                  "viewbox": _vb}))
            _esperar()
            req = _ur.Request(url, headers={
                "User-Agent": "vera-mapa/1.0 (mapa personal, contacto local)"})
            with _ur.urlopen(req, timeout=12) as resp:
                d = _js.loads(resp.read().decode("utf-8", "replace") or "[]")
        except Exception:  # noqa: BLE001
            continue
        for x in (d or []):
            _nom = (x.get("display_name") or "").split(",")[0].strip()
            if not _nom:
                continue
            try:
                _la = float(x.get("lat")); _lo = float(x.get("lon"))
            except (TypeError, ValueError):
                continue
            # Solo lo que este DENTRO del radio (Nominatim a veces devuelve lejos).
            if _dist_km({"lat": lat, "lon": lon},
                        {"lat": _la, "lon": _lo}) > radio_km * 1.3:
                continue
            _tipo_d = (x.get("type") or "") + " " + (x.get("class") or "")
            _tl = _nom.lower()
            if "subte" in _tl or "metro" in _tl or "subway" in _tipo_d:
                _tipo = "subte"
            elif "tren" in _tl or "estacion" in _tl or "station" in _tipo_d:
                _tipo = "tren"
            else:
                _tipo = "colectivo"
            _k = _nom.lower()[:40]
            if _k in vistos:
                continue
            vistos.add(_k)
            # La linea suele estar en el nombre ("Subte H", "Colectivo 29").
            _lin = ""
            import re as _re2
            _m = _re2.search(r"\b(subte|colectivo|linea|linea\s*)\s*([0-9A-Z]{1,3})\b",
                             _nom, _re2.I)
            if _m:
                _lin = _m.group(2)
            out.append({"nombre": _nom[:60], "tipo": _tipo, "lineas": _lin,
                        "lat": _la, "lon": _lo})
    _orden = {"subte": 0, "tren": 1, "colectivo": 2}
    out.sort(key=lambda x: _orden.get(x["tipo"], 9))
    return out[:limite]


def lineas_transporte(origen, destino=None, radio=400, limite=10):
    """SUBTE, COLECTIVOS y TRENES cerca del origen (OpenStreetMap, gratis).

    Pedido de Leandro: *"y subte y los colectivos tambien che"*.

    Da lo que se puede saber SIN API paga: las paradas reales y las LINEAS que
    pasan (tag `route_ref`, ej "1 2 3 46"). NO da horarios en vivo (eso necesita
    la API de cada ciudad).
    """
    if not origen:
        return {}
    try:
        lat = float(origen["lat"])
        lon = float(origen["lon"])
    except (KeyError, TypeError, ValueError):
        return {}
    _ck = "lineas3:%.4f,%.4f:%d" % (lat, lon, radio)
    _c = _cache_leer(_ck)
    if _c:
        return _c
    # 0) GTFS LOCAL PRIMERO (30/11): las paradas salen del indice oficial, al
    # instante. Antes dependia de Nominatim/Overpass y en Madrid decia "no
    # encontre paradas cerca" aunque el GTFS las tenia todas.
    try:
        import gtfs_ba as _gpar
        _cp = _gpar.ciudad_de(lat, lon)
        if _gpar.hay_datos(_cp):
            _ind = _gpar._indice(_cp)
            _cercanas = []
            for _d, _sid, _nomp in _gpar._cerca(lat, lon, radio, 999, _cp):
                _pr = _ind["paradas"].get(_sid)
                if not _pr:
                    continue
                _tipo = "colectivo"
                _ln = ""
                _cercanas.append({"nombre": _nomp, "tipo": _tipo,
                                  "lineas": _ln, "lat": _pr[0], "lon": _pr[1],
                                  "dist_m": int(_d)})
            if _cercanas:
                _cercanas.sort(key=lambda x: x["dist_m"])
                _outp = {"paradas": _cercanas[:limite], "fuente": "gtfs"}
                _cache_guardar(_ck, _outp)
                return _outp
    except Exception as _egp:  # noqa: BLE001
        print("  [paradas gtfs] %r" % (_egp,))
    # 1) NOMINATIM PRIMERO, CON TOPE DURO (29/11): `_paradas_nominatim` hace 6
    # busquedas con 1 s de espera entre cada una; si el servidor esta lento,
    # tardaba 37 s MEDIDOS y el pedido entero se colgaba ("cuelga en el buscando
    # transporte"). Con tope de 8 s: si no llega, se sigue con lo que haya.
    _nom = _con_limite(lambda: _paradas_nominatim(lat, lon, radio / 1000.0,
                                                  limite), 6, [])
    if _nom:
        out = {"paradas": _nom, "fuente": "nominatim"}
        _cache_guardar(_ck, out)
        return out
    # Si Nominatim no llego, el respaldo Overpass TAMBIEN va con tope: sin esto
    # el "respaldo" costaba otros 20-30 s y el tope no servia de nada.
    _resp = _con_limite(lambda: _paradas_overpass(lat, lon, radio, limite),
                        7, {})
    if _resp:
        _cache_guardar(_ck, _resp)
        return _resp
    return {}
    return {}


_PARADAS_CACHE = {}


def _paradas_overpass(lat, lon, radio, limite=10):
    """Paradas cerca, CON REINTENTO y CACHE.

    Overpass devuelve 504 muy seguido (y sin reintento la busqueda quedaba
    vacia: "No encontre paradas cerca"). Dos pasadas con 2 s de pausa y una
    hora de cache por zona.
    """
    clave = (round(float(lat), 3), round(float(lon), 3), int(radio))
    _c = _PARADAS_CACHE.get(clave)
    if _c and time.time() - _c[0] < 3600:
        return _c[1][:limite]
    for _intento in range(2):
        try:
            _res = _paradas_overpass_una(lat, lon, radio, limite)
        except Exception:  # noqa: BLE001
            _res = []
        if _res:
            _PARADAS_CACHE[clave] = (time.time(), _res)
            print('  [mapas] paradas: %d (intento %d)'
                  % (len(_res), _intento + 1), flush=True)
            return _res[:limite]
        time.sleep(2)
    print('  [mapas] paradas: sin respuesta de Overpass', flush=True)
    return []


def _paradas_overpass_una(lat, lon, radio, limite=10):
    """Paradas por Overpass (RESPALDO de `lineas_transporte`).

    Se separo en su propia funcion (29/11) para poder llamarla con TOPE DE
    TIEMPO: dentro de `lineas_transporte` el respaldo costaba otros 20-30 s y
    el tope de Nominatim no servia de nada.
    """
    # OJO: el cuerpo va como `data=<query>` URL-ENCODED en un POST. Con
    # urllib.urlencode({"data": q}) ANDA; lo que fallaba antes era el armado de
    # la query (pedia stop_position y no devolvia nada en Madrid).
    _q = ("[out:json][timeout:25];("
          "node[highway=bus_stop](around:%d,%f,%f);"
          "node[public_transport=platform](around:%d,%f,%f);"
          "node[railway=station](around:%d,%f,%f);"
          "node[station=subway](around:%d,%f,%f);"
          "node[railway=subway_entrance](around:%d,%f,%f);"
          ");out body 80;"
          % (radio, lat, lon, radio, lat, lon, radio * 2, lat, lon,
             radio * 2, lat, lon, radio, lat, lon))
    d = None
    # ESPEJOS (29/11): `overpass-api.de` devuelve **502** casi siempre y
    # `kumi.systems` queda colgado (000). El que responde y tiene datos de
    # Argentina es el de mail.ru: se prueba PRIMERO, los otros de respaldo.
    for _u in (OVERPASS_MIRRORES):
        try:
            import urllib.request as _ur
            import urllib.parse as _up
            _datos = _up.urlencode({"data": _q}).encode()
            _req = _ur.Request(_u, data=_datos)
            _req.add_header("User-Agent", "vera-mapa/1.0 (mapa personal)")
            _req.add_header("Content-Type",
                            "application/x-www-form-urlencoded")
            with _ur.urlopen(_req, timeout=30) as _resp:
                import json as _js2
                d = _js2.loads(_resp.read().decode("utf-8", "replace"))
            if d and d.get("elements"):
                break
        except Exception as exc:  # noqa: BLE001
            print("  [mapas] overpass fallo (%s): %r" % (_u[:30], exc))
            d = None
    if not d:
        return {}
    paradas, vistos = [], set()
    for el in (d.get("elements") or []):
        tg = el.get("tags") or {}
        nombre = (tg.get("name") or tg.get("ref") or "").strip()
        if not nombre:
            continue
        # Tipo REAL de parada.
        if tg.get("station") == "subway" or tg.get("railway") == "subway_entrance":
            tipo = "subte"
        elif tg.get("railway") == "station":
            tipo = "tren"
        elif tg.get("highway") == "bus_stop":
            tipo = "colectivo"
        else:
            tipo = "parada"
        lineas = (tg.get("route_ref") or tg.get("lines") or
                  tg.get("ref") or "").strip()
        if nivel_ciudad := tg.get("network"):
            pass
        k = (nombre.lower(), tipo)
        if k in vistos:
            continue
        vistos.add(k)
        paradas.append({"nombre": nombre[:60], "tipo": tipo,
                        "lineas": lineas[:80], "lat": el.get("lat"),
                        "lon": el.get("lon")})
    # Orden: subte primero (es lo que mas se usa), despues tren y colectivo.
    _orden = {"subte": 0, "tren": 1, "colectivo": 2, "parada": 3}
    paradas.sort(key=lambda x: _orden.get(x["tipo"], 9))
    out = {"paradas": paradas[:limite], "fuente": "overpass"}
    return out


def _overpass_post(consulta, timeout=25):
    """POST a Overpass. Devuelve el JSON o None.

    OJO (29/11): se probaban 3 espejos en 2 vueltas. Pero `overpass-api.de`
    devuelve **Connection refused** y `kumi.systems` **siempre** hace timeout
    (medido en el log): esperar a esos dos costaba 2x timeout POR CONSULTA.
    Ahora se usa SOLO el espejo que funciona (mail.ru) y como mucho se
    reintenta UNA vez. Si falla, se devuelve None rapido: el que llama decide.
    """
    import urllib.parse as _up
    import urllib.request as _ur
    import time as _tm
    # 2 INTENTOS (29/11): el espejo da **504 intermitente** (medido: 1 de cada
    # 4-5 pedidos). Un 504 devuelve vacio y el mapa decia "no hay lineas" en
    # pleno CABA. Con un reintento se arregla el 80% de los casos.
    for _int in range(2):
        for _u in OVERPASS_MIRRORES:
            try:
                _datos = _up.urlencode({"data": consulta}).encode()
                _req = _ur.Request(_u, data=_datos)
                _req.add_header("User-Agent", UA)
                _req.add_header("Content-Type",
                                "application/x-www-form-urlencoded")
                with _ur.urlopen(_req, timeout=timeout) as _resp:
                    _txt = _resp.read().decode("utf-8", "replace") or "{}"
                    return json.loads(_txt)
            except Exception as exc:  # noqa: BLE001
                print("  [mapas] overpass fallo v%d (%s): %r"
                      % (_int + 1, _u[:30], exc))
        if _int == 0:
            _tm.sleep(1.5)
    return None


def _lineas_de_relacion(tags):
    """Saca el NUMERO de linea de una relacion route=bus/tram/train de OSM.

    En Buenos Aires las paradas NO traen `route_ref`: las lineas viven en las
    relaciones `route=bus`, con `ref` ("45", "8-5", "129AR") y un `name` tipo
    "Línea 45: Ciudad Universitaria → Remedios de Escalada".
    El `ref` puede traer el ramal pegado ("24-1", "50R"): se muestra el numero.
    """
    if not tags:
        return ""
    _ref = (tags.get("ref") or "").strip()
    _nom = (tags.get("name") or "").strip()
    # "8-5" -> "8"; "50R" -> "50"; "180x155" -> "180"; "129CR" -> "129"
    import re as _re
    _m = _re.match(r"^(\d{1,3})", _ref)
    if _m:
        return _m.group(1)
    # Sin ref usable: se intenta con el nombre ("Línea 45: ...").
    _m = _re.search(r"l[ií]nea\s*(\d{1,3})", _nom, _re.I)
    return _m.group(1) if _m else ""


_REFRESCANDO = set()


def _refrescando(clave):
    return clave in _REFRESCANDO


def _refrescar_atras(clave, ola, olo, dla, dlo, radio_m):
    """Recalcula en segundo plano y actualiza el cache. No bloquea."""
    import threading as _th
    _REFRESCANDO.add(clave)

    def _tarea():
        try:
            lineas_directas({"lat": ola, "lon": olo},
                            {"lat": dla, "lon": dlo},
                            radio_m=radio_m, _forzar=True)
        except Exception:  # noqa: BLE001
            pass
        finally:
            _REFRESCANDO.discard(clave)

    _th.Thread(target=_tarea, daemon=True).start()


def lineas_directas(origen, destino, radio_m=700, limite=6, _forzar=False):
    """QUE COLECTIVO/SUBTE TE LLEVA de origen a destino, SIN transbordo.

    Pedido de Leandro (29/11): *"el mapa me dice cuanto demora en colectivo pero
    sin mostrarme cuales son"*.

    COMO: se buscan las lineas de OSM (`route=bus|tram|subway|train`) que tengan
    una parada CERCA DEL ORIGEN **y** otra CERCA DEL DESTINO. Eso es,
    exactamente, "un colectivo que te lleva sin cambiar".
    Devuelve [{"linea","tipo","nombre","ramal"}] ordenado (subte primero).
    """
    if not origen or not destino:
        return []
    try:
        _ola, _olo = float(origen["lat"]), float(origen["lon"])
        _dla, _dlo = float(destino["lat"]), float(destino["lon"])
    except (KeyError, TypeError, ValueError):
        return []
    # CLAVE POR ZONA, NO POR PUNTO EXACTO (29/11): con 4 decimales (~11 m),
    # moverse 20 m invalidaba el cache y habia que esperar Overpass de nuevo.
    # Con 3 decimales (~110 m) la misma esquina reusa el resultado.
    # OJO: hay que redondear ANTES de armar la clave; si se formatea el float
    # original con %.3f, dos puntos distintos de la misma zona dan claves
    # distintas igual (el formato no agrupa, solo recorta el texto).
    _zo = (round(_ola, 3), round(_olo, 3))
    _zd = (round(_dla, 3), round(_dlo, 3))
    _ck = ("directas:%d:%.3f,%.3f->%.3f,%.3f"
           % (radio_m, _zo[0], _zo[1], _zd[0], _zd[1]))
    _c = None if _forzar else _cache_leer(_ck)
    # OJO (29/11): el cache guarda una LISTA de lineas, y la marca de "vacio"
    # es un DICT. Hay que distinguirlos: `_c.get(...)` sobre una lista tira
    # AttributeError y rompia TODAS las consultas con cache.
    if isinstance(_c, dict) and _c.get("_vacio_hasta"):
        if time.time() < _c["_vacio_hasta"]:
            return []
        _c = None
    if isinstance(_c, list) and _c:
        # STALE-WHILE-REVALIDATE (29/11): Overpass tarda 6-20 s por consulta y
        # a veces 40. Si YA hay un resultado para esta zona, se devuelve AL
        # INSTANTE y se refresca atras. Asi el mapa responde siempre rapido.
        if not _refrescando(_ck):
            _refrescar_atras(_ck, _ola, _olo, _dla, _dlo, radio_m)
        return _c
    # El radio va en metros. Un `around` de 700 m cubre "la parada de la esquina"
    # sin agarrar lineas de otro barrio.
    # CONSULTA EN DOS PASOS (29/11): la version anterior pedia las lineas que
    # tocan origen Y destino en UNA consulta; Overpass la resolvia con un
    # `rel(bn...)(bn...)` que tardaba **74 s** medidos en zonas con muchas
    # lineas -> "cuelga en el buscando transporte".
    # Ahora: (1) se piden las lineas de las paradas del ORIGEN (barato, ~2 s) y
    # (2) se filtra en PYTHON por las que tambien pasan cerca del DESTINO.
    # Para (2) alcanza con mirar los nodos de parada de esas relaciones, que
    # ya vienen en la misma respuesta.
    # PASO 1 (liviano): SOLO las lineas que pasan por las paradas del origen.
    # Medido (29/11): `out tags` = 76 KB en 5 s; con `out body` + los nodos
    # costaba 5 MB y 11 s. La diferencia es lo que hacia lento el mapa.
    # BBOX en vez de `around` (29/11): medido 5-8 s y 14 KB contra 10 s y 76 KB.
    # El bbox es un cuadrado que contiene el circulo del radio.
    _dlat = radio_m / 111000.0
    _dlon = radio_m / (111000.0 * max(0.2, __import__("math").cos(
        _ola * 0.0174533)))
    # SOLO `highway=bus_stop` (29/11, MEDIDO): con `nwr[public_transport~...]`
    # la misma zona tardaba **22 s**; asi tarda **5 s** y trae casi las mismas
    # lineas (145 vs 157). Esa diferencia era la lentitud del mapa.
    # El subte/tren se pierde en el filtro, pero las lineas de colectivo (lo
    # que el usuario pide) salen todas.
    _q = (
        "[out:json][timeout:12];"
        "node[highway=bus_stop](%.6f,%.6f,%.6f,%.6f)->.po;"
        "rel(bn.po)[route~\"^(bus|tram|light_rail)$\"]->.r;"
        ".r out tags;"
    ) % (_ola - _dlat, _olo - _dlon, _ola + _dlat, _olo + _dlon)
    # TOPE DURO de 25 s: si el espejo esta lento, se devuelve vacio y el texto
    # dice las lineas de la parada (mejor eso que 2 minutos de espera).
    # Tope interno 20 s: tiene que alcanzar para los 2 intentos (2 x ~7 s).
    # Con 10 s el reintento del 504 no llegaba a completarse y devolvia vacio.
    d = _con_limite(lambda: _overpass_post(_q, timeout=9), 20, None)
    if d is None:
        return []
    _orden_tipo = {"subway": 0, "light_rail": 1, "train": 2, "tram": 3, "bus": 4}
    out, vistos = [], set()
    _rels = [el for el in (d.get("elements") or [])
             if el.get("type") == "relation"]
    # PASO 2: ¿cuales de esas lineas pasan tambien cerca del DESTINO?
    # Se pide UNA sola vez, solo para las relaciones del paso 1 y solo sus
    # paradas (coordenadas, sin geometria ni tags): es liviano.
    _cerca_ids = set()
    if _rels:
        # TOPE DE RELACIONES: con 100+ relaciones esta consulta sola tarda 10 s.
        # Se mandan como maximo 40 (las primeras, que ya vienen ordenadas por
        # tipo: subte/tren antes que colectivo). Las que quedan afuera NO se
        # descartan: se muestran igual (mejor una de mas que ninguna).
        # Se piden las RELACIONES que tienen una parada cerca del destino y se
        # cruzan con las del origen. Es UNA consulta (4 s medidos) y devuelve
        # las relaciones directamente, sin mapear nodos a mano.
        _dlat2 = radio_m / 111000.0
        _dlon2 = radio_m / (111000.0 * max(0.2, __import__("math").cos(
            _dla * 0.0174533)))
        _q2 = ("[out:json][timeout:12];"
               "node[highway=bus_stop](%.6f,%.6f,%.6f,%.6f)->.pd;"
               "rel(bn.pd)[route~\"^(bus|tram|light_rail)$\"];"
               "out ids;"
               % (_dla - _dlat2, _dlo - _dlon2, _dla + _dlat2, _dlo + _dlon2))
        _d2 = _con_limite(lambda: _overpass_post(_q2, timeout=12), 14, None)
        for _e in ((_d2 or {}).get("elements") or []):
            if _e.get("type") == "relation" and _e.get("id"):
                _cerca_ids.add(_e["id"])
    for el in _rels:
        t = el.get("tags") or {}
        _num = _lineas_de_relacion(t)
        if not _num:
            continue
        # Si el paso 2 funciono, se exige que la linea llegue al destino.
        # Si fallo (None), NO se descarta: mejor mostrar la linea de mas que
        # decir "no hay ninguna" cuando el servidor no contesto.
        # FILTRAR SIEMPRE que el paso 2 haya respondido (29/11). Antes habia
        # un `len(_rels) <= 40` "por las dudas": con 145 relaciones NO filtraba
        # NADA y devolvia las 145 lineas como "te llevan directo" cuando en
        # realidad solo 2 llegaban al destino. Leandro: *"me tira varias
        # alternativas"* (que no iban).
        if _cerca_ids and el.get("id") not in _cerca_ids:
            continue
        _tipo = (t.get("route") or "bus").lower()
        # La misma linea suele venir en los DOS sentidos (ida y vuelta): se
        # deduplica por numero+tipo y se queda la primera.
        _k = (_tipo, _num)
        if _k in vistos:
            continue
        vistos.add(_k)
        _nom = (t.get("name") or "").strip()
        # "Línea 45: Ciudad Universitaria → Remedios de Escalada" -> ramal
        _ramal = ""
        if ":" in _nom:
            _ramal = _nom.split(":", 1)[1].strip()[:60]
        out.append({"linea": _num, "tipo": _tipo, "nombre": _nom[:80],
                    "ramal": _ramal,
                    "desde": (t.get("from") or "")[:40],
                    "hasta": (t.get("to") or "")[:40]})
    out.sort(key=lambda x: (_orden_tipo.get(x["tipo"], 9),
                            int(x["linea"]) if x["linea"].isdigit() else 999))
    out = out[:limite]
    # El VACIO se guarda con VENCIMIENTO CORTO (29/11): antes no se guardaba
    # nunca, asi que cada pedido volvia a golpear a Overpass (19 s) y el mapa
    # parecia colgado. Ahora se guarda 3 minutos: si fue un 504 pasajero, se
    # recupera solo; si de verdad no hay lineas, no se martilla el servidor.
    _cache_guardar(_ck, out if out else {"_vacio_hasta": time.time() + 180})
    return out


def _dist_m(a, b):
    """Distancia en metros entre dos puntos {lat,lon} (plana, sobra a esta escala)."""
    import math as _m
    dy = (a["lat"] - b["lat"]) * 111320.0
    dx = (a["lon"] - b["lon"]) * 111320.0 * _m.cos(a["lat"] * 0.0174533)
    return _m.hypot(dx, dy)


def _rels_de_linea(linea, origen, radio_grado=0.12):
    """IDs de las relaciones `route=bus` de una linea, cerca del origen.

    Se busca por `ref` en un bbox alrededor del origen (no en toda la ciudad)
    para que Overpass no tarde 30 s.
    """
    try:
        _la, _lo = float(origen["lat"]), float(origen["lon"])
    except (KeyError, TypeError, ValueError):
        return []
    _r = radio_grado
    # OJO (29/11): el `ref` de OSM NO es solo el numero. La linea 8 es `8A`
    # (Aeroparque -> Ezeiza) y `8-5` (Ex 5); la 50 es `50R`; la 129 es `129CR`.
    # Con `ref="8"` EXACTO no encontraba NADA -> la linea salia en la lista de
    # "te llevan directo" pero SIN recorrido.
    # Se busca por PREFIJO exigiendo que despues del numero venga el final o
    # algo que no sea otro digito: `^8($|[^0-9])` matchea "8", "8A", "8-5" y
    # NO matchea "80", "85" ni "87".
    _q = ('[out:json][timeout:20];'
          'rel[route~"^(bus|tram|subway|train|light_rail)$"]'
          '[ref~"^%s($|[^0-9])"]'
          '(%.5f,%.5f,%.5f,%.5f);out ids;'
          % (linea, _la - _r, _lo - _r, _la + _r, _lo + _r))
    d = _overpass_post(_q, timeout=20)
    if not d:
        return []
    return [e["id"] for e in (d.get("elements") or []) if e.get("id")]


def _nombre_parada(lat, lon, radio_m=40):
    """NOMBRE del nodo de parada ("Metrobús 9 de Julio"), como RESPALDO.

    Se usa solo cuando `_esquina_parada` no encontro calles (una parada en medio
    de una avenida, sin cruce cerca). Es peor que la esquina, pero ubica mas
    que decir "a 284 m".
    OJO (29/11): esta funcion se habia PERDIDO al reescribir el bloque de
    esquinas, y `_punto_parada` la seguia llamando -> `NameError` silencioso
    que hacia que la linea 8 no devolviera recorrido y el mapa mostrara una
    sola linea de las dos ("me tira las lineas sin decirme que recorrido").
    """
    _ck = "nomparada:%.5f,%.5f" % (lat, lon)
    _c = _cache_leer(_ck)
    if _c is not None:
        return _c.get("n") or ""
    _q = ('[out:json][timeout:15];'
          'node(around:%d,%.6f,%.6f)[public_transport~"stop|platform"];'
          'out tags;' % (int(radio_m), lat, lon))
    d = _overpass_post(_q, timeout=15)
    _nom = ""
    for e in ((d or {}).get("elements") or []):
        _n = ((e.get("tags") or {}).get("name") or "").strip()
        if _n:
            _nom = _n[:60]
            break
    _cache_guardar(_ck, {"n": _nom})
    return _nom


def _punto_parada(nodo, dist_m):
    """Datos de una parada para mostrar: ESQUINA + nombre de la parada + metros.

    La esquina manda ("9 de Julio y Tucumán"). Si no se pudo sacar, se usa el
    nombre de la parada (peor, pero mejor que nada).
    """
    _la, _lo = nodo["lat"], nodo["lon"]
    _esq = _esquina_parada(_la, _lo)
    _nom = "" if _esq else _nombre_parada(_la, _lo)
    return {"lat": _la, "lon": _lo, "dist_m": int(dist_m),
            "esquina": _esq, "nombre": _nom,
            # `donde` es LO QUE SE MUESTRA: la esquina si hay, si no el nombre.
            "donde": _esq or _nom}


def _esquina_parada(lat, lon, radio_m=45):
    """LA ESQUINA de una parada, tipo "9 de Julio y Tucumán".

    POR QUE (29/11): lo que devolvia antes era el `name` de la parada, que en
    CABA es el nombre de UNA calle ("Avenida Presidente Roque Sáenz Peña") o de
    la estacion ("Metrobús 9 de Julio"). Leandro, tres veces: *"que me diga
    donde subir y hasta donde pero con las esquinas precisas"*. Para pararse en
    la calle sirve el CRUCE, no el nombre de la parada.

    COMO: se piden las CALLES (`highway=*` con `name`) a <45 m del punto. Un
    cruce devuelve 2+ calles; se descartan las que no son calles (paradas,
    plazas, teatros, estaciones: `highway` no matchea esas) y se arma
    "<calle A> y <calle B>".

    Devuelve "" si no encontro dos calles (mejor vacio que una calle sola, que
    no ubica a nadie).
    """
    _ck = "esquina:%.5f,%.5f" % (lat, lon)
    _c = _cache_leer(_ck)
    if _c is not None:
        _v = _c.get("_vacio_hasta")
        if _v and time.time() >= _v:
            _c = None      # vencio: se vuelve a preguntar
        else:
            return _c.get("e") or ""
    # `out geom`: hace falta la geometria para saber QUE CALLE PASA MAS CERCA.
    # Con `out tags` el orden es arbitrario y en una esquina de avenida podia
    # elegir la paralela en vez de la transversal.
    _q = ('[out:json][timeout:20];'
          'way(around:%d,%.6f,%.6f)[highway][name];out geom;'
          % (int(radio_m), lat, lon))
    d = _overpass_post(_q, timeout=20)
    _pt = {"lat": lat, "lon": lon}
    _cands = []
    for e in ((d or {}).get("elements") or []):
        _t = e.get("tags") or {}
        _n = (_t.get("name") or "").strip()
        if not _n:
            continue
        # SOLO CALLES DE VERDAD. Se usa una LISTA BLANCA de tipos de via: con
        # lista negra se colaba el Metrobus ("Metrobús 9 de Julio (Sur)"), que
        # en OSM es `highway=platform`/`service` y terminaba como si fuera la
        # calle del cruce.
        _hw = (_t.get("highway") or "").lower()
        if _hw not in ("motorway", "trunk", "primary", "secondary", "tertiary",
                       "unclassified", "residential", "living_street",
                       "pedestrian", "motorway_link", "trunk_link",
                       "primary_link", "secondary_link", "tertiary_link"):
            continue
        # Y se descarta lo que se llama como una parada/estacion aunque el tipo
        # sea de calle (en CABA hay plataformas de metrobus con esos tags).
        if "metrobus" in _n.lower() or "metrobús" in _n.lower():
            continue
        _dmin = 9999.0
        for p in (e.get("geometry") or []):
            try:
                _dmin = min(_dmin, _dist_m(_pt, {"lat": p["lat"],
                                                 "lon": p["lon"]}))
            except (KeyError, TypeError):
                continue
        _cands.append((_dmin, _n))
    # ORDENAR POR DISTANCIA REAL: las dos primeras son el cruce.
    _cands.sort(key=lambda x: x[0])
    calles, vistos = [], set()
    for _dd, _n in _cands:
        _k = _n.lower()
        if _k in vistos:
            continue
        vistos.add(_k)
        calles.append(_n)
    # Un cruce tiene al menos DOS calles. Si hay UNA sola, no es una esquina:
    # se devuelve esa calle (sirve: "sobre Av. Costanera") y el que llama la
    # usa tal cual. Solo si no hay NINGUNA se devuelve vacio.
    # Ejemplo real: la parada de Aeroparque esta sobre la Costanera, sin cruce
    # cerca; decir "Avenida Costanera Rafael Obligado" ES la ubicacion.
    if not calles:
        # NO se cachea el vacio PARA SIEMPRE (29/11): si Overpass fallo, esa
        # parada quedaba sin esquina en todos los pedidos siguientes (se veia
        # "sube: Lima" en vez de "Av. de Mayo y Salta"). Se guarda 10 minutos.
        _cache_guardar(_ck, {"e": "", "_vacio_hasta": time.time() + 600})
        return ""
    _corto = lambda n: n.replace("Avenida ", "Av. ").replace("avenida ", "Av. ")
    if len(calles) >= 2:
        _e = "%s y %s" % (_corto(calles[0]), _corto(calles[1]))
    else:
        # Una sola calle: se dice "sobre <calle>" para que se lea como una
        # ubicacion y no como una esquina inventada.
        _e = "sobre %s" % _corto(calles[0])
    _cache_guardar(_ck, {"e": _e})
    return _e


def _con_limite(fn, segundos, defecto=None):
    """Corre `fn()` con un LIMITE DURO de tiempo. Devuelve `defecto` si se pasa.

    POR QUE (29/11): un tope "entre llamadas" no alcanza: UNA sola consulta
    puede tardar 70 s y el pedido quedaba colgado ("cuelga en el buscando
    transporte"). Y **SIGALRM no sirve**: el servidor atiende en varios HILOS y
    `signal` solo funciona en el hilo principal (en los demas tira ValueError
    y el tope no se aplicaba nunca).
    Se usa un HILO aparte con `join(timeout)`: funciona en cualquier hilo.
    El hilo que queda colgado es daemon, no frena el proceso.
    """
    import threading as _th

    _caja = {}

    def _correr():
        try:
            _caja["r"] = fn()
        except Exception as _e:  # noqa: BLE001
            _caja["e"] = _e

    _t = _th.Thread(target=_correr, daemon=True)
    _t.start()
    _t.join(float(segundos))
    if _t.is_alive():
        print("  [mapas] corte por tiempo (%ds)" % segundos)
        return defecto
    if "e" in _caja:
        print("  [mapas] error dentro del limite: %r" % (_caja["e"],))
        return defecto
    return _caja.get("r")


def recorridos_varias(lineas, origen, destino, radio_m=900, max_puntos=400):
    """TRAZA VARIAS LINEAS EN UNA SOLA CONSULTA.

    POR QUE (29/11): `recorrido_linea` hace una consulta pesada por linea
    (`out geom` de ~130 KB). Con 6 lineas eran 6 x ~20 s = 2 MINUTOS, y el mapa
    se quedaba "trazando" (Leandro: *"es muy lento cuando hay varias lineas"*).
    Medido: 3 relaciones en UNA consulta = 11 s y 400 KB, contra 3 x 20 s.

    Devuelve {linea: {puntos, sube, baja, km, rel, nombre}} con las que pudo.
    """
    if not (lineas and origen and destino):
        return {}
    _res = {}
    # 1) IDs de relacion de TODAS las lineas en UNA consulta (29/11): antes se
    #    hacia `_rels_de_linea` por linea = 6 consultas de ~5 s = 30 s solo
    #    para saber los IDs.
    _ckr_all = "relsids_all:%.3f,%.3f" % (round(origen["lat"], 3),
                                          round(origen["lon"], 3))
    _mapa_ids = _cache_leer(_ckr_all)
    # QUE FALTEN LINEAS (29/11): la clave es por ZONA, asi que si el cache se
    # armo con 2 lineas, despues pidiendo 6 solo encontraba 2 y las otras 4
    # quedaban SIN recorrido para siempre. Ahora se completa lo que falte.
    _faltan_ln = [l for l in lineas
                  if not (isinstance(_mapa_ids, dict) and _mapa_ids.get(l))]
    if not isinstance(_mapa_ids, dict) or _faltan_ln:
        _ola, _olo = float(origen["lat"]), float(origen["lon"])
        _rg = 0.20
        _pedir = _faltan_ln if (isinstance(_mapa_ids, dict)
                                and _mapa_ids) else list(lineas)
        _patron = "|".join("^%s($|[^0-9])" % _l for _l in _pedir)
        _q = ('[out:json][timeout:20];'
              'rel[route~"^(bus|tram|subway|train|light_rail)$"]'
              '[ref~"%s"](%.5f,%.5f,%.5f,%.5f);out tags;'
              % (_patron, _ola - _rg, _olo - _rg, _ola + _rg, _olo + _rg))
        _d0 = _con_limite(lambda: _overpass_post(_q, timeout=18), 20, None)
        _nuevo = dict(_mapa_ids) if isinstance(_mapa_ids, dict) else {}
        for _e in ((_d0 or {}).get("elements") or []):
            _n = _lineas_de_relacion(_e.get("tags") or {})
            if _n:
                _nuevo.setdefault(_n, []).append(_e.get("id"))
        if _nuevo:
            _mapa_ids = _nuevo
            _cache_guardar(_ckr_all, _mapa_ids)
    # 3 relaciones por linea: la 8 tiene `8`, `8-5` (Ex 5) y `8A` (Aeroparque).
    # Con 2 solo agarraba los "Ex 5", que NO van al aeropuerto, y la linea
    # aparecia en la lista pero sin recorrido.
    _por_linea = {_ln: (_mapa_ids or {}).get(_ln, [])[:3] for _ln in lineas}
    _por_linea = {k: v for k, v in _por_linea.items() if v}
    if not _por_linea:
        return _res
    # 2) UNA consulta con TODAS las relaciones juntas (tope 24: mas de eso
    #    pesa demasiado y Overpass corta).
    _todos = []
    for _ids in _por_linea.values():
        _todos.extend(_ids)
    _todos = list(dict.fromkeys(_todos))[:24]
    _d = _con_limite(
        lambda: _overpass_post('[out:json][timeout:20];rel(id:%s);out geom;'
                               % ",".join(str(i) for i in _todos), timeout=22),
        24, None)
    if not _d:
        return _res
    # 3) Se procesa cada relacion igual que en `recorrido_linea`.
    _rel_de = {}
    for _ln, _ids in _por_linea.items():
        for _i in _ids:
            _rel_de[_i] = _ln
    for rel in (_d.get("elements") or []):
        _ln = _rel_de.get(rel.get("id"))
        if not _ln:
            continue
        _cand = _armar_recorrido(rel, origen, destino, radio_m, max_puntos)
        if not _cand:
            continue
        # Se queda el MAS CORTO por linea (ramales que dan la vuelta entera).
        _ant = _res.get(_ln)
        if _ant is None or _cand["km"] < _ant["km"]:
            _cand["linea"] = _ln
            _res[_ln] = _cand
    return _res


def _armar_recorrido(rel, origen, destino, radio_m=900, max_puntos=400):
    """Arma el trozo de UNA relacion (el cuerpo de `recorrido_linea`)."""
    _m = rel.get("members") or []
    pts = []
    for x in _m:
        if x.get("type") != "way":
            continue
        for p in (x.get("geometry") or []):
            q = {"lat": p["lat"], "lon": p["lon"]}
            if not pts or _dist_m(pts[-1], q) > 0.5:
                pts.append(q)
    par = [x for x in _m if x.get("type") == "node" and x.get("lat")
           and x.get("role") in ("stop", "stop_entry_only")]
    if len(pts) < 20 or len(par) < 4:
        return None
    _io = min(range(len(par)), key=lambda i: _dist_m(origen, par[i]))
    _idd = min(range(len(par)), key=lambda i: _dist_m(destino, par[i]))
    _d_sub = _dist_m(origen, par[_io])
    _d_baj = _dist_m(destino, par[_idd])
    if _io == _idd or _d_sub > radio_m or _d_baj > radio_m:
        return None
    _ip = min(range(len(pts)), key=lambda i: _dist_m(par[_io], pts[i]))
    _fp = min(range(len(pts)), key=lambda i: _dist_m(par[_idd], pts[i]))
    if _ip == _fp:
        return None
    _inv = _ip > _fp
    trozo = pts[min(_ip, _fp):max(_ip, _fp) + 1]
    if _inv:
        trozo = list(reversed(trozo))
    if len(trozo) > max_puntos:
        _paso = len(trozo) / float(max_puntos)
        trozo = [trozo[int(i * _paso)] for i in range(max_puntos - 1)]
        trozo.append(pts[max(_ip, _fp)])
    _km = sum(_dist_m(trozo[i], trozo[i + 1])
              for i in range(len(trozo) - 1)) / 1000.0
    return {
        "puntos": [[round(p["lat"], 6), round(p["lon"], 6)] for p in trozo],
        "sube": _punto_parada(par[_io], _d_sub),
        "baja": _punto_parada(par[_idd], _d_baj),
        "km": round(_km, 1),
        "rel": rel.get("id"),
        "nombre": ((rel.get("tags") or {}).get("name") or "")[:80],
    }


def recorrido_linea(linea, origen, destino, radio_m=900, max_puntos=400):
    """EL RECORRIDO REAL de la linea, desde la parada donde SUBIS hasta donde BAJAS.

    Pedido de Leandro (29/11): *"me tiene que trazar la linea con el recorrido
    que haria, donde tomarlo y hasta donde"*.

    COMO: la relacion `route=bus` de OSM trae (a) los WAYS con la geometria de
    la calle por donde va y (b) los NODOS de parada en orden. Se arma UNA
    polilinea con los ways, se ubica la parada mas cercana al origen y la mas
    cercana al destino, y se RECORTA entre esos dos puntos.
    Si la parada de subida queda DESPUES de la de bajada, esa relacion va al
    revés: se usa la otra (ida/vuelta) o se invierte el trozo.

    Devuelve {"puntos": [[lat,lon],...], "sube": {...}, "baja": {...},
              "km": x, "rel": id} o None.
    """
    if not (origen and destino and linea):
        return None
    # OJO: la clave lleva VERSION. Si se agrega un dato nuevo al recorrido
    # (como los nombres de esquina del 29/11) y la clave no cambia, los
    # recorridos viejos se sirven del cache SIN el dato nuevo y parece que el
    # cambio no funciono.
    _ck = ("recorrido3:%s:%.4f,%.4f->%.4f,%.4f"
           % (linea, origen["lat"], origen["lon"],
              destino["lat"], destino["lon"]))
    _c = _cache_leer(_ck)
    if _c is not None:
        return None if _c.get("vacio") else _c
    _ids = _rels_de_linea(linea, origen)
    if not _ids:
        # Se cachea el FALLO: si la linea no esta en OSM, repetir la busqueda
        # cuesta 20 s y siempre da lo mismo (fue lo que hacia tardar 78 s).
        _cache_guardar(_ck, {"vacio": True})
        return None
    # TOPE DURO (29/11): con 10 relaciones `out geom` pesa MEGAS y colgaba el
    # pedido entero (medido: se paso de 250 s). Se limita a las 4 primeras
    # relaciones (alcanza: son ida/vuelta de la misma linea) y 20 s.
    _ids = _ids[:4]
    d = _con_limite(
        lambda: _overpass_post('[out:json][timeout:15];rel(id:%s);out geom;'
                               % ",".join(str(i) for i in _ids), timeout=18),
        20, None)
    if not d:
        return None
    _mejor = None
    for rel in (d.get("elements") or []):
        _m = rel.get("members") or []
        # 1) LA POLILINEA: solo los ways, en el orden en que vienen.
        pts = []
        for x in _m:
            if x.get("type") != "way":
                continue
            for p in (x.get("geometry") or []):
                q = {"lat": p["lat"], "lon": p["lon"]}
                if not pts or _dist_m(pts[-1], q) > 0.5:
                    pts.append(q)
        # 2) LAS PARADAS, en orden de recorrido.
        par = [x for x in _m if x.get("type") == "node" and x.get("lat")
               and x.get("role") in ("stop", "stop_entry_only")]
        if len(pts) < 20 or len(par) < 4:
            continue
        # 3) Donde subir y donde bajar = la parada mas cercana a cada punta.
        _io = min(range(len(par)), key=lambda i: _dist_m(origen, par[i]))
        _idd = min(range(len(par)), key=lambda i: _dist_m(destino, par[i]))
        _d_sub = _dist_m(origen, par[_io])
        _d_baj = _dist_m(destino, par[_idd])
        if _io == _idd or _d_sub > radio_m or _d_baj > radio_m:
            continue
        # 4) Ubicar esas paradas DENTRO de la polilinea.
        _ip = min(range(len(pts)), key=lambda i: _dist_m(par[_io], pts[i]))
        _fp = min(range(len(pts)), key=lambda i: _dist_m(par[_idd], pts[i]))
        if _ip == _fp:
            continue
        # Si la de subida queda despues, el trozo se toma al reves.
        _inv = _ip > _fp
        trozo = pts[min(_ip, _fp):max(_ip, _fp) + 1]
        if _inv:
            trozo = list(reversed(trozo))
        # 5) Recorte por si la polilinea viene larga (no mandar 5000 puntos).
        if len(trozo) > max_puntos:
            _paso = len(trozo) / float(max_puntos)
            trozo = [trozo[int(i * _paso)] for i in range(max_puntos - 1)]
            trozo.append(pts[max(_ip, _fp)])
        _km = sum(_dist_m(trozo[i], trozo[i + 1])
                  for i in range(len(trozo) - 1)) / 1000.0
        _cand = {
            "puntos": [[round(p["lat"], 6), round(p["lon"], 6)] for p in trozo],
            # CON NOMBRE DE ESQUINA (29/11): sin esto el mapa decia
            # "subí a 284 m", que no dice DONDE.
            "sube": _punto_parada(par[_io], _d_sub),
            "baja": _punto_parada(par[_idd], _d_baj),
            "km": round(_km, 1),
            "rel": rel.get("id"),
            "nombre": ((rel.get("tags") or {}).get("name") or "")[:80],
        }
        # Se queda el recorrido MAS CORTO que una las dos puntas: es el que
        # menos vueltas da (hay ramales que dan la vuelta entera).
        if _mejor is None or _cand["km"] < _mejor["km"]:
            _mejor = _cand
    # Se guarda TAMBIEN cuando no hubo resultado (`{"vacio": True}`): evita
    # reintentar la linea que no traza en CADA pedido.
    _cache_guardar(_ck, _mejor if _mejor else {"vacio": True})
    return _mejor


def lineas_en_paradas(origen, radio_m=450, limite=12):
    """LINEAS REALES de las paradas cercanas (no solo el nombre de la parada).

    POR QUE (29/11): `_paradas_nominatim` devuelve el nombre ("Mitre y Paraná")
    pero **`lineas` vacio**, porque en Argentina OSM no usa `route_ref` en la
    parada: las lineas estan en las relaciones `route=*`. Sin esto el mapa
    decia "Parada Mitre y Paraná" y NUNCA QUE COLECTIVO TOMAR.
    """
    if not origen:
        return []
    try:
        _la, _lo = float(origen["lat"]), float(origen["lon"])
    except (KeyError, TypeError, ValueError):
        return []
    _ck = "lineasparada:%d:%.4f,%.4f" % (radio_m, _la, _lo)
    _c = _cache_leer(_ck)
    if _c is not None:
        return _c
    # GTFS LOCAL PRIMERO (30/11): Overpass tarda hasta 15 s y en Madrid el
    # indice local ya sabe que lineas pasan. Es instantaneo y oficial.
    try:
        import gtfs_ba as _gl
        _ci = _gl.ciudad_de(_la, _lo)
        if _gl.hay_datos(_ci):
            _nums = _gl.lineas_que_pasan(_la, _lo, radio_m, _ci) or []
            if _nums:
                _out = []
                for _n in _nums:
                    _out.append({"linea": _n, "tipo": "bus",
                                 "nombre": "Linea " + _n})
                _out = _out[:limite]
                _cache_guardar(_ck, _out)
                return _out
    except Exception as _egl:  # noqa: BLE001
        print("  [lineas gtfs] %r" % (_egl,))
    _q = (
        "[out:json][timeout:25];"
        "(node[highway=bus_stop](around:%d,%.6f,%.6f);"
        " node[public_transport=platform](around:%d,%.6f,%.6f);"
        " node[railway=station](around:%d,%.6f,%.6f);"
        " node[railway=subway_entrance](around:%d,%.6f,%.6f);"
        ")->.p;"
        "rel(bn.p)[route~\"^(bus|tram|subway|train|light_rail)$\"];"
        "out tags;"
    ) % (radio_m, _la, _lo, radio_m, _la, _lo, radio_m, _la, _lo,
         radio_m, _la, _lo)
    # TOPE DURO (29/11): medido 72,7 s en una zona con muchas lineas, y sin
    # tope colgaba el pedido entero (lo llamaba `alternativas`).
    d = _con_limite(lambda: _overpass_post(_q, timeout=14), 15, None)
    if d is None:
        return []
    _orden_tipo = {"subway": 0, "light_rail": 1, "train": 2, "tram": 3, "bus": 4}
    out, vistos = [], set()
    for el in (d.get("elements") or []):
        t = el.get("tags") or {}
        _num = _lineas_de_relacion(t)
        if not _num:
            continue
        _tipo = (t.get("route") or "bus").lower()
        _k = (_tipo, _num)
        if _k in vistos:
            continue
        vistos.add(_k)
        out.append({"linea": _num, "tipo": _tipo,
                    "nombre": (t.get("name") or "")[:80]})
    out.sort(key=lambda x: (_orden_tipo.get(x["tipo"], 9),
                            int(x["linea"]) if x["linea"].isdigit() else 999))
    out = out[:limite]
    _cache_guardar(_ck, out)
    return out


def ciudad_de(lat, lon):
    """La ciudad del GTFS a la que corresponden esas coordenadas."""
    try:
        import gtfs_ba as _gc
        return _gc.ciudad_de(lat, lon)
    except Exception:  # noqa: BLE001
        return None


def _nombre_medio(tipo, ciudad=""):
    """Como se nombra el medio: 'el metro' en Madrid, 'el colectivo' en CABA."""
    if tipo in ("subway", "light_rail"):
        return "el metro" if ciudad == "madrid" else "el subte"
    if tipo == "train":
        return "el tren"
    return "el colectivo"


def _caminata(origen, destino, max_osrm_m=1200):
    """Geometria de la caminata. Si es CORTA, linea recta (instantaneo).

    Pedido de Leandro: *"el asunto es que muestre rapido"*. Medido: cada
    `puntos_ruta(..., "foot")` cuesta ~0,56 s contra OSRM, y `pasos_viaje`
    arma hasta 8 viajes -> 2 caminatas por viaje = varios segundos. Para un
    tramo de 300 m la recta alcanza y no se nota.
    """
    try:
        _d = _dist_km(origen, destino)
    except Exception:  # noqa: BLE001
        _d = 0
    if _d * 1000 <= max_osrm_m:
        return [[float(origen["lat"]), float(origen["lon"])],
                [float(destino["lat"]), float(destino["lon"])]]
    return puntos_ruta(origen, destino, "foot")


def _geo_tramo(rec, sube, baja):
    """Geometria para dibujar el tramo, AUDITADA antes de usarse.

    Leandro: *"aplica eso a cualquier dibujo mal armado en el lugar que sea"*.
    Una geometria es VALIDA solo si:
      1) arranca y termina cerca de las paradas reales (<= 250 m), y
      2) no se va lejos: no mas de 3x la distancia recta entre paradas.
    Si no cumple (el GTFS tiene shapes de OTRO ramal: la 57 pasaba a 4,5 km),
    se usa la RECTA entre las paradas reales: corta y honesta. Nunca se dibuja
    un rodeo inventado.
    """
    pts = (rec or {}).get("puntos") or []
    if len(pts) > 1 and sube and baja:
        try:
            _ps = {"lat": float(sube["lat"]), "lon": float(sube["lon"])}
            _pb = {"lat": float(baja["lat"]), "lon": float(baja["lon"])}
            _p0 = {"lat": float(pts[0][0]), "lon": float(pts[0][1])}
            _p1 = {"lat": float(pts[-1][0]), "lon": float(pts[-1][1])}
            _recta = _dist_km(_ps, _pb) or 0.001
            _largo = sum(_dist_km({"lat": pts[i][0], "lon": pts[i][1]},
                                  {"lat": pts[i + 1][0], "lon": pts[i + 1][1]})
                         for i in range(len(pts) - 1))
            # El punto del shape no coincide EXACTO con la parada (el shape
            # pasa por la calle, la parada esta en la vereda): 700 m de margen
            # es realista. Lo que importa es que NO sea otra parte de la ciudad
            # (la 57 fallaba por 4500 m).
            _ok_puntas = (_dist_km(_p0, _ps) <= 0.7
                          and _dist_km(_p1, _pb) <= 0.7)
            # El largo: 3x la recta es generoso pero deja pasar vueltas reales
            # (una avenida de mano unica, un puente). Lo que corta es el absurdo.
            _ok_largo = _largo <= _recta * 3.0 + 0.5
            if _ok_puntas and _ok_largo:
                return pts
            print("  [geo-audit] descarto geometria: puntas %.2f/%.2f km, "
                  "largo %.1f vs recta %.1f -> uso la recta"
                  % (_dist_km(_p0, _ps), _dist_km(_p1, _pb), _largo, _recta))
        except Exception as _eg:  # noqa: BLE001
            print("  [geo-audit] %r" % (_eg,))
    elif len(pts) > 1:
        return pts
    # Sin shape valido: la recta entre las dos paradas REALES del viaje.
    try:
        if sube and baja:
            return [[float(sube["lat"]), float(sube["lon"])],
                    [float(baja["lat"]), float(baja["lon"])]]
    except Exception:  # noqa: BLE001
        pass
    return []


def _pasos_de_linea(origen, destino, linea, radio_m=700, ciudad=None,
                    tipo="bus"):
    """Los 3 pasos (caminar / bondi / caminar) de UNA linea. None si no sirve."""
    try:
        import gtfs_ba as _g
    except Exception:  # noqa: BLE001
        return None
    _sube = _g.parada_mas_cercana(origen["lat"], origen["lon"], linea, radio_m,
                                  ciudad)
    _baja = _g.parada_mas_cercana(destino["lat"], destino["lon"], linea,
                                  radio_m, ciudad,
                                  destino.get("nombre") or "")
    if not _sube or not _baja:
        return None
    pasos = []
    # 1) CAMINAR HASTA LA PARADA (OSRM a pie, con geometria para el mapa).
    _w1 = _caminata(origen, _sube)
    _m1 = 0
    if _w1:
        _m1 = int(round(_dist_km(origen, _sube) / 5.0 * 60))  # 5 km/h
        pasos.append({"tipo": "caminar", "texto":
                      "Caminá %d m hasta %s (%d min a pie)" % (
                          _sube["dist_m"], _sube["nombre"], max(1, _m1)),
                      "dist": "%d m" % _sube["dist_m"],
                      "lat": _sube["lat"], "lon": _sube["lon"],
                      "ruta": _w1, "min": max(1, _m1)})
    # 2) EL BONDI + EN CUANTOS MINUTOS PASA (GTFS programado).
    _hs = _g.horarios_en_parada(_sube["lat"], _sube["lon"], linea,
                                radio_m=120, limite=1, ciudad=ciudad)
    if not _hs:
        # Estaciones grandes (metro de Madrid): la parada de la linea puede
        # estar a 300 m dentro de la misma estacion.
        _hs = _g.horarios_en_parada(_sube["lat"], _sube["lon"], linea,
                                    radio_m=500, limite=1, ciudad=ciudad)
    _espera = None
    _hora = ""
    _fuera_servicio = False
    if _hs:
        _espera = _hs[0]["seg"] // 60
        _hora = _hs[0]["hora"]
        # FUERA DE SERVICIO (08/12). Leandro: *"pasa en 87 minutos"* en la
        # linea 57 a las 3 de la mañana: el primer pase es el de MAÑANA. Un
        # numero asi no es informacion util. Se marca y el texto avisa.
        if _espera > 90:
            _fuera_servicio = True
    _rec = _g.recorrido(linea, origen, destino, radio_m, ciudad,
                        destino.get("nombre") or "")
    # PARADA REAL DEL RECORRIDO (08/12). `recorrido` puede haber tenido que
    # buscar la parada con MAS radio; si el paso usa la de antes, la distancia
    # caminando queda mal (decia "Caminá 130 m" con la parada a 1261 m: el
    # "trayecto ridiculo" de la linea 57). Se sincroniza con la del recorrido.
    if _rec and _rec.get("sube"):
        _sube = dict(_sube or {}, **{
            "lat": _rec["sube"]["lat"], "lon": _rec["sube"]["lon"],
            "nombre": _rec["sube"]["nombre"],
            "dist_m": _rec["sube"].get("dist_m") or _sube.get("dist_m")})
    if _rec and _rec.get("baja"):
        _baja = dict(_baja or {}, **{
            "lat": _rec["baja"]["lat"], "lon": _rec["baja"]["lon"],
            "nombre": _rec["baja"]["nombre"],
            "dist_m": _rec["baja"].get("dist_m") or _baja.get("dist_m")})
    _min_bondi = None
    # DISTANCIA DEL TRAMO: la del recorrido del GTFS, PERO saneada.
    # OJO (08/12): `recorrido` a veces empareja mal las paradas y devuelve un
    # km enorme (o el viaje entero). Leandro: *"confunde metros con minutos"*:
    # veia "38 min de viaje" en un tramo de 2 km. El km del tramo no puede ser
    # mas grande que la distancia en linea recta entre subida y bajada por un
    # factor absurdo: si lo supera, se usa la recta.
    _km_tramo = (_rec or {}).get("km") or 0
    try:
        _recta = _dist_km(_sube, _baja)
    except Exception:  # noqa: BLE001
        _recta = 0
    if _recta and (_km_tramo <= 0 or _km_tramo > _recta * 2.5 + 0.5):
        _km_tramo = _recta
    if _km_tramo:
        # VELOCIDAD SEGUN EL MEDIO: el subte no sufre transito (30 km/h), el
        # bondi usa la velocidad REAL medida en la ciudad.
        _v = vel_del_medio(tipo, origen, destino)
        _min_bondi = max(1, int(round(_km_tramo / _v * 60)))
    _txt_bondi = "Tomá %s %s en %s" % (_nombre_medio(tipo, ciudad), linea,
                                       _sube["nombre"])
    # HORA REAL del pase (GTFS, hora de Buenos Aires) + cuanto falta.
    # Leandro: *"que diga horarios los reales en lugar de en 2 minutos"*.
    if _espera is not None:
        _hora_txt = (" a las %s" % _hora) if _hora else ""
        if _espera < 1:
            _txt_bondi += " · pasa ahora%s" % _hora_txt
        elif _espera == 1:
            _txt_bondi += " · pasa en 1 minuto%s" % _hora_txt
        elif _espera > 90:
            # FUERA DE SERVICIO (08/12): el primer pase es el de mañana. Decir
            # "pasa en 197 minutos" es peor que no decir nada.
            _txt_bondi += " · fuera de servicio ahora"
        else:
            _txt_bondi += " · pasa en %d minutos%s" % (_espera, _hora_txt)
    _txt_bondi += " y bajate en %s" % _baja["nombre"]
    if _min_bondi:
        _txt_bondi += " (%d min de viaje)" % _min_bondi
    pasos.append({"tipo": "bondi", "texto": _txt_bondi,
                  "linea": linea, "medio": tipo,
                  "espera_min": _espera, "hora": _hora,
                  "lat": _sube["lat"], "lon": _sube["lon"],
                  "ruta": _geo_tramo(_rec, _sube, _baja),
                  "min": _min_bondi})
    # 3) CAMINAR DESDE LA PARADA AL DESTINO.
    _w2 = _caminata(_baja, destino)
    if _w2:
        _m2 = int(round(_dist_km(_baja, destino) / 5.0 * 60))
        pasos.append({"tipo": "caminar", "texto":
                      "Caminá %d m desde %s hasta el destino (%d min a pie)"
                      % (_baja["dist_m"], _baja["nombre"], max(1, _m2)),
                      "dist": "%d m" % _baja["dist_m"],
                      "lat": destino["lat"], "lon": destino["lon"],
                      "ruta": _w2, "min": max(1, _m2)})
    _tot = sum(x.get("min") or 0 for x in pasos) + (_espera or 0)
    return {"pasos": pasos, "linea": linea, "sube": _sube, "baja": _baja,
            "espera_min": _espera, "min_total": _tot,
            "km": (_rec or {}).get("km") or 0}


def _viajes_con_transbordo(origen, destino, trans, radio_m, ciudad):
    """Arma los PASOS de un viaje con trasbordo (caminar / linea1 / combinar /
    linea2 / caminar) a partir de `lineas_con_transbordo`."""
    import gtfs_ba as _g
    viajes = []
    for t in trans:
        l1, l2 = t["linea1"], t["linea2"]
        _sube = _g.parada_mas_cercana(origen["lat"], origen["lon"], l1,
                                      radio_m, ciudad)
        _baja = _g.parada_mas_cercana(destino["lat"], destino["lon"], l2,
                                      radio_m, ciudad,
                                      destino.get("nombre") or "")
        if not _sube or not _baja:
            continue
        _comb = {"lat": t["transbordo_lat"], "lon": t["transbordo_lon"],
                 "nombre": t["transbordo"]}
        pasos = []
        # 1) caminar ala parada de la 1ra linea
        _w1 = _caminata(origen, _sube)
        _m1 = max(1, int(round(_dist_km(origen, _sube) / 5.0 * 60)))
        pasos.append({"tipo": "caminar",
                      "texto": "Caminá %d m hasta %s (%d min a pie)" % (
                          _sube["dist_m"], _sube["nombre"], _m1),
                      "dist": "%d m" % _sube["dist_m"],
                      "lat": _sube["lat"], "lon": _sube["lon"],
                      "ruta": _w1 or [], "min": _m1})
        # 2) primer tramo
        _med1 = _nombre_medio(t.get("tipo1"), ciudad)
        _hs1 = _g.horarios_en_parada(_sube["lat"], _sube["lon"], l1,
                                     radio_m=500, limite=1, ciudad=ciudad)
        _txt1 = "Tomá %s %s en %s" % (_med1, l1, _sube["nombre"])
        if _hs1:
            _e1 = _hs1[0]["seg"] // 60
            _h1 = _hs1[0].get("hora") or ""
            _txt1 += (" · pasa %s%s" % (
                "ahora" if _e1 < 1 else "en %d min" % _e1,
                (" a las %s" % _h1) if _h1 else ""))
        _txt1 += " y bajate en %s" % _comb["nombre"]
        _rec1 = _g.recorrido(l1, _sube, _comb, radio_m=radio_m, ciudad=ciudad)
        _v1 = vel_del_medio(t.get("tipo1"), origen, _comb)
        # OJO (08/12): antes el fallback era `min_total // 2`, o sea LA MITAD
        # DEL VIAJE ENTERO puesto como duracion de UN TRAMO: el usuario veia
        # "35 min de viaje" en un bondi y el viaje completo eran 35 min.
        # Leandro: *"confunde metros con minutos"*. Si no hay geometria, se
        # estima con la DISTANCIA entre subida y combinacion (nunca con el
        # total del viaje).
        _km1 = (_rec1 or {}).get("km")
        if not _km1:
            try:
                _km1 = _dist_km(_sube, _comb)
            except Exception:  # noqa: BLE001
                _km1 = 0
        _mb1 = max(1, int(round((_km1 or 0) / _v1 * 60)))
        if _mb1:
            _txt1 += " (%d min de viaje)" % _mb1
        pasos.append({"tipo": "bondi", "texto": _txt1, "linea": l1,
                      "medio": t.get("tipo1"),
                      "lat": _sube["lat"], "lon": _sube["lon"],
                      "ruta": _geo_tramo(_rec1, _sube, _comb), "min": _mb1})
        # 3) EL TRANSBORDO: aca esta lo que Leandro pidio.
        _txt_c = "Hacé COMBINACIÓN en %s: tomá %s %s" % (
            _comb["nombre"], _nombre_medio(t.get("tipo2"), ciudad), l2)
        if t.get("espera2_min") is not None:
            # FUERA DE SERVICIO (08/12): a las 2:30 el subte C no circula y el
            # primer pase es el de MAÑANA -> decia "pasa en 163 min". Se avisa
            # que esta fuera de servicio en vez de tirar un numero absurdo.
            if t.get("fuera_servicio") or t["espera2_min"] > 90:
                # AVISAR CUANDO ABRE (08/12): Leandro: *"que avise cuando abre
                # la linea de subte"*. Si el GTFS dice la hora del primer
                # servicio, se dice esa; si no, "fuera de servicio".
                if t.get("abre"):
                    _txt_c += " (abre a las %s)" % t["abre"]
                else:
                    _txt_c += " (fuera de servicio ahora)"
            else:
                _txt_c += " (pasa en %d min)" % t["espera2_min"]
        pasos.append({"tipo": "combinar", "texto": _txt_c, "linea": l2,
                      "medio": t.get("tipo2"),
                      "lat": _comb["lat"], "lon": _comb["lon"],
                      "ruta": [], "min": t.get("espera2_min") or 0})
        # 4) segundo tramo
        _med2 = _nombre_medio(t.get("tipo2"), ciudad)
        _rec2 = _g.recorrido(l2, _comb, destino, radio_m=radio_m, ciudad=ciudad,
                             nombre_destino=destino.get("nombre") or "")
        _v2 = vel_del_medio(t.get("tipo2"), _comb, destino)
        _mb2 = int(round(((_rec2 or {}).get("km") or 0) / _v2 * 60))
        _txt2 = "Tomá %s %s en %s y bajate en %s" % (
            _med2, l2, _comb["nombre"], _baja["nombre"])
        if _mb2:
            _txt2 += " (%d min de viaje)" % _mb2
        pasos.append({"tipo": "bondi", "texto": _txt2, "linea": l2,
                      "medio": t.get("tipo2"),
                      "lat": _comb["lat"], "lon": _comb["lon"],
                      "ruta": _geo_tramo(_rec2, _comb, _baja), "min": _mb2})
        # 5) caminar al destino
        _w2 = _caminata(_baja, destino)
        _dist_final = _dist_km(_baja, destino)
        _m2 = max(1, int(round(_dist_final / 5.0 * 60)))
        # CAMINATA FINAL ABSURDA (08/12). Leandro: *"hay un bondi que hace un
        # trayecto ridiculo"*. La linea 57 te dejaba en "Av. Gral Paz y
        # Zufriategui" y despues habia que caminar 3268 m (39 min): la parada se
        # elegia por cercania al destino SIN mirar si la linea llega cerca.
        # Si hay que caminar mas de 1.2 km, el viaje se DESCARTA (no es una
        # opcion real, es un error de emparejamiento de paradas).
        if _dist_final > 1.2:
            return None
        pasos.append({"tipo": "caminar",
                      "texto": "Caminá %d m desde %s hasta el destino (%d min "
                               "a pie)" % (_baja["dist_m"], _baja["nombre"], _m2),
                      "dist": "%d m" % _baja["dist_m"],
                      "lat": destino["lat"], "lon": destino["lon"],
                      "ruta": _w2 or [], "min": _m2})
        viajes.append({"pasos": pasos, "linea": l1 + "+" + l2,
                       "sube": _sube, "baja": _baja,
                       # TIPOS (08/12): sin esto la prioridad subte+subte de
                       # `pasos_viaje` no podia ver que era una combinacion
                       # de subte y la mandaba al final.
                       "tipo1": t.get("tipo1"), "tipo2": t.get("tipo2"),
                       "espera_min": t.get("espera2_min"),
                       "min_total": t.get("min_total") or 0,
                       "km": 0, "transbordo": _comb["nombre"]})
    if not viajes:
        return None
    viajes.sort(key=lambda v: v.get("min_total") or 9999)
    mejor = viajes[0]
    return {"pasos": mejor["pasos"], "viajes": viajes,
            "linea": mejor["linea"], "sube": mejor["sube"],
            "baja": mejor["baja"], "espera_min": mejor["espera_min"],
            "min_total": mejor["min_total"], "ciudad": ciudad or "",
            "transbordo": mejor.get("transbordo") or ""}


def _pasos_viaje_sin_l3(origen, destino, linea=None, radio_m=700, limite=8,
                       ciudad=None):
    """PASOS COMPLETOS del viaje: caminar a la parada, el bondi y caminar al final.

    Pedido de Leandro (30/11): *"en pasos agrega ir hacia las paradas y caminar
    desde las paradas hacia donde vamos"* y *"en cuantos minutos estarian
    llegando los colectivos segun programado"*.
    Despues (30/11): *"los pasos me indica uno solo de los colectivos, que se
    pueda poner en todos"* -> se arman los viajes de TODAS las lineas directas
    (hasta `limite`), ordenados por duracion total.

    Todo con datos REALES:
      - el tramo caminando sale de OSRM (`foot`);
      - la parada y la hora de paso, del GTFS oficial.
    Devuelve {"pasos": [...], "viajes": [...], "linea", ...} o None.
    `pasos` es el MEJOR viaje (compatibilidad); `viajes` trae todos.
    """
    try:
        import gtfs_ba as _g
    except Exception:  # noqa: BLE001
        return None
    # CACHE (30/11): sin esto cada busqueda recalculaba TODO (8 lineas x 4
    # consultas al GTFS + geocoding). Leandro: *"el asunto es que muestre
    # rapido"*. La clave incluye origen/destino/ciudad/linea/radio.
    _ckv = "pasos:%.4f,%.4f->%.4f,%.4f|%s|%s|%d|%d" % (
        origen.get("lat") or 0, origen.get("lon") or 0,
        destino.get("lat") or 0, destino.get("lon") or 0,
        (ciudad or ""), (linea or ""), int(radio_m), int(limite))
    _cv = _cache_leer(_ckv)
    if _cv is not None:
        return _cv
    # LA CIUDAD SALE DE LAS COORDENADAS (30/11). Leandro: *"le pedí viaje de
    # Madrid y me tiró bondis de acá"*. Antes se usaba SIEMPRE el GTFS de Buenos
    # Aires (o lo que dijera GTFS_CIUDAD, que nadie setea): un viaje en Madrid
    # caia a Overpass de CABA y devolvia lineas porteñas.
    _ciudades = set()
    for _p in (origen, destino):
        _c = _g.ciudad_de(_p.get("lat"), _p.get("lon"))
        if _c:
            _ciudades.add(_c)
    if ciudad:
        # Ciudad FORZADA (para testear otra ciudad sin mover el GPS). Se
        # valida igual que el origen/destino esten dentro de ella.
        _dentro = all(_g.ciudad_de(_p.get("lat"), _p.get("lon")) in (None, ciudad)
                      for _p in (origen, destino))
        if not _dentro:
            return None
    elif len(_ciudades) > 1:
        # Viaje ENTRE ciudades distintas (Buenos Aires -> Madrid): no hay
        # colectivo. Que lo resuelva la ruta normal (avion/auto).
        return None
    elif _ciudades:
        ciudad = _ciudades.pop()
    if not _g.hay_datos(ciudad):
        # Sin GTFS de esa ciudad: NO se cae al de Buenos Aires.
        return None
    # QUE LINEAS: si la piden, solo esa; si no, todas las directas.
    _tipos = {}
    if linea:
        lineas = [linea]
    else:
        # TOPE ALTO + SUBTE PRIMERO (08/12). Antes se pedian solo `limite`
        # lineas (8): en un trayecto con 17 directas, el SUBTE quedaba afuera.
        # "Congreso de Tucuman -> Puente Saavedra" tiene la D directa (6 min) y
        # el usuario veia solo colectivos. Ahora se piden todas y se ordenan
        # poniendo el SUBTE/METRO adelante (es el que conviene).
        _d = _g.lineas_directas(origen, destino, radio_m=radio_m,
                                limite=60, ciudad=ciudad)
        _d.sort(key=lambda x: (0 if (x.get("tipo") or "") == "subway" else 1))
        lineas = [x["linea"] for x in _d][:max(12, limite)]
        _tipos = {x["linea"]: (x.get("tipo") or "bus") for x in _d}
    if not lineas:
        # SIN LINEA DIRECTA: se busca un viaje con TRASBORDO (30/11).
        # Leandro: *"si es subte que me muestre donde combinar lineas"*.
        # Ej: Sol -> Aeropuerto T4 = linea 5 + linea 8 en Nuevos Ministerios.
        # OJO: este chequeo va ANTES del `return None` de abajo; si no, el
        # transbordo nunca se intentaba (era el bug de "en Madrid falla").
        try:
            _trans = _g.lineas_con_transbordo(origen, destino,
                                              radio_m=radio_m,
                                              ciudad=ciudad, limite=25)
        except Exception as _et:  # noqa: BLE001
            print("  [transbordo] %r" % (_et,))
            _trans = []
        if _trans:
            _tr_out = _viajes_con_transbordo(origen, destino, _trans, radio_m,
                                             ciudad)
            if _tr_out:
                try:
                    _cache_guardar(_ckv, _tr_out)
                except Exception:  # noqa: BLE001
                    pass
            return _tr_out
        return None
    viajes = []
    for _l in lineas:
        try:
            _v = _pasos_de_linea(origen, destino, _l, radio_m, ciudad,
                                 _tipos.get(_l, "bus"))
        except Exception as _e:  # noqa: BLE001
            print("  [pasos %s] %r" % (_l, _e))
            continue
        if _v and _v.get("pasos"):
            viajes.append(_v)
    # TRASBORDOS TAMBIEN CUANDO HAY DIRECTA (30/11). Leandro: *"desde
    # aeropuerto a museo del Prado dos alternativas y pasos muestra una"*.
    # Aeropuerto->Prado: la 203 tarda 59 min; combinando 200+5 son 44 min.
    # Antes el transbordo SOLO se buscaba si NO habia ninguna directa, asi que
    # se perdian las mejores alternativas.
    try:
        _mejor_directo = min((v.get("min_total") or 9999) for v in viajes) \
            if viajes else 9999
        # LIMITE ALTO (08/12): con 3 se perdian las combinaciones de SUBTE.
        # "Castillo 15 -> Retiro" con B+C tarda 25 min y hay decenas de pares
        # de colectivos de 20-24: con limite=3 el subte NUNCA entraba. Se pide
        # un lote grande y despues se recorta por tiempo (el orden NO cambia).
        _trans2 = _g.lineas_con_transbordo(origen, destino, radio_m=radio_m,
                                           ciudad=ciudad, limite=25)
        # Solo las que MEJORAN a la directa (o si no hay directa).
        _trans2 = [t for t in _trans2
                   if (t.get("min_total") or 9999) < _mejor_directo]
        if _trans2:
            _con_t = _viajes_con_transbordo(origen, destino, _trans2,
                                            radio_m, ciudad)
            if _con_t and _con_t.get("viajes"):
                _ya = {v.get("linea") for v in viajes}
                for _vt in _con_t["viajes"]:
                    if _vt.get("linea") not in _ya:
                        viajes.append(_vt)
    except Exception as _et2:  # noqa: BLE001
        print("  [transbordo+] %r" % (_et2,))
    if not viajes:
        return None
    # ESPERAS LARGAS FUERA (30/11): a las 05:16 de Madrid el primer 51 pasa a
    # las 06:28 (72 min de espera). Es un dato REAL, pero no sirve para decidir
    # ahora. Se descartan las que superan `MAX_ESPERA` (salvo que TODAS lo
    # superen, ahi se muestran igual con el aviso).
    # NO SE DESCARTA NADA (30/11). Leandro: *"che pero si anda quiero que
    # aparezca en los dos lados"*. La N27 pasa a las 23:10 (es nocturna): SIRVE,
    # solo que hay que esperar. Antes se filtraba por espera y por eso figuraba
    # en transporte pero no en los pasos. Ahora se muestra SIEMPRE, con su hora
    # real, y las de espera larga quedan al final (ordenadas por duracion).
    _MAX_ESPERA = int(os.environ.get("MAX_ESPERA_MIN", "45"))
    # ORDEN: primero las que pasan PRONTO (espera <= MAX), despues las de
    # espera larga (nocturnas como la N27), y dentro de cada grupo por
    # duracion. Antes se ordenaba solo por min_total y la N27 quedaba ultima;
    # despues el filtro de "absurdos" la borraba (640 min vs 60).
    def _clave(v):
        _e = v.get("espera_min")
        _tarde = 0 if (_e is None or _e <= _MAX_ESPERA) else 1
        return (_tarde, v.get("min_total") or 9999, v.get("linea") or "")
    viajes.sort(key=_clave)
    _servicio_tarde = bool(viajes) and all(
        (v.get("espera_min") or 0) > _MAX_ESPERA for v in viajes)
    # VIAJES ABSURDOS FUERA: se descartan los que tardan mas del triple que el
    # mejor... PERO solo si su ESPERA tambien es razonable. Una nocturna como
    # la N27 tarda 640 min porque hay que esperar hasta las 23:10: es REAL, no
    # un error de trazado. Leandro: *"si anda quiero que aparezca en los dos
    # lados"*.
    _mejor_min = viajes[0].get("min_total") or 0
    if _mejor_min:
        viajes = [v for v in viajes
                  if (v.get("min_total") or 0) <= _mejor_min * 3 + 15
                  or (v.get("espera_min") or 0) > _MAX_ESPERA]
    mejor = viajes[0]
    _out = {"pasos": mejor["pasos"], "viajes": viajes,
            "linea": mejor["linea"], "sube": mejor["sube"],
            "baja": mejor["baja"], "espera_min": mejor["espera_min"],
            "min_total": mejor["min_total"], "ciudad": ciudad or ""}
    try:
        _cache_guardar(_ckv, _out)
    except Exception:  # noqa: BLE001
        pass
    if _servicio_tarde:
        _out["aviso"] = ("El servicio recien arranca: el primero pasa a las %s "
                         "(%d min de espera)." % (
                             (mejor["pasos"][1].get("hora") if len(mejor["pasos"]) > 1
                              else "") or "",
                             mejor.get("espera_min") or 0))
    return _out


def decir_transporte(origen, destino=None, nombre_destino=""):
    """TEXTO COMPLETO para la VOZ: tiempos, transito y lineas.

    Pedido de Leandro: *"que todo eso que implementas se pueda por voz"*.
    Incluye a pie / auto / bici con tiempos reales, el transito del auto y las
    paradas de subte/colectivo/tren con sus lineas.
    """
    if not origen:
        return ""
    # TOPE GLOBAL (29/11): todo el pedido tiene que contestar en <30 s. Si una
    # consulta se cuelga, se sigue sin ese dato en vez de dejar al usuario
    # esperando minutos ("cuelga en el buscando transporte").
    import time as _tg
    _t0 = _tg.time()
    # PRESUPUESTO COMPARTIDO (29/11): poner un tope por etapa NO alcanza porque
    # los topes SE SUMAN (8+16+20+25 = 69 s). Aca cada etapa recibe solo lo que
    # queda del total, asi el pedido nunca pasa de `TRANSP_TOTAL` segundos.
    # Leandro: *"cuelga en el buscando transporte"*.
    _total = float(os.environ.get("TRANSP_TOTAL", "20"))

    def _queda(_minimo=4.0):
        return max(_minimo, _total - (_tg.time() - _t0))

    # ORDEN POR IMPORTANCIA (29/11): lo PRIMERO es "que linea me lleva y por
    # donde", porque es lo que el usuario pidio. Las paradas sueltas y los
    # tiempos son secundarios: si no llegan a tiempo, se contestan igual.
    # Antes se gastaba el presupuesto en paradas y quedaba sin tiempo para las
    # lineas -> 42 s y SIN lineas (peor que antes).
    tt = (_con_limite(lambda: tiempos_transporte(origen, destino),
                      min(5, _queda()), {}) if destino else {})
    tr = (_con_limite(lambda: transito(origen, destino),
                      min(4, _queda()), {}) if destino else {})
    # GTFS PRIMERO (30/11): `lineas_directas` de Overpass devolvia vacio (el
    # espejo daba 504) y la voz decia "no encontre una linea directa" aunque
    # habia 7. El GTFS es local e instantaneo: si tiene datos, manda.
    _directas = []
    _usar_gtfs = False
    _ciudades = set()
    _ciudad_t = None
    if destino:
        try:
            import gtfs_ba as _gd
            for _p in (origen, destino):
                _cc = _gd.ciudad_de(_p.get("lat"), _p.get("lon"))
                if _cc:
                    _ciudades.add(_cc)
            # Entre ciudades distintas NO hay colectivo: no se pregunta al GTFS.
            if len(_ciudades) <= 1:
                _ciudad_t = _ciudades.pop() if _ciudades else None
                if _gd.hay_datos(_ciudad_t):
                    _directas = _gd.lineas_directas(
                        origen, destino, limite=6, ciudad=_ciudad_t)
                    _usar_gtfs = bool(_directas)
        except Exception as _ed:  # noqa: BLE001
            print("  [transporte gtfs] %r" % (_ed,))
    if not _directas and destino:
        _directas = (_con_limite(lambda: lineas_directas(origen, destino),
                                 _queda(6), []) if destino else [])
    # Las PARADAS SOLO SI HACEN FALTA (29/11): si ya hay lineas directas, el
    # usuario tiene su respuesta y las paradas son relleno -> no se gastan 12 s
    # en ellas. Solo se piden si NO hay directas (ahi son LA respuesta).
    if _directas:
        lineas = {}
    else:
        lineas = _con_limite(lambda: lineas_transporte(origen),
                             min(10, _queda(4)), {})
    _paradas = (lineas or {}).get("paradas") or []
    if not tt and not tr and not (lineas or {}).get("paradas"):
        return ""
    out = []
    if tt:
        out.append("Para ir a %s, tenes estas opciones:"
                   % (nombre_destino or "ese lugar"))
        # ALTERNATIVAS ordenadas por conveniencia (pedido de Leandro).
        for o in alternativas(origen, destino, _paradas=_paradas,
                              _directas=_directas):
            out.append("  %s %s" % (o["icono"], o["texto"]))
    if tr:
        out.append("Transito: %s, %s km/h promedio." % (tr["detalle"], tr["kmh"]))
    # QUE COLECTIVO TOMAR, por VOZ (pedido de Leandro 29/11: *"me dice cuanto
    # demora pero sin mostrarme cuales son"*). Va ANTES del listado de paradas:
    # es la respuesta a "como voy".
    if destino:
        _dirs = _directas or []
        if _dirs:
            _nombres = []
            for x in _dirs[:4]:
                _nombres.append(("subte linea " if x["tipo"] in
                                 ("subway", "light_rail") else "colectivo ")
                                + x["linea"])
            out.append("")
            # Sin la lista suelta: abajo va el detalle POR LINEA (con esquina y
            # km), que es lo que sirve. Repetir "colectivo 8, 45" era ruido.
            # DONDE SUBIR Y DONDE BAJAR, con la ESQUINA (29/11): *"que me diga
            # donde subir y hasta donde pero con las esquinas precisas"*.
            # UN RECORRIDO POR LINEA, CON TOPE DE TIEMPO (29/11).
            # POR QUE EL TOPE: trazar cada linea cuesta 20-70 s (Overpass devuelve
            # relaciones de 100 KB) y hacerlo con 3 lineas colgaba el pedido MAS
            # DE 4 MINUTOS: Leandro, *"cuelga en el buscando transporte"*.
            # Se reparte un presupuesto: si no alcanza, se dicen las lineas sin
            # el detalle en vez de dejar al usuario esperando.
            import time as _tp
            _tope = _tp.time() + max(4.0, _total - (_tp.time() - _t0))
            _dichos = 0
            for _dl in _dirs[:(6 if _usar_gtfs else 3)]:
                if _tp.time() > _tope:
                    print("  [transporte] tope de tiempo: dejo los recorridos "
                          "que faltan")
                    break
                _resta = max(6.0, _tope - _tp.time())
                # CON GTFS NO SE LLAMA A OVERPASS: `recorrido_linea` tarda
                # 20-70 s por linea y es el que colgaba el pedido. El GTFS ya
                # sabe la parada y la hora (va por la rama de abajo).
                _rec = (None if _usar_gtfs else _con_limite(
                    lambda _l=_dl["linea"]: recorrido_linea(_l, origen, destino),
                    _resta))
                if not _rec:
                    # SIN RECORRIDO, SE USA EL GTFS OFICIAL (29/11): dice DONDE
                    # esta la parada de esa linea y A QUE HORA pasa, sin
                    # depender de Overpass. Es instantaneo.
                    _g = ""
                    try:
                        import gtfs_ba as _gb2
                        if _gb2.hay_datos(_ciudad_t):
                            _pd = _gb2.parada_mas_cercana(origen["lat"],
                                                          origen["lon"],
                                                          _dl["linea"], 900,
                                                          _ciudad_t)
                            if _pd:
                                _g = (" subis en %s (%d m)" % (
                                    _pd["nombre"], _pd["dist_m"]))
                                _hs = _gb2.horarios_en_parada(
                                    _pd["lat"], _pd["lon"], _dl["linea"],
                                    radio_m=120, limite=1,
                                    ciudad=_ciudad_t)
                                if _hs:
                                    _mm = _hs[0]["seg"] // 60
                                    # ESPERAS ABSURDAS FUERA: si la proxima
                                    # pasa en 6 horas es un ramal mal trazado
                                    # (la 60 daba 386 min). No se ofrece.
                                    if _mm > 90:
                                        continue
                                    _hh = _hs[0].get("hora") or ""
                                    _g += ("; pasa %s%s" % (
                                        "ahora" if _mm < 1
                                        else ("en %d min" % _mm),
                                        (" a las %s" % _hh) if _hh else ""))
                                _g += "."
                    except Exception:  # noqa: BLE001
                        _g = ""
                    out.append("  Linea %s: te lleva directo.%s"
                               % (_dl["linea"], _g))
                    _dichos += 1
                    continue
                _s = _rec["sube"].get("donde") or ""
                _b = _rec["baja"].get("donde") or ""
                if not (_s and _b):
                    out.append("  Linea %s (%s km): te lleva directo."
                               % (_dl["linea"],
                                  str(_rec["km"]).replace(".", ",")))
                    _dichos += 1
                    continue
                # "sobre Av. X" ya arranca con preposicion: no se le pone "en".
                _pre_s = "" if _s.lower().startswith("sobre ") else "en "
                _pre_b = "" if _b.lower().startswith("sobre ") else "en "
                # HORARIO REAL del GTFS oficial (29/11): si esta disponible,
                # se dice a que hora pasa. Es el dato que faltaba.
                _hora_txt = ""
                try:
                    import gtfs_ba as _gb
                    if _gb.hay_datos(_ciudad_t):
                        _hs = _gb.horarios_en_parada(
                            _rec["sube"]["lat"], _rec["sube"]["lon"],
                            _dl["linea"], radio_m=350, limite=1,
                            ciudad=_ciudad_t)
                        if _hs:
                            _m = _hs[0]["seg"] // 60
                            _hora_txt = (" Proximo: %s." % (
                                "ahora" if _m < 1 else
                                ("en %d min" % _m)))
                except Exception:  # noqa: BLE001
                    _hora_txt = ""
                _t = ("  Linea %s (%s km): subis %s%s (%d m); bajas %s%s "
                      "(%d m del destino).%s" % (
                          _dl["linea"], str(_rec["km"]).replace(".", ","),
                          _pre_s, _s, _rec["sube"]["dist_m"],
                          _pre_b, _b, _rec["baja"]["dist_m"], _hora_txt))
                out.append(_t)
                _dichos += 1
            if not _dichos:
                out.append("  (no pude trazar el recorrido ahora; probá de "
                           "nuevo en un rato)")
        else:
            # OJO: NO decir "no hay linea directa" sin comprobarlo. Si el
            # servidor de mapas no contesto, NO SE SABE: es distinto de "no
            # hay". Leandro: *"me tira las lineas sin decirme que recorrido"*.
            _cerca = _con_limite(lambda: lineas_en_paradas(origen), 10, []) or []
            if _cerca:
                out.append("")
                out.append("No encontre una linea que te lleve directo. En la "
                           "parada tenes: %s."
                           % ", ".join(x["linea"] for x in _cerca[:6]))
            else:
                out.append("")
                out.append("El servidor de mapas no me contesto a tiempo, asi "
                           "que no pude ver que linea te lleva. Proba de nuevo "
                           "en un rato.")
    paradas = (lineas or {}).get("paradas") or []
    if paradas:
        out.append("")
        out.append("Paradas cerca:")
        for tipo, etiqueta in (("subte", "Subte"), ("tren", "Tren"),
                               ("colectivo", "Colectivo")):
            for x in [y for y in paradas if y["tipo"] == tipo][:3]:
                _l = (" - lineas " + x["lineas"]) if x.get("lineas") else ""
                out.append("  - %s %s%s" % (etiqueta, x["nombre"], _l))
    if out:
        out.append("")
        if _usar_gtfs:
            _nom_ciudad = {"ba": "Buenos Aires",
                           "madrid": "Madrid"}.get(_ciudad_t, "la ciudad")
            out.append("(Los horarios de paso son los OFICIALES del GTFS de "
                       "%s, en hora local; el resto son estimados.)"
                       % _nom_ciudad)
        else:
            out.append("(Recorridos y esquinas salen de OpenStreetMap. Los "
                       "minutos son estimados.)")
    return "\n".join(out)


def navegacion(origen, destino, max_pasos=25, perfil="driving"):
    """Instrucciones de giro entre dos puntos. Devuelve dict o None.

    {"km", "min", "pasos": [{"n", "texto", "dist", "lat", "lon"}],
     "resumen", "destino":{lat,lon,nombre}}

    GRATIS (OSRM `steps=true`), sin API key. Se cachea: el OSRM publico tiene
    tope de 1 pedido/s.
    """
    if not origen or not destino:
        return None
    _ck = "nav:%s:%.4f,%.4f->%.4f,%.4f" % (
        perfil, origen["lat"], origen["lon"], destino["lat"], destino["lon"])
    _c = _cache_leer(_ck)
    if _c:
        return _c
    _perfil = (perfil or "driving").lower()
    if _perfil in ("foot", "pie", "a pie", "caminando", "walking"):
        _modo = "foot"
        _urls = (
            "https://routing.openstreetmap.de/routed-foot/route/v1/foot/"
            "%s,%s;%s,%s?overview=full&geometries=geojson&steps=true"
            % (origen["lon"], origen["lat"], destino["lon"], destino["lat"]),
        )
    elif _perfil in ("bike", "bici"):
        _modo = "bike"
        _urls = (
            "https://routing.openstreetmap.de/routed-bike/route/v1/bike/"
            "%s,%s;%s,%s?overview=full&geometries=geojson&steps=true"
            % (origen["lon"], origen["lat"], destino["lon"], destino["lat"]),
        )
    else:
        _modo = "driving"
        _urls = (
            "%s/driving/%s,%s;%s,%s?overview=full&geometries=geojson"
            "&steps=true&annotations=false"
            % (OSRM, origen["lon"], origen["lat"], destino["lon"],
               destino["lat"]),
            "https://routing.openstreetmap.de/routed-car/route/v1/driving/"
            "%s,%s;%s,%s?overview=full&geometries=geojson&steps=true"
            % (origen["lon"], origen["lat"], destino["lon"], destino["lat"]),
        )
    d = None
    for _u in _urls:
        try:
            d = _get(_u)
            if d and d.get("routes"):
                break
            d = None
        except Exception:  # noqa: BLE001
            continue
    if not d:
        return None
    try:
        r0 = d["routes"][0]
        km = round((r0.get("distance") or 0) / 1000.0, 1)
        minutos = int(round((r0.get("duration") or 0) / 60.0))
        pasos = []
        for i, leg in enumerate(r0.get("legs") or []):
            for paso in (leg.get("steps") or []):
                man = paso.get("maneuver") or {}
                loc = man.get("location") or [None, None]
                pasos.append({
                    "n": len(pasos) + 1,
                    "texto": _frase_paso(paso),
                    "dist": _formato_corto(paso.get("distance")),
                    "lat": loc[1], "lon": loc[0],
                    "tipo": man.get("type"),
                })
        # Se agrupan los "Seguí" seguidos (OSRM parte la misma calle en tramos).
        agrupados = []
        for p in pasos:
            if (agrupados and p["texto"].startswith("Seguí")
                    and agrupados[-1]["texto"].startswith("Seguí")):
                agrupados[-1]["texto"] = p["texto"]
                agrupados[-1]["dist"] = p["dist"]
                continue
            agrupados.append(p)
        agrupados = agrupados[:max_pasos]
        for i, p in enumerate(agrupados, 1):
            p["n"] = i
        _geo = ((r0.get("geometry") or {}).get("coordinates") or [])
        _ruta = [[c[1], c[0]] for c in _geo if len(c) >= 2]
        out = {
            "km": km, "min": minutos,
            "resumen": "%s km, %s" % (str(km).replace(".", ","),
                                      _fmt_tiempo(minutos * 60)),
            "pasos": agrupados,
            "ruta": _ruta,
            "perfil": _modo,
            "destino": {"lat": destino["lat"], "lon": destino["lon"],
                        "nombre": destino.get("nombre") or ""},
        }
        _cache_guardar(_ck, out)
        return out
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] navegacion fallo: {exc!r}")
        return None


def _formato_corto(m):
    """Metros -> texto corto para la lista de pasos."""
    try:
        m = float(m or 0)
    except (TypeError, ValueError):
        return ""
    if m < 1000:
        return "%d m" % int(m)
    return ("%.1f km" % (m / 1000.0)).replace(".", ",")


def _minutos_hablados(m):
    """'en 5 minutos' / 'en 1 minuto', o 'en unos minutos' si no se sabe."""
    try:
        _m = int(round(float(m)))
    except (TypeError, ValueError):
        return "en unos minutos"
    if _m <= 0:
        return "en menos de un minuto"
    return "en 1 minuto" if _m == 1 else "en %d minutos" % _m


def decir_navegacion(nav, max_pasos=4):
    """Las instrucciones como TEXTO para que Vera las lea por voz.

    Si hay varias lineas directas, primero dice CUALES te llevan y cuanto tardan
    (Leandro: *"los pasos me indica uno solo de los colectivos, que se pueda
    poner en todos"*), y despues detalla la mejor.
    """
    if not nav or not nav.get("pasos"):
        return ""
    out = []
    _vs = nav.get("viajes") or []
    if len(_vs) > 1:
        _partes = []
        for v in _vs[:5]:
            # El GTFS usa `min_total`; el formato del endpoint usa `min`.
            _m = v.get("min")
            if _m is None:
                _m = v.get("min_total")
            # OJO: "el 1 en 13 minutos" lo leia como FECHA ("el 1 de enero de
            # 13 minutos"). Se dice "la linea 1 tarda 13 minutos".
            _mt = (_minutos_hablados(_m) or "").strip()
            if _mt.lower().startswith("en "):
                _mt = _mt[3:]
            _partes.append("la linea %s tarda %s" % (
                v.get("linea") or "?", _mt))
        out.append("Te llevan %d lineas: %s." % (
            min(len(_vs), 5), ", ".join(_partes)))
        out.append("Te detallo la mejor.")
    # Si el servicio arranca tarde (madrugada), decirlo PRIMERO: es lo que
    # cambia la decision (Leandro: "que diga horarios los reales").
    if nav.get("aviso"):
        out.append(nav["aviso"])
    _res = (nav.get("resumen") or "").replace("AVISO: ", "")
    if _res:
        out.append("Son %s. Te doy los primeros pasos:" % _res)
    else:
        out.append("Te doy los primeros pasos:")
    # Los pasos del GTFS NO traen "n" (los de OSRM si): se numera por posicion.
    for _i, p in enumerate(nav["pasos"][:max_pasos], 1):
        _n = p.get("n") or _i
        # EL TRANSBORDO SE DICE CLARO: es el dato que Leandro pidio.
        if p.get("tipo") == "combinar":
            out.append("  Paso %d: %s" % (_n, p["texto"]))
            continue
        if p.get("tipo") == "arrive":
            out.append("  Paso %d: %s" % (_n, p["texto"]))
            continue
        # La distancia ya va DENTRO de la frase ("... y seguí 100 m"): repetirla
        # entre parentesis daba "seguí 100 m (104 m)". Solo se agrega si la
        # frase NO la trae (p.ej. "Llegaste al destino").
        _t = p["texto"]
        _extra = ""
        # Se compara el NUMERO, no el texto: la frase dice "seguí 100 m"
        # (redondeado a decenas) y `dist` dice "104 m" -> el texto no matchea
        # aunque sea la misma distancia.
        # La distancia ya va DENTRO de la frase en los pasos del GTFS
        # ("Caminá 206 m hasta ..."), asi que no se repite entre parentesis.
        _ya_la_tiene = (" y seguí " in _t or "seguí " in _t
                        or "Caminá " in _t)
        if p.get("dist") and not _ya_la_tiene:
            _extra = " (%s)" % p["dist"]
        out.append("  Paso %d: %s%s" % (_n, _t, _extra))
    if len(nav["pasos"]) > max_pasos:
        out.append("Los otros %d pasos estan en el mapa."
                   % (len(nav["pasos"]) - max_pasos))
    return "\n".join(out)


# ─────────────── HERRAMIENTAS DE DIRECCION ───────────────
# Pedido de Leandro: "agregale todas las herramientas de direccion".
# Nominatim resuelve direcciones exactas ("Calle Alcalá 100, Madrid" OK), asi
# que lo que faltaba era la CAPA que las usa bien.

NOMINATIM_REVERSE = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_SEARCH = "https://nominatim.openstreetmap.org/search"
# USIG = normalizador oficial de direcciones de CABA. Es el UNICO que resuelve
# bien las ALTURAS porteñas: Nominatim devuelve la avenida entera o una ciudad
# homonima ("Corrientes 1000" -> Rosario o Pueyrredon y Once). Con
# `geocodificar=true` devuelve coordenadas exactas.
USIG = "https://servicios.usig.buenosaires.gob.ar/normalizar/"


def _usig(texto):
    """Direccion de CABA por el servicio OFICIAL (USIG). {"lat","lon",...} o None.

    POR QUE: Nominatim NO tiene las alturas de CABA. "Corrientes 1000" cae en
    Rosario (otra ciudad) o en Pueyrredon y Once (altura 2900). USIG resuelve
    la altura exacta: devuelve `coordenadas: {x: lon, y: lat}`.
    """
    import json as _js
    t = (texto or "").strip()
    if not t:
        return None
    _ck = "usig:" + t.lower()
    _c = _cache_leer(_ck)
    if _c:
        return _c
    url = USIG + "?" + urllib.parse.urlencode(
        {"direccion": t, "geocodificar": "true"})
    try:
        _esperar()
        with urllib.request.urlopen(url, timeout=20) as r:
            d = _js.loads(r.read().decode("utf-8", "replace") or "{}")
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] usig fallo: {exc!r}")
        return None
    for x in (d.get("direccionesNormalizadas") or []):
        if (x.get("nombre_partido") or "").lower() != "caba":
            continue
        co = x.get("coordenadas") or {}
        try:
            lat, lon = float(co.get("y")), float(co.get("x"))
        except (TypeError, ValueError):
            continue
        out = {"lat": lat, "lon": lon,
               "nombre": x.get("direccion") or t, "tipo": "calle_altura"}
        _cache_guardar(_ck, out)
        return out
    return None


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
    # LUGAR CONOCIDO PRIMERO (08/12). `/navegar` llama `direccion()` ANTES que
    # `resolver_lugar()`, y para "Congreso" Nominatim devolvia "Congreso,
    # BELGRANO" (una calle, 9 km al norte): el viaje salia de Belgrano y daba
    # 38 min donde son 6. Leandro: *"subte de congreso a obelisco confunde
    # metros con minutos"*. Los CONOCIDOS ya tienen la direccion exacta.
    _tl = re.sub(r"^(el|la|los|las|al|del)\s+", "", t.lower()).strip(" .!?,")
    if _tl in CONOCIDOS:
        _r = resolver_lugar(t, ciudad or "Buenos Aires, Argentina")
        if _r:
            return _r
    _ciudad = ciudad or ciudad_del_texto(t, "")
    # CABA PRIMERO: el servicio oficial resuelve la ALTURA. Nominatim no.
    _es_caba = (not ciudad) or ("buenos aires" in (ciudad or "").lower()) \
        or (ciudad or "").lower() == "ba"
    if _es_caba:
        _u = _usig(t)
        if _u:
            return _u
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


def _cc_de_coords(lat, lon):
    """Codigo ISO de pais (para Nominatim countrycodes) segun lat/lon."""
    try:
        la = float(lat)
        lo = float(lon)
    except (TypeError, ValueError):
        return ""
    if 49.8 <= la <= 61.0 and -8.3 <= lo <= 2.0:   # Reino Unido
        return "gb"
    if -55.5 <= la <= -21.0 and -73.6 <= lo <= -53.0:  # Argentina
        return "ar"
    if 27.5 <= la <= 44.0 and -19.0 <= lo <= 5.0:   # Espana
        return "es"
    return ""


def buscar_direcciones(consulta, ciudad=None, n=5, cerca=None):
    """VARIAS coincidencias, ACOTADAS a la zona del usuario (tipo Google Maps).

    Leandro: *"igual que Google Maps que sea"*. Antes, sin ciudad en el texto,
    buscaba en TODO EL PLANETA: escribir "obel" devolvia Obel de UGANDA, de
    BULGARIA y de BELFAST. Ahora:
      1) si viene `cerca` (lat/lon del usuario), se usa un `viewbox` + `bounded`
         alrededor suyo: solo devuelve lo que esta en su zona;
      2) si no, se usa la ciudad como pista;
      3) los resultados se ORDENAN por cercania al usuario.
    """
    t = (consulta or "").strip()
    if len(t) < 3:
        return []
    # Nombres reales de las ciudades-clave del panel (evita "obel, ba" -> PUER).
    if ciudad:
        ciudad = {"ba": "Buenos Aires, Argentina", "madrid": "Madrid, España",
                  "cordoba": "Cordoba, Argentina",
                  "edimburgo": "Edinburgh, United Kingdom"}.get(
                      str(ciudad).lower(), ciudad)
    # REINO UNIDO (30/12): buscar en TODO el pais (por relevancia) para que
    # "Glasgow" aparezca desde Edimburgo; el recuadro de ~90 km lo dejaba afuera.
    _cc_uk = _cc_de_coords(cerca.get("lat"), cerca.get("lon")) if cerca else ""
    if _cc_uk == "gb":
        _p = {"q": t, "format": "json", "limit": max(n * 4, 16),
              "addressdetails": 1, "countrycodes": "gb"}
        try:
            _esperar()
            _res = _get(NOMINATIM_SEARCH + "?" + urllib.parse.urlencode(_p))
        except Exception:  # noqa: BLE001
            _res = []
        _out = [{"lat": float(r["lat"]), "lon": float(r["lon"]),
                 "nombre": str(r.get("display_name") or "")[:180],
                 "tipo": r.get("type") or ""} for r in (_res or [])]
        return _out[:n]
    _ciudad = ciudad or ciudad_del_texto(t, "")
    # CIUDAD DEDUCIDA DEL GPS (08/12): si el texto no nombra ciudad, se saca de
    # la lat/lon del usuario (`ciudad_de`). Sin esto, buscar "puer" en Madrid
    # devolvia VACIO: la consulta salia sin ciudad y el recuadro solo no
    # alcanzaba para Nominatim.
    if not _ciudad and cerca:
        try:
            _clave = ciudad_de(cerca.get("lat"), cerca.get("lon")) or ""
            # OJO (09/12): `ciudad_de` devuelve la CLAVE del GTFS ("ba"/"madrid"),
            # no un nombre de ciudad. Poner "ba" en la consulta hacia que
            # Nominatim buscara "puer, ba" -> devolvia PUER (China). Se traduce.
            _ciudad = {"ba": "Buenos Aires, Argentina",
                       "madrid": "Madrid, España",
                       "cordoba": "Cordoba, Argentina"}.get(
                           (_clave or "").lower(), _clave) or ""
        except Exception:  # noqa: BLE001
            _ciudad = ""
    _q = t
    if _ciudad:
        _primera = _ciudad.split(",")[0].strip().lower()
        if _primera and _primera not in t.lower():
            _q = f"{t}, {_primera}"
    _params = {"q": _q, "format": "json", "limit": max(n * 3, 12),
               "addressdetails": 1}
    # RECUADRO alrededor del usuario (~40 km): es lo que hace que "obel" no
    # devuelva Uganda. `bounded=1` prohibe resultados fuera del recuadro.
    if cerca:
        try:
            _la = float(cerca.get("lat"))
            _lo = float(cerca.get("lon"))
            import math as _mm2
            # ~90 km de latitud: cubre CABA + GBA + La Plata enteros. Con 50 km
            # se quedaba corto y una busqueda de 3 letras volvia vacia.
            _d = 0.8
            _dlon = _d / max(0.2, _mm2.cos(_mm2.radians(_la)))
            _params.update({
                "viewbox": "%f,%f,%f,%f" % (_lo - _dlon, _la + _d,
                                            _lo + _dlon, _la - _d),
                "bounded": 1})
        except (TypeError, ValueError):
            pass
    url = NOMINATIM_SEARCH + "?" + urllib.parse.urlencode(_params)
    try:
        _esperar()
        res = _get(url)
    except Exception:  # noqa: BLE001
        res = []
    # SI EL ACOTADO DA POCO, se repite con la ciudad como texto (sin recuadro):
    # con `bounded=1` a veces devuelve 1 solo resultado (o ninguno) porque el
    # lugar no esta mapeado con ese nombre exacto. Se mantiene la zona via
    # "lugar, ciudad", nunca se abre al planeta.
    if len(res or []) < 2 and _ciudad:
        try:
            _esperar()
            # "lugar, CIUDAD" (nombre completo, no la clave del GTFS).
            _q2 = "%s, %s" % (t, _ciudad.split(",")[0].strip())
            res2 = _get(NOMINATIM_SEARCH + "?" + urllib.parse.urlencode(
                {"q": _q2, "format": "json", "limit": max(n * 2, 10),
                 "addressdetails": 1}))
            if res2:
                res = res2
        except Exception:  # noqa: BLE001
            pass
    # COINCIDENCIA PARCIAL (09/12). Nominatim NO hace prefijos: escribir "puer"
    # o "congre" devuelve 0. Google Maps SI sugiere con las primeras letras.
    # Si no hubo nada, se prueban los NOMBRES CONOCIDOS de la zona que empiecen
    # con lo tipeado, y despues se completa con Nominatim usando la 1ra palabra.
    if not res:
        _t_low = _norm_txt_aud(t) if "_norm_txt_aud" in globals() else t.lower()
        _cand = []
        try:
            import sys as _slp
            _slp.path.insert(0, os.path.join(os.path.dirname(
                os.path.abspath(__file__)), ""))
            for _clave in (LUGARES_FIJOS or {}):
                if _clave.startswith(_t_low) and len(_clave) >= 3:
                    _lat, _lon, _nom, _ciu = LUGARES_FIJOS[_clave]
                    if cerca and _dist_km(
                            {"lat": float(cerca.get("lat")),
                             "lon": float(cerca.get("lon"))},
                            {"lat": _lat, "lon": _lon}) > 120:
                        continue
                    _cand.append({"lat": _lat, "lon": _lon,
                                  "nombre": "%s, %s" % (_nom, _ciu),
                                  "tipo": "lugar"})
        except Exception:  # noqa: BLE001
            pass
        if _cand:
            res = [{"lat": c["lat"], "lon": c["lon"],
                    "display_name": c["nombre"], "type": "lugar"}
                   for c in _cand[:max(n, 5)]]
    salida = []
    for r in res or []:
        salida.append({"lat": float(r["lat"]), "lon": float(r["lon"]),
                       "nombre": str(r.get("display_name") or "")[:180],
                       "tipo": r.get("type") or ""})
    # ORDEN POR CERCANIA al usuario (lo mas util primero, como Google).
    if cerca:
        try:
            _la = float(cerca.get("lat"))
            _lo = float(cerca.get("lon"))
            salida.sort(key=lambda x: _dist_km(
                {"lat": _la, "lon": _lo}, x))
        except (TypeError, ValueError):
            pass
    return salida[:n]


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


def geocodificar_cerca(lugar, centro, radio_km=60):
    """Geocodifica `lugar` DENTRO de un recuadro alrededor de `centro`.

    Es lo que arregla los homonimos: "Palermo" desde Buenos Aires caia en
    **Palermo, Sicilia** (Nominatim elige el pueblo italiano). Con `viewbox` +
    `bounded=1` solo puede devolver lo que este en el recuadro. Leandro:
    *"el punto móvil con dónde estoy en cualquier navegación"* y, de paso,
    que el destino sea el de SU ciudad.
    """
    lugar = (lugar or "").strip()
    if not lugar or not centro:
        return None
    # LUGAR CONOCIDO PRIMERO (08/12). `geocodificar_cerca` es el que usa
    # /navegar para el DESTINO, y "Puente Saavedra" caia en NUNEZ (3 km al sur
    # del puente real): la caminata final serpenteaba por Belgrano y Villa
    # Crespo. Los CONOCIDOS ya tienen la direccion exacta y se usan tal cual.
    _tl = re.sub(r"^(el|la|los|las|al|del)\s+", "",
                 lugar.lower()).strip(" .!?,")
    if _tl in CONOCIDOS:
        _r = resolver_lugar(lugar, "Buenos Aires, Argentina")
        if _r:
            return _r
    try:
        _la, _lo = float(centro["lat"]), float(centro["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    # 1 grado de latitud ~111 km. El recuadro va como (lon_min, lat_max,
    # lon_max, lat_min), que es lo que espera Nominatim.
    import math as _mth
    _dlat = radio_km / 111.0
    _dlon = radio_km / max(1.0, 111.0 * _mth.cos(_mth.radians(_la)))
    clave = "geocerca:%.3f,%.3f|%s|%d" % (_la, _lo, lugar.lower(), radio_km)
    _c = _cache_leer(clave)
    if _c:
        return _c
    _vb = "%f,%f,%f,%f" % (_lo - _dlon, _la + _dlat, _lo + _dlon, _la - _dlat)
    url = NOMINATIM + "?" + urllib.parse.urlencode(
        {"q": lugar, "format": "json", "limit": 1, "addressdetails": 0,
         "viewbox": _vb, "bounded": 1})
    try:
        _esperar()
        res = _get_geo(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  [mapas] geocerca fallo: {exc!r}")
        return None
    if not res:
        return None
    r = res[0]
    out = {"lat": float(r["lat"]), "lon": float(r["lon"]),
           "nombre": (r.get("display_name") or lugar)[:120]}
    _cache_guardar(clave, out)
    return out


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


_CACHE_LUGAR_IA = {}


def _ia_interpreta_lugar(frase):
    """LA IA ENTIENDE el lugar: devuelve el nombre LIMPIO para geocodificar.

    Pedido de Leandro: *"si ve que hay que sacar articulo o simplificar un nombre
    lo que sea"*.

    POR QUE (fallo real 28/11): "el aeropuerto de barajas" geocodificado literal
    daba **"AP Hotel & Parking Madrid Aeropuerto"** (un parking de al lado) y
    "0,0 km". La IA entiende que "barajas" es el aeropuerto, saca el articulo y
    elige el nombre correcto entre las coincidencias.
    """
    f = " ".join((frase or "").split()).strip()
    if len(f) < 3:
        return ""
    if f in _CACHE_LUGAR_IA:
        return _CACHE_LUGAR_IA[f]
    try:
        import egm as _eg
        # Se le dan las coincidencias REALES del geocodificador y tiene que
        # elegir la que corresponde a lo que quiso decir el usuario.
        _cos = buscar_direcciones(f, None, n=6) or []
        _lista = "\n".join(
            "%d) %s" % (i + 1, (c.get("nombre") or "")[:110])
            for i, c in enumerate(_cos)) or "(ninguna)"
        r = _eg._llm(
            "El usuario pidio un LUGAR y hay que geocodificarlo. Te doy lo que "
            "dijo y las coincidencias que devolvio un buscador de mapas.\n"
            "Contesta SOLO el nombre del lugar como buscarlo (sin articulo, sin "
            "ciudad si sobra), en una linea. Si ninguna coincidencia es lo que "
            "quiso decir, contesta el nombre simplificado igual (ej: de 'el "
            "aeropuerto de barajas' -> 'Aeropuerto de Barajas Madrid').\n"
            "NUNCA contestes un hotel/parking/comercio cuando el usuario pidio "
            "un aeropuerto, estacion o monumento.",
            f"LO QUE DIJO: {f}\n\nCOINCIDENCIAS:\n{_lista}",
            max_tokens=40)
        out = " ".join((r or "").split()).strip(' ."\'')
        if not out or len(out) > 90 or out.upper() == "NADA":
            out = ""
        _CACHE_LUGAR_IA[f] = out
        if out:
            print("  [mapas-ia] %r -> %r" % (f, out))
        return out
    except Exception as _exc:  # noqa: BLE001
        print("  [mapas-ia] fallo: %r" % (_exc,))
        return ""


def _geocodificar_entendiendo(frase, ciudad=""):
    """Geocodifica ENTENDIENDO la frase (articulos, simplificacion, sentido).

    1) Limpia articulos y muletillas.
    2) Prueba literal y con la ciudad agregada.
    3) Si lo que encuentra es un comercio/hotel/parking pero el usuario hablaba
       de un tipo de lugar (aeropuerto, estacion, museo, hotel...), RECHAZA esa
       coincidencia y pide a la IA el nombre correcto.
    """
    import re as _re_g
    f = " ".join((frase or "").split()).strip(" ,.:;")
    # 1) Articulos y muletillas del habla.
    f = _re_g.sub(r"^(el|la|los|las|un|una|lo|al)\s+", "", f, flags=_re_g.I)
    f = _re_g.sub(r"\b(cerca de|por favor|che|dale|bueno|ese|este)\b", " ", f,
                  flags=_re_g.I)
    f = " ".join(f.split()).strip(" ,.:;")
    if len(f) < 3:
        return None
    # 2) Tipos de lugar que NO se deben confundir con comercios.
    _tipos = ("aeropuerto", "airport", "estacion", "estación", "terminal",
              "museo", "monumento", "plaza", "parque", "hospital",
              "universidad", "estadio", "catedral", "iglesia", "puerto")
    _quiere_tipo = next((x for x in _tipos if x in _sin_acentos_txt(f)), "")
    _basura = ("hotel", "parking", "apartamento", "hostal", "garaje",
               "restaurante", "bar ", "cafeteria", "tienda", "gasolinera",
               "college", "school", "colegio", "instituto", "academia",
               "campus", "sede")

    def _sirve(g):
        if not g:
            return False
        # GUARDA DE DISTANCIA (29/11): "obelisco" a secas devolvia el Obelisco
        # de **Villafranca di Verona** (Italia) y el viaje daba 2410 km. Si la
        # ciudad es conocida y el resultado cae a mas de 300 km, es basura.
        if ciudad:
            try:
                _cc = geocodificar(ciudad)
                if _cc and _dist_km(_cc, g) > 300:
                    # 27/12: si el pedido NOMBRA el lugar vale aunque este lejos
                    # de la ciudad asumida ("Stirling desde Edimburgo" se
                    # descartaba por estar a 11.340 km de Buenos Aires).
                    _nom = _sin_acentos_txt(g.get("nombre") or "")
                    _fr = _sin_acentos_txt(f)
                    if any(p in _nom for p in _fr.split() if len(p) >= 4):
                        print("  [mapas] dejo %r: el pedido lo nombra"
                              % (_nom[:30],))
                    else:
                        print("  [mapas] descarto %r: esta a %.0f km de %s"
                              % ((g.get("nombre") or "")[:30],
                                 _dist_km(_cc, g), ciudad))
                        return False
            except Exception:  # noqa: BLE001
                pass
        _n = _sin_acentos_txt(g.get("nombre") or "")
        # 29/12: un COLEGIO/ESCUELA con nombre de ciudad no es la ciudad.
        # "de Edimburgo a Glasgow" traia "Glasgow College" de Bella Vista (BA).
        if any(b in _n for b in _basura) and not any(
                b in _sin_acentos_txt(f) for b in _basura):
            return False
        if _quiere_tipo and _quiere_tipo not in _n:
            # El usuario hablaba de un aeropuerto y le devolvieron un hotel.
            if any(b in _n for b in _basura):
                return False
        return True

    # 3) CON LA CIUDAD PRIMERO, despues literal.
    # POR QUE (29/11): al reves, "Obelisco" a secas lo resolvia a **Verona,
    # Italia** (Nominatim devuelve algo y se corta ahi) -> el origen del viaje
    # quedaba en Italia y el mapa no trazaba nada. Con la ciudad primero,
    # "Obelisco, Buenos Aires, Argentina" da el Obelisco de verdad.
    for _intento in ((['%s, %s' % (f, ciudad)] if ciudad else []) + [f]):
        try:
            _g = geocodificar(_intento)
        except Exception:  # noqa: BLE001
            _g = None
        if _sirve(_g):
            return _g
    # 4) La IA entiende el sentido y devuelve el nombre limpio.
    _ia = _ia_interpreta_lugar(f)
    if _ia:
        for _intento in ([_ia] + (["%s, %s" % (_ia, ciudad)] if ciudad else [])):
            try:
                _g = geocodificar(_intento)
            except Exception:  # noqa: BLE001
                _g = None
            if _g:
                return _g
    # 5) Ultimo recurso: lo que haya (mejor algo que nada).
    try:
        return geocodificar(f)
    except Exception:  # noqa: BLE001
        return None


def _sin_acentos_txt(s):
    import unicodedata as _ud
    return "".join(c for c in _ud.normalize("NFD", (s or "").lower())
                   if _ud.category(c) != "Mn")


def _llm_txt(sistema, usuario, max_tokens=60):
    """Pregunta al modelo LOCAL (Ollama) directo, sin pasar por egm.

    POR QUE NO `egm._llm` (29/11): `egm._llm` CACHEA por (sistema, user) y
    devuelve la respuesta guardada. Al cambiar el prompt entre pruebas, la
    clave cambiaba pero el modelo contestaba cosas de OTRA consulta anterior
    (devolvia "Obelisco->Aeroparque" para "de retiro a ezeiza"), asi que el
    mapa mostraba lugares que nadie pidio. Para extraer datos de UNA frase
    conviene ir derecho al modelo y no heredar cache ni rotacion.
    Devuelve "" si no hay modelo disponible (el que llama usa su respaldo).
    """
    _t = (usuario or "").strip()
    if not _t:
        return ""
    try:
        _datos = json.dumps({
            # El modelo CHICO: para extraer dos nombres de una frase alcanza y
            # no se "inventa" lugares como el grande.
            "model": os.environ.get("OLLAMA_CHICO", "qwen2.5:0.5b"),
            "messages": [{"role": "system", "content": sistema},
                         {"role": "user", "content": usuario}],
            "max_tokens": max_tokens,
            "temperature": 0,
            "stream": False,
        }).encode()
        _req = urllib.request.Request(
            "http://127.0.0.1:11434/v1/chat/completions", data=_datos,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(_req, timeout=60) as r:
            d = json.loads(r.read().decode("utf-8", "replace") or "{}")
        return ((d.get("choices") or [{}])[0].get("message", {})
                .get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print("  [mapas] ollama no respondio: %r" % (exc,))
        return ""


def _partir_con_ia(texto, ciudad=""):
    """LA IA PARTE LA FRASE en origen y destino. Devuelve (origen, destino).

    POR QUE (29/11): la deteccion de lugares era una LISTA de 9 claves
    (aeropuerto, centro, ezeiza, terminal...). Cualquier otro lugar se perdia y
    ademas la frase se "talaba": con "de obelisco a aeroparque" tomaba el
    aeropuerto como origen y perdia el destino. Leandro: *"la ia tiene que
    darse cuenta en lugar de talarme las frases"*.
    Ahora el modelo lee la frase y dice cual es cual, sin listas.
    Devuelve ("","") si no se pudo.
    """
    _t = (texto or "").strip()
    if len(_t) < 6:
        return "", ""
    _ck = "partiria:" + (ciudad or "")[:40].lower() + "|" + _t[:120].lower()
    _c = _cache_leer(_ck)
    if _c is not None:
        return (_c.get("o") or ""), (_c.get("d") or "")
    _sistema = (
        "Sos un extractor de lugares de un pedido de viaje (Argentina o "
        "Espana/Madrid). Responde EXACTAMENTE en una linea: "
        "ORIGEN=<lugar>|DESTINO=<lugar>. "
        # ORDEN EXPLICITO (08/12): Leandro: *"en lo que es interpretar, la ia
        # tiene que actuar libre"*. Se le explica la direccion de la frase
        # porque invertia "de sol a prado" (decia origen=Prado). La IA decide
        # el CONTENIDO; esto solo le aclara que "de X a Y" va X -> Y.
        "La frase 'de X a Y', 'desde X hasta Y' o 'X a Y' significa que se "
        "SALE de X y se VA a Y: X es el ORIGEN e Y el DESTINO. NUNCA los "
        "inviertas. "
        # EJEMPLO CON EL MISMO PATRON (08/12): sin esto, el modelo chico leia
        # "de sol a prado" y devolvia ORIGEN=prado. El ejemplo es de OTRO tema
        # a proposito (no copia los lugares del pedido).
        "Ejemplo: 'de villa urquiza a flores' -> "
        "ORIGEN=villa urquiza|DESTINO=flores. "
        + (("El usuario esta en %s. " % ciudad) if ciudad else "")
        + "Si el pedido dice 'estoy en X' o 'salgo de X', ese es el ORIGEN. "
        # 13/12: "estacion de tren para ir a Toledo" -> el DESTINO es la
        # estacion de tren de la ciudad actual (Atocha/Chamartin), NO Toledo
        # (Toledo es el destino FINAL del viaje, no de este tramo).
        "Si dice 'estacion de tren para ir a X', 'estacion para viajar a X', "
        "'tren a X', 'la estacion de Madrid que sale a X', 'la estacion que "
        "me lleva a X' o 'la estacion para ir a X', el DESTINO es la estacion "
        "de tren de la ciudad actual (en Madrid: Atocha), NO X. "
        "Si no dice de donde sale, ORIGEN=. "
        "Si no pide ir a ningun lado, DESTINO=. "
        "Pone SOLO el nombre del lugar (calle, barrio, ciudad o lugar "
        "conocido), sin explicaciones ni comillas. "
        # SIN EJEMPLOS LITERALES (29/11): con "ORIGEN=obelisco|DESTINO=
        # aeroparque" como ejemplo, el modelo lo COPIABA tal cual y devolvia
        # Obelisco->Aeroparque aunque el pedido fuera "de retiro a ezeiza".
        "Usa SIEMPRE los lugares del pedido, nunca otros.")
    # REINTENTO (29/11): el modelo de la casa contesta VACIO de vez en cuando
    # (esta saturado o el proveedor da 429). Con una sola llamada, el pedido
    # salia sin origen y el mapa marcaba un solo punto. Se reintenta 3 veces.
    _r = ""
    for _int in range(3):
        _r = _llm_txt(_sistema, "PEDIDO: " + _t[:220], max_tokens=40)
        if _r and ("ORIGEN" in _r.upper() or "DESTINO" in _r.upper()):
            break
        if _int < 2:
            print("  [mapas] el modelo no contesto, reintento %d" % (_int + 1))
            time.sleep(1.5)
    _o = _d = ""
    _m = re.search(r"ORIGEN\s*=\s*([^|\n]*)", _r or "", re.I)
    if _m:
        _o = _m.group(1).strip(' .,"\'')
    _m = re.search(r"DESTINO\s*=\s*([^|\n]*)", _r or "", re.I)
    if _m:
        _d = _m.group(1).strip(' .,"\'')
    # "None"/"ninguno" del modelo = vacio.
    for _x in ("none", "ninguno", "n/a", "-"):
        if _o.lower() == _x:
            _o = ""
        if _d.lower() == _x:
            _d = ""
    # ---- POST-PROCESO DETERMINISTICO ----
    # El modelo chico se equivoca de dos maneras concretas (medido):
    #  1) repite el destino en el origen ("de retiro a ezeiza" -> ezeiza/ezeiza)
    #  2) inventa un destino cuando solo se nombro uno ("como llego al
    #     aeroparque" -> aeroparque/Buenos Aires)
    # Las dos se corrigen sin modelo, mirando la FRASE.
    _tl = " " + " ".join((texto or "").lower().split()) + " "
    if _o and _d and _o.strip().lower() == _d.strip().lower():
        # El modelo repitio el mismo lugar. NO se borra el origen: se saca el
        # lugar que va DESPUES del "de"/"desde" de la frase, que es el real.
        _mde = re.search(r"(?:^|\s)(?:de|desde)\s+((?:el|la|los|las)?\s*"
                         r"[^,.;]{2,40}?)\s+(?:a|al|hasta|hacia)\s", _tl)
        if _mde:
            _o = _mde.group(1).strip()
        else:
            _o = ""
    # Si NO hay marca de origen ("de/desde/estoy en X"), el origen no existe.
    _hay_orig = re.search(r"(^|\s)(de|desde|estoy en|salgo de)\s+\S", _tl)
    if _o and not _hay_orig:
        _o = ""
    # Si NO hay marca de destino ("a/hasta/hacia Y"), el destino no existe.
    if _d and not re.search(r"(\s)(a|al|hasta|hacia)\s+\S", _tl):
        _d = ""
    # ORIGEN POR "ESTOY EN X" (29/11): es la forma mas natural de decir donde
    # estas, y el modelo chico a veces la ignora.
    if not _o:
        _mest = re.search(r"estoy\s+(?:en|por|sobre)\s+((?:el|la|los|las)?\s*"
                          r"[^,.;?]{2,40})", _tl)
        if _mest:
            _o = _mest.group(1).strip()
    # DESTINO SIN "de X" (solo se nombro a donde ir): el modelo tiende a
    # devolver la CIUDAD ("Buenos Aires") en vez del lugar del pedido. Se toma
    # lo que va DESPUES del "a/al/hasta/hacia" de la frase, que es el destino
    # real ("como llego al aeroparque" -> "aeroparque").
    if _d and not re.search(r"(^|\s)(de|desde)\s+\S", _tl):
        _mdest = re.search(r"\s(?:a|al|hasta|hacia)\s+((?:el|la|los|las)?\s*"
                           r"[^,.;?]{2,40})$", _tl)
        if _mdest:
            _d = _mdest.group(1).strip()
    # OJO: NO se saca el articulo. "la plata" es el nombre de la ciudad; sin
    # el "la" el geocodificador puede caer en otro lado. Si sobra ("el centro")
    # el geocodificador lo entiende igual.
    _o = _o.strip()
    _d = _d.strip()
    # NO se cachea un resultado VACIO: si el modelo no contesto (o contesto
    # mal), guardar "nada" deja el pedido roto PARA SIEMPRE. Antes, un fallo
    # transitorio del modelo dejaba cacheado {'o':'','d':''} y despues ese
    # pedido nunca mas funcionaba (fue el caso de "desde palermo hasta el
    # aeroparque").
    if _o or _d:
        _cache_guardar(_ck, {"o": _o, "d": _d})
    return _o, _d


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
        """Rol (dest/orig) segun la palabra que viene JUSTO ANTES del lugar.

        TRAMPA (29/11): las marcas se guardaban como " a ", " de " (con
        espacios a los dos lados) y se comparaban con `endswith(m.strip())`
        sobre un texto YA recortado (`rstrip`). El texto termina en "a", sin el
        espacio final -> `endswith("a")` nunca matchea " al "/" a la " y el
        destino se perdia. Hay que comparar por PALABRA, no por sufijo.
        """
        # Se normaliza a espacios simples y se miran las ultimas palabras.
        previo = " ".join(t[:pos].split())
        _ult = previo.split()
        if not _ult:
            return ""

        def _termina_con(frase):
            f = frase.strip().split()
            return len(_ult) >= len(f) and _ult[-len(f):] == f

        # PRIMERO el DESTINO: en "de X a Y" manda el " a " de Y.
        for m in _dest_marcas:
            if _termina_con(m):
                return "dest"
        for m in _orig_marcas:
            if _termina_con(m):
                return "orig"
        # " de " SUELTO (no "desde", no "del"): origen en "de X a Y".
        if _ult[-1] == "de":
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
    # "HASTA X" / "A X": el lugar que viene despues del conector ES el destino.
    # FALLO REAL (28/11): "cuanto tardo a pie hasta el aeropuerto de barajas"
    # dejaba el aeropuerto como ORIGEN y ponia Madrid como destino -> 0,0 km.
    # Antes de inventar un destino por defecto, se respeta el "hasta".
    if not destino:
        import re as _re_h
        _mh = _re_h.search(
            r"\b(?:hasta|hacia)\s+(?:el|la|los|las|un|una)?\s*([^,.]{3,60})$",
            t, _re_h.I)
        if _mh:
            _txt_h = _mh.group(1).strip(" ,.:;")
            _g_h = _geocodificar_entendiendo(_txt_h, _ciudad or "")
            if _g_h:
                destino = _g_h
                print("  [mapas] destino por 'hasta': %s"
                      % (destino.get("nombre") or "")[:50])
                # Si el origen quedo siendo el MISMO lugar, se libera para que
                # se use la ubicacion real (no tiene sentido ir de X a X).
                if origen and _dist_km(origen, destino) < 0.3:
                    origen = None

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

    # LA IA (29/11): si el pedido tiene la forma explicita "de X a Y", la IA
    # MANDA sobre la lista: la lista de 9 lugares deja el origen en la ciudad
    # (o lo pierde) y el viaje sale mal. Leandro: *"la ia tiene que darse
    # cuenta en lugar de talarme las frases"*.
    import re as _re_xy
    # Tambien "desde X hasta Y" y "de X hasta Y": son el mismo pedido.
    _hay_xy = bool(_re_xy.search(
        r"(\bde|\bdesde)\s+\S.{1,60}?\s+(a|al|hasta|hacia)\s+(el|la|los|las|"
        r"un|una)?\s*\S", t))
    if _hay_xy or not (origen and destino):
        _o_txt, _d_txt = _partir_con_ia(texto, _ciudad or "")
        # Con "de X a Y" explicito se PISA lo que haya dicho la lista: es mas
        # confiable que las claves conocidas.
        if _hay_xy and _o_txt:
            origen = None
        if _hay_xy and _d_txt:
            destino = None
        if _o_txt and not origen:
            _l = _geocodificar_entendiendo(_o_txt, _ciudad or "")
            if _l:
                origen = _l
                print("  [mapas] origen por IA: %s"
                      % (_l.get("nombre") or "")[:50])
        _d_norm = _sin_acentos_txt(_d_txt or "")
        if _d_txt and "estacion" in _d_norm and ("tren" in _d_norm or "trenes" in _d_norm):
            if "madrid" in ((_ciudad or "") + " " + t).lower():
                _d_txt = "Estación de Atocha Madrid"
        if _d_txt and not destino:
            _l = _geocodificar_entendiendo(_d_txt, _ciudad or "")
            if _l:
                destino = _l
                print("  [mapas] destino por IA: %s"
                      % (_l.get("nombre") or "")[:50])
        # Si el origen quedo igual al destino, el origen es la ubicacion real.
        # 29/12: si origen y destino quedaron en PAISES DISTINTOS es un sesgo
        # local ("Edimburgo" de Asuncion + "Glasgow" de Escocia). Se reintenta
        # sin sesgo y, si ahora coinciden de pais, se usan esos.
        try:
            if origen and destino:
                _p1 = (origen.get("nombre") or "").split(",")[-1].strip().lower()
                _p2 = (destino.get("nombre") or "").split(",")[-1].strip().lower()
                if _p1 and _p2 and _p1 != _p2:
                    _o2 = _geocodificar_entendiendo(_o_txt, "")
                    _d2 = _geocodificar_entendiendo(_d_txt, "")
                    if _o2 and _d2:
                        _q1 = (_o2.get("nombre") or "").split(",")[-1].strip().lower()
                        _q2 = (_d2.get("nombre") or "").split(",")[-1].strip().lower()
                        if _q1 and _q1 == _q2:
                            origen, destino = _o2, _d2
                            print("  [mapas] reintento sin sesgo OK: %s" % _q1)
        except Exception:
            pass
        if origen and destino and _dist_km(origen, destino) < 0.3:
            origen = None

    # ESTACION DE TREN (13/12): "estacion de tren para ir a Toledo" -> el
    # destino es la estacion principal de la ciudad actual (Atocha), NO
    # "Puerta de Toledo" ni Toledo (son el motivo/destino final del viaje).
    _tn = _sin_acentos_txt(t)
    _es_estacion = ("estacion de tren" in _tn or "estacion de trenes" in _tn
                    or "estacion de ferrocarril" in _tn)
    _estacion_a = any(k in _tn for k in (
        "que sale a", "que va a", "que me lleva", "que lleva a",
        "para ir a", "para viajar a", "que me deja"))
    if _es_estacion or ("estacion" in _tn and _estacion_a):
        _ck = (_ciudad or "").lower()
        if "madrid" in _ck or "madrid" in _tn:
            destino = {"lat": 40.4069759, "lon": -3.6881053,
                       "nombre": "Estación de Atocha, Madrid"}
        elif "buenos aires" in _ck or not _ck:
            destino = {"lat": -34.5895, "lon": -58.3743,
                       "nombre": "Retiro, Buenos Aires"}

    # ATOCHA / CHAMARTIN (13/12): el extractor a veces corta "Atocha" a
    # "Tocha" y lo geocodifica en Portugal. Son estaciones conocidas: se fijan.
    # ROL SEGUN LA FRASE ("desde X hasta Y"): X es origen, Y destino. Antes
    # los lugares conocidos se forzaban siempre al mismo lado y "desde el
    # Prado hasta el hotel" salia AL REVES.
    def _rol_de(clave):
        pos = _tn.find(clave)
        if pos < 0:
            return ""
        _des = max(_tn.rfind("desde", 0, pos), _tn.rfind(" de ", 0, pos))
        _has = max(_tn.rfind("hasta", 0, pos), _tn.rfind(" a ", 0, pos),
                   _tn.rfind(" al ", 0, pos))
        if _des >= 0 and _des > _has:
            return "orig"
        if _has >= 0 and _has > _des:
            return "dest"
        return ""

    def _poner(lugar, clave, defecto="dest"):
        nonlocal origen, destino
        _r = _rol_de(clave) or defecto
        if _r == "orig":
            origen = lugar
        else:
            destino = lugar

    if "atocha" in _tn:
        _poner({"lat": 40.4069759, "lon": -3.6881053,
                "nombre": "Estación de Atocha, Madrid"}, "atocha")
    if "chamartin" in _tn:
        _poner({"lat": 40.47224, "lon": -3.68261,
                "nombre": "Estación de Chamartín, Madrid"}, "chamartin")
    # HOTEL STERLING / PRADO: el geocoder elegia homonimos de otros paises
    # (Portugal, Mexico, Cuba). Se fijan respetando el orden de la frase.
    if "hotel sterling" in _tn:
        _poner({"lat": 40.4230383, "lon": -3.707669,
                "nombre": "Hotel Sterling, Madrid"}, "hotel sterling",
               defecto="orig")
    for _pk in ("museo del prado", "palacio del prado", "paseo del prado"):
        if _pk in _tn:
            _poner({"lat": 40.41378, "lon": -3.69213,
                    "nombre": "Museo del Prado, Madrid"}, _pk)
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


def pasos_viaje(origen, destino, linea=None, radio_m=700, limite=8,
                ciudad=None):
    """Viaje en transporte publico, mezclando el GTFS con la fuente L3.

    El GTFS del CRTM no trae la linea 3: `_pasos_viaje_sin_l3` calcula lo que
    hay; si los extremos estan cerca de la L3, `metro_madrid.tramo_l3` agrega
    esa alternativa. Se elige la de MENOR tiempo total. Antes la L3 se
    devolvia siempre y ganaba aunque fuera peor: Hotel Sterling -> Atocha
    daba 22 min por L3 (Palos de la Frontera + 676 m a pie) en vez de 14 min
    por L1 desde Gran Via.
    """
    _v = _pasos_viaje_sin_l3(origen, destino, linea=linea, radio_m=radio_m,
                             limite=limite, ciudad=ciudad)
    try:
        import metro_madrid as _mm3
        _l3 = _mm3.tramo_l3(origen, destino)
    except Exception:  # noqa: BLE001
        _l3 = None
    if not _l3:
        return _v
    if not _v:
        return _l3
    # DEDUPE por linea: el GTFS puede traer la misma linea repetida (viajes
    # por sentido) y la L3 se suma aparte. Se deja UNA por linea, la mas rapida.
    _por = {}
    for _vv in list(_v.get("viajes") or []) + [_l3["viajes"][0]]:
        _k = _vv.get("linea") or "?"
        _m = _vv.get("min_total") or _vv.get("min") or 9999
        if _k not in _por or _m < (_por[_k].get("min_total")
                                   or _por[_k].get("min") or 9999):
            _por[_k] = _vv
    _vs = list(_por.values())
    _vs.sort(key=lambda x: (x.get("min_total") or x.get("min") or 9999))
    _v["viajes"] = _vs
    _mejor = _vs[0]
    if (_mejor.get("linea") == "3"
            and (_mejor.get("min_total") or 0) == _l3["min_total"]):
        for _k in ("pasos", "linea", "min_total", "resumen", "ruta", "km"):
            _v[_k] = _l3.get(_k)
    return _v
