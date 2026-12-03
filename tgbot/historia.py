"""ALIMENTADOR HISTORICO: lecciones y variables CAUSALES reales (desde la web).

Idea del usuario: "que el mundo tenga un alimentador historico de politica,
economia y ciencia; que se active por la web; que de ahi tome VARIABLES para
saber FLUJOS CAUSALES y aplicarlas en el mundo simulado, para que lo que ocurra
tenga ASIDERO".

Que hace:
- Busca en la WEB temas reales (causas de la inflacion, por que caen los imperios,
  factores de crecimiento, causas de guerras, ciclos economicos, etc.).
- Extrae: (a) LECCIONES/conceptos reales -> a la universidad (depto Historia/
  Economia) y a `mejora`/`abstraer`; (b) VARIABLES CAUSALES -> reglas
  {factor, efecto, direccion, fuerza} que el MOTOR del mundo aplica.
- Asi, lo que pasa en el mundo simulado tiene una base real (no inventada).

Archivos:
  memoria/historia.json  -> reglas causales + temas ya alimentados
  memoria/historia.md    -> las lecciones legibles
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
ESTADO = os.path.join(BASE, "historia.json")
LECCIONES_MD = os.path.join(BASE, "historia.md")

# Temas REALES para alimentar (politica, economia, ciencia/historia).
TEMAS = (
    "causas de la inflacion alta",
    "por que caen los imperios",
    "factores del crecimiento economico",
    "causas de las guerras entre paises",
    "efectos de la desigualdad en la estabilidad",
    "por que caen las dictaduras",
    "ciclos economicos de expansion y crisis",
    "hiperinflacion y sus consecuencias",
    "deuda publica y crisis",
    "recursos naturales y conflictos",
    "efectos de la corrupcion en la economia",
    "teoria de juegos y diplomacia",
    "causas de las revoluciones",
    "instituciones y desarrollo economico",
)

# Campos del pais a los que mapean los factores/efectos.
_CAMPOS = {
    "inflacion": ("inflacion", "precios", "hiperinflacion", "costo de vida"),
    "estabilidad": ("estabilidad", "inestabilidad", "conflicto social", "protesta",
                    "descontento", "crisis politica", "orden"),
    "pib": ("pib", "crecimiento", "economia", "producto", "riqueza", "ingreso",
            "desarrollo", "inversion"),
    "militar": ("militar", "ejercito", "defensa", "armamento", "fuerza militar"),
    "poblacion": ("poblacion", "demografia", "habitantes"),
}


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


def activa():
    return bool(_leer().get("activo"))


def activar():
    d = _leer()
    d["activo"] = True
    d.setdefault("reglas", [])
    d.setdefault("temas", [])
    _guardar(d)
    return True


def desactivar():
    d = _leer()
    d["activo"] = False
    _guardar(d)
    return True


def _llm(sistema, user, max_tokens=500):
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


def _campo(txt):
    """Mapea un texto (factor/efecto) a un campo del pais, o None."""
    t = (txt or "").lower()
    for campo, claves in _CAMPOS.items():
        if any(k in t for k in claves):
            return campo
    return None


def _web(tema):
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/voz")
        import servidor as _S
        res = _S._buscar_web(tema)
        if res and "No encontre" not in res:
            return res[:1500]
    except Exception:  # noqa: BLE001
        pass
    return ""


def alimentar(tema):
    """Busca un tema REAL en la web, saca LECCIONES y VARIABLES CAUSALES.

    Devuelve {"tema","lecciones":[...],"reglas":[...]}.
    """
    material = _web(tema)
    # 1) LECCIONES y VARIABLES CAUSALES en un solo pedido.
    r = _llm(
        "Sos un HISTORIADOR y ECONOMISTA. Te doy un TEMA y material de la web. "
        "Saca (a) de 2 a 4 LECCIONES reales (hechos/principios), y (b) de 2 a 4 "
        "VARIABLES CAUSALES: relaciones 'si pasa X, entonces Y sube o baja', con "
        "la direccion. Usa SOLO hechos reales. Responde SOLO JSON:\n"
        '{"lecciones":["..."],'
        '"reglas":[{"factor":"inflacion","efecto":"estabilidad","direccion":"baja",'
        '"fuerza":3,"umbral":12}]}\n'
        "`factor` y `efecto` deben ser uno de: inflacion, estabilidad, pib, militar, "
        "poblacion. `direccion`: sube|baja. `fuerza`: 1-5. `umbral`: valor del "
        "factor a partir del cual se dispara (ej: inflacion>12).",
        f"TEMA: {tema}\n\n{('MATERIAL WEB:\n' + material) if material else ''}",
        max_tokens=600)
    d = _json(r, {})
    lecciones = [str(x).strip()[:200] for x in (d.get("lecciones") or [])][:4]
    reglas = []
    for g in (d.get("reglas") or [])[:4]:
        f = _campo(g.get("factor", ""))
        e = _campo(g.get("efecto", ""))
        if not f or not e or f == e:
            continue
        try:
            fuerza = max(1, min(5, int(float(g.get("fuerza", 2)))))
        except (TypeError, ValueError):
            fuerza = 2
        try:
            umbral = float(g.get("umbral", 60))
        except (TypeError, ValueError):
            umbral = 60.0
        direccion = 1 if str(g.get("direccion", "")).lower().startswith("sub") else -1
        reglas.append({"factor": f, "efecto": e, "direccion": direccion,
                       "fuerza": fuerza, "umbral": umbral, "tema": tema})
    # 2) Guardar.
    est = _leer()
    est.setdefault("reglas", [])
    # evito duplicados (mismo factor/efecto).
    vistos = {(x["factor"], x["efecto"]) for x in est["reglas"]}
    nuevas = [x for x in reglas if (x["factor"], x["efecto"]) not in vistos]
    est["reglas"] = (est["reglas"] + nuevas)[-60:]
    temas = est.get("temas") or []
    if tema not in temas:
        temas.append(tema)
    est["temas"] = temas[-60:]
    _guardar(est)
    # 3) Lecciones -> universidad + mejora + abstraer (conceptos validos).
    if lecciones:
        try:
            import universidad as _uni
            _uni._guardar_apunte(f"Historia: {tema}", lecciones,
                                 fuente="web", depto="historia")
        except Exception:  # noqa: BLE001
            pass
        try:
            import mejora as _mej
            _mej._agregar_leccion("\n".join(
                f"- (Historia/{tema}) {x}" for x in lecciones))
        except Exception:  # noqa: BLE001
            pass
        try:
            import abstraer as _abs
            for x in lecciones:
                mm = re.match(r"^(?:el|la|los|las|un|una)?\s*([\wáéíóúñ ]{2,30}?)\s+es\s+"
                              r"(?:un|una|el|la)\s+([\wáéíóúñ ]{2,30})", x, re.I)
                if mm:
                    _abs.guardar_concepto(mm.group(1).strip(), mm.group(2).strip(),
                                          fuente="historia")
        except Exception:  # noqa: BLE001
            pass
        try:
            with open(LECCIONES_MD, "a", encoding="utf-8") as f:
                f.write(f"\n## {tema} ({time.strftime('%Y-%m-%d')})\n"
                        + "\n".join(f"- {x}" for x in lecciones) + "\n")
        except OSError:
            pass
    return {"tema": tema, "lecciones": lecciones, "reglas": nuevas}


def variables():
    """Las VARIABLES CAUSALES (reglas) que el MOTOR del mundo aplica (depuradas)."""
    reglas = _leer().get("reglas") or []
    return [r for r in reglas if _regla_valida(r)]


def _regla_valida(r):
    """DEPURACION: descarta reglas flojas/absurdas.

    - factor == efecto (no aporta).
    - umbral <= 0 (seria 'siempre' -> tautologia).
    - umbral fuera de rango segun el campo (estabilidad/pib/militar: 0-100;
      inflacion: hasta ~60 razonable).
    - fuerza <= 0.
    """
    try:
        f, e = r.get("factor"), r.get("efecto")
        if not f or not e or f == e:
            return False
        fuerza = float(r.get("fuerza", 0))
        umbral = float(r.get("umbral", 0))
        if fuerza <= 0:
            return False
        # Umbral SENSATO por campo: inflacion 3-60; los 0-100 (estabilidad/pib/
        # militar/poblacion) 15-100. Evita tautologias tipo "militar>1".
        if f == "inflacion":
            if not (3 <= umbral <= 60):
                return False
        else:
            if not (15 <= umbral <= 100):
                return False
        return True
    except (TypeError, ValueError):
        return False


def depurar():
    """Depura las reglas guardadas: saca las flojas y devuelve cuantas quedaron."""
    d = _leer()
    reglas = d.get("reglas") or []
    buenas = [r for r in reglas if _regla_valida(r)]
    # dedupe por (factor,efecto): me quedo con la de MAYOR fuerza (mas marcada).
    porpar = {}
    for r in buenas:
        k = (r["factor"], r["efecto"])
        if k not in porpar or r.get("fuerza", 0) > porpar[k].get("fuerza", 0):
            porpar[k] = r
    d["reglas"] = list(porpar.values())
    _guardar(d)
    return len(d["reglas"])


def parece_alimentar(texto):
    t = (texto or "").lower()
    return any(g in t for g in (
        "alimenta la historia", "alimentá la historia", "alimenta el mundo",
        "alimentá el mundo", "alimentador historico", "alimentador histórico",
        "buscá historia", "busca historia", "lecciones de historia",
        "que el mundo aprenda historia", "alimenta la politica",
        "alimentá la economía", "alimenta la economia", "nutre el mundo",
        "activá el alimentador", "activa el alimentador",
    ))


def parece_desactivar(texto):
    t = (texto or "").lower()
    return any(g in t for g in ("apaga el alimentador", "apagá el alimentador",
                                "desactiva el alimentador", "basta de alimentar"))


def alimentar_varios(n=3):
    """Alimenta VARIOS temas de la lista (los que falten). Devuelve cuantos hizo."""
    d = _leer()
    hechos = set(d.get("temas") or [])
    pendientes = [t for t in TEMAS if t not in hechos][:n]
    if not pendientes:
        pendientes = list(TEMAS)[:n]
    out = []
    for t in pendientes:
        try:
            out.append(alimentar(t))
        except Exception:  # noqa: BLE001
            continue
    return out


def alimentar_si_toca(cada_seg=3600):
    """Si el alimentador esta ACTIVO y paso el tiempo, alimenta un tema nuevo."""
    if not activa():
        return None
    d = _leer()
    if time.time() - float(d.get("ultimo", 0)) < cada_seg:
        return None
    r = alimentar_varios(1)
    d = _leer()
    d["ultimo"] = time.time()
    _guardar(d)
    return r[0] if r else None


def pistas(texto):
    """Lecciones/variables historicas para los goldfish ESPONTANEOS."""
    t = (texto or "").lower()
    claves = ("historia", "economia", "economía", "politica", "política", "guerra",
              "inflacion", "inflación", "crisis", "imperio", "revolucion",
              "revolución", "crecimiento", "desigualdad", "por que", "por qué",
              "causas", "consecuencias")
    if not any(k in t for k in claves):
        return ""
    reglas = variables()
    if not reglas:
        return ""
    lineas = []
    for r in reglas[:6]:
        d = "sube" if r["direccion"] > 0 else "baja"
        lineas.append(f"Si {r['factor']} supera {r['umbral']}, entonces "
                      f"{r['efecto']} {d}.")
    return ("\nHISTORIA/ECONOMIA (causalidades reales, usalas para razonar y "
            "aconsejar):\n" + "\n".join(f"- {x}" for x in lineas))


def resumen(canal="texto"):
    d = _leer()
    reglas = d.get("reglas") or []
    temas = d.get("temas") or []
    if not reglas and not temas:
        return "El alimentador historico todavia no corrio, che."
    if canal == "voz":
        return (f"El alimentador historico tiene {len(temas)} temas y "
                f"{len(reglas)} variables causales.")
    out = f"\U0001F4DA *Alimentador historico* ({len(temas)} temas, {len(reglas)} reglas)\n\n"
    for r in reglas[:8]:
        d2 = "sube" if r["direccion"] > 0 else "baja"
        out += f"- Si {r['factor']}>{r['umbral']}: {r['efecto']} {d2} ({r['fuerza']})\n"
    return out.rstrip()
