"""GOLDFISH MATEMATICOS: descubren REGLAS matematicas/estadisticas y aconsejan
con CRITERIO PROBABILISTICO.

Idea: no hardcodear teoremas. Los goldfish (el modelo) DESTILAN reglas utiles
(probabilidad condicional, valor esperado, teorema de Bayes, regresion a la
media, sesgos, ley de los grandes numeros...) a partir de la pregunta, las
guardan, y despues las APLICAN para aconsejar con numeros y supuestos explicitos.

Archivos:
  memoria/matematicas.jsonl -> reglas descubiertas (regla, formula, cuando usar)
  memoria/matematicas.md    -> legible
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
REGLAS = os.path.join(BASE, "matematicas.jsonl")
REGLAS_MD = os.path.join(BASE, "matematicas.md")


def _leer():
    try:
        return [json.loads(l) for l in open(REGLAS, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []


def _escribir(lista):
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(REGLAS, "w", encoding="utf-8") as f:
            for r in lista[-300:]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        with open(REGLAS_MD, "w", encoding="utf-8") as f:
            for r in lista[-300:]:
                f.write(f"## {r.get('regla')}\n")
                if r.get("formula"):
                    f.write(f"  formula: {r['formula']}\n")
                if r.get("cuando"):
                    f.write(f"  cuando: {r['cuando']}\n")
                f.write("\n")
    except OSError:
        pass


def _llm(sistema, user, max_tokens=350):
    try:
        import egm as _eg
        return _eg._llm(sistema, user, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001
        return None


def _slug(regla):
    import unicodedata
    s = unicodedata.normalize("NFD", (regla or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s[:70]


def guardar(regla, formula="", cuando="", fuente="descubrimiento", padre="",
           tipo="matematica", hipotesis="", tesis="", demo="", uso=""):
    """Guarda una regla (no repite la misma).

    `padre`: id de la regla de la que DEPENDE -> arma la JERARQUIA VERTICAL
    (una ley general arriba, sus casos/derivadas abajo).
    `tipo`: "matematica", "estadistica" o "logica".
    """
    regla = (regla or "").strip()
    if not regla:
        return None
    lista = _leer()
    sid = _slug(regla)
    for r in lista:
        if r.get("id") == sid:
            # Si ahora se sabe el padre, lo completo (no piso lo que ya hay).
            if padre and not r.get("padre"):
                r["padre"] = padre
                _escribir(lista)
            return r
    nueva = {"id": sid, "regla": regla[:220], "formula": (formula or "")[:160],
             "cuando": (cuando or "")[:200], "fuente": fuente, "t": time.time(),
             "usos": 0, "padre": padre or "", "tipo": tipo, "nivel": 0,
             "hijos": [], "hipotesis": (hipotesis or "")[:200],
             "tesis": (tesis or "")[:200], "demo": (demo or "")[:400],
             "uso": (uso or "")[:200]}
    lista.append(nueva)
    _recalcular_niveles(lista)
    _escribir(lista)
    return nueva


def _recalcular_niveles(lista):
    """Pone el NIVEL de cada regla segun su profundidad en la jerarquia."""
    porid = {r.get("id"): r for r in lista}
    for r in lista:
        r["hijos"] = [x.get("id") for x in lista if x.get("padre") == r.get("id")]
    def _nivel(r, visto=None):
        visto = visto or set()
        p = r.get("padre")
        if not p or p not in porid or p in visto:
            return 0
        visto.add(r.get("id"))
        return 1 + _nivel(porid[p], visto)
    for r in lista:
        r["nivel"] = _nivel(r)


def _parecida(regla, texto):
    a = set(w for w in _slug(regla).split() if len(w) > 3)
    b = set(w for w in _slug(texto).split() if len(w) > 3)
    return len(a & b)


def reglas(n=8):
    """Las reglas guardadas (las mas usadas primero)."""
    rs = _leer()
    rs.sort(key=lambda r: (r.get("usos", 0), r.get("t", 0)), reverse=True)
    return rs[:n]


def _json_tolerante(txt):
    r"""Parsea un JSON que puede venir con LaTeX mal escapado (\lim, \mu) o comas
    colgantes. Devuelve el dict, o None. NO falla por el LaTeX de las formulas."""
    if not txt:
        return None
    try:
        return json.loads(txt)
    except ValueError:
        pass
    # Escapo los backslashes sueltos (LaTeX: \lim, \frac, \u...) que rompen el
    # JSON. Dejo intactos \\ y \" (esos son escapes validos de JSON).
    t = re.sub(r'(?<!\\)\\(?![\\"])', r"\\\\", txt)
    try:
        return json.loads(t)
    except ValueError:
        pass
    # Saco comas colgantes y reintento.
    t2 = re.sub(r",\s*([\]}])", r"\1", t)
    try:
        return json.loads(t2)
    except ValueError:
        pass
    # ULTIMO intento: el JSON puede estar TRUNCADO (se corto por max_tokens).
    # Cierro los corchetes/llaves que falten y recorto al ultimo cierre valido.
    cierre = _cerrar_json(t2)
    if cierre:
        try:
            return json.loads(cierre)
        except ValueError:
            return None
    return None


def _cerrar_json(t):
    """Cierra un JSON truncado: corta en el ultimo punto coherente y agrega los
    cierres que faltan (], }). Devuelve el texto arreglado o None."""
    if not t:
        return None
    # Recorto hasta el ultimo cierre de objeto/valor razonable.
    corte = max(t.rfind("}"), t.rfind("]"), t.rfind('"'))
    if corte <= 0:
        return None
    t = t[:corte + 1]
    # Cuento lo abierto (fuera de strings).
    abre_llave = abre_cor = 0
    en_str = False
    esc = False
    for ch in t:
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if ch == '"':
            en_str = not en_str
            continue
        if en_str:
            continue
        if ch == "{":
            abre_llave += 1
        elif ch == "}":
            abre_llave -= 1
        elif ch == "[":
            abre_cor += 1
        elif ch == "]":
            abre_cor -= 1
    # Saco una coma/espacio colgante antes de cerrar.
    t = t.rstrip().rstrip(",")
    return t + ("]" * max(0, abre_cor)) + ("}" * max(0, abre_llave))


def _por_id(sid):
    for r in _leer():
        if r.get("id") == sid:
            return r
    return None


def _buscar(texto, umbral=1):
    """Reglas que se parecen al texto (para encontrar el 'padre' de un pedido)."""
    rs = [(r, _parecida(r.get("regla", ""), texto)) for r in _leer()]
    rs = [x for x in rs if x[1] >= umbral]
    rs.sort(key=lambda x: x[1], reverse=True)
    return [r for r, _ in rs]


def complejizar(regla=None, n=3, tipo="matematica"):
    """HORIZONTAL + VERTICAL: complejiza una regla.

    - VERTICAL: le cuelga DERIVADAS/casos particulares (hijos) -> jerarquia.
    - HORIZONTAL: le suma REGLAS PARALELAS/hermanas (mismo nivel, otro angulo).

    Si no le paso regla, toma la mas usada. Devuelve {"padre","hijos","hermanas"}.
    """
    if not regla:
        rs = reglas(1)
        regla = rs[0].get("regla") if rs else ""
    regla = (regla or "").strip()
    if not regla:
        return {"padre": None, "hijos": [], "hermanas": []}
    base = _por_id(_slug(regla)) or guardar(regla, fuente="complejizar")
    _es_teo = (base.get("tipo") == "teorema")
    r = None
    for _int in range(2):
        r = _llm(
        ("Sos un MATEMATICO/LOGICO. Te doy un TEOREMA. Complejizalo: da 2 COROLARIOS "
         "(teoremas que se desprenden) y 2 teoremas PARALELOS. Responde SOLO JSON: "
         '{"hijos":[{"regla":"...","formula":"...","hipotesis":"...","tesis":"...",'
         '"demo":"...","uso":"..."}],"hermanas":[{"regla":"...","formula":"..."}]}'
         if _es_teo else
         "Sos un GOLDFISH MATEMATICO/LOGICO. Te doy una LEY o REGLA. Complejizala:\n"
        "- VERTICAL: 2 o 3 DERIVADAS o casos particulares (leyes MAS especificas "
        "que se desprenden de ella).\n"
        "- HORIZONTAL: 2 reglas PARALELAS (mismo nivel, otro angulo o disciplina).\n"
        "Usa leyes REALES, no inventes. Responde SOLO JSON: "
        '{"hijos":[{"regla":"...","formula":"...","cuando":"..."}],'
        '"hermanas":[{"regla":"...","formula":"...","cuando":"..."}]}'),
        f"REGLA: {regla}", max_tokens=900 if _es_teo else 600)
        if r and "{" in r:
            break
    _tp = base.get("tipo", "matematica")
    _fuente = "corolario" if _tp == "teorema" else "derivada"
    hijos, hermanas = [], []
    if r:
        m = re.search(r"\{.*\}", r, re.S)
        if m:
            d = _json_tolerante(m.group(0))
            if d:
                for it in (d.get("hijos") or []):
                    g = guardar(str(it.get("regla", "")), str(it.get("formula", "")),
                                str(it.get("cuando", "")), fuente=_fuente,
                                padre=base.get("id", ""), tipo=_tp,
                                hipotesis=str(it.get("hipotesis", "")),
                                tesis=str(it.get("tesis", "")),
                                demo=str(it.get("demo", "")),
                                uso=str(it.get("uso", "")))
                    if g:
                        hijos.append(g)
                for it in (d.get("hermanas") or []):
                    g = guardar(str(it.get("regla", "")), str(it.get("formula", "")),
                                str(it.get("cuando", "")), fuente="paralela",
                                padre=base.get("padre", ""), tipo=base.get("tipo", "matematica"))
                    if g:
                        hermanas.append(g)
    lista = _leer()
    _recalcular_niveles(lista)
    _escribir(lista)
    return {"padre": base, "hijos": hijos, "hermanas": hermanas}


def leyes_logicas():
    """Descubre/asegura LEYES LOGICAS reales (para el manejo de reglas)."""
    fijas = [
        ("Modus Ponens", "Si P->Q y P, entonces Q", "cuando afirmas el antecedente"),
        ("Modus Tollens", "Si P->Q y no Q, entonces no P", "cuando niegas el consecuente"),
        ("Silogismo hipotetico", "Si P->Q y Q->R, entonces P->R", "para encadenar reglas"),
        ("Contrapositiva", "P->Q equivale a no Q -> no P", "para reformular"),
        ("No contradiccion", "no (P y no P)", "para detectar contradicciones"),
        ("Tercero excluido", "P o no P", "cuando hay que decidir"),
        ("De Morgan", "no (P y Q) = (no P) o (no Q)", "para negar conjuntos"),
        ("Conjuncion/Simplificacion", "Si P y Q, entonces P", "para usar una parte"),
    ]
    out = []
    for n, f, c in fijas:
        g = guardar(n, formula=f, cuando=c, fuente="logica", tipo="logica")
        if g:
            out.append(g)
    return out


def arbol(raiz=None, maxn=40):
    """Muestra la JERARQUIA VERTICAL (padres -> hijos) de las reglas."""
    rs = _leer()
    porid = {r.get("id"): r for r in rs}
    if raiz:
        base = _por_id(_slug(raiz))
        raices = [base] if base else []
    else:
        raices = [r for r in rs if not r.get("padre") or r.get("padre") not in porid]
    lineas = []
    def _pinta(r, sangria):
        if len(lineas) >= maxn:
            return
        t = r.get("tipo", "matematica")[:4]
        lineas.append(f"{'  ' * sangria}- [{t}] {r.get('regla')}"
                      f"{(' [' + r['formula'] + ']') if r.get('formula') else ''}")
        for h in r.get("hijos", []):
            if h in porid:
                _pinta(porid[h], sangria + 1)
    for r in raices:
        _pinta(r, 0)
    return "\n".join(lineas) if lineas else "No hay reglas en el arbol todavia."


def descubrir_original(tema, n=2):
    """DESCUBRE reglas ORIGINALES (no de manual): el goldfish PROPONE conjeturas
    propias para ese tema, con su CONDICION de validez y COMO se refutaria.

    Distinto de `descubrir` (que trae leyes reales conocidas): aca se le pide
    EXPLICITAMENTE no repetir Bayes/TLC/Modus Ponens, sino inventar una
    regularidad plausible y util. Se guardan con fuente="original" -> despues
    Popper las puede refutar (una conjetura).
    """
    tema = (tema or "").strip()
    if not tema:
        return []
    r = None
    for _ in range(2):
        r = _llm(
            "Sos un GOLDFISH MATEMATICO/LOGICO ORIGINAL. Te doy un TEMA. NO repitas "
            "leyes de manual (PROHIBIDO Bayes, TLC, Modus Ponens, valor esperado: "
            "esas ya las se). INVENTA 1 o 2 REGLAS o REGULARIDADES PROPIAS "
            "(conjeturas originales) que sirvan para DECIDIR en ese tema: una "
            "regularidad que observas o propones, con su CONDICION de validez y "
            "COMO SE REFUTARIA. Que sean plausibles y utiles, no obviedades. "
            'Responde SOLO JSON: [{"regla":"...","formula":"...","cuando":"...",'
            '"refuta":"..."}]',
            f"TEMA: {tema}", max_tokens=500)
        if r and "{" in r:
            break
    out = []
    if r:
        # El modelo a veces devuelve un ARRAY [...] y a veces un OBJETO {...}.
        m = re.search(r"\[.*\]", r, re.S)
        d = _json_tolerante(m.group(0)) if m else None
        if d is None:
            m2 = re.search(r"\{.*\}", r, re.S)
            d = _json_tolerante(m2.group(0)) if m2 else None
            if isinstance(d, dict):
                d = [d]
        for it in (d or []):
            g = guardar(str(it.get("regla", "")), str(it.get("formula", "")),
                        str(it.get("cuando", "")), fuente="original",
                        tipo="original")
            if g:
                g["refuta"] = str(it.get("refuta", ""))[:200]
                out.append(g)
        if out:
            lista = _leer()
            for x in lista:
                for g in out:
                    if x.get("id") == g.get("id"):
                        x["refuta"] = g.get("refuta", "")
            _escribir(lista)
    return out


def aplicar(problema):
    """Aplica el criterio matematico/logico a un PROBLEMA COTIDIANO cualitativo.

    No busca un numero: da las MEJORES ALTERNATIVAS. Usa las reglas (originales
    y clasicas) + las leyes logicas para ordenar opciones, marcar riesgos y
    recomendar. Devuelve {"alternativas":[...], "recomendacion":"...", "reglas":[]}.
    """
    problema = (problema or "").strip()
    if not problema:
        return {"alternativas": [], "recomendacion": "", "reglas": []}
    # Reglas relevantes: las originales primero (son las "propias"), despues las
    # clasicas y las leyes logicas.
    orig = [r for r in reglas(40) if r.get("tipo") == "original"]
    rel = _buscar(problema, 1)[:5]
    vistas, reglas_rel = set(), []
    for r in orig + rel:
        if r.get("id") not in vistas:
            vistas.add(r.get("id")); reglas_rel.append(r)
    reglas_rel = reglas_rel[:6]
    leyes = leyes_logicas()[:6]
    pistas_txt = ""
    if reglas_rel:
        pistas_txt += "\n\nREGLAS (usa las ORIGINALES como criterio propio):\n" + \
            "\n".join(f"- {r.get('regla')} [{r.get('formula','')}]"
                       f"{(' (refuta: ' + r['refuta'] + ')') if r.get('refuta') else ''}"
                       for r in reglas_rel)
    if leyes:
        pistas_txt += "\n\nLEYES LOGICAS:\n" + "\n".join(
            f"- {x.get('regla')}: {x.get('formula')}" for x in leyes)
    r = _llm(
        "Sos un GOLDFISH que ACONSEJA sobre un PROBLEMA COTIDIANO (puede ser "
        "cualitativo, sin numeros). Aplica el criterio matematico/logico y las "
        "reglas de la lista. Contesta en rioplatense, CORTO (4-6 lineas):\n"
        "- Da 2 o 3 ALTERNATIVAS concretas (mejor a peor), con el pro y el contra "
        "de cada una.\n"
        "- Marca el RIESGO de cada una y que la haria fallar (como se refuta).\n"
        "- Cierra con UNA recomendacion clara y el porque.\n"
        "- Si falta un dato clave, decilo.",
        f"PROBLEMA: {problema}{pistas_txt}", max_tokens=500)
    return {"recomendacion": (r or "").strip(), "reglas": reglas_rel,
            "leyes": leyes}


def descubrir_teorema(tema):
    """Descubre un TEOREMA PURO (matematica o logica), estilo Pitagoras: enunciado
    formal con HIPOTESIS, TESIS y una DEMOSTRACION (o bosquejo), + USO practico.

    NO es una regla cotidiana: es matematica/logica dura. Se guarda tipo="teorema".
    """
    tema = (tema or "").strip()
    if not tema:
        return None
    r = None
    for _ in range(2):
        r = _llm(
            "Sos un MATEMATICO/LOGICO que FORMULA UN TEOREMA PURO sobre el area que "
            "te pido (como el de Pitagoras: enunciado formal). Debe ser COHERENTE y "
            "VERDADERO dentro de un sistema (no una metáfora cotidiana). Da: "
            "nombre, enunciado, HIPOTESIS, TESIS, DEMOSTRACION (bosquejo en 2-3 "
            "pasos) y USO (para que sirve). Si el area no da para un teorema nuevo, "
            "usa uno REAL conocido y explicitalo formalmente. Responde SOLO JSON: "
            '{"nombre":"...","formula":"...","hipotesis":"...","tesis":"...",'
            '"demo":"...","uso":"..."}',
            f"AREA/TEMA: {tema}", max_tokens=600)
        if r and "{" in r:
            break
    d = _json_tolerante(re.search(r"\{.*\}", r or "", re.S).group(0)) \
        if r and re.search(r"\{.*\}", r, re.S) else None
    if not d:
        return None
    g = guardar(str(d.get("nombre", "Teorema")), str(d.get("formula", "")),
                "", fuente="teorema", tipo="teorema",
                hipotesis=str(d.get("hipotesis", "")), tesis=str(d.get("tesis", "")),
                demo=str(d.get("demo", "")), uso=str(d.get("uso", "")))
    return g


def usar_teorema(teorema=None, caso=None):
    """Da USO a un teorema: lo aplica a un caso concreto (paso a paso).

    Si no le paso teorema, toma uno de los guardados (los mas usados).
    """
    if not teorema:
        ts = [r for r in reglas(40) if r.get("tipo") == "teorema"]
        teorema = (ts[0].get("regla") if ts else "")
    teorema = (teorema or "").strip()
    if not teorema:
        return ""
    base = _por_id(_slug(teorema)) or guardar(teorema, tipo="teorema")
    det = ""
    if base:
        det = (f"ENUNCIADO: {base.get('regla')}\nFORMULA: {base.get('formula','')}\n"
               f"HIPOTESIS: {base.get('hipotesis','')}\nTESIS: {base.get('tesis','')}\n"
               f"DEMO: {base.get('demo','')}")
    caso = (caso or "").strip()
    r = _llm(
        "Sos un MATEMATICO que EXPLICA COMO SE USA un teorema. Te doy el teorema "
        "(enunciado, hipotesis, tesis) y, si hay, un CASO concreto. Explica en "
        "rioplatense y CORTO (4-6 lineas): (1) que dice el teorema, (2) COMO se "
        "aplica al caso paso a paso, (3) un ejemplo numerico o concreto. Si no hay "
        "caso, da 2 usos practicos distintos.",
        f"TEOREMA:\n{det}" + (f"\n\nCASO: {caso}" if caso else ""), max_tokens=450)
    return (r or "").strip()


def razonar(problema, teoremas=True, cotidianas=True):
    """RAZONA un problema usando TODO lo que sabe: teoremas puros, reglas
    cotidianas y leyes logicas. Mejora la capacidad de razonamiento del goldfish:
    encadena reglas y muestra el paso a paso.

    Devuelve {"razonamiento": "...", "usadas": [...]}.
    """
    problema = (problema or "").strip()
    if not problema:
        return {"razonamiento": "", "usadas": []}
    usadas = []
    if teoremas:
        usadas += [r for r in reglas(40) if r.get("tipo") == "teorema"]
    if cotidianas:
        usadas += [r for r in reglas(40) if r.get("tipo") == "original"]
    usadas += _buscar(problema, 1)[:4]
    vistas, u = set(), []
    for r in usadas:
        if r.get("id") not in vistas:
            vistas.add(r.get("id")); u.append(r)
    u = u[:7]
    leyes = leyes_logicas()[:6]
    pistas = "\n".join(
        f"- {r.get('regla')} [{r.get('formula','')}]"
        f"{(' | hipotesis: ' + r['hipotesis']) if r.get('hipotesis') else ''}"
        f"{(' | uso: ' + r['uso']) if r.get('uso') else ''}" for r in u)
    logica = "\n".join(f"- {x.get('regla')}: {x.get('formula')}" for x in leyes)
    r = _llm(
        "Sos un GOLDFISH que RAZONA con RIGOR. Te doy un PROBLEMA, TEOREMAS/REGLAS "
        "y LEYES LOGICAS. Resolvelo ENCADENANDO las reglas: paso 1, paso 2... "
        "Mostra QUE regla usas en cada paso (por su nombre) y por que. Si una regla "
        "no aplica, decilo. Cerra con la conclusion. Rioplatense, claro, 5-8 lineas.",
        f"PROBLEMA: {problema}\n\nREGLAS/TEOREMAS:\n{pistas}\n\nLEYES LOGICAS:\n{logica}",
        max_tokens=550)
    return {"razonamiento": (r or "").strip(), "usadas": u, "leyes": leyes}


def descubrir(tema, n=3):
    """Los goldfish DESCUBREN reglas matematicas/estadisticas para un tema.

    Devuelve la lista de reglas (nuevas + las que ya estaban). Guarda las nuevas.
    """
    tema = (tema or "").strip()
    if not tema:
        return []
    # Las que ya se que se relacionan con el tema -> van primero.
    ya = [r for r in reglas(20) if _parecida(r.get("regla", ""), tema) > 0]
    r = _llm(
        "Sos un GOLDFISH MATEMATICO (estadistico). Te doy un TEMA. Descubri 2 o 3 "
        "REGLAS matematicas o estadisticas UTILES para aconsejar sobre ese tema "
        "(probabilidad condicional, valor esperado, Bayes, ley de los grandes "
        "numeros, regresion a la media, varianza, sesgos, riesgo, etc.). NO "
        "inventes teoremas: usa los reales. Responde SOLO JSON: "
        '[{"regla":"...", "formula":"...", "cuando":"..."}]',
        f"TEMA: {tema}", max_tokens=400)
    out = list(ya)
    if r:
        m = re.search(r"\[.*\]", r, re.S)
        if m:
            try:
                for it in json.loads(m.group(0)):
                    g = guardar(str(it.get("regla", "")), str(it.get("formula", "")),
                                str(it.get("cuando", "")))
                    if g and g not in out:
                        out.append(g)
            except ValueError:
                pass
    return out


_USO_LOCK = __import__("threading").Lock()


def _contar_uso(ids):
    """Suma 1 a `usos` de las reglas dadas. Silencioso si algo falla."""
    ids = [i for i in (ids or []) if i]
    if not ids:
        return
    try:
        with _USO_LOCK:
            lista = _leer()
            cambio = False
            for x in lista:
                if x.get("id") in ids:
                    x["usos"] = int(x.get("usos", 0)) + 1
                    cambio = True
            if cambio:
                _escribir(lista)
    except Exception:  # noqa: BLE001
        pass


def pistas(texto, n=3):
    """Reglas matematicas relevantes al tema, para dar de contexto al modelo."""
    rs = []
    for r in reglas(30):
        if _parecida(r.get("regla", ""), texto or "") > 0:
            rs.append(r)
    if not rs:
        rs = reglas(n)
    rs = rs[:n]
    if not rs:
        return ""
    lineas = []
    for r in rs:
        l = f"- {r.get('regla')}"
        if r.get("formula"):
            l += f" [{r['formula']}]"
        if r.get("cuando"):
            l += f" (usala cuando: {r['cuando']})"
        lineas.append(l)
    # CONTAR EL USO: este es el camino que se usa en CADA respuesta
    # (`pistas` lo llama el servidor de voz). Antes solo lo hacia
    # `aconsejar()`, que casi nunca corre -> todas las leyes quedaban en
    # "usos: 0" para siempre y no se podia saber cuales sirven.
    _contar_uso([r.get("id") for r in rs])
    return ("\n\nREGLAS MATEMATICAS/ESTADISTICAS (aplicalas y mostra el criterio "
            "probabilistico, con numeros y supuestos explicitos):\n" + "\n".join(lineas))


def aconsejar(pregunta, descubrir_si_falta=True):
    """Aconseja con CRITERIO PROBABILISTICO, usando las reglas descubiertas.

    Devuelve {"consejo": "...", "reglas": [...], "descubiertas": [...]}.
    """
    pregunta = (pregunta or "").strip()
    if not pregunta:
        return {"consejo": "", "reglas": [], "descubiertas": []}
    reglas_rel = [r for r in reglas(30)
                  if _parecida(r.get("regla", ""), pregunta) > 0]
    descubiertas = []
    if not reglas_rel and descubrir_si_falta:
        descubiertas = descubrir(pregunta)
        reglas_rel = descubiertas
    reglas_rel = reglas_rel[:4]
    pistas_txt = ""
    if reglas_rel:
        pistas_txt = ("\n\nREGLAS DISPONIBLES:\n" +
                      "\n".join(f"- {r.get('regla')} [{r.get('formula','')}]"
                                for r in reglas_rel))
    r = _llm(
        "Sos un GOLDFISH MATEMATICO que ACONSEJA con CRITERIO PROBABILISTICO. "
        "Te doy una PREGUNTA del usuario. Contesta CORTO (3-5 lineas) y en "
        "rioplatense, aplicando las reglas de la lista:\n"
        "- Da un numero o una probabilidad estimada cuando se pueda.\n"
        "- DECI los supuestos (de donde sale el numero).\n"
        "- Aclara el RANGO o la INCERTIDUMBRE (no des un numero solo).\n"
        "- Si el dato no alcanza, deci que falta y como conseguirlo.\n"
        "NADA de inventar precision: si es a ojo, decilo.",
        f"PREGUNTA: {pregunta}{pistas_txt}", max_tokens=400)
    # Cuento el uso de las reglas aplicadas.
    if r:
        lista = _leer()
        ids = {x.get("id") for x in reglas_rel}
        for x in lista:
            if x.get("id") in ids:
                x["usos"] = int(x.get("usos", 0)) + 1
        _escribir(lista)
    return {"consejo": (r or "").strip(), "reglas": reglas_rel,
            "descubiertas": descubiertas}


def parece_matematica(texto):
    """True si el pedido quiere criterio matematico/probabilistico."""
    t = (texto or "").lower()
    claves = ("probabilidad", "probabilistic", "estadistic", "riesgo", "valor esperado",
              "cuanto conviene", "conviene mas", "matematicamente", "calculo",
              "cuantas chances", "que probabilidad", "apuestas", "esperanza",
              "bayes", "promedio", "varianza", "desvio", "desvío", "azar",
              "que chance", "es probable")
    return any(c in t for c in claves)


def listar(n=15):
    rs = reglas(n)
    if not rs:
        return "No hay reglas matematicas guardadas todavia."
    return "\n".join(f"- {r.get('regla')}"
                     f"{(' [' + r['formula'] + ']') if r.get('formula') else ''}"
                     f" (usos: {r.get('usos', 0)})" for r in rs)


if __name__ == "__main__":
    import sys
    if "--descubrir" in sys.argv:
        i = sys.argv.index("--descubrir")
        print(descubrir(" ".join(sys.argv[i + 1:])))
    elif "--aconsejar" in sys.argv:
        i = sys.argv.index("--aconsejar")
        print(aconsejar(" ".join(sys.argv[i + 1:])))
    else:
        print(listar())
