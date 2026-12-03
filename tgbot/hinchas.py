"""HINCHAS (goldfish futboleros): cada uno es hincha de un EQUIPO y mira TODO con
su enfoque propio. Surgen ESPONTANEAMENTE cuando el tema es de futbol, se GUARDAN,
y los nuevos que aparecen tambien se guardan.

IDEA (de Leandro): "armame goldfish que sean hinchas de equipos de futbol y que
surjan espontaneamente cuando el tema sea de eso; que los hinchas se guarden y si
espontaneamente van surgiendo mas que se guarden. Y que cada hincha de equipo tenga
un enfoque propio".

COMO FUNCIONA:
  1. DETECCION: `es_tema_futbol(texto)` -> si el pedido habla de futbol (clasico,
     partido, copa, tecnico, jugador, camiseta, penal, offside...).
  2. PLANTEL: se juntan los hinchas YA GUARDADOS (memoria) + los que se suman para
     ESTE tema (el modelo propone equipos, sin lista fija).
  3. ENFOQUE PROPIO: cada hincha critica desde SU equipo: su historia, su estilo,
     su rivalidad, su idiosincrasia. No son "criticos genericos con camiseta":
     el de Boca mira por la garra y la mística; el de River por el juego y la
     institucion; el de Racing por la academia; etc. El enfoque LO ESCRIBE EL
     MODELO para cada equipo (sin hardcodear).
  4. GUARDA: cada hincha nuevo queda en `memoria/hinchas.jsonl` y vuelve solo.

Archivo: /workspace/tgbot/memoria/hinchas.jsonl
  {"equipo":"Boca","hincha":"El Xeneize de la Ribera","enfoque":"...","t":...}
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, "/workspace/tgbot")
BASE = "/workspace/tgbot/memoria"
HINCHAS = os.path.join(BASE, "hinchas.jsonl")

# Palabras que indican TEMA DE FUTBOL (para que surjan solos).
_GATILLOS = (
    "futbol", "fútbol", "futbolistico", "partido", "clasico", "clásico",
    "superclasico", "superclásico", "copa", "libertadores", "mundial",
    "seleccion", "selección", "gol", "penal", "offside", "arquero", "tecnico",
    "técnico", "dt", "jugador", "camiseta", "hinchada", "cancha", "tribuna",
    "boca", "river", "racing", "independiente", "san lorenzo", "huracan",
    "huracán", "velez", "vélez", "estudiantes", "gimnasia", "lanus", "lanús",
    "banfield", "tigre", "rosario central", "newell", "colon", "colón",
    "barcelona", "real madrid", "atletico", "atlético", "milan", "juventus",
    "manchester", "liverpool", "chelsea", "arsenal", "psg", "bayern",
    "peñarol", "penarol", "nacional", "flamengo", "palmeiras", "santos",
    "ascenso", "descenso", "promedio", "transferencia", "mercado de pases",
    "goleador", "copa america", "copa américa", "eliminatorias", "scaloni",
    "messi", "maradona", "riquelme", "roman", "román",
)


def es_tema_futbol(texto):
    """TRUE si el pedido es de FUTBOL (para que surjan los hinchas solos)."""
    t = (texto or "").lower()
    if not t:
        return False
    return any(g in t for g in _GATILLOS)


def _leer():
    try:
        return [json.loads(l) for l in open(HINCHAS, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []


def _escribir(lista):
    os.makedirs(BASE, exist_ok=True)
    tmp = HINCHAS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for h in lista:
            f.write(json.dumps(h, ensure_ascii=False) + "\n")
    os.replace(tmp, HINCHAS)


def guardar(equipo, hincha, enfoque):
    """Guarda un hincha NUEVO (no repite el mismo equipo+nombre)."""
    equipo = (equipo or "").strip()[:40]
    if not equipo:
        return None
    lista = _leer()
    for h in lista:
        if (h.get("equipo", "").lower() == equipo.lower()
                and h.get("hincha", "").lower() == (hincha or "").lower()):
            return h        # ya estaba
    nuevo = {"equipo": equipo, "hincha": (hincha or f"Hincha de {equipo}")[:60],
             "enfoque": (enfoque or "")[:300], "t": time.time()}
    lista.append(nuevo)
    _escribir(lista)
    return nuevo


def guardados(n=20):
    """Los hinchas ya guardados (los mas nuevos primero)."""
    return sorted(_leer(), key=lambda x: x.get("t", 0), reverse=True)[:n]


def _llm(sistema, user, max_tokens=600):
    try:
        import egm as _eg
        return _eg._llm(sistema, user, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001
        return ""


def _json_lista(txt):
    if not txt:
        return []
    m = re.search(r"\[.*\]", txt, re.S)
    if not m:
        return []
    try:
        return json.loads(m.group(0))
    except ValueError:
        try:
            return json.loads(re.sub(r",\s*([\]}])", r"\1", m.group(0)))
        except ValueError:
            return []


def plantel(texto, n=4):
    """Arma el plantel de HINCHAS para este tema: los guardados + los que surgen.

    - Toma hasta `n` hinchas ya guardados (para mantener continuidad).
    - Pide al modelo equipos NUEVOS relevantes al pedido (sin lista fija) y, por
      cada uno, un ENFOQUE PROPIO (su idiosincrasia, su historia, su rivalidad).
    - GUARDA los nuevos.
    Devuelve [{"equipo","hincha","enfoque","nuevo":bool}].
    """
    previos = guardados(n=n)
    equipos_ya = {p["equipo"].lower() for p in previos}
    # El modelo propone equipos + enfoque propio (sin lista fija de equipos).
    r = _llm(
        "Sos un hincha EXPERTO en futbol argentino y mundial. Te doy el PEDIDO del "
        "usuario. Elegí los EQUIPOS cuya mirada aporta algo DISTINTO al tema (ej: "
        "el club involucrado, su rival historico, un club con escuela opuesta). "
        "Por cada equipo, escribí un HINCHA con un enfoque PROPIO Y RECONOCIBLE: "
        "su historia, su estilo de juego, su rivalidad, su idiosincrasia "
        "(Boca=garra y mística; River=juego e institucion; Racing=academia; "
        "Independiente=gloria continental; San Lorenzo=los Carasucias; etc.). "
        "No repitas estos equipos que ya tengo: " + (", ".join(equipos_ya) or "(ninguno)") + ".\n"
        "Responde SOLO JSON: [{\"equipo\":\"...\",\"hincha\":\"un apodo/nombre "
        "de ese hincha\",\"enfoque\":\"como mira el futbol desde ESE club, 1-2 "
        "lineas\"}, ...]",
        f"PEDIDO: {texto}", max_tokens=700)
    nuevos = []
    for d in _json_lista(r)[:max(0, n - len(previos)) + 2]:
        if not isinstance(d, dict) or not d.get("equipo"):
            continue
        eq = str(d["equipo"])[:40]
        if eq.lower() in equipos_ya:
            continue
        h = guardar(eq, str(d.get("hincha") or ""), str(d.get("enfoque") or ""))
        if h:
            equipos_ya.add(eq.lower())
            nuevos.append({**h, "nuevo": True})
    out = [{**p, "nuevo": False} for p in previos] + nuevos

    def _key(x):
        # los que ya estaban primero (continuidad), despues los nuevos
        return (1 if x.get("nuevo") else 0, -x.get("t", 0))
    out.sort(key=_key)
    return out[:n]


def criticar(texto, respuesta, hinchas=None):
    """Cada hincha CRITICA la respuesta desde SU equipo. Devuelve las criticas."""
    eq = hinchas or plantel(texto)
    if not eq:
        return []
    import egm as _eg
    consultas = []
    for h in eq:
        consultas.append((
            f"Sos '{h['hincha']}', hincha de {h['equipo']}. Tu enfoque: {h['enfoque']}\n"
            "Criticá la respuesta del agente desde TU club: que le falta, que "
            "entiende mal del futbol, que un hincha de tu equipo no diria. "
            "2 lineas, concreto, sin vueltas.",
            f"TEMA: {texto}\n\nRESPUESTA A CRITICAR:\n{respuesta}"))
    resp = _eg._llm_batch(consultas, max_tokens=250)
    out = []
    for h, t in zip(eq, resp):
        if t and t.strip():
            out.append({"equipo": h["equipo"], "hincha": h["hincha"],
                        "critica": t.strip()[:400]})
    return out


def pistas(texto):
    """Bloque para el PROMPT: los hinchas guardados (para que Vera hable como ellos)."""
    hs = guardados(6)
    if not hs:
        return ""
    lineas = [f"- {h['equipo']}: {h['enfoque'][:110]}" for h in hs]
    return ("\nHINCHAS QUE CONOCES (mirá el futbol como ellos):\n" + "\n".join(lineas))


def render(hinchas, criticas=None):
    if not hinchas:
        return "No hay hinchas para este tema."
    out = [f"⚽ PLANTEL DE HINCHAS ({sum(1 for h in hinchas if h.get('nuevo'))} nuevos):"]
    for h in hinchas:
        marca = " 🆕" if h.get("nuevo") else ""
        out.append(f"\n  • {h['equipo']} — {h['hincha']}{marca}")
        out.append(f"    enfoque: {h['enfoque'][:150]}")
    if criticas:
        out.append("\n=== CRITICAS (cada uno desde su club) ===")
        for c in criticas:
            out.append(f"\n{c['equipo']} ({c['hincha']}): {c['critica'][:300]}")
    return "\n".join(out)


if __name__ == "__main__":
    tema = " ".join(sys.argv[1:]) or "quien gana el superclasico Boca River"
    print("tema de futbol?", es_tema_futbol(tema))
    hs = plantel(tema)
    print(render(hs))
    print("\n=== guardados (" + str(len(_leer())) + ") ===")
    for h in _leer():
        print(f"  {h['equipo']:18} {h['hincha'][:28]:30} {h['enfoque'][:60]}")
