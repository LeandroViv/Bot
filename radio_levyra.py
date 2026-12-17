"""LA RADIO DE LEVYRA: la IA elige UN tema por vez y el celu lo pasa.

PEDIDO DE LEANDRO (15/12): *"el intent continuo lo tenes que hacer vos con ia
agente de openhands uno por uno"* y *"que siga encontrando temas con ese prompt
cuando completa esos temas"*.

POR QUE ASI: Levyra (com.luc4n3x.levyra) NO tiene extra de cola. Lo que acepta
(verificado en el dex) es MEDIA_PLAY_FROM_SEARCH + SearchManager.QUERY,
`levyra.autoplay` y `levyra.open_release_*`. Entonces:
  - el server elige UN tema (con historial, para no repetir),
  - la APK lo abre en Levyra,
  - cuando termina (o se cumple la duracion), la APK pide el siguiente.

Estado en /workspace/subwave/cola_levyra.json:
  {"vibe": "...", "cola": [ultimo], "historial": [...], "modo": "uno", "ts": ...}
"""

import json
import os
import random
import time

ARCHIVO = os.environ.get("COLA_LEVYRA", "/workspace/subwave/cola_levyra.json")
MAX = 20
DUR_DEF = 210


def _leer():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(d):
    try:
        os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)
        tmp = ARCHIVO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ARCHIVO)
    except OSError as exc:
        print("  [cola-levyra] no pude guardar: %r" % (exc,), flush=True)


def _norm_tema(q):
    """'B.B. King - The Thrill Is Gone (Live)' -> 'the thrill is gone'."""
    import re
    import unicodedata
    t = (q or "").strip()
    if " - " in t:
        t = t.split(" - ", 1)[1]
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)
    t = re.sub(r"\b(feat|ft|featuring|remaster(ed)?|live|en vivo|version|"
               r"acustico|acoustic|edit|mix)\b.*$", " ", t, flags=re.I)
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower())
                if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", t).split())


def _hist_limpio(d):
    hist = []
    for q in (d.get("historial") or []):
        if _norm_tema(q) not in {_norm_tema(x) for x in hist}:
            hist.append(q)
    return hist


def estado():
    d = _leer()
    d.setdefault("vibe", "")
    d["cola"] = _cola_actual(d)
    d.setdefault("historial", [])
    # ENVIADA = la tanda que esta sonando en Levyra (lo que ve el usuario).
    env = []
    for x in (d.get("enviada") or []):
        if isinstance(x, dict) and x.get("q"):
            env.append({"q": str(x["q"]), "dur": int(x.get("dur") or DUR_DEF)})
        elif isinstance(x, str) and x.strip():
            env.append({"q": x.strip(), "dur": DUR_DEF})
    d["enviada"] = env
    return d


def fijar_vibe(vibe):
    """Guarda la vibra (la radio va tema por tema, sin lista)."""
    vibe = (vibe or "").strip()
    if not vibe:
        return {"ok": False, "error": "falta la vibra"}
    d = _leer()
    d.update({"vibe": vibe, "cola": [], "modo": "vibe", "ts": time.time()})
    _guardar(d)
    return {"ok": True, "vibe": vibe}


