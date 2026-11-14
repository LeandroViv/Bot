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


def desde_correccion(canal, pedido):
    """Cuando el usuario CORRIGE a Vera: el pedido es un EJEMPLO que refuta.

    - Si hay una regla del ambito que el pedido contradice -> la REFORMULA.
    - Si no hay ninguna -> CONJETURA una regla nueva con el pedido.
    """
    pedido = (pedido or "").strip()
    if not pedido:
        return None
    ambito = canal or "agente"
    r = chequear_ejemplo(ambito, pedido, "correccion del usuario")
    if r:
        return r
    return conjeturar(ambito, pedido, fuente="correccion")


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


def listar(ambito=None):
    rs = reglas(ambito)
    if not rs:
        return "No hay reglas guardadas todavia."
    out = []
    for r in rs:
        out.append(f"[{r.get('ambito')}] (v{r.get('version')}) {r.get('regla')}")
        for x in r.get("refutaciones", [])[-3:]:
            out.append(f"    refutada por: {x.get('ejemplo')}")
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
