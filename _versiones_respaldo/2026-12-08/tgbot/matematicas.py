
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


def guardar(regla, formula="", cuando="", fuente="descubrimiento"):
    """Guarda una regla matematica/estadistica (no repite la misma)."""
    regla = (regla or "").strip()
    if not regla:
        return None
    lista = _leer()
    sid = _slug(regla)
    for r in lista:
        if r.get("id") == sid:
            return r
    nueva = {"id": sid, "regla": regla[:220], "formula": (formula or "")[:160],
             "cuando": (cuando or "")[:200], "fuente": fuente, "t": time.time(),
             "usos": 0}
    lista.append(nueva)
    _escribir(lista)
    return nueva


def _parecida(regla, texto):
    a = set(w for w in _slug(regla).split() if len(w) > 3)
    b = set(w for w in _slug(texto).split() if len(w) > 3)
    return len(a & b)


def reglas(n=8):
    """Las reglas guardadas (las mas usadas primero)."""
    rs = _leer()
    rs.sort(key=lambda r: (r.get("usos", 0), r.get("t", 0)), reverse=True)
    return rs[:n]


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
