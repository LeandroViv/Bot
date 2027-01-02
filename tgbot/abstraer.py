"""Abstraccion jerarquica + logica formal (silogismos), que se profundiza sola.

Tres piezas:
1. CONCEPTOS  (memoria/conceptos.jsonl) -> jerarquia: "pera" -> "fruta" -> ...
   Sube en abstraccion: de lo concreto a lo general.
2. SILOGISMOS (memoria/silogismos.jsonl) -> reglas de logica formal:
   premisa mayor + premisa menor -> conclusion (con su forma logica).
3. PROFUNDIZAR -> por propia reflexion, sube de nivel: agarra lo que sabe,
   abstrae mas alto y encadena silogismos nuevos.

La gracia: cuando Vera aprende "pera es fruta" y "manzana es fruta", PUEDE
concluir sola "pera y manzana comparten ser frutas" (abstraccion), y de ahi
sacar reglas generales ("si algo es fruta, es comestible") que aplica a lo
nuevo sin que se lo digan.
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
CONCEPTOS = os.path.join(BASE, "conceptos.jsonl")
SILOGISMOS = os.path.join(BASE, "silogismos.jsonl")
TOPE = 600


def _leer(ruta):
    try:
        out = []
        for ln in open(ruta, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
        return out
    except OSError:
        return []


def _escribir(ruta, lista):
    os.makedirs(BASE, exist_ok=True)
    lista = lista[-TOPE:]
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for x in lista:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    os.replace(tmp, ruta)


def _norm(s):
    """Normaliza un termino para comparar (minusculas, sin acentos, sin plural)."""
    import unicodedata
    s = (s or "").strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s)
                if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-zñ ]", "", s).strip()
    # singular simple
    if s.endswith("es") and len(s) > 4:
        s = s[:-2]
    elif s.endswith("s") and len(s) > 3:
        s = s[:-1]
    return s


# Modelos que responden hoy (verificado 27/12/2026). Antes habia UN slug fijo
# (nemotron-3.5-bolt-e4b) que se colgaba y llenaba el log de TimeoutError.
_MODELOS = ("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
            "qwen/qwen4-35b-a3b")


def _clave_nvidia():
    """NVIDIA_API_KEY del entorno o de los .env (el archivo trae `export ...`).

    Antes solo se aceptaba `NVIDIA_API_KEY=` al principio de la linea: como
    .env.voz dice `export NVIDIA_API_KEY=...`, la clave NUNCA se encontraba y
    `_llm()` devolvia None en silencio (la abstraccion no corria)."""
    v = os.environ.get("NVIDIA_API_KEY", "").strip()
    if v:
        return v
    for ruta in ("/workspace/.env.voz",
                 os.path.expanduser("~/.config/vera/nvidia.env")):
        try:
            for ln in open(ruta, encoding="utf-8"):
                ln = ln.strip()
                if ln.startswith("export "):
                    ln = ln[7:].lstrip()
                if ln.startswith("NVIDIA_API_KEY="):
                    val = ln.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
        except OSError:
            continue
    return ""


def _llm(sistema, user, max_tokens=300):
    """Reusa el cerebro del bot (NVIDIA), rotando modelos si uno falla."""
    import urllib.request
    key = _clave_nvidia()
    if not key:
        return None
    # RECORTE (15/12): con prompts largos NVIDIA contesta HTTP 400 y el log se
    # llenaba de "[abstraer] llm fallo: HTTPError 400" en cada vuelta. Se corta
    # a un presupuesto fijo: el resumen igual entra y el 400 desaparece.
    sistema = (sistema or "")[:6000]
    user = (user or "")[:6000]
    for modelo in _MODELOS:
        body = {"model": modelo,
                "messages": [{"role": "system", "content": sistema},
                             {"role": "user", "content": user}],
                "max_tokens": max_tokens, "temperature": 0.3}
        # 45 s no alcanzaba: los modelos de razonamiento tardan mas y el
        # TimeoutError se comia la vuelta entera. 120 s + un reintento por
        # modelo, porque el timeout suele ser transitorio.
        for intento in range(2):
            try:
                req = urllib.request.Request(
                    "https://integrate.api.nvidia.com/v1/chat/completions",
                    data=json.dumps(body).encode(),
                    headers={"Content-Type": "application/json",
                             "Authorization": f"Bearer {key}"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    msg = json.loads(r.read().decode())["choices"][0]["message"]
                # Los modelos de razonamiento a veces devuelven content vacio y
                # todo el texto en reasoning_content: sin este fallback el
                # modelo "contestaba" y `_llm` igual devolvia None.
                txt = ((msg.get("content") or "").strip()
                       or (msg.get("reasoning_content") or "").strip())
                if txt:
                    return txt
                break
            except Exception as exc:  # noqa: BLE001
                print(f"  [abstraer] {modelo} fallo "
                      f"(intento {intento + 1}/2): {exc!r}")
                if intento == 0:
                    time.sleep(2)
    # Sin ningun modelo: se devuelve None una vez. La abstraccion es opcional,
    # asi que quien llama sigue sin cortar la vuelta.
    return None


# ---------------- JERARQUIA DE CONCEPTOS ----------------
def _padre_de(termino):
    """El concepto MAS ABSTRACTO que contiene a `termino` (o None)."""
    t = _norm(termino)
    for c in _leer(CONCEPTOS):
        if _norm(c.get("hijo")) == t:
            return c.get("padre")
    return None


def _cadena(termino, maxn=6):
    """La cadena de abstraccion: pera -> fruta -> alimento -> ..."""
    out, vistos, t = [], set(), termino
    for _ in range(maxn):
        p = _padre_de(t)
        if not p or _norm(p) in vistos:
            break
        out.append(p)
        vistos.add(_norm(p))
        t = p
    return out


def guardar_concepto(hijo, padre, fuente="reflexion"):
    """Guarda el salto de abstraccion hijo -> padre (si no estaba)."""
    if not hijo or not padre or _norm(hijo) == _norm(padre):
        return False
    for c in _leer(CONCEPTOS):
        if _norm(c.get("hijo")) == _norm(hijo) and _norm(c.get("padre")) == _norm(padre):
            return False
    lista = _leer(CONCEPTOS)
    lista.append({"t": time.time(), "hijo": hijo.strip(), "padre": padre.strip(),
                  "fuente": fuente})
    _escribir(CONCEPTOS, lista)
    return True


def subir(items):
    """ABSTRACCION: dado varios concretos, devuelve el concepto comun mas alto.

    Ej: ["pera","manzana"] -> "fruta". Si ya lo sabe, no llama al modelo.
    Devuelve (concepto, es_nuevo).
    """
    items = [i for i in (items or []) if i and i.strip()]
    if not items:
        return None, False
    if len(items) == 1:
        p = _padre_de(items[0])
        return (p, False) if p else (None, False)
    # ¿Ya hay un padre comun entre lo que sabe?
    comunes = None
    for it in items:
        cad = set(_norm(x) for x in _cadena(it)) | {_norm(_padre_de(it) or "")}
        comunes = cad if comunes is None else (comunes & cad)
    comunes.discard("")
    if comunes:
        # el mas "cercano" (el que este mas arriba en cualquier cadena)
        for it in items:
            for c in _cadena(it):
                if _norm(c) in comunes:
                    return c, False
    # No lo sabe: se lo pregunto al modelo (con logica).
    r = _llm(
        "Sos un razonador logico. Te doy cosas concretas y devolves UNA sola "
        "palabra: el concepto ABSTRACTO que las contiene a todas (la categoria "
        "comun). Ej: 'pera, manzana' -> fruta. Responde SOLO la palabra, sin "
        "nada mas.",
        ", ".join(items[:8]), max_tokens=20)
    if not r:
        return None, False
    concepto = re.sub(r"[^a-záéíóúñA-ZÁÉÍÓÚÑ ]", "", r.splitlines()[0]).strip()
    if not concepto or len(concepto) > 30:
        return None, False
    # Guardo los saltos (cada item -> concepto) para no volver a preguntar.
    nuevo = False
    for it in items:
        if guardar_concepto(it, concepto, fuente="abstraccion"):
            nuevo = True
    return concepto, nuevo


# ---------------- SILOGISMOS (LOGICA FORMAL) ----------------
def guardar_silogismo(mayor, menor, conclusion, forma=None):
    """Guarda un silogismo (premisa mayor + menor -> conclusion)."""
    if not (mayor and menor and conclusion):
        return False
    for s in _leer(SILOGISMOS):
        if (_norm(s.get("mayor")) == _norm(mayor)
                and _norm(s.get("menor")) == _norm(menor)):
            return False
    lista = _leer(SILOGISMOS)
    lista.append({"t": time.time(), "mayor": mayor.strip(), "menor": menor.strip(),
                  "conclusion": conclusion.strip(), "forma": forma or "Barbara",
                  "fuente": "reflexion"})
    _escribir(SILOGISMOS, lista)
    return True


def silogizar(premisa1, premisa2):
    """LOGICA FORMAL: de dos premisas, deduce la conclusion.

    Devuelve dict {conclusion, forma, valido} o None. `forma` es el modo
    (Barbara, Celarent, ...) si se puede clasificar.
    """
    r = _llm(
        "Sos un razonador de LOGICA FORMAL. Te doy dos premisas. Deduci la "
        "conclusion valida (silogismo). Responde SOLO un JSON:\n"
        '{"conclusion":"...","forma":"Barbara|Celarent|Darii|Ferio|otra",'
        '"valido":true/false}\n'
        "Si no se deduce nada valido, valido=false. Responde SOLO el JSON.",
        f"Premisa 1: {premisa1}\nPremisa 2: {premisa2}", max_tokens=160)
    if not r:
        return None
    m = re.search(r"\{.*\}", r, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    conc = str(d.get("conclusion", "")).strip()
    if not conc:
        return None
    return {"conclusion": conc, "forma": str(d.get("forma", "")).strip() or "otra",
            "valido": bool(d.get("valido"))}


def _leer_silogismos():
    return _leer(SILOGISMOS)


def profundizar(casos=None):
    """REFLEXION que SUBE en abstraccion y encadena silogismos (se profundiza).

    Pasos:
      1. Junta lo que sabe (conceptos + casos recientes).
      2. ABSTRAE: si varios concretos comparten categoria, sube un nivel mas.
      3. SILOGIZA: saca reglas generales "SI <cond> ENTONCES <cons>".
      4. Guarda lo nuevo. Cada corrida profundiza un poco mas que la anterior.
    Devuelve un texto con lo que subio/profundo (o None).
    """
    conceptos = _leer(CONCEPTOS)
    hijos = [c.get("hijo") for c in conceptos][-40:]
    # Terminos que mas aparecen en los casos (lo concreto que ve seguido).
    terminos = {}
    for c in (casos or []):
        for w in re.findall(r"[a-záéíóúñ]{4,}", (c.get("pedido", "") or "").lower()):
            terminos[w] = terminos.get(w, 0) + 1
    frecuentes = [w for w, n in sorted(terminos.items(), key=lambda x: -x[1])[:12]]

    # 2) Subir un nivel de abstraccion si varios comparten categoria.
    subidas = []
    padres = {}
    for h in hijos:
        p = _padre_de(h)
        if p:
            padres.setdefault(_norm(p), []).append(h)
    for grupo in padres.values():
        if len(grupo) >= 3:
            alto, nuevo = subir(grupo)
            if alto and nuevo:
                subidas.append(f"{', '.join(grupo[:3])}... son '{alto}'")

    # 3) Silogismos nuevos a partir de lo que sabe.
    base = "\n".join(f"{c.get('hijo')} es {c.get('padre')}" for c in conceptos[-12:])
    if frecuentes:
        base += "\nCosas que ve seguido: " + ", ".join(frecuentes[:8])
    r = _llm(
        "Sos un razonador de LOGICA FORMAL que SUBE en abstraccion. Con lo que "
        "sabe, saca 1 o 2 REGLAS GENERALES (silogismos) utiles para razonar "
        "mejor. Cada regla en una linea con este formato EXACTO:\n"
        "- SI <condicion general> ENTONCES <consecuencia> [forma: Barbara]\n"
        "Ejemplo: - SI algo es fruta ENTONCES es comestible [forma: Barbara]\n"
        "Solo reglas logicamente validas. Nada mas que las lineas.",
        base or "(todavia no se mucho)", max_tokens=200)
    reglas = []
    if r:
        for ln in r.splitlines():
            ln = ln.strip()
            if not ln.lower().startswith("- si"):
                continue
            m = re.search(r"SI\s+(.+?)\s+ENTONCES\s+(.+?)(?:\s*\[forma:\s*(\w+)\])?$",
                          ln[2:].strip(), re.I)
            if m:
                cond, cons, forma = m.group(1).strip(), m.group(2).strip(), m.group(3)
                if guardar_silogismo(cond, "algo cumple la condicion", cons,
                                     forma or "Barbara"):
                    reglas.append(f"SI {cond} ENTONCES {cons}")

    partes = []
    if subidas:
        partes.append("SUBI EN ABSTRACCION: " + "; ".join(subidas))
    if reglas:
        partes.append("SILOGISMOS NUEVOS: " + "; ".join(reglas))
    if not partes:
        return None
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(os.path.join(BASE, "abstraccion.jsonl"), "a",
                  encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "subidas": subidas,
                                "reglas": reglas}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return "\n".join(partes)


def pistas_abstraccion(texto, n=4):
    """Para el prompt: que conceptos/silogismos aplican a lo que pidio."""
    palabras = set(_norm(w) for w in re.findall(r"[a-záéíóúñ]{4,}",
                                                (texto or "").lower()))
    if not palabras:
        return ""
    rel = []
    for w in list(palabras)[:6]:
        cad = _cadena(w)
        if cad:
            rel.append(f"{w} -> " + " -> ".join(cad))
    for s in _leer_silogismos()[-30:]:
        may, con = (s.get("mayor", ""), s.get("conclusion", ""))
        ws = set(_norm(x) for x in re.findall(r"[a-záéíóúñ]{4,}", (may + " " + con).lower()))
        if palabras & ws:
            rel.append(f"SI {may} ENTONCES {con}")
    if not rel:
        return ""
    return "\n\nLO QUE SE POR ABSTRACCION/LOGICA:\n" + "\n".join(f"- {x}" for x in rel[:n + 4])
