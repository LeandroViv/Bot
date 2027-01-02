"""VIGIA DE LA PLAYLIST (27/12): reintenta el agregado y MANTIENE la cola.

Catalogo grande por vibra: el refill con IA depende del LLM y con el proxy en
402 la cola quedaba vacia (y en el cierre no habia nada para agregar). Esto no
usa LLM: siembra titulos conocidos y resuelve los video ids por YouTube.
"""
import os
import sys
import time

VOZ = os.path.realpath("/workspace/voz")
P = os.path.dirname(VOZ)
sys.path.insert(0, os.path.join(P, "tgbot"))
import radio_levyra as r  # noqa: E402

CATALOGO = {
    "blues": [
        "Muddy Waters - Hoochie Coochie Man", "Muddy Waters - Mannish Boy",
        "Muddy Waters - Rollin Stone", "Muddy Waters - Got My Mojo Working",
        "Howlin Wolf - Spoonful", "Howlin Wolf - Smokestack Lightning",
        "Howlin Wolf - Little Red Rooster", "Howlin Wolf - Killing Floor",
        "Elmore James - Dust My Broom", "Elmore James - The Sky Is Crying",
        "Elmore James - Shake Your Moneymaker", "B.B. King - The Thrill Is Gone",
        "B.B. King - Sweet Little Angel", "B.B. King - Rock Me Baby",
        "B.B. King - Every Day I Have the Blues", "T-Bone Walker - Call It Stormy Monday",
        "T-Bone Walker - T-Bone Shuffle", "Etta James - At Last",
        "Etta James - Id Rather Go Blind", "Etta James - Something's Got a Hold on Me",
        "Little Walter - My Babe", "Little Walter - Juke",
        "Little Walter - Blues with a Feeling", "Sonny Boy Williamson - Help Me",
        "Sonny Boy Williamson - Bring It On Home", "Jimmy Reed - Honest I Do",
        "Jimmy Reed - Baby What You Want Me to Do", "Freddie King - Hide Away",
        "Freddie King - Going Down", "Otis Rush - Double Trouble",
        "Otis Rush - I Cant Quit You Baby", "Albert King - Born Under a Bad Sign",
        "Albert King - The Hunter", "Willie Dixon - I Just Want to Make Love to You",
        "Big Mama Thornton - Ball and Chain", "Big Mama Thornton - Hound Dog",
        "Snooks Eaglin - Thats All Right", "Junior Wells - Messin with the Kid",
        "Buddy Guy - Damn Right Ive Got the Blues", "Stevie Ray Vaughan - Texas Flood",
        "Robert Johnson - Cross Road Blues", "John Lee Hooker - Boogie Chillen",
        "John Lee Hooker - Boom Boom", "Koko Taylor - Wang Dang Doodle",
    ],
    "cumbia": [
        "Los Wemblers - La Danza del Petrolero", "Los Mirlos - La Danza de los Mirlos",
        "Chicha Libre - Sonido Amazonico", "Juaneco y su Combo - Mujer Hilandera",
        "Los Destellos - Elsa", "Pintura Roja - El Chinito", "Cuarteto Continental - Sirena",
        "Los Shapis - El Aguajal", "La Sonora Dinamita - Mi Cucu",
        "Los Angeles de Charly - Un Sueño", "Grupo Bryndis - Te Vas",
        "Los Bukis - Tu Carcel", "Los Askis - Cumbia del Sol", "Aniceto Molina - La Burrita",
    ],
    "rock": [
        "Los Gatos - La Balsa", "Almendra - Muchacha Ojos de Papel",
        "Vox Dei - Presente", "Pappo's Blues - El Hombre Suburbano",
        "Manal - Jugo de Tomate", "Sui Generis - Rasguña las Piedras",
        "Serú Girán - Seminare", "Charly Garcia - Nos Siguen Pegando Abajo",
        "Fito Paez - El Amor Despues del Amor", "Soda Stereo - De Musica Ligera",
        "Patricio Rey - Ji Ji Ji", "Divididos - Que Tal", "Bersuit - Los Eternos",
        "La Renga - La Balada del Diablo y la Muerte", "Catupecu Machu - Y Lo Que Quiero",
    ],
    "jazz": [
        "Miles Davis - So What", "Miles Davis - All Blues", "John Coltrane - Giant Steps",
        "John Coltrane - Naima", "Bill Evans - Waltz for Debby",
        "Chet Baker - My Funny Valentine", "Duke Ellington - Take the A Train",
        "Count Basie - April in Paris", "Thelonious Monk - Round Midnight",
        "Charlie Parker - Ornithology", "Oscar Peterson - C Jam Blues",
        "Stan Getz - The Girl from Ipanema", "Dave Brubeck - Take Five",
        "Art Blakey - Moanin", "Herbie Hancock - Cantaloupe Island",
    ],
    "tango": [
        "Carlos Gardel - Por una Cabeza", "Carlos Gardel - El Dia Que Me Quieras",
        "Anibal Troilo - Sur", "Osvaldo Pugliese - La Yumba",
        "Juan D'Arienzo - El Choclo", "Astor Piazzolla - Libertango",
        "Astor Piazzolla - Adios Nonino", "Goyeneche - Naranjo en Flor",
        "Edmundo Rivero - Caminito", "Roberto Goyeneche - Balada para un Loco",
        "Julio Sosa - Cambalache", "Alfredo De Angelis - El Tango del Adios",
    ],
    "cuarteto": [
        "Carlos Mona Jimenez - Beso a Beso", "La Mona Jimenez - Bum Bum",
        "Rodrigo - La Mano de Dios", "Cuarteto de Oro - El Marginal",
        "Jean Carlos - Mar de Copas", "Ulises Bueno - Tu Carcel",
        "Damián Cordoba - Amor Infiel", "La Barra - El Bombon Asesino",
    ],
    "folklore": [
        "Mercedes Sosa - Gracias a la Vida", "Mercedes Sosa - Alfonsina y el Mar",
        "Atahualpa Yupanqui - Los Ejes de Mi Carreta", "Los Chalchaleros - Luna Tucumana",
        "Los Fronterizos - Zamba del Che", "Soledad - Tren del Cielo",
        "Los Nocheros - La Pomeña", "Chaqueño Palavecino - La Ley y la Trampa",
        "Horacio Guarany - Si Se Calla el Cantor", "Los Hermanos Abalos - Agitando Pañuelos",
    ],
    "pop": [
        "Soda Stereo - Persiana Americana", "Virus - Wadu Wadu",
        "Miranda - Don", "Babasonicos - Yegua", "Coti - Nada Fue un Error",
        "Diego Torres - Color Esperanza", "Shakira - Antologia",
        "Luis Miguel - La Incondicional", "Natalia Lafourcade - Hasta la Raiz",
        "Julieta Venegas - Me Voy", "Bomba Estereo - Soy Yo", "Mon Laferte - Tu Falta de Querer",
    ],
}
GENERICO = CATALOGO["blues"]


