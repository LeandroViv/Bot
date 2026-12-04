"""METODO DE POPPER (conjeturas y refutaciones) para Vera y TODOS sus goldfish.

Regla de oro: cuando un EJEMPLO contradice una REGLA, la regla NO se abandona ni
queda rota: se REFORMULA para que el ejemplo entre y la regla siga sirviendo.
Se guarda la historia (regla vieja, el ejemplo que la rompio, la version nueva),
asi el conocimiento CRECE en vez de acumular reglas muertas.

Sirve para el AGENTE (ambito "agente") y para CUALQUIER goldfish
(ambito "goldfish:<nombre>") o departamento ("depto:<nombre>").

Archivos:
  memoria/popper.jsonl -> reglas con su historia de refutaciones
  memoria/popper.md    -> legible, de un vistazo
"""
import json
import os
import time
import unicodedata

BASE = "/workspace/tgbot/memoria"
REGLAS = os.path.join(BASE, "popper.jsonl")
REGLAS_MD = os.path.join(BASE, "popper.md")


def _plano(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _leer():
    try:
        return [json.loads(l) for l in open(REGLAS, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []


def _escribir(lista):
    os.makedirs(BASE, exist_ok=True)
    tmp = REGLAS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in lista[-500:]:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, REGLAS)
    # version legible
    try:
        with open(REGLAS_MD, "w", encoding="utf-8") as f:
            for r in lista[-500:]:
                f.write(f"## [{r.get('ambito')}] (v{r.get('version')}) "
                        f"{r.get('regla')}\n")
                for h in r.get("historia", [])[:-1]:
                    f.write(f"  - (v{h.get('v')}) {h.get('regla')}\n")
                for x in r.get("refutaciones", []):
                    f.write(f"  - REFUTADA por: {x.get('ejemplo')}"
                            f"{(' -> ' + x['motivo']) if x.get('motivo') else ''}\n")
                f.write("\n")
    except OSError:
        pass


def _llm(sistema, user, max_tokens=300):
    """Cerebro para reformular (reusa el de egm/mejora; si no, NVIDIA directo)."""
    try:
        import egm as _eg
        r = _eg._llm(sistema, user, max_tokens=max_tokens)
        if r:
            return r
    except Exception:  # noqa: BLE001
        pass
    try:
        import mejora as _mej
        r = _mej._llm(sistema, user, max_tokens=max_tokens)
        if r:
            return r
    except Exception:  # noqa: BLE001
        pass
    return None


def _slug(ambito, regla):
    return f"{_plano(ambito)[:40]}:{_plano(regla)[:60]}"


def reglas(ambito=None):
    """Todas las reglas, o solo las de un ambito."""
    rs = _leer()
    if ambito:
        pa = _plano(ambito)
        rs = [r for r in rs if _plano(r.get("ambito", "")) == pa]
    return rs


def conjeturar(ambito, regla, fuente="conjetura"):
    """ACLARA/AGREGA una regla nueva (una CONJETURA, en el sentido de Popper)."""
    regla = (regla or "").strip()
    if not regla:
        return None
    lista = _leer()
    sid = _slug(ambito, regla)
    for r in lista:
        if r.get("id") == sid:
            return r
    nueva = {"id": sid, "ambito": ambito, "regla": regla, "version": 1,
             "fuente": fuente, "historia": [{"v": 1, "regla": regla, "t": time.time()}],
             "refutaciones": [], "t": time.time()}
    lista.append(nueva)
    _escribir(lista)
    return nueva


def probar(regla, ejemplo):
    """TRUE si el EJEMPLO contradice la REGLA (un intento de refutacion).

    No hardcodea: le pregunta al modelo. Si no hay modelo, cae a una heuristica
    simple (mismo tema y negacion explicita).
    """
    r = _llm(
        "Sos un logico. Te doy una REGLA y un EJEMPLO. Responde SOLO 'SI' si el "
        "ejemplo CONTRADICE la regla (la refuta), o 'NO' si no. Nada mas.",
        f"REGLA: {regla}\n\nEJEMPLO: {ejemplo}")
    if r:
        return _plano(r).strip().startswith("si")
    # Respaldo sin modelo: comparten palabras y el ejemplo niega la regla.
    a, b = set(_plano(regla).split()), set(_plano(ejemplo).split())
    return bool(a & b) and any(n in _plano(ejemplo) for n in
                               (" no ", "nunca", "jamas", "salvo", "excepto"))


def _reformular_sin_modelo(regla, ejemplo):
    """Respaldo determinista: conserva la regla y le agrega la excepcion.

    Sirve cuando no hay modelo (o fallo): la regla NO queda rota, se vuelve MAS
    PRECISA al contemplar el caso que la contradijo.
    """
    regla = regla.strip().rstrip(".")
    ej = ejemplo.strip().rstrip(".")
    # Saco un "cuando" inicial del ejemplo para no escribir "salvo cuando cuando".
    if ej.lower().startswith("cuando "):
        ej = ej[7:]
    return f"{regla}, salvo cuando {ej}"


def refutar(ambito, regla, ejemplo, motivo=""):
    """REFORMULA la regla para que el ejemplo que la contradice entre.

    Conserva lo que sigue valiendo (no tira la regla a la basura), suma el caso
    nuevo y guarda la version anterior en la HISTORIA.
    """
    regla = (regla or "").strip()
    ejemplo = (ejemplo or "").strip()
    if not regla or not ejemplo:
        return None
    nueva = _llm(
        "Sos un cientifico que trabaja como Popper: conjeturas y refutaciones. "
        "Te doy una REGLA y un EJEMPLO que la CONTRADICE. REFORMULA la regla para "
        "que el ejemplo quede contemplado, CONSERVANDO lo que sigue valiendo (no "
        "la tires ni la dejes mas vaga: hacela mas precisa). Una o dos lineas, "
        "sin comillas ni explicaciones.",
        f"REGLA: {regla}\n\nEJEMPLO QUE LA CONTRADICE: {ejemplo}"
        + (f"\n\nMOTIVO: {motivo}" if motivo else ""))
    if not nueva:
        # Sin modelo: reformulo conservando la regla (nunca la dejo rota).
        nueva = _reformular_sin_modelo(regla, ejemplo)
    nueva = nueva.strip().strip('"').split("\n")[0].strip()
    lista = _leer()
    sid = _slug(ambito, regla)
    actual = None
    for r in lista:
        if r.get("id") == sid:
            actual = r
            break
    if actual is None:
        actual = {"id": sid, "ambito": ambito, "regla": regla, "version": 1,
                  "fuente": "conjetura",
                  "historia": [{"v": 1, "regla": regla, "t": time.time()}],
                  "refutaciones": [], "t": time.time()}
        lista.append(actual)
    v = int(actual.get("version", 1)) + 1
    actual["refutaciones"].append({"ejemplo": ejemplo[:300], "motivo": motivo[:200],
                                   "v": v, "t": time.time()})
    actual["historia"].append({"v": v, "regla": nueva, "t": time.time()})
    actual["regla"] = nueva
    actual["version"] = v
    actual["id"] = _slug(ambito, nueva)
    actual["t"] = time.time()
    _escribir(lista)
    return actual


def _parecida(regla, texto):
    a = set(w for w in _plano(regla).split() if len(w) > 3)
    b = set(w for w in _plano(texto).split() if len(w) > 3)
    return len(a & b)


def chequear_ejemplo(ambito, ejemplo, motivo=""):
    """Busca la regla mas parecida; si el ejemplo la contradice, la REFORMULA.

    Devuelve el dict de la regla reformulada, o None si no habia regla/nada que
    hacer. Si no hay ninguna regla parecida, NO inventa una (eso lo decide quien
    llama con `conjeturar`).
    """
    rs = reglas(ambito)
    if not rs:
        return None
    rs.sort(key=lambda r: _parecida(r.get("regla", ""), ejemplo), reverse=True)
    mejor = rs[0]
    if _parecida(mejor.get("regla", ""), ejemplo) == 0:
        return None
    if not probar(mejor.get("regla", ""), ejemplo):
        return None
    return refutar(ambito, mejor.get("regla", ""), ejemplo, motivo)


def asimilar(ambito, ejemplos, motivo=""):
    """Aplica el metodo a VARIOS ejemplos (ej: las criticas de un panel)."""
    out = []
    for e in ejemplos or []:
        try:
            r = chequear_ejemplo(ambito, e, motivo)
            if r:
                out.append(r)
        except Exception:  # noqa: BLE001
            pass
    return out


RECHAZADAS = os.path.join(BASE, "popper_rechazadas.jsonl")


def _guardar_rechazada(ambito, correccion, veredicto):
    """Guarda una correccion RECHAZADA por el consenso (queda el rastro)."""
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(RECHAZADAS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "ambito": ambito,
                                "correccion": correccion[:300],
                                "motivo": (veredicto or {}).get("conclusion", "")[:300],
                                "acepta": False}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def consenso_acepta(correccion, contexto="", max_rondas=2):
    """CONSENSO DE GOLDFISH: un panel DEBATE y VOTA si ACEPTA la correccion.

    El ELEPHANT arma el panel. Cada goldfish da su VOTO (SI/NO) con un motivo, y
    ademas el panel DEBATE (se rectifican). Gana la MAYORIA (mas robusto que un
    veredicto unico, que sale ruidoso). Recien si el consenso ACEPTA, la
    correccion se vuelve (o reformula) una REGLA.
    """
    correccion = (correccion or "").strip()
    if not correccion:
        return {"acepta": False, "conclusion": "correccion vacia", "panel": [],
                "votos": {}, "si": 0, "no": 0}
    try:
        import egm as _eg
    except Exception as exc:  # noqa: BLE001
        # Sin panel no puedo juzgar: NO acepto (antes se aceptaba a ciegas).
        return {"acepta": False, "panel": [], "votos": {}, "si": 0, "no": 0,
                "conclusion": f"sin panel de goldfish ({exc!r})"}
    try:
        panel = _eg._generar_goldfish(correccion, contexto or correccion)
    except Exception:  # noqa: BLE001
        panel = list(getattr(_eg, "_PERSONAS", {}).items())

    # 1) VOTO de cada goldfish (en PARALELO): acepta la correccion como regla?
    def _votar(item):
        nombre, persona = item
        r = _eg._llm(
            persona + "\n\nSos un Goldfish con OJOS FRESCOS. Te doy una "
            "CORRECCION que el usuario le hizo a Vera. Decidi si es VALIDA y "
            "GENERAL como para volverse una REGLA (o reformular una existente), "
            "y si es CONSISTENTE con el resto del sistema. Responde SOLO 'SI' o "
            "'NO' y, en la misma linea, el motivo en pocas palabras.",
            f"CORRECCION: {correccion}\n\nCONTEXTO: {contexto or '(sin contexto)'}")
        v = _plano(r or "").strip()
        return (nombre, v.startswith("si"), (r or "").strip()[:160])

    votos_lista = _eg._en_paralelo(_votar, list(panel))
    votos = {n: {"acepta": a, "motivo": m} for n, a, m in votos_lista if n}
    si = sum(1 for _, a, _ in votos_lista if a)
    no = sum(1 for _, a, _ in votos_lista if not a)
    total = si + no

    # 2) DEBATE del panel (se leen y se rectifican) + consenso, para el acta.
    try:
        dlg = _eg.dialogar(
            correccion, panel, que="correccion del usuario", max_rondas=max_rondas,
            extra="El objeto es una CORRECCION que el usuario le hizo a Vera. El "
                  "panel discute si es VALIDA y GENERAL como para volverse una "
                  "REGLA (o reformular una existente). Unos la defienden y otros "
                  "la refutan con casos que la contradigan.")
        con = _eg.consensuar(correccion, dlg, que="correccion")
        rondas = dlg.get("rondas", 0)
    except Exception:  # noqa: BLE001
        con = {"conclusion": "", "acuerdos": [], "desacuerdos": []}
        rondas = 0

    # 3) GANA LA MAYORIA de los votos (empate -> NO acepta, conservador).
    acepta = total > 0 and si > no
    motivos_si = [m for n, a, m in votos_lista if a and m]
    motivos_no = [m for n, a, m in votos_lista if not a and m]
    concl = con.get("conclusion") or ""
    if not concl:
        concl = (motivos_si[0] if acepta and motivos_si
                 else (motivos_no[0] if motivos_no else ""))
    return {"acepta": acepta, "conclusion": concl[:300],
            "panel": [n for n, _ in panel], "votos": votos,
            "si": si, "no": no, "rondas": rondas,
            "acuerdos": con.get("acuerdos", []),
            "desacuerdos": con.get("desacuerdos", []),
            "motivos_si": motivos_si[:4], "motivos_no": motivos_no[:4]}


def desde_correccion(canal, pedido, exigir_consenso=True, contexto=""):
    """Cuando el usuario CORRIGE a Vera: el pedido es un EJEMPLO que refuta.

    OJO: por pedido del usuario, la correccion NO cuenta sola. Antes de tocar
    ninguna regla, un CONSENSO DE GOLDFISH la tiene que ACEPTAR (debaten y
    deciden). Si el consenso no la acepta, no se crea ni se reformula nada y
    queda guardada como rechazada.

    - Si el consenso acepta y hay una regla que el pedido contradice -> REFORMULA.
    - Si acepta y no hay ninguna -> CONJETURA una regla nueva.
    Devuelve el dict de la regla, o {"acepta": False, ...} si no paso el consenso.
    """
    pedido = (pedido or "").strip()
    if not pedido:
        return None
    ambito = canal or "agente"
    if exigir_consenso:
        ver = consenso_acepta(pedido, contexto)
        if not ver.get("acepta"):
            _guardar_rechazada(ambito, pedido, ver)
            return {"acepta": False, "conclusion": ver.get("conclusion", ""),
                    "panel": ver.get("panel", [])}
    r = chequear_ejemplo(ambito, pedido, "correccion del usuario aceptada por consenso")
    if r:
        r["acepta"] = True
        return r
    r = conjeturar(ambito, pedido, fuente="correccion")
    if r:
        r["acepta"] = True
    return r


def _limpiar_critica(c):
    """Saca el prefijo "[nombre]" que pone el panel y normaliza."""
    t = (c or "").strip()
    if t.startswith("[") and "]" in t:
        t = t.split("]", 1)[1].strip()
    return t


def _veredicto_critica(critica, respuesta, reglas_vigentes):
    """El modelo decide, con la critica y las reglas del agente, que hacer.

    Devuelve {"accion": "reformular"|"nueva"|"ninguna", "regla": <vigente>,
    "nueva": <regla reformulada o nueva>}.
    """
    reglas_txt = "\n".join(f"- {r.get('regla')}" for r in reglas_vigentes) or "(ninguna)"
    r = _llm(
        "Sos el SECRETARIO de un panel de Goldfish que critico la respuesta de "
        "Vera (el agente). Te doy la CRITICA y las REGLAS VIGENTES del agente. "
        "Decidi en JSON EXACTO:\n"
        '{"accion":"reformular","regla":"<la regla vigente TAL CUAL, copiada>",'
        '"nueva":"<esa regla reformulada para que la falla entre>"}\n'
        "si la critica muestra que una regla vigente esta MAL o INCOMPLETA;\n"
        '{"accion":"nueva","nueva":"<una regla general nueva>"}\n'
        "si la critica marca una FALLA GENERAL que ninguna regla cubre;\n"
        '{"accion":"ninguna"}\n'
        "si la critica es puntual, injusta o ya esta cubierta. Nada de relleno.",
        f"CRITICA:\n{critica}\n\nRESPUESTA DE VERA:\n{(respuesta or '')[:400]}"
        f"\n\nREGLAS VIGENTES:\n{reglas_txt}", max_tokens=300)
    if not r:
        return {"accion": "ninguna"}
    import re as _re
    m = _re.search(r"\{.*\}", r, _re.S)
    if not m:
        return {"accion": "ninguna"}
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return {"accion": "ninguna"}
    accion = str(d.get("accion", "")).strip().lower()
    return {"accion": accion, "regla": str(d.get("regla", "")).strip()[:300],
            "nueva": str(d.get("nueva", "")).strip()[:300]}


def desde_critica_al_agente(criticas, respuesta="", crear_si_no_hay=True):
    """Los GOLDFISH criticaron lo que DIJO el agente (Vera).

    Si la critica muestra que una REGLA VIGENTE del agente esta mal o incompleta
    -> se REFORMULA. Si marca una falla GENERAL que ninguna regla cubre -> se
    CONJETURA una regla nueva. Si es puntual/injusta -> no se toca nada.
    Devuelve la lista de reglas tocadas.
    """
    out = []
    for c in criticas or []:
        txt = _limpiar_critica(c)
        if len(txt) < 12:
            continue
        try:
            rs = reglas("agente")
            v = _veredicto_critica(txt, respuesta, rs)
            accion = v.get("accion")
            if accion == "reformular":
                # Uso la regla que el modelo eligio (o la mas parecida si no).
                regla = v.get("regla") or ""
                if not regla and rs:
                    rs.sort(key=lambda r: _parecida(r.get("regla", ""), txt), reverse=True)
                    regla = rs[0].get("regla", "")
                if not regla:
                    continue
                r = refutar("agente", regla, txt, "critica del panel al agente")
                if r:
                    out.append(r)
            elif accion == "nueva" and crear_si_no_hay and v.get("nueva"):
                r = conjeturar("agente", v["nueva"], fuente="critica del panel")
                if r:
                    out.append(r)
        except Exception:  # noqa: BLE001
            pass
    return out


def refutar_goldfish(nombre, regla, ejemplo, motivo=""):
    """CUALQUIER goldfish aplica el metodo (ambito goldfish:<nombre>)."""
    return refutar(f"goldfish:{nombre}", regla, ejemplo, motivo)


def pistas(ambito, texto, n=4):
    """Reglas vigentes del ambito relevantes al tema, para dar de contexto."""
    rs = reglas(ambito)
    if not rs:
        return ""
    rs.sort(key=lambda r: _parecida(r.get("regla", ""), texto or ""), reverse=True)
    elegidas = [r for r in rs[:n] if _parecida(r.get("regla", ""), texto or "") > 0]
    if not elegidas:
        elegidas = rs[:2]
    lineas = [f"- {r.get('regla')}" for r in elegidas]
    return ("\n\nREGLAS VIGENTES (metodo de Popper: si un caso las contradice, se "
            "reformulan, no se ignoran):\n" + "\n".join(lineas))


def rechazadas(ambito=None, n=20):
    """Las correcciones que el CONSENSO NO acepto (para auditar)."""
    try:
        xs = [json.loads(l) for l in open(RECHAZADAS, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []
    if ambito:
        pa = _plano(ambito)
        xs = [x for x in xs if _plano(x.get("ambito", "")) == pa]
    return xs[-n:]


def listar(ambito=None):
    rs = reglas(ambito)
    if not rs:
        return "No hay reglas guardadas todavia."
    out = []
    for r in rs:
        out.append(f"[{r.get('ambito')}] (v{r.get('version')}) {r.get('regla')}")
        for x in r.get("refutaciones", [])[-3:]:
            out.append(f"    refutada por: {x.get('ejemplo')}")
    rch = rechazadas(ambito, n=5)
    if rch:
        out.append("\nRECHAZADAS por el consenso (no se volvieron regla):")
        for x in rch:
            out.append(f"  - {x.get('correccion')}"
                       f"{(' -> ' + x['motivo']) if x.get('motivo') else ''}")
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    if "--listar" in sys.argv:
        print(listar())
    elif "--refutar" in sys.argv:
        i = sys.argv.index("--refutar")
        amb = sys.argv[i + 1] if len(sys.argv) > i + 1 else "agente"
        reg = sys.argv[i + 2] if len(sys.argv) > i + 2 else ""
        ej = sys.argv[i + 3] if len(sys.argv) > i + 3 else ""
        print(refutar(amb, reg, ej))
    else:
        print("uso: popper.py --listar | --refutar <ambito> <regla> <ejemplo>")
