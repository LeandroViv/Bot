"""LA COLA DE LEVYRA: la IA arma la lista y el celu la va pasando.

PEDIDO DE LEANDRO (15/12): *"si ponemos el levyra que es opensource que arme la
playlist radio con cola armada con la ia vibecoding"*.

POR QUE ASI: Levyra (com.luc4n3x.levyra) NO tiene extra de COLA. Lo que acepta
(el dex lo confirma) es:
  - `MEDIA_PLAY_FROM_SEARCH` + `SearchManager.QUERY`  -> busca y reproduce
  - `levyra.autoplay` (true)                          -> sigue solo
  - `levyra.open_release_id/_title/_artist/_artwork/_year`
Asi que la "cola" la maneja la APK: guarda la lista, lanza el primero y, cuando
Levyra deja de sonar, lanza el siguiente.

La lista la arma la IA (un pedido) y queda en /workspace/subwave/cola_levyra.json
para que la PWA la mande al puente `VeraOido.cola(...)`.
"""

import json
import os
import time

ARCHIVO = os.environ.get("COLA_LEVYRA", "/workspace/subwave/cola_levyra.json")
MAX = 20


def _leer():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def estado():
    d = _leer()
    d.setdefault("vibe", "")
    d.setdefault("cola", [])
    return d


def armar(vibe, n=10):
    """La IA arma la cola para esa vibra. Devuelve {"ok","vibe","cola"}."""
    vibe = (vibe or "").strip()
    if not vibe:
        return {"ok": False, "error": "falta la vibra"}
    try:
        n = max(3, min(MAX, int(n or 10)))
    except (TypeError, ValueError):
        n = 10
    cola = _ia_cola(vibe, n)
    if not cola:
        return {"ok": False, "error": "la IA no devolvio temas"}
    d = {"vibe": vibe, "cola": cola, "ts": time.time(), "modo": "nueva",
         "creada": time.strftime("%Y-%m-%d %H:%M")}
    try:
        os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)
        tmp = ARCHIVO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ARCHIVO)
    except OSError as exc:
        print("  [cola-levyra] no pude guardar: %r" % (exc,), flush=True)
    return {"ok": True, "vibe": vibe, "cola": cola}


def _norm_tema(q):
    """El TEMA normalizado: 'B.B. King - The Thrill Is Gone (Live)' -> 'the thrill is gone'."""
    import re as _re
    import unicodedata as _ud
    t = (q or "").strip()
    if " - " in t:
        t = t.split(" - ", 1)[1]
    t = _re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)
    t = _re.sub(r"\b(feat|ft|featuring|remaster(ed)?|live|en vivo|version|"
                r"versión|acoustic|acustico|acústico|edit|mix)\b.*$", " ", t,
                flags=_re.I)
    t = "".join(c for c in _ud.normalize("NFD", t.lower())
                if _ud.category(c) != "Mn")
    return " ".join(_re.sub(r"[^a-z0-9 ]", " ", t).split())


