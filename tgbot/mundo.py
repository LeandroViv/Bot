"""MUNDO DE LOS GOLDFISH: paises, regimenes y economia que EVOLUCIONAN.

Es una simulacion CONTINUADA: cada pais tiene su REGIMEN (monarquia, democracia,
republica, dictadura, teocracia...) y su ECONOMIA; los paises INTERACTUAN
(comercio, diplomacia, conflicto, alianzas); los regimenes cambian; y todo queda
en SNAPSHOTS para seguir desde donde quedo.

Se ACTIVA cuando el usuario lo pide. Cada TURNO avanza la historia. Lo que pasa
se guarda como CONOCIMIENTO (universidad/mejora), asi los goldfish espontaneos
lo usan. Y te CUENTA como va.

Archivos:
  memoria/mundo.json  -> el estado (snapshot): turno, paises, historia
  memoria/mundo.md    -> la cronica legible (turno por turno)
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
ESTADO = os.path.join(BASE, "mundo.json")
CRONICA = os.path.join(BASE, "mundo.md")
SAGA_F = os.path.join(BASE, "mundo_saga.md")

REGIMENES = ("monarquia", "democracia", "republica", "dictadura", "teocracia",
             "oligarquia", "tribal")

_ACTIVAR = ("activa el mundo", "activá el mundo", "simula el mundo",
            "simulá el mundo", "mundo de goldfish", "arranca el mundo",
            "empeza el mundo", "empezá el mundo", "que arranque el mundo",
            "arranquemos el mundo", "crea el mundo", "creá el mundo",
            "prende el mundo", "prendé el mundo")
_DESACTIVAR = ("apaga el mundo", "apagá el mundo", "para el mundo", "pará el mundo",
               "cerra el mundo", "cerrá el mundo", "basta de mundo",
               "pausa el mundo", "pausá el mundo")
_PASO = ("un turno mas", "un turno más", "avanza el mundo", "avanzá el mundo",
         "pasa un turno", "pasa el tiempo en el mundo", "siguiente turno",
         "que pase el tiempo", "otro turno", "avanza un turno", "avanzá un turno")
_CONTAR = ("como va el mundo", "cómo va el mundo", "contame del mundo",
           "contame como va el mundo", "contame cómo va el mundo",
           "que pasa en el mundo", "qué pasa en el mundo", "como esta el mundo",
           "cómo está el mundo", "que onda el mundo", "novedades del mundo",
           "como van los paises", "cómo van los países")


def _leer():
    try:
        d = json.load(open(ESTADO, encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(d):
    try:
        os.makedirs(BASE, exist_ok=True)
        tmp = ESTADO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ESTADO)
    except OSError:
        pass


def existe():
    return bool(_leer().get("paises"))


def activo():
    return bool(_leer().get("activo"))


def parece_activar(t):
    t = (t or "").lower()
    return any(g in t for g in _ACTIVAR)


def parece_desactivar(t):
    t = (t or "").lower()
    return any(g in t for g in _DESACTIVAR)


def parece_paso(t):
    t = (t or "").lower()
    return any(g in t for g in _PASO)


def parece_contar(t):
    t = (t or "").lower()
    return any(g in t for g in _CONTAR)


def _llm(sistema, user, max_tokens=700):
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    return _eg._llm(sistema, user, max_tokens=max_tokens)


def _eg_batch(consultas, max_tokens=200):
    """BATCH: corre varias consultas en PARALELO (ahorra tiempo/tokens)."""
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    return _eg._llm_batch(consultas, max_tokens=max_tokens)


def _json(texto, defecto):
    try:
        m = re.search(r"[\{\[].*[\}\]]", texto or "", re.S)
        if m:
            return json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        pass
    return defecto


# --- Crear el mundo ------------------------------------------------------------
def crear_mundo(n=4):
    """El ELEPHANT funda N paises con regimen, economia y relaciones."""
    r = _llm(
        "Sos el ELEPHANT que FUNDA un mundo de paises. Crea " + str(n) + " paises "
        "variados y creibles, con regimenes DISTINTOS (monarquia, democracia, "
        "republica, dictadura, teocracia...). Cada pais con nombre, regimen, un "
        "lider, poblacion (millones), pib (indice 1-100), inflacion (%), "
        "estabilidad (0-100), militar (0-100). Responde SOLO JSON:\n"
        '[{"nombre":"...","regimen":"...","lider":"...","poblacion":20,'
        '"pib":50,"inflacion":5,"estabilidad":60,"militar":40}, ...]',
        "Funda el mundo.", max_tokens=700)
    lista = _json(r, [])
    if not isinstance(lista, list) or not lista:
        lista = [{"nombre": "Valdoria", "regimen": "monarquia", "lider": "Rey Aldo",
                  "poblacion": 30, "pib": 55, "inflacion": 4, "estabilidad": 65,
                  "militar": 45},
                 {"nombre": "Puerto Claro", "regimen": "democracia",
                  "lider": "Presidenta Ríos", "poblacion": 45, "pib": 60,
                  "inflacion": 9, "estabilidad": 58, "militar": 38}]
    paises = {}
    for p in lista[:8]:
        nom = str(p.get("nombre", "")).strip()[:40]
        if not nom:
            continue
        paises[nom] = {
            "regimen": str(p.get("regimen", "republica")).lower()[:32],
            "lider": str(p.get("lider", "")).strip()[:40],
            "poblacion": _num(p.get("poblacion"), 20, 1, 2000),
            "pib": _num(p.get("pib"), 50, 1, 100),
            "inflacion": _num(p.get("inflacion"), 5, -10, 500),
            "estabilidad": _num(p.get("estabilidad"), 60, 0, 100),
            "militar": _num(p.get("militar"), 40, 0, 100),
            "relaciones": {},
        }
    # relaciones iniciales entre todos (0 = neutral)
    nombres = list(paises)
    for a in nombres:
        for b in nombres:
            if a != b:
                paises[a]["relaciones"][b] = 0
    d = {"activo": True, "turno": 0, "paises": paises, "historia": [],
         "creado": time.time()}
    _guardar(d)
    _escribir_cronica(d)
    return d


def _num(v, defo, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return defo
    return round(max(lo, min(hi, x)), 1)


# --- Un turno ------------------------------------------------------------------
def _ronda_alimentacion(d):
    """RONDA DE ALIMENTACION WEB de la simulacion: aprende causas reales y las
    incorpora (variables causales + lecciones) ANTES de avanzar el turno.

    Asi cada simulacion se maneja con "conocimiento posta": causalidades de
    historia/economia/ciencia que salen de la web. Devuelve cuantas reglas nuevas.
    """
    reglas_nuevas = 0
    try:
        import historia as _hist
        # elige un tema segun lo que esta pasando (los mas inflamables).
        tema = None
        mas_inf = max((p["inflacion"], n) for n, p in d["paises"].items())[1] \
            if d.get("paises") else None
        mas_inest = min((p["estabilidad"], n) for n, p in d["paises"].items())[1] \
            if d.get("paises") else None
        if mas_inf and d["paises"][mas_inf]["inflacion"] > 12:
            tema = "causas de la inflacion alta"
        elif mas_inest and d["paises"][mas_inest]["estabilidad"] < 35:
            tema = "por que caen las dictaduras"
        if tema:
            r = _hist.alimentar(tema)
            reglas_nuevas = len(r.get("reglas", []))
    except Exception:  # noqa: BLE001
        pass
    return reglas_nuevas


def _interacciones_previas(d, n=6):
    """Las ULTIMAS interacciones (eventos) del mundo, para que los goldfish
    'aprendan de las interacciones' ademas del feed historico."""
    hist = d.get("historia") or []
    lineas = []
    for h in hist[-n:]:
        for e in h.get("eventos", []):
            lineas.append(f"[{e.get('tipo','')}] {e.get('descripcion','')}")
    return lineas[-n:]


def paso():
    """Avanza UN TURNO: los paises actuan, interactuan, y la economia cambia."""
    d = _leer()
    paises = d.get("paises") or {}
    if not paises:
        return {"error": "no hay mundo; decime 'activa el mundo'"}
    # 0) DOBLE ALIMENTACION: ronda web (causas reales) + interacciones previas.
    _reglas = _ronda_alimentacion(d)
    situacion = _resumen_estado(paises)
    # 1) Cada pais decide su accion segun regimen e intereses.
    #    Le paso el CONOCIMIENTO (causalidades reales) + lo que paso antes.
    _inter = _interacciones_previas(d)
    try:
        import historia as _hist
        _causal = "\n".join(
            f"- Si {r['factor']}>{r['umbral']}: {r['efecto']} "
            f"{'sube' if r['direccion'] > 0 else 'baja'}"
            for r in _hist.variables()[:6])
    except Exception:  # noqa: BLE001
        _causal = ""
    # 1) Cada pais decide su accion. BATCH: todas las consultas en PARALELO
    #    (ahorra tiempo: antes era un llamado por pais, en serie).
    _sistema_pais = ("Sos el GOBIERNO de un pais. Pensa como SU regimen (una "
                     "monarquia cuida la dinastia; una democracia la opinion "
                     "publica; una dictadura la fuerza; una teocracia la fe). "
                     "Decide UNA accion del turno, mirando las CAUSALIDADES REALES "
                     "y lo que paso antes. Responde SOLO JSON: "
                     '{"accion":"...","tipo":"comercio|diplomacia|conflicto|'
                     'interno","objetivo":"..."}')
    _comun = (f"SITUACION DEL MUNDO:\n{situacion}\n\n"
              f"CAUSALIDADES REALES:\n{_causal or '(sin datos)'}\n\n"
              f"LO QUE PASO ANTES:\n" + "\n".join(_inter or ["(nada todavia)"]))
    _consultas = []
    for nom, p in paises.items():
        _consultas.append((_sistema_pais,
                           f"{_comun}\n\nTU PAIS: {nom} (regimen {p['regimen']}, "
                           f"lider {p['lider']}). DATOS: {json.dumps(p, ensure_ascii=False)}"))
    _respuestas = _eg_batch(_consultas, max_tokens=200)
    intenciones = []
    for (nom, p), r in zip(list(paises.items()), _respuestas):
        it = _json(r, {})
        intenciones.append({"pais": nom, "regimen": p["regimen"],
                            "accion": str(it.get("accion", "se mantiene"))[:200],
                            "tipo": str(it.get("tipo", "interno"))[:20],
                            "objetivo": str(it.get("objetivo", ""))[:120]})
    # 2) Resolver: el mundo reacciona (eventos, cambios, regimenes, escisiones).
    r = _llm(
        "Sos el ARBITRO de un mundo de paises. Te doy el estado y las INTENCIONES "
        "de cada pais este turno. Resolve que pasa, con EFECTOS MARCADOS:\n"
        "- GUERRAS: si dos paises se declaran la guerra, el mas fuerte (militar + "
        "aliados) tiende a ganar; el perdedor PIERDE pib/estabilidad/militar y "
        "puede ser ANEXADO (desaparece) si queda muy debil.\n"
        "- TRATADOS/ALIANZAS: suben mucho las relaciones y el comercio (pib+).\n"
        "- ESCISION: un pais con estabilidad MUY baja (<=25) puede PARTIRSE en dos "
        "(rebelde vs gobierno).\n"
        "- CAMBIOS DE REGIMEN: una dictadura puede caer; una monarquia ser derrocada.\n"
        "Responde SOLO JSON:\n"
        '{"eventos":[{"tipo":"guerra|tratado|alianza|escision|anexion|'
        'crisis|cambio_regimen|comercio","actores":["PaisA","PaisB"],'
        '"descripcion":"..."}],'
        '"cambios":[{"pais":"PaisA","pib":+3,"inflacion":+2,"estabilidad":-5,'
        '"militar":+1,"regimen":"democracia","relacion":["PaisB",-20]}],'
        '"nuevos_paises":[{"nombre":"Nuevo","regimen":"republica","lider":"...",'
        '"poblacion":10,"pib":40,"inflacion":8,"estabilidad":45,"militar":30,'
        '"se_de":"PaisA"}],'
        '"eliminar_paises":["PaisAnexado"],'
        '"cronica":"2-3 frases de la cronica del turno"}',
        f"ESTADO:\n{situacion}\n\nCAUSALIDADES REALES:\n{_causal or '(sin datos)'}\n\n"
        f"LO QUE PASO ANTES:\n" + "\n".join(_inter or ["(nada todavia)"]) + "\n\n"
        f"INTENCIONES:\n{json.dumps(intenciones, ensure_ascii=False)}",
        max_tokens=1000)
    res = _json(r, {})
    eventos = res.get("eventos") or []
    cambios = res.get("cambios") or []
    nuevos = res.get("nuevos_paises") or []
    eliminar = res.get("eliminar_paises") or []
    cronica = str(res.get("cronica", "")).strip()[:600]
    # MOTOR DETERMINISTA: SIEMPRE evoluciona (el modelo chico suele no devolver
    # cambios -> sin esto el mundo quedaba congelado). Fusiono con lo del arbitro.
    try:
        mev, mcam, mnue, melim = _motor(paises, intenciones, int(d.get("turno", 0)) + 1)
        eventos = eventos + mev
        cambios = cambios + mcam
        nuevos = nuevos + mnue
        eliminar = eliminar + melim
    except Exception:  # noqa: BLE001
        pass
    # FALLBACK de cronica: si el arbitro no devolvio, la armo con lo del motor.
    if not cronica:
        acciones = [f"{i['pais']} ({i['regimen']}) {i['accion']}"
                    for i in intenciones if i.get("accion")]
        _ev = "; ".join(e.get("descripcion", "") for e in eventos[:4])
        cronica = ("Turno " + str(int(d.get("turno", 0)) + 1) + ": "
                   + ("; ".join(acciones[:4]) + ". " if acciones else "")
                   + (_ev + "." if _ev else "")) or "Turno sin novedades."
    if not eventos and intenciones:
        eventos = [{"tipo": i.get("tipo", "interno"),
                    "actores": [i["pais"], i.get("objetivo", "")],
                    "descripcion": f"{i['pais']}: {i['accion']}"}
                   for i in intenciones[:6]]
    # 3) Aplicar cambios.
    for c in cambios:
        nom = c.get("pais")
        if nom not in paises:
            continue
        p = paises[nom]
        for campo in ("pib", "inflacion", "estabilidad", "militar"):
            if campo in c:
                try:
                    p[campo] = _num(float(p.get(campo, 0)) + float(c[campo]),
                                    p.get(campo, 0), -500, 2000)
                except (TypeError, ValueError):
                    pass
        # pib/estabilidad/militar acotados
        p["pib"] = _num(p.get("pib"), 50, 1, 100)
        p["estabilidad"] = _num(p.get("estabilidad"), 60, 0, 100)
        p["militar"] = _num(p.get("militar"), 40, 0, 100)
        if c.get("regimen") and str(c["regimen"]).lower() in REGIMENES:
            p["regimen"] = str(c["regimen"]).lower()
        # relaciones_inc: sube/baja TODAS las relaciones por igual (motor).
        if c.get("relaciones_inc"):
            try:
                inc = float(c["relaciones_inc"])
                for otro in list(p["relaciones"]):
                    p["relaciones"][otro] = _num(
                        float(p["relaciones"][otro]) + inc,
                        p["relaciones"][otro], -100, 100)
            except (TypeError, ValueError):
                pass
        rel = c.get("relacion")
        if isinstance(rel, list) and len(rel) == 2 and rel[0] in p["relaciones"]:
            try:
                p["relaciones"][rel[0]] = _num(
                    float(p["relaciones"][rel[0]]) + float(rel[1]),
                    p["relaciones"][rel[0]], -100, 100)
            except (TypeError, ValueError):
                pass
    # 3b) NUEVOS PAISES (escision) y PAISES ELIMINADOS (anexion).
    nombres = list(paises)
    for np in nuevos[:3]:
        nom = str(np.get("nombre", "")).strip()[:40]
        if not nom or nom in paises:
            continue
        paises[nom] = {
            "regimen": str(np.get("regimen", "republica")).lower()[:32],
            "lider": str(np.get("lider", "")).strip()[:40],
            "poblacion": _num(np.get("poblacion"), 10, 1, 2000),
            "pib": _num(np.get("pib"), 40, 1, 100),
            "inflacion": _num(np.get("inflacion"), 8, -10, 500),
            "estabilidad": _num(np.get("estabilidad"), 45, 0, 100),
            "militar": _num(np.get("militar"), 30, 0, 100),
            "relaciones": {x: (-40 if x == np.get("se_de") else 0)
                           for x in nombres if x != nom},
        }
        # los demas lo registran (tension con el pais del que se separo).
        for x in nombres:
            if x in paises:
                paises[x]["relaciones"][nom] = -30 if x == np.get("se_de") else 0
        eventos.append({"tipo": "escision", "actores": [nom, np.get("se_de", "")],
                        "descripcion": f"{nom} se separa de {np.get('se_de','')}"})
    for nom in eliminar[:3]:
        if nom in paises and len(paises) > 2:
            del paises[nom]
            for x in paises:
                paises[x]["relaciones"].pop(nom, None)
            eventos.append({"tipo": "anexion", "actores": [nom],
                            "descripcion": f"{nom} fue anexado y deja de existir"})
    d["turno"] = int(d.get("turno", 0)) + 1
    d["paises"] = paises
    entrada = {"turno": d["turno"], "t": time.time(), "cronica": cronica,
               "eventos": [{"tipo": str(e.get("tipo", ""))[:30],
                            "actores": e.get("actores", []),
                            "descripcion": str(e.get("descripcion", ""))[:300]}
                           for e in eventos][:8]}
    hist = d.get("historia") or []
    hist.append(entrada)
    d["historia"] = hist[-60:]
    _guardar(d)
    _escribir_cronica(d, entrada)
    # 4) APRENDER: de las INTERACCIONES saco LECCIONES y CONCEPTOS VALIDOS,
    #    aplicables fuera del mundo (no solo la cronica).
    try:
        _aprender_de(entrada, d["turno"])
    except Exception:  # noqa: BLE001
        pass
    return {"turno": d["turno"], "cronica": cronica, "eventos": entrada["eventos"]}


def _aprender_de(entrada, turno):
    """Extrae LECCIONES y CONCEPTOS validos de lo que paso en el mundo.

    No guarda la cronica cruda: destila PRINCIPIOS aplicables (de geopolitica,
    economia, politica) que los goldfish espontaneos pueden usar.
    """
    import sys as _s
    _s.path.insert(0, "/workspace/tgbot")
    import egm as _eg
    detalle = entrada.get("cronica", "")
    for e in entrada.get("eventos", [])[:6]:
        detalle += f"\n- [{e['tipo']}] {e['descripcion']}"
    r = _eg._llm(
        "Sos un ANALISTA que saca ENSENANZAS de una simulacion geopolitica. Te doy "
        "lo que paso en un turno. Extrae de 2 a 4 LECCIONES o PRINCIPIOS VALIDOS y "
        "APLICABLES mas alla del juego (sobre economia, politica, poder, alianzas, "
        "guerra, estabilidad). Cada linea: un principio GENERAL, no el hecho puntual. "
        "Ejemplo: 'Un pais con alta inflacion pierde estabilidad y queda vulnerable "
        "a golpes de estado.' Responde SOLO lineas '- '.",
        f"LO QUE PASO (turno {turno}):\n{detalle}", max_tokens=400)
    lecciones = [ln.strip()[2:].strip() for ln in (r or "").splitlines()
                 if ln.strip().startswith("- ") and len(ln.strip()) > 15]
    if not lecciones:
        return
    # a) lecciones (las usa `mejora.pistas` -> las ven TODOS los canales).
    try:
        import mejora as _mej
        _mej._agregar_leccion("\n".join(
            f"- (Mundo/geopolitica) {x}" for x in lecciones))
    except Exception:  # noqa: BLE001
        pass
    # b) conceptos validos (los usa `abstraer.pistas_abstraccion`).
    try:
        import abstraer as _abs
        for x in lecciones:
            mm = re.match(r"^(?:el|la|los|las|un|una)?\s*([\wáéíóúñ ]{2,30}?)\s+es\s+"
                          r"(?:un|una|el|la)\s+([\wáéíóúñ ]{2,30})", x, re.I)
            if mm:
                _abs.guardar_concepto(mm.group(1).strip(), mm.group(2).strip(),
                                      fuente="mundo")
    except Exception:  # noqa: BLE001
        pass
    # c) apunte en el departamento de Historia (para consulta del tema).
    try:
        import universidad as _uni
        _uni._guardar_apunte(f"Lecciones del mundo (turno {turno})", lecciones,
                             fuente="simulacion", depto="historia")
    except Exception:  # noqa: BLE001
        pass


def _motor(paises, intenciones, turno):
    """MOTOR determinista: evoluciona el mundo SIEMPRE, aunque el modelo falle.

    Aplica economia, diplomacia, guerras (gana el mas fuerte), anexiones,
    escisiones y cambios de regimen. Devuelve (eventos, cambios, nuevos, eliminar).
    """
    import random as _rnd
    rnd = _rnd.Random(int(turno) * 7919)
    eventos, cambios, nuevos, eliminar = [], [], [], []
    rel_inc = {n: 0 for n in paises}
    objetivos = {}
    # 1) Intenciones: comercio/diplomacia suben relaciones; conflicto las baja.
    for it in intenciones:
        a, ob, tipo = it["pais"], it.get("objetivo", ""), it.get("tipo", "interno")
        if ob in paises and ob != a:
            if tipo == "comercio":
                rel_inc[a] += 8; rel_inc[ob] += 8
            elif tipo in ("diplomacia", "alianza"):
                rel_inc[a] += 12; rel_inc[ob] += 12
            elif tipo == "conflicto":
                rel_inc[a] -= 25; rel_inc[ob] -= 25
                objetivos.setdefault(a, ob)
    for n, inc in rel_inc.items():
        if n in paises and inc:
            cambios.append({"pais": n, "relaciones_inc": inc})
    # 2) ECONOMIA de fondo: inflacion alta baja estabilidad; pib alto la sube.
    for n, p in paises.items():
        d_est = -3 if p["inflacion"] > 15 else (-1 if p["inflacion"] > 8 else 1)
        if p["pib"] > 70:
            d_est += 1
        if p["militar"] > 80:
            d_est -= 1
        cambios.append({"pais": n, "inflacion": round(rnd.uniform(-1, 2), 1),
                        "estabilidad": d_est, "pib": round(rnd.uniform(-1, 1.5), 1)})
    # 2b) REGLAS CAUSALES REALES (alimentador historico): si el factor supera el
    #     umbral, el efecto sube/baja. Asi lo que pasa tiene ASIDERO en historia.
    try:
        import historia as _hist
        for r in _hist.variables():
            for n, p in paises.items():
                base = p.get(r["factor"])
                if base is None:
                    continue
                # Si el FACTOR supera el umbral, el EFECTO se mueve en la direccion
                # de la regla (sube=+, baja=-), con la fuerza indicada.
                if base > r["umbral"]:
                    cambios.append({"pais": n,
                                    r["efecto"]: r["fuerza"] * r["direccion"]})
    except Exception:  # noqa: BLE001
        pass
    # 3) GUERRAS: el mas fuerte gana; el perdedor puede ser ANEXADO.
    for a, ob in list(objetivos.items()):
        if a not in paises or ob not in paises:
            continue
        pa, pb = paises[a], paises[ob]
        gana, pierde = (a, ob) if (pa["militar"] + pa["pib"] * 0.3) >= \
            (pb["militar"] + pb["pib"] * 0.3) else (ob, a)
        eventos.append({"tipo": "guerra", "actores": [a, ob],
                        "descripcion": f"{gana} gana la guerra contra {pierde}"})
        cambios.append({"pais": gana, "militar": -5, "estabilidad": 3, "pib": 2})
        cambios.append({"pais": pierde, "militar": -15, "estabilidad": -20, "pib": -10})
        pp = paises[pierde]
        if (pp["estabilidad"] <= 20 or pp["militar"] <= 12) and len(paises) > 2:
            eliminar.append(pierde)
            eventos.append({"tipo": "anexion", "actores": [gana, pierde],
                            "descripcion": f"{gana} anexa {pierde}"})
            cambios.append({"pais": gana, "pib": 5})
    # 4) ESCISION y CAMBIO DE REGIMEN por estabilidad MUY baja.
    for n, p in list(paises.items()):
        est = p["estabilidad"]
        if est <= 22 and len(paises) < 8 and rnd.random() < 0.5:
            nuevo = f"Rebelde {n}"[:40]
            if nuevo not in paises:
                nuevos.append({"nombre": nuevo, "regimen": "republica",
                               "lider": "Consejo rebelde",
                               "poblacion": max(1, p["poblacion"] * 0.3),
                               "pib": max(5, p["pib"] - 10),
                               "inflacion": p["inflacion"] + 5, "estabilidad": 40,
                               "militar": max(10, p["militar"] - 15), "se_de": n})
                eventos.append({"tipo": "escision", "actores": [nuevo, n],
                                "descripcion": f"{nuevo} se separa de {n}"})
        if est <= 15 and p["regimen"] in ("dictadura", "teocracia", "oligarquia"):
            cambios.append({"pais": n, "regimen": "republica"})
            eventos.append({"tipo": "cambio_regimen", "actores": [n],
                            "descripcion": f"cae el regimen de {n}: pasa a republica"})
    return eventos, cambios, nuevos, eliminar


def _resumen_estado(paises):
    lineas = []
    for nom, p in paises.items():
        rel = ", ".join(f"{k}:{int(v):+d}" for k, v in list(p["relaciones"].items())[:4])
        lineas.append(f"- {nom} ({p['regimen']}, lider {p['lider']}): pib {p['pib']}, "
                      f"inflacion {p['inflacion']}%, estabilidad {p['estabilidad']}, "
                      f"militar {p['militar']}. Relaciones: {rel}")
    return "\n".join(lineas)


# --- Snapshot / cronica --------------------------------------------------------
def _escribir_cronica(d, entrada=None):
    try:
        os.makedirs(BASE, exist_ok=True)
        if entrada is None:
            with open(CRONICA, "w", encoding="utf-8") as f:
                f.write("# MUNDO DE LOS GOLDFISH\n\n")
                f.write(f"Fundado {time.strftime('%Y-%m-%d %H:%M')}\n\n")
                for nom, p in (d.get("paises") or {}).items():
                    f.write(f"## {nom} — {p['regimen']}\nLider: {p['lider']} | "
                            f"pib {p['pib']} | inflacion {p['inflacion']}% | "
                            f"estabilidad {p['estabilidad']} | militar {p['militar']}\n\n")
            return
        with open(CRONICA, "a", encoding="utf-8") as f:
            f.write(f"\n### Turno {entrada['turno']} ({time.strftime('%Y-%m-%d %H:%M')})\n")
            if entrada.get("cronica"):
                f.write(entrada["cronica"] + "\n")
            for e in entrada.get("eventos", []):
                f.write(f"- [{e['tipo']}] {e['descripcion']}\n")
    except OSError:
        pass


def snapshot():
    """Devuelve el snapshot del estado actual (para seguir/guardar)."""
    d = _leer()
    if not d.get("paises"):
        return None
    return {"turno": d.get("turno", 0), "paises": d["paises"],
            "historia": (d.get("historia") or [])[-10:]}


def contar(canal="texto"):
    """Cuenta como va el mundo (ultimo turno + estado de los paises)."""
    d = _leer()
    paises = d.get("paises") or {}
    if not paises:
        return "No hay mundo todavia, che. Deci 'activa el mundo' y lo fundo."
    turno = d.get("turno", 0)
    ult = (d.get("historia") or [{}])[-1]
    if canal == "voz":
        partes = [f"El mundo va por el turno {turno}."]
        if ult.get("cronica"):
            partes.append(ult["cronica"])
        resumen = "; ".join(
            f"{nom} es {p['regimen']} con pib {p['pib']} y estabilidad {p['estabilidad']}"
            for nom, p in list(paises.items())[:4])
        partes.append(resumen + ".")
        return " ".join(partes)[:1200]
    out = f"\U0001F30D *MUNDO DE LOS GOLDFISH* — turno {turno}\n\n"
    if ult.get("cronica"):
        out += f"_{ult['cronica']}_\n\n"
    out += "*Paises:*\n"
    for nom, p in paises.items():
        out += (f"- *{nom}* ({p['regimen']}, {p['lider']}): pib {p['pib']}, "
                f"inflacion {p['inflacion']}%, estabilidad {p['estabilidad']}, "
                f"militar {p['militar']}\n")
    if ult.get("eventos"):
        out += "\n*Ultimos eventos:*\n"
        for e in ult["eventos"][:5]:
            out += f"- [{e['tipo']}] {e['descripcion']}\n"
    return out.rstrip()


def pistas(texto):
    """Conocimiento del mundo para los goldfish ESPONTANEOS (si viene al caso).

    Incluye el estado actual + las ULTIMAS LECCIONES sacadas de la simulacion
    (asi los espontaneos las APLICAN, no solo ven la cronica).
    """
    t = (texto or "").lower()
    claves = ("mundo", "pais", "país", "paises", "países", "regimen", "régimen",
              "monarquia", "monarquía", "democracia", "dictadura", "geopolit",
              "guerra", "diplomacia", "frontera", "imperio", "economia",
              "economía", "inflacion", "inflación", "politica", "política")
    if not any(k in t for k in claves):
        return ""
    d = _leer()
    if not d.get("paises"):
        return ""
    ult = (d.get("historia") or [{}])[-1]
    lineas = [f"El mundo de los goldfish va por el turno {d.get('turno', 0)}."]
    for nom, p in list(d["paises"].items())[:5]:
        lineas.append(f"{nom} es {p['regimen']} (lider {p['lider']}, pib {p['pib']}, "
                      f"estabilidad {p['estabilidad']}).")
    if ult.get("cronica"):
        lineas.append(ult["cronica"])
    # LECCIONES que saco la simulacion (principios aplicables).
    try:
        import universidad as _uni
        for a in _uni.que_sabe("historia"):
            if a.get("tema", "").startswith("Lecciones del mundo"):
                lineas += a.get("hechos", [])[:3]
    except Exception:  # noqa: BLE001
        pass
    # GOLDFISH FIJOS que HABITAN el mundo (departamentos con conocimiento posta):
    # los espontaneos saben con quien comparten el mundo y que saben ellos.
    try:
        import universidad as _uni
        deptos = sorted({a.get("departamento", "general")
                         for a in _uni.que_sabe()})
        if deptos:
            nombres = ", ".join(_uni.titulo(d) for d in deptos[:6])
            lineas.append(f"En este mundo habitan los goldfish fijos de: {nombres}.")
    except Exception:  # noqa: BLE001
        pass
    return ("\nMUNDO SIMULADO (datos y LECCIONES de la simulacion; aplicalos si "
            "vienen al caso):\n" + "\n".join(f"- {x}" for x in lineas))


# --- Auto-avance (como la universidad) -----------------------------------------
def saga():
    """NARRA EL MUNDO EN PROSA DESDE EL PRINCIPIO (una sola cronica continua).

    Junta TODO (fundacion + cada turno con sus eventos) y lo escribe el modelo
    como una SAGA en prosa (parrafos corridos, sin bullets). La guarda en
    `memoria/mundo_saga.md` y la devuelve como texto.
    """
    d = _leer()
    paises = d.get("paises") or {}
    if not paises:
        return None
    hist = d.get("historia") or []
    # armo el material crudo: fundacion + turnos.
    lineas = ["FUNDACION:"]
    for nom, p in paises.items():
        lineas.append(f"- {nom}: regimen {p.get('regimen')}, lider {p.get('lider')}, "
                      f"pib {p.get('pib')}, estabilidad {p.get('estabilidad')}")
    for h in hist:
        ev = "; ".join(e.get("descripcion", "") for e in h.get("eventos", []))
        lineas.append(f"Turno {h.get('turno')}: {h.get('cronica','')} {ev}")
    material = "\n".join(lineas)
    # lo escribo en prosa (en tandas para no exceder el contexto).
    r = _llm(
        "Sos un CRONISTA. Te doy la historia COMPLETA de un mundo de paises (la "
        "fundacion y lo que paso en cada turno). Escribi la SAGA EN PROSA: "
        "parrafos CORRIDOS (nada de listas ni titulos), en rioplatense, contando "
        "como nacio el mundo, como fueron creciendo los paises, los conflictos, "
        "las alianzas y las crisis, hasta hoy. Que se lea como una historia. "
        "Usa SOLO los datos.",
        material[:9000], max_tokens=1500)
    txt = (r or "").strip()
    if not txt:
        # Fallback: la cronica cruda.
        txt = material
    encabezado = ("# LA SAGA DEL MUNDO DE LOS GOLDFISH\n\n"
                  f"_Desde la fundacion hasta el turno {d.get('turno', 0)}._\n\n")
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(SAGA_F, "w", encoding="utf-8") as f:
            f.write(encabezado + txt + "\n")
    except OSError:
        pass
    return encabezado + txt


def enviar_saga():
    """Manda la SAGA por Telegram (mensaje + archivo .md). Devuelve True/False."""
    txt = saga()
    if not txt:
        return False
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import bots as _b
        ok = bool(_b.escribir(("🌍 LA SAGA DEL MUNDO\n\n" + txt)[:3900]))
        try:
            ok = bool(_b.enviar_documento(SAGA_F,
                                          "📜 La saga completa del mundo de los goldfish")) or ok
        except Exception:  # noqa: BLE001
            pass
        return ok
    except Exception:  # noqa: BLE001
        return False


def avanzar_si_toca(cada_seg=1800):
    """Si el mundo esta ACTIVO y paso el tiempo, avanza un turno solo."""
    d = _leer()
    if not d.get("paises") or not d.get("activo"):
        return None
    if time.time() - float(d.get("ultimo_turno", 0)) < cada_seg:
        return None
    r = paso()
    dd = _leer()
    dd["ultimo_turno"] = time.time()
    _guardar(dd)
    return r


def enviar_cronica(r=None):
    """Manda la cronica del ultimo turno por Telegram (aviso proactivo).

    Devuelve True si pudo. Lo llama el vigilante cuando el mundo avanza solo.
    """
    if r is None:
        d = _leer()
        ult = (d.get("historia") or [{}])[-1]
        r = {"turno": d.get("turno", 0), "cronica": ult.get("cronica", ""),
             "eventos": ult.get("eventos", [])}
    d = _leer()
    paises = d.get("paises") or {}
    if not paises:
        return False
    txt = f"\U0001F30D *Mundo de los Goldfish* — turno {r.get('turno')}\n\n"
    if r.get("cronica"):
        txt += r["cronica"] + "\n\n"
    if r.get("eventos"):
        txt += "*Eventos:*\n" + "\n".join(
            f"- [{e.get('tipo','')}] {e.get('descripcion','')}"
            for e in r["eventos"][:5]) + "\n\n"
    txt += "*Paises:*\n" + "\n".join(
        f"- *{n}* ({p['regimen']}): pib {p['pib']}, estabilidad {p['estabilidad']}"
        for n, p in list(paises.items())[:6])
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import bots as _b
        return bool(_b.escribir(txt[:3900]))
    except Exception:  # noqa: BLE001
        return False