def mantener_cola():
    d = r._leer()
    vib = (d.get("vibe") or "").strip()
    if not vib:
        return
    cola = r._cola_actual(d)
    con_id = [x for x in cola if x.get("id")]
    if len(con_id) >= 25:
        return
    if time.time() - float(d.get("siembra_ts") or 0) < 90:
        return
    pool = CATALOGO.get(vib.lower(), GENERICO)
    hist = set(x.lower() for x in (d.get("historial") or []) if isinstance(x, str))
    ya = set((x.get("q") or "").lower() for x in cola)
    nuevos = [q for q in pool if q.lower() not in hist and q.lower() not in ya][:25]
    if not nuevos:
        nuevos = [q for q in pool if q.lower() not in ya][:25]
    if not nuevos:
        nuevos = pool[:25]          # ultimo recurso: se repite el catalogo
    # Si el historial ya tiene casi todo el catalogo, se permite REPETIR
    # (antes sembraba 1 solo tema y la cola quedaba vacia).
    if len(nuevos) < 25:
        nuevos = [q for q in pool if q.lower() not in ya][:25]
    # ORDEN: primero a la COLA y despues resolver:  actualiza
    # los items de la cola EN SU LUGAR (si se le pasan sueltos no los encuentra
    # y, si no hay id, los purga).
    d["siembra_ts"] = time.time()
    d["cola"] = cola + [{"q": q, "dur": 210} for q in nuevos]
    r._guardar(d)
    print("[vigia] siembro %d de %r (resolviendo ids...)" % (len(nuevos), vib),
          flush=True)
    try:
        r._resolver_ids(d["cola"], tope_seg=60)
    except Exception as e:  # noqa: BLE001
        print("[vigia] resolver ids: %r" % (e,), flush=True)
    d = r._leer()
    print("[vigia] cola total %d | con id %d"
          % (len(d.get("cola") or []),
             len([x for x in (d.get("cola") or []) if x.get("id")])), flush=True)

ultimo = 0.0
intentos = 0
aviso = False
print("[vigia] arranco (cada 10 s) | %s | catalogo: %d generos"
      % (P, len(CATALOGO)), flush=True)
while True:
    try:
        mantener_cola()
        gp = r.guardar_pendiente()
        if gp.get("hay") and gp.get("listo"):
            if not ultimo:
                ultimo = time.time()
                print("[vigia] cierre de lista: orden de agregado pendiente (%d temas)"
                      % gp.get("n", 0), flush=True)
            # BACKOFF + TOPE: si la app no toma la orden, se reintenta cada vez
            # mas espaciado y a los 5 intentos se DEJA vencer. Antes era cada
            # 20 s sin tope: 1525 reintentos de los mismos 9 temas. Peor: cada
            # reintento refrescaba `guardar_ts`, asi que `guardar_pendiente`
            # nunca la daba por vencida (900 s) y el bucle no terminaba nunca.
            # Hoy nadie consume la orden (la PWA tiene `_quizasGuardar`
            # desactivada y la APK guarda por el sondeo nativo), asi que lo
            # correcto es dejar que venza.
            elif intentos < 5 and time.time() - ultimo >= min(20 * (2 ** max(0, intentos - 1)), 300):
                d = r._leer()
                tanda = d.get("guardar_tanda") or []
                if tanda:
                    d["guardar_ts"] = time.time() - 60
                    r._guardar(d)
                    intentos += 1
                    ultimo = time.time()
                    print("[vigia] reintento de agregado #%d (%d temas)"
                          % (intentos, len(tanda)), flush=True)
                    if intentos >= 3 and not aviso:
                        aviso = True
                        print("[vigia] AVISO: la app no toma el agregado", flush=True)
                    if intentos >= 5:
                        print("[vigia] dejo vencer la orden: nadie la consume",
                              flush=True)
        else:
            if ultimo:
                print("[vigia] orden tomada por la app: ok", flush=True)
            ultimo, intentos, aviso = 0.0, 0, False
    except Exception as e:  # noqa: BLE001
        print("[vigia] error: %r" % (e,), flush=True)
    time.sleep(10)