def _ia_cola(vibe, n, evitar=None):
    """La IA arma N temas DISTINTOS (sin repetir tema ni abusar de un artista).

    POR QUE (15/12): para "blues con guitarra" devolvio **The Thrill Is Gone**
    en varias versiones: el filtro era por texto exacto, asi que "The Thrill Is
    Gone (Live)" pasaba como tema nuevo. Ahora se compara el TEMA normalizado y
    se pide de nuevo lo que falte, diciendole que evite lo ya elegido.
    """
    vistos = set()
    for x in (evitar or []):
        vistos.add(_norm_tema(x))
    out = []
    for intento in range(2):
        falta = n - len(out)
        if falta <= 0:
            break
        try:
            import sys as _s
            _s.path.insert(0, "/workspace/project/46f8fa06c9da45968718351458471c11/tgbot")
            import egm
            _ev = ""
            # Solo en el PRIMER intento y con pocos: si la lista es larga, el
            # pedido crece y el agente no llega a contestar en el tiempo.
            if vistos and intento == 0:
                _ev = ("\nNO repitas NINGUNO de estos temas (ni otra version): "
                       + "; ".join(sorted(vistos)[-8:])[:400])
            sis = (
                "Sos el programador musical de una radio. Te doy una VIBRA y "
                "armas una COLA de %d temas para buscar en YouTube Music. "
                "Contesta SOLO un JSON: una lista de objetos {\"q\": "
                "\"artista - tema\"}.\n"
                "Reglas: temas REALES y conocidos; q va como se busca en "
                "YouTube Music; los TEMAS tienen que ser DISTINTOS (no vale el mismo "
                "tema en otra version, en vivo, remasterizado ni con otro "
                "invitado); podes repetir ARTISTA si da la vibra; variados "
                "pero de la MISMA vibra; si es un genero, mezcla epocas." % falta
            ) + _ev
            r = egm._llm(sis, "VIBRA: %s\nArmá la cola de %d temas." % (vibe, falta),
                         max_tokens=min(1800, 120 * falta), _reintentos=1) or ""
            for o in _objetos(r):
                q = str(o.get("q") or o.get("tema") or "").strip()
                if not (3 <= len(q) <= 90):
                    continue
                t = _norm_tema(q)
                if not t or t in vistos:
                    continue
                vistos.add(t)
                out.append(q)
                if len(out) >= n:
                    break
        except Exception as exc:  # noqa: BLE001
            print("  [cola-levyra] %r" % (exc,), flush=True)
    print("  [cola-levyra] %d temas distintos para %r" % (len(out), vibe),
          flush=True)
    return out


def _objetos(txt):
    """Los objetos {...} de un texto, aunque el modelo meta prosa alrededor."""
    import json as _j
    out, prof, ini, en_str, esc = [], 0, None, False, False
    for i, ch in enumerate(txt or ""):
        if en_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                en_str = False
            continue
        if ch == '"':
            en_str = True
        elif ch == "{":
            if prof == 0:
                ini = i
            prof += 1
        elif ch == "}":
            if prof:
                prof -= 1
                if prof == 0 and ini is not None:
                    try:
                        out.append(_j.loads(txt[ini:i + 1]))
                    except ValueError:
                        pass
    return out


def armar_async(vibe, n=10):
    """Arma la cola en SEGUNDO PLANO (la IA tarda ~4 s) y devuelve al toque."""
    import threading as _th
    _th.Thread(target=armar, args=(vibe, n), daemon=True).start()
    return {"ok": True, "vibe": vibe, "n": n, "generando": True}


def mas(n=6):
    """MAS temas de la MISMA vibra (la radio sigue cuando se acaba la cola).

    La APK avisa `veraColaFin()` cuando termino la lista; la PWA pide esto y le
    agrega los nuevos. Sin esto la radio se cortaba al terminar los N temas.
    """
    d = _leer()
    vibe = (d.get("vibe") or "").strip()
    if not vibe:
        return {"ok": False, "error": "no hay vibra guardada"}
    try:
        n = max(3, min(MAX, int(n or 6)))
    except (TypeError, ValueError):
        n = 6
    # Se evitan los que ya pasaron (la IA no repite si se le dice).
    ya = (list(d.get("historial") or []) + list(d.get("cola") or []))[-12:]
    nuevos = _ia_cola(vibe, n, evitar=ya)[:n]
    if not nuevos:
        return {"ok": False, "error": "la IA no devolvio temas nuevos"}
    hist = (list(d.get("historial") or []) + nuevos)[-80:]
    out = {"vibe": vibe, "cola": nuevos, "ts": time.time(), "modo": "mas",
           "historial": hist}
    try:
        tmp = ARCHIVO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ARCHIVO)
    except OSError as exc:
        print("  [cola-levyra] no pude guardar: %r" % (exc,), flush=True)
    return {"ok": True, "vibe": vibe, "cola": nuevos}


def mas_async(n=6):
    import threading as _th
    _th.Thread(target=mas, args=(n,), daemon=True).start()
    return {"ok": True, "generando": True}


def fijar_vibe(vibe):
    """Guarda la vibra sin armar lista (la radio va tema por tema)."""
    vibe = (vibe or "").strip()
    if not vibe:
        return {"ok": False, "error": "falta la vibra"}
    d = _leer()
    d.update({"vibe": vibe, "cola": [], "ts": time.time(), "modo": "vibe"})
    try:
        tmp = ARCHIVO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ARCHIVO)
    except OSError as exc:
        print("  [cola-levyra] no pude guardar: %r" % (exc,), flush=True)
    return {"ok": True, "vibe": vibe}