def _mismo_tema(a, b):
    """True si a y b son EL MISMO tema (aunque cambie el titulo).

    POR QUE: la lista tenia "T-Bone Walker - Stormy Monday" y despues "T-Bone
    Walker - Call It Stormy Monday": mismo tema, distinto titulo, y el filtro
    por igualdad lo dejaba pasar (Leandro: *"estoy viendo que replica"*).
    """
    na, nb = _norm_tema(a), _norm_tema(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    # uno contenido en el otro ("call it stormy monday" / "stormy monday")
    if len(na) >= 8 and len(nb) >= 8 and (na in nb or nb in na):
        return True
    # mucha coincidencia de palabras
    pa, pb = set(na.split()), set(nb.split())
    if pa and pb and len(pa & pb) / float(len(pa | pb)) >= 0.8:
        return True
    # PARECIDO ORTOGRAFICO: "good rockin tonight" vs "good rocking tonight" (la
    # misma cancion escrita distinto). Antes se colaban como temas nuevos.
    try:
        import difflib
        return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.85
    except Exception:  # noqa: BLE001
        return False


def _artista(q):
    import re
    import unicodedata
    t = (q or "").strip()
    x = t.split(" - ", 1)[0] if " - " in t else ""
    x = "".join(c for c in unicodedata.normalize("NFD", x.lower())
                if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", x).split())


def _artista_reciente(q, hist, ventana=15):
    """True si el ARTISTA ya sono en los ultimos `ventana` temas.

    Leandro se quejo de ver "Homesick" dos veces en la lista: era el ARTISTA
    (Homesick James) con otro tema, pero confunde. Mejor no repetir artista
    seguido.
    """
    a = _artista(q)
    if not a:
        return False
    return any(_artista(x) == a for x in hist[-ventana:])


def _ya_sono(q, hist):
    return any(_mismo_tema(q, x) for x in hist)


def _es_tema(q):
    """True si parece un tema de verdad ("artista - tema"), no "NINGUNO".

    El modelo a veces contesta NINGUNO / NADA y eso se colaba como cancion
    (Leandro lo habria escuchado como tema).
    """
    q = (q or "").strip()
    if not (3 <= len(q) <= 90):
        return False
    if q.upper().strip(" .:") in ("NINGUNO", "NINGUNA", "NADA", "NO", "N/A"):
        return False
    if " - " not in q:
        return False
    return True


def _pedir_ia(vibe, evitar, hist):
    """Un pedido a la IA: devuelve una LISTA de candidatos [(q, dur), ...].

    Se piden 4 de una: el modelo suele repetir sus favoritos, y pidiendo uno
    solo habia que reintentar y la radio se cortaba.
    """
    import sys
    sys.path.insert(0, "/workspace/project/46f8fa06c9da45968718351458471c11/tgbot")
    import egm
    sis = (
        'Sos el programador musical de una radio. Te doy una VIBRA y elegis '
        'los PROXIMOS TEMAS para buscar en YouTube Music. Contesta SOLO un '
        'JSON valido, con comillas, asi: '
        '{"temas": [{"q": "artista - tema", "dur": 215}, ...]} con 4 temas '
        'REALES y conocidos (dur = duracion aproximada en segundos). '
        'Reglas: todos DISTINTOS entre si (no vale el mismo tema con otro '
        'titulo, en vivo, remasterizado ni con otro invitado); podes repetir '
        'artista pero no el tema; si la vibra es un genero, mezcla epocas.'
    )
    if hist:
        sis += ("\nYA SONARON (no los repitas): "
                + "; ".join(hist[-12:])[:500])
    if evitar:
        sis += ("\nNO uses NINGUNO de estos (ni otra version): "
                + "; ".join(evitar)[:250])
    if hist:
        sis += ("\nNO repitas ARTISTA de estos ultimos: "
                + "; ".join(dict.fromkeys(_artista(x) for x in hist[-10:] if _artista(x)))[:300])
    if len(hist) >= 30:
        sis += ("\nYa sonaron MUCHOS de este estilo: busca en OTRA rama o "
                "decada del genero (artistas menos conocidos, otro subgenero).")
    if len(hist) >= 12:
        # Con muchos temas ya sonados el modelo recicla los clasicos de siempre.
        sis += ("\nYa sonaron muchos: busca artistas MENOS OBVIOS y temas "
                "menos conocidos (no los 20 clasicos de siempre).")
    pedido = "VIBRA: %s\nDame 4 temas.\n(semilla %d)" % (
        vibe, random.randint(1, 10 ** 6))
    r = egm._llm(sis, pedido, max_tokens=400, _reintentos=1) or ""
    out = []
    for o in _objetos(r):
        for it in (o.get("temas") or [o]):
            if not isinstance(it, dict):
                continue
            q = str(it.get("q") or it.get("tema") or "").strip()
            if not _es_tema(q):
                continue
            try:
                dur = int(float(it.get("dur") or DUR_DEF))
            except (TypeError, ValueError):
                dur = DUR_DEF
            out.append((q, max(90, min(420, dur))))
    # RESCATE: si no vino JSON, se piden de a uno en texto plano.
    if not out:
        try:
            r2 = egm._llm(
                "Contesta 4 temas reales de la vibra pedida, uno por linea, "
                "con el formato artista - tema, sin comillas ni explicar.",
                "VIBRA: %s (semilla %d)" % (vibe, random.randint(1, 10 ** 6)),
                max_tokens=120, _reintentos=1) or ""
            for ln in r2.splitlines():
                q = ln.strip().strip("-*0123456789. ").strip('"').strip("'")
                if _es_tema(q):
                    out.append((q, DUR_DEF))
        except Exception:  # noqa: BLE001
            pass
    return out


def _ia_verificar(cands, hist):
    """LA IA decide cuales candidatos son el MISMO tema que uno ya sonado.

    Leandro: *"que la ia sea la que intervenga para ver si son versiones del
    mismo tema directamente sin reglas"*. Se le pasan los temas que ya sonaron
    y los candidatos numerados; contesta los numeros repetidos (o NINGUNO).
    """
    if not hist or not cands:
        return set()
    try:
        import sys
        sys.path.insert(0, "/workspace/project/46f8fa06c9da45968718351458471c11/tgbot")
        import egm
        sis = (
            "Sos el programador de una radio. Te doy los temas que YA SONARON y "
            "una lista NUMERADA de CANDIDATOS. Decime cuales candidatos son EL "
            "MISMO TEMA que alguno de los ya sonados, aunque cambie el titulo, "
            "sea en vivo, remasterizado, acustico, un cover o la version de "
            "otro artista. Contesta SOLO los numeros separados por coma, o la "
            "palabra NINGUNO. No expliques."
        )
        pedido = ("YA SONARON:\n- " + "\n- ".join(hist[-20:])
                  + "\n\nCANDIDATOS:\n"
                  + "\n".join("%d. %s" % (i + 1, q)
                              for i, (q, _d) in enumerate(cands)))
        r = egm._llm(sis, pedido, max_tokens=40, _reintentos=1) or ""
        import re
        if re.search(r"\bNINGUNO\b", r.upper()):
            return set()
        # Solo cuentan numeros de CANDIDATO (1..len): el modelo a veces
        # devuelve tambien duraciones u otros numeros.
        nums = {int(n) - 1 for n in re.findall(r"\d+", r)
                if 1 <= int(n) <= len(cands)}
        print("  [cola-levyra] la IA marco repetidos: %s"
              % (sorted(n + 1 for n in nums) or "-"), flush=True)
        return nums
    except Exception as exc:  # noqa: BLE001
        print("  [cola-levyra] verificacion IA fallo: %r" % (exc,), flush=True)
        return set()


def _cola_actual(d=None):
    """La cola pendiente como lista de {"q","dur"} (acepta el formato viejo)."""
    d = d if d is not None else _leer()
    out = []
    for x in (d.get("cola") or []):
        if isinstance(x, dict) and x.get("q"):
            out.append({"q": str(x["q"]), "dur": int(x.get("dur") or DUR_DEF)})
        elif isinstance(x, str) and x.strip():
            out.append({"q": x.strip(), "dur": DUR_DEF})
    return out


def _guardar_cola(vibe, cola, hist, modo="cola", enviada=None):
    d = {"vibe": vibe, "cola": cola, "historial": hist, "modo": modo,
         "ts": time.time()}
    if enviada is not None:
        d["enviada"] = enviada
    else:
        # conservar la que ya estaba
        try:
            d["enviada"] = _leer().get("enviada") or []
        except Exception:  # noqa: BLE001
            d["enviada"] = []
    _guardar(d)


def _refill(vibe=None, objetivo=5):
    """Completa la cola hasta `objetivo`. Hasta 3 pedidos a la IA.

    El modelo se queda sin ideas despues de muchos temas, asi que se insiste y
    en el ultimo intento se permite repetir ARTISTA (pero nunca tema).
    """
    d = _leer()
    vibe = (vibe or d.get("vibe") or "").strip()
    if not vibe:
        return 0
    hist = _hist_limpio(d)
    cola = _cola_actual(d)
    if len(cola) >= objetivo:
        return 0
    total = 0
    for intento in range(3):
        cands = _pedir_ia(vibe, [], hist + [c["q"] for c in cola])
        if not cands:
            continue
        rep = _ia_verificar(cands, hist[-20:] + [c["q"] for c in cola])
        if rep and len(rep) >= len(cands):
            # La IA marco TODO: con historial largo se equivoca. Se ignora y
            # decide el filtro local (Leandro: *"se cuelga en armando la lista"*).
            print("  [cola-levyra] la IA marco todo: ignoro su veredicto",
                  flush=True)
            rep = set()
        for i, (q, dur) in enumerate(cands):
            if i in rep:
                continue
            if _ya_sono(q, hist) or _ya_sono(q, [c["q"] for c in cola]):
                continue
            if intento < 2 and _artista_reciente(q, hist + [c["q"] for c in cola]):
                continue
            cola.append({"q": q, "dur": dur})
            total += 1
            if len(cola) >= objetivo:
                break
        if len(cola) >= objetivo:
            break
    if total:
        _guardar_cola(vibe, cola, hist)
        print("  [cola-levyra] cola: +%d (quedan %d)"
              % (total, len(cola)), flush=True)
    else:
        print("  [cola-levyra] cola: no encontre temas nuevos", flush=True)
    return total


def _refill_async(vibe=None, objetivo=5):
    import threading
    threading.Thread(target=_refill, args=(vibe, objetivo), daemon=True).start()


def siguiente(vibe=None, _int=0, _evitar=None):
    """EL PROXIMO TEMA: sale de la COLA ya armada (y se repone en 2do plano)."""
    d = _leer()
    vibe = (vibe or d.get("vibe") or "").strip()
    if not vibe:
        return {"ok": False, "error": "no hay vibra"}
    cola = _cola_actual(d)
    if not cola:
        # primera vez (o se vacio): se arma una tanda y se espera
        _refill(vibe, 5)
        d = _leer()
        cola = _cola_actual(d)
        if not cola:
            return {"ok": False, "error": "sin tema nuevo"}
    item = cola.pop(0)
    hist = _hist_limpio(d)
    hist = (hist + [item["q"]])[-80:]
    _guardar_cola(vibe, cola, hist)
    if len(cola) < 3:
        _refill_async(vibe, 5)
    print("  [cola-levyra] proximo: %r (%ds) | quedan %d"
          % (item["q"], item["dur"], len(cola)), flush=True)
    return {"ok": True, "q": item["q"], "dur": item["dur"], "vibe": vibe}


def _objetos(txt):
    """Los objetos {...} de un texto, aunque el modelo meta prosa alrededor."""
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
                        out.append(json.loads(txt[ini:i + 1]))
                    except ValueError:
                        pass
    return out


# ── compatibilidad: los endpoints viejos de lista siguen existiendo ──────────
def _lista(vibe, n, evitar=None):
    vistos = {_norm_tema(x) for x in (evitar or [])}
    out = []
    for _ in range(n):
        try:
            q, _dur = _pedir_ia(vibe, list(vistos)[-8:], list(vistos))
        except Exception:  # noqa: BLE001
            break
        if not q or _norm_tema(q) in vistos:
            break
        vistos.add(_norm_tema(q))
        out.append(q)
    return out


def armar(vibe, n=10):
    vibe = (vibe or "").strip()
    if not vibe:
        return {"ok": False, "error": "falta la vibra"}
    cola = _lista(vibe, max(3, min(MAX, int(n or 10))))
    if not cola:
        return {"ok": False, "error": "la IA no devolvio temas"}
    _guardar({"vibe": vibe, "cola": cola, "modo": "nueva", "ts": time.time()})
    return {"ok": True, "vibe": vibe, "cola": cola}


def armar_async(vibe, n=10):
    import threading
    threading.Thread(target=armar, args=(vibe, n), daemon=True).start()
    return {"ok": True, "vibe": vibe, "n": n, "generando": True}


def mas(n=6):
    d = _leer()
    vibe = (d.get("vibe") or "").strip()
    if not vibe:
        return {"ok": False, "error": "no hay vibra guardada"}
    hist = _hist_limpio(d)
    nuevos = _lista(vibe, max(3, min(MAX, int(n or 6))), hist)
    if not nuevos:
        return {"ok": False, "error": "la IA no devolvio temas nuevos"}
    _guardar({"vibe": vibe, "cola": nuevos, "historial": (hist + nuevos)[-80:],
              "modo": "mas", "ts": time.time()})
    return {"ok": True, "vibe": vibe, "cola": nuevos}


def mas_async(n=6):
    import threading
    threading.Thread(target=mas, args=(n,), daemon=True).start()
    return {"ok": True, "generando": True}


def lote(n=5):
    """Una TANDA de n temas NUEVOS para mandarle a Levyra de una.

    Marca los que entrega como sonados y deja la cola repuesta para la proxima
    (Leandro: *"como continuarla si se completa"*).
    """
    d = _leer()
    vibe = (d.get("vibe") or "").strip()
    if not vibe:
        return []
    cola = _cola_actual(d)
    if len(cola) < n:
        _refill(vibe, n)
        d = _leer()
        cola = _cola_actual(d)
    tanda = cola[:n]
    if not tanda:
        return []
    hist = _hist_limpio(d)
    hist = (hist + [x["q"] for x in tanda])[-80:]
    resto = cola[n:]
    _guardar_cola(vibe, resto, hist, enviada=tanda)
    _refill_async(vibe, n)
    print("  [cola-levyra] lote de %d para Levyra" % len(tanda), flush=True)
    return [x["q"] for x in tanda]


def lote_json(n=10):
    """Como `lote()` pero devuelve tambien la duracion total en segundos."""
    d = _leer()
    vibe = (d.get("vibe") or "").strip()
    if not vibe:
        return {"texto": "", "total_seg": 0, "temas": []}
    cola = _cola_actual(d)
    if len(cola) < n:
        _refill(vibe, n)
        d = _leer()
        cola = _cola_actual(d)
    tanda = cola[:n]
    if not tanda:
        return {"texto": "", "total_seg": 0, "temas": []}
    hist = _hist_limpio(d)
    hist = (hist + [x["q"] for x in tanda])[-80:]
    _guardar_cola(vibe, cola[n:], hist, enviada=tanda)
    _refill_async(vibe, n)
    total = sum(int(x.get("dur") or DUR_DEF) for x in tanda)
    print("  [cola-levyra] lote_json de %d (%ds)" % (len(tanda), total),
          flush=True)
    return {"texto": "\n".join(x["q"] for x in tanda), "total_seg": total,
            "temas": [x["q"] for x in tanda]}
