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
def paso():
    """Avanza UN TURNO: los paises actuan, interactuan, y la economia cambia."""
    d = _leer()
    paises = d.get("paises") or {}
    if not paises:
        return {"error": "no hay mundo; decime 'activa el mundo'"}
    situacion = _resumen_estado(paises)
    # 1) Cada pais decide su accion segun regimen e intereses.
    intenciones = []
    for nom, p in paises.items():
        r = _llm(
            f"Sos el GOBIERNO de {nom}, un pais con regimen {p['regimen']} "
            f"(lider: {p['lider']}). Pensa como ESE regimen (una monarquia cuida "
            "la dinastia; una democracia cuida la opinion publica; una dictadura "
            "la fuerza; una teocracia la fe). Decide UNA accion de este turno. "
            'Responde SOLO JSON: {"accion":"...","tipo":"comercio|diplomacia|'
            'conflicto|interno","objetivo":"..."}',
            f"SITUACION DEL MUNDO:\n{situacion}\n\nTU PAIS:\n{json.dumps(p, ensure_ascii=False)}",
            max_tokens=200)
        it = _json(r, {})
        intenciones.append({"pais": nom, "regimen": p["regimen"],
                            "accion": str(it.get("accion", "se mantiene"))[:200],
                            "tipo": str(it.get("tipo", "interno"))[:20],
                            "objetivo": str(it.get("objetivo", ""))[:120]})
    # 2) Resolver: el mundo reacciona (eventos, cambios, regimenes).
    r = _llm(
        "Sos el ARBITRO de un mundo de paises. Te doy el estado y las INTENCIONES "
        "de cada pais este turno. Resolve que pasa: comercio, alianzas, tensiones, "
        "guerras, crisis, cambios de REGIMEN (una dictadura puede caer, una "
        "monarquia puede ser derrocada...). Ajusta economia (pib, inflacion, "
        "estabilidad, militar) y relaciones. Responde SOLO JSON:\n"
        '{"eventos":[{"tipo":"...","actores":["PaisA","PaisB"],"descripcion":"..."}],'
        '"cambios":[{"pais":"PaisA","pib":+3,"inflacion":+2,"estabilidad":-5,'
        '"militar":+1,"regimen":"democracia","relacion":["PaisB",-20]}],'
        '"cronica":"2-3 frases de la cronica del turno"}',
        f"ESTADO:\n{situacion}\n\nINTENCIONES:\n{json.dumps(intenciones, ensure_ascii=False)}",
        max_tokens=900)
    res = _json(r, {})
    eventos = res.get("eventos") or []
    cambios = res.get("cambios") or []
    cronica = str(res.get("cronica", "")).strip()[:600]
    # FALLBACK: si el arbitro no devolvio cronica, la armo con las INTENCIONES.
    # (Antes, si el modelo fallaba, el turno quedaba vacio y no se guardaba nada.)
    if not cronica:
        acciones = [f"{i['pais']} ({i['regimen']}) {i['accion']}"
                    for i in intenciones if i.get("accion")]
        cronica = ("Turno " + str(int(d.get("turno", 0)) + 1) + ": "
                   + "; ".join(acciones[:5]) + ".") if acciones else \
                  "Turno sin novedades."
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
        rel = c.get("relacion")
        if isinstance(rel, list) and len(rel) == 2 and rel[0] in p["relaciones"]:
            try:
                p["relaciones"][rel[0]] = _num(
                    float(p["relaciones"][rel[0]]) + float(rel[1]),
                    p["relaciones"][rel[0]], -100, 100)
            except (TypeError, ValueError):
                pass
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
    # 4) APRENDER: guardo la cronica como conocimiento de los departamentos.
    try:
        import universidad as _uni
        hechos = [cronica] if cronica else []
        for e in entrada["eventos"][:4]:
            if e["descripcion"]:
                hechos.append(f"[{e['tipo']}] {e['descripcion']}")
        if hechos:
            _uni._guardar_apunte(f"Mundo (turno {d['turno']})", hechos,
                                 fuente="simulacion", depto="historia")
            import mejora as _mej
            _mej._agregar_leccion("\n".join(
                f"- (Mundo, turno {d['turno']}) {h}" for h in hechos[:4]))
    except Exception:  # noqa: BLE001
        pass
    return {"turno": d["turno"], "cronica": cronica, "eventos": entrada["eventos"]}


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
    """Conocimiento del mundo para los goldfish ESPONTANEOS (si viene al caso)."""
    t = (texto or "").lower()
    claves = ("mundo", "pais", "país", "paises", "países", "regimen", "régimen",
              "monarquia", "monarquía", "democracia", "dictadura", "geopolit",
              "guerra", "diplomacia", "frontera", "imperio")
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
    return ("\nMUNDO SIMULADO (datos de la simulacion, usalos si viene al caso):\n"
            + "\n".join(f"- {x}" for x in lineas))