def siguiente(vibe=None, _int=0, _evitar=None):
    """EL PROXIMO TEMA, elegido por la IA en el momento (uno por uno).

    Leandro: *"el intent continuo lo tenes que hacer vos con ia agente de
    openhands uno por uno"*. En vez de armar una lista y que Levyra la pase, se
    elige UN tema cuando hace falta, mirando lo que ya sono (para no repetir ni
    volver con otra version del mismo tema).
    """
    d = _leer()
    vibe = (vibe or d.get("vibe") or "").strip()
    if not vibe:
        return {"ok": False, "error": "no hay vibra"}
    hist = []
    for _q in (d.get("historial") or []):
        if _norm_tema(_q) not in {_norm_tema(x) for x in hist}:
            hist.append(_q)
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/project/46f8fa06c9da45968718351458471c11/tgbot")
        import egm
        _ult = ""
        if hist:
            _ult = ("\nYA SONARON (no los repitas, ni otra version): "
                    + "; ".join(hist[-10:])[:400])
        sis = (
            "Sos el programador musical de una radio. Te doy una VIBRA y elegis "
            "EL PROXIMO TEMA para buscar en YouTube Music. Contesta SOLO el "
            "JSON {\"q\": \"artista - tema\"} con UN tema REAL y conocido.\n"
            "Reglas: distinto de los que ya sonaron (no vale el mismo tema en "
            "otra version, en vivo, remasterizado ni con otro invitado); podes "
            "repetir artista pero no el tema; si la vibra es un genero, mezcla "
            "epocas."
        ) + _ult
        # SEMILLA distinta en cada pedido: si no, `egm._llm` devuelve la misma
        # respuesta cacheada y la radio repite el mismo tema.
        import random as _rr
        _no = ""
        if _evitar:
            _no = ("\nNO uses NINGUNO de estos (ni otra version): "
                   + "; ".join(_evitar)[:250]
                   + "\nDame un tema de un ARTISTA DISTINTO y de otra epoca.")
        _pedido = ("VIBRA: %s\nDame el proximo tema.%s\n(semilla %d)"
                   % (vibe, _no, _rr.randint(1, 10 ** 6)))
        r = egm._llm(sis, _pedido, max_tokens=120, _reintentos=1) or ""
        q = ""
        for o in _objetos(r):
            c = str(o.get("q") or o.get("tema") or "").strip()
            if 3 <= len(c) <= 90:
                q = c
                break
        if not q:
            return {"ok": False, "error": "la IA no devolvio tema"}
        vistos = {_norm_tema(x) for x in hist}
        if _norm_tema(q) in vistos:
            # TOPE DE REINTENTOS: antes se llamaba a si misma sin freno y
            # reventaba con "maximum recursion depth exceeded".
            if _int < 3:
                print("  [cola-levyra] la IA repitio %r: pido otro" % q,
                      flush=True)
                return siguiente(vibe, _int + 1,
                                 list(_evitar or []) + [q])
            # NO SE MANDA REPETIDO (Leandro: *"replico temas"*): mejor cortar
            # que volver a poner el mismo tema.
            print("  [cola-levyra] no consigo un tema nuevo: corto", flush=True)
            return {"ok": False, "error": "sin tema nuevo"}
        hist = (hist + [q])[-80:]
        out = {"vibe": vibe, "cola": [q], "historial": hist, "ts": time.time(),
               "modo": "uno"}
        try:
            tmp = ARCHIVO + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
            os.replace(tmp, ARCHIVO)
        except OSError as exc:
            print("  [cola-levyra] no pude guardar: %r" % (exc,), flush=True)
        print("  [cola-levyra] proximo: %r" % (q,), flush=True)
        return {"ok": True, "q": q, "vibe": vibe}
    except Exception as exc:  # noqa: BLE001
        print("  [cola-levyra] %r" % (exc,), flush=True)
        return {"ok": False, "error": str(exc)[:120]}
