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
import re
import threading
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
        # TMP UNICO POR LLAMADA: con un solo ".tmp" dos hilos guardando a la vez
        # se pisaban y el os.replace fallaba con FileNotFoundError.
        tmp = "%s.tmp-%d-%d" % (ARCHIVO, os.getpid(),
                                threading.get_ident())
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


_CLIENTE = {"ts": 0.0}   # ultimo latido de la app de voz

def reportar_cliente(visible):
    """La app de voz avisa si esta EN PRIMER PLANO (visibilityState).

    No alcanza con que la pagina pollee `estado()`: el webview sigue
    polleando en segundo plano y asi se entregaba la tanda sin estar en la
    app (el "al reves" del 27/12).
    """
    _CLIENTE["ts"] = time.time()
    _CLIENTE["visible"] = bool(visible)
    print("  [cola-levyra] app de voz visible=%s" % bool(visible), flush=True)
    return True

def estado():
    d = _leer()
    d.setdefault("vibe", "")
    d["cola"] = _cola_actual(d)
    d.setdefault("historial", [])
    # ENVIADA = la tanda que esta sonando en Levyra (lo que ve el usuario).
    env = []
    for x in (d.get("enviada") or []):
        if isinstance(x, dict) and x.get("q"):
            it = {"q": str(x["q"]), "dur": int(x.get("dur") or DUR_DEF)}
            # EL ID SE CONSERVA: sin el, /playlist.m3u decia "armando la lista"
            # para siempre (estado() los tiraba y el endpoint filtra por id).
            if x.get("id"):
                it["id"] = str(x["id"])
            if x.get("dur_real"):
                it["dur_real"] = int(x["dur_real"])
            env.append(it)
        elif isinstance(x, str) and x.strip():
            env.append({"q": x.strip(), "dur": DUR_DEF})
    d["enviada"] = env
    d["en_curso"] = _en_vuelo(d)
    # UNICA FUENTE: now_playing. `pedir_lista` sale de confirmar()
    d["pedir_lista"] = _hace_falta_lista(d)
    # PARADA (01/01): si se pidio silencio, no se le pide NADA al cliente
    # (ni lista ni tema): si no, el celular re-importa la playlist y Levyra
    # arranca de nuevo desde 0. Eso era el "va a 0 pero arranca".
    if d.get("parada"):
        d["pedir_lista"] = False
        d["en_curso"] = {}
        d["parada"] = True
    return d


def corregir_ajeno():
    """Levyra se fue a SU radio (temas que Vera no mando): se re-manda la lista.

    Se dispara con UN solo ajeno:
    panel, `confirmar()` marca "ajeno" temas que SI son de la tanda (el titulo
    llega sin el artista) y el reenvio reiniciaba la lista -> se salteaban temas
    y fallaba el cierre. Por ahora solo se registra en /tmp/levyra_ajenos.log.
    """
    d = _leer()
    ahora = time.time()
    d["ajeno_n"] = int(d.get("ajeno_n") or 0) + 1
    if d["ajeno_n"] < 1:
        _guardar(d)
        return "contando"
    d["ajeno_n"] = 0
    if ahora - float(d.get("ajeno_ts") or 0) < 90:
        _guardar(d)
        return "throttle"
    tanda = [x for x in (d.get("enviada") or [])
             if isinstance(x, dict) and x.get("id")]
    if not tanda:
        _guardar(d)
        return "sin_tanda"
    d["enviada"] = tanda
    d["enviada_idx"] = 0
    d["en_curso"] = None
    d["ajeno_ts"] = ahora
    d["ts"] = ahora
    d["arranque"] = ahora
    _guardar(d)
    print("  [cola-levyra] ajeno: re-mando la lista de Vera (%d temas)"
          % len(tanda), flush=True)
    return "reabrir"


def _vibe_valida(v):
    """Una VIBRA es un genero/mood corto, no una frase del chat (27/12)."""
    v = (v or "").strip()
    if not v:
        return ""
    if len(v) > 40 or len(v.split()) > 5:
        return ""
    if any(c in v for c in ".,;:!?"):
        return ""
    return v


def fijar_vibe(vibe):
    """Guarda la vibra (la radio va tema por tema, sin lista)."""
    vibe = (vibe or "").strip()
    _v = _vibe_valida(vibe)
    if not _v:
        print("  [cola-levyra] vibra RECHAZADA: %r" % vibe[:60], flush=True)
        return {"ok": False, "error": "eso no es un genero; decime el estilo"}
    vibe = _v
    if not vibe:
        return {"ok": False, "error": "falta la vibra"}
    d = _leer()
    # PLAYLIST NUEVA ARMADA: la APK arranca a sonar sola.
    d.update({"vibe": vibe, "modo": "vibe", "ts": time.time(),
              "arranque": time.time()})
    _guardar(d)
    # Se arma la primera tanda YA, en segundo plano (20-30 s): cuando la pide,
    # esta lista.
    _refill_async(vibe, 10)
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
        'artista pero no el tema; si la vibra es un genero, mezcla epocas. '
        'IMPORTANTE: elegí temas que EXISTAN como cancion oficial en YouTube '
        'Music (artista/sello), no videos subidos por usuarios: si no, no '
        'suenan en Levyra.'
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
    # RESCATE 1: OLLAMA LOCAL DIRECTO. La cascada puede devolver el texto del
    # agente (basura) sin fallar, y entonces no hay temas ("no agrega").
    if not out:
        try:
            r1 = egm._llm_ollama(sis, pedido, 300) or ""
            _m1 = re.search(r"\{.*\}", r1, re.S)
            if _m1:
                try:
                    _d1 = json.loads(_m1.group(0))
                    for it in (_d1.get("temas") or []):
                        q = str((it or {}).get("q") or "").strip()
                        if not q or not _es_tema(q):
                            continue
                        try:
                            dur = int(float(it.get("dur") or DUR_DEF))
                        except (TypeError, ValueError):
                            dur = DUR_DEF
                        out.append((q, max(90, min(420, dur))))
                except ValueError:
                    pass
            if not out:
                for ln in r1.splitlines():
                    q = ln.strip().strip("-*0123456789. ").strip('"').strip("'")
                    if _es_tema(q):
                        out.append((q, DUR_DEF))
        except Exception:  # noqa: BLE001
            pass
    # RESCATE 2: si no vino JSON, se piden de a uno en texto plano.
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
            item = {"q": str(x["q"]), "dur": int(x.get("dur") or DUR_DEF)}
            # EL VIDEO ID NO SE PIERDE: `_cola_actual` lo tiraba y por eso el
            # link salia sin temas ("resolviendo ids (0 de 5)" eterno).
            if x.get("id"):
                item["id"] = str(x["id"])
            if x.get("dur_real"):
                item["dur_real"] = int(x["dur_real"])
            if x.get("fallos"):
                item["fallos"] = int(x["fallos"])
            out.append(item)
        elif isinstance(x, str) and x.strip():
            out.append({"q": x.strip(), "dur": DUR_DEF})
    return out


def _guardar_cola(vibe, cola, hist, modo="cola", enviada=None, nuevo_pedido=False):
    with _CANDADO:
        # OJO CON EL ts: la pagina manda la lista cuando cambia. Antes se cambiaba
        # en CADA guardado (cada refill) y por eso mandaba listas en loop (Leandro
        # veia la playlist recrearse cada 2 segundos). Ahora solo cambia cuando hay
        # un pedido nuevo de verdad.
        _prev = _leer()
        _ts = time.time() if nuevo_pedido or not _prev.get("ts") else _prev["ts"]
        # Se parte de lo que ya habia: `en_curso` y `pedido` los maneja el
        # encolado (pendiente/avanzar) y no se pueden perder en cada refill.
        d = dict(_prev)
        d.update({"vibe": vibe, "cola": cola, "historial": hist, "modo": modo,
                  "ts": _ts})
        if enviada is not None:
            d["enviada"] = enviada
        else:
            # conservar la que ya estaba
            try:
                d["enviada"] = _leer().get("enviada") or []
            except Exception:  # noqa: BLE001
                d["enviada"] = []
        _guardar(d)


_CATALOGO = {}


def _catalogo(vibe):
    """Temas FIJOS por vibra (catalogo.json). Respaldo cuando la IA no repone.

    POR QUE: los proveedores de IA estan caidos o limitados (410/404/429) y la
    cola se quedaba en 3 temas: la radio llegaba al tema N y no seguia.
    """
    if not _CATALOGO:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "catalogo.json"), encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                _CATALOGO.update(d)
        except (OSError, ValueError):
            pass
    v = (vibe or "").strip().lower()
    if not v:
        return []
    for clave, lista in _CATALOGO.items():
        c = str(clave).lower()
        if c in v or v in c:
            return list(lista)
    return []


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
    if not total:
        # RECICLAR (17/12): con el historial lleno el modelo ya no propone nada
        # nuevo y la cola quedaba vacia -> radio muda. Antes que eso, se aceptan
        # temas que no sonaron en los ultimos 25.
        cands = _pedir_ia(vibe, [], hist[-25:])
        for q, dur in cands:
            if _ya_sono(q, hist[-25:]) or _ya_sono(q, [c["q"] for c in cola]):
                continue
            cola.append({"q": q, "dur": dur})
            total += 1
            if len(cola) >= objetivo:
                break
        if total:
            print("  [cola-levyra] cola: reciclo %d (historial lleno)" % total,
                  flush=True)
    if total:
        # FUSIONAR, NO PISAR: la IA tarda 20-30 s y en el medio se pueden haber
        # entregado temas. Si se guarda la `cola` que armamos al principio,
        # VUELVEN los ya entregados (se escuchaba el mismo tema dos veces y
        # parecia que "se cuelga cargando").
        with _CANDADO:
            d2 = _leer()
            actual = _cola_actual(d2)
            ya = {_norm_tema(x.get("q") or "") for x in actual}
            ya |= {_norm_tema(x.get("q") or "")
                   for x in (d2.get("enviada") or []) if isinstance(x, dict)}
            ya |= {_norm_tema(x.get("q") or "")
                   for x in (d2.get("buffer") or []) if isinstance(x, dict)}
            ya |= {_norm_tema(x) for x in _hist_limpio(d2)}
            nuevos = 0
            for c in cola:
                n = _norm_tema(c.get("q") or "")
                if not n or n in ya:
                    continue
                actual.append(c)
                ya.add(n)
                nuevos += 1
            if not nuevos:
                # LA IA SOLO DEVUELVE CLASICOS QUE YA SONARON (pasa con el
                # modelo chico local y el historial en 80): se recicla del
                # historial para que la radio NO se quede sin temas.
                for q in (_catalogo(d2.get("vibe") or vibe)
                          + _hist_limpio(d2)):
                    n = _norm_tema(q)
                    if not n or n in ya:
                        continue
                    actual.append({"q": q, "dur": DUR_DEF})
                    ya.add(n)
                    nuevos += 1
                    if nuevos >= max(3, objetivo):
                        break
                if nuevos:
                    print("  [cola-levyra] solo repetidos: reciclo %d del "
                          "historial (quedan %d)" % (nuevos, len(actual)),
                          flush=True)
            _guardar_cola(d2.get("vibe") or vibe, actual, _hist_limpio(d2))
        print("  [cola-levyra] cola: +%d (quedan %d)"
              % (nuevos, len(actual)), flush=True)
        # VIDEO IDS por adelantado: resolver 10 temas tarda ~25 s y no se puede
        # hacer cuando Leandro pide la lista ("demora en responder").
        import threading as _th
        _th.Thread(target=_resolver_ids, args=(list(actual),),
                   daemon=True).start()
    else:
        # IA CAIDA: los proveedores devuelven 410/404/429/timeout y la cola se
        # queda VACIA -> "no se agregan temas". Se recicla del historial (los
        # ids ya estan cacheados, se resuelven al toque).
        d2 = _leer()
        cola2 = _cola_actual(d2)
        ya = {_norm_tema(x.get("q") or "") for x in cola2}
        ya |= {_norm_tema(x.get("q") or "")
               for x in (d2.get("enviada") or []) if isinstance(x, dict)}
        ya |= {_norm_tema(x.get("q") or "")
               for x in (d2.get("buffer") or []) if isinstance(x, dict)}
        reciclados = 0
        for q in (_catalogo(d2.get("vibe") or vibe) + _hist_limpio(d2)):
            n = _norm_tema(q)
            if not n or n in ya:
                continue
            cola2.append({"q": q, "dur": DUR_DEF})
            ya.add(n)
            reciclados += 1
            if reciclados >= max(3, objetivo):
                break
        if reciclados:
            _guardar_cola(d2.get("vibe") or vibe, cola2, _hist_limpio(d2))
            print("  [cola-levyra] IA caida: reciclo %d del historial (quedan %d)"
                  % (reciclados, len(cola2)), flush=True)
            total = reciclados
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
    # EL ID TAMBIEN: la app lo necesita para bajar el tema por intent.
    return {"ok": True, "q": item["q"], "dur": item["dur"], "vibe": vibe,
            "id": item.get("id") or _yt_id(item["q"])}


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
    # 31/12: `armar` es REPOSICION/generar la cola -> NO setea "arranque".
    # Setearlo hacia que la app re-iniciara la lista y SALTARA de tema. El
    # arranque lo pone SOLO el pedido explicito (fijar_vibe). Se mantiene `ts`
    # para refrescar la lista sin reiniciar la reproduccion.
    _guardar({"vibe": vibe, "cola": cola, "modo": "nueva",
              "ts": time.time()})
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
    """La tanda como M3U (`texto`) + duracion total en segundos.

    OJO: `texto` va en M3U con la URL de YouTube de cada tema. Antes iba en
    lineas peladas ("Artista - Tema") y la APK las metia en un M3U sin ids: en
    Levyra quedaban SIN sonar ("este archivo no esta disponible").
    """
    par, _err = _tanda(n)
    if par is None:
        # SIN TEMAS NUEVOS: se repite la tanda que esta sonando. La APK, si
        # recibe vacio, corta la radio ("sin tanda nueva: corto la lista").
        _d = _leer()
        _env = [x for x in (_d.get("enviada") or [])
                if isinstance(x, dict) and x.get("q") and x.get("id")]
        if not _env:
            return {"texto": "", "total_seg": 0, "temas": []}
        par = ((_d.get("vibe") or ""), _env)
        print("  [cola-levyra] lote_json: sin nuevos, repito la tanda (%d)"
              % len(_env), flush=True)
    _vibe, tanda = par
    lineas = []
    total = 0
    for t in tanda:
        seg = _dur_de(t)
        total += seg
        lineas.append("#EXTINF:%d,%s" % (seg, t["q"]))
        lineas.append("https://www.youtube.com/watch?v=" + str(t["id"]))
    # SIN bump: si cambia el ts, la pagina manda la lista y la app la reproduce
    # en el acto (dos caminos peleando). El que avisa ahora es Levyra.
    print("  [cola-levyra] lote_json de %d (%ds)" % (len(tanda), total),
          flush=True)
    # LINK DE LEVYRA (`levyra://playlist?...`): con ESTE formato Levyra importa
    # la lista SOLA (no abre el importador a pedir "aceptar"). El M3U de texto
    # queda como respaldo.
    _lk = ""
    try:
        _lk = _link_levyra("Vera " + _vibe, tanda)
    except Exception:  # noqa: BLE001
        _lk = ""
    return {"texto": "\n".join(lineas), "total_seg": total,
            "temas": [t["q"] for t in tanda], "link": _lk}


# ── EL FORMATO DE LEVYRA (levyra://playlist?d=...) ──────────────────────────
# Su codigo (`LevyraPlaylistShareCodec`) arma:
#   body = titulo + "\n" + id + US + titulo + US + artista + US + seg
#   doc  = "LVP1\n" + crc32(body) en hex + "\n" + body
#   link = "levyra://playlist?v=1&d=" + base64url(deflate(doc)) sin "="
# El `id` es el VIDEO ID de YouTube (11 chars). Las listas M3U de TEXTO se
# importan pero quedan SIN temas reproducibles (Leandro: *"importa sin sonar"*).
_YT_CACHE = {}
_YT_ARCH = os.environ.get("YT_IDS", "/workspace/subwave/yt_ids.json")


def _yt_cargar():
    try:
        with open(_YT_ARCH, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            _YT_CACHE.update(d)
    except (OSError, ValueError):
        pass


def _yt_guardar():
    try:
        os.makedirs(os.path.dirname(_YT_ARCH), exist_ok=True)
        with open(_YT_ARCH, "w", encoding="utf-8") as f:
            json.dump(_YT_CACHE, f, ensure_ascii=False)
    except OSError:
        pass


def _resolver_ids(items, tope_seg=None):
    """Completa `id` y `dur` real de cada tema de la cola.

    `tope_seg` corta la resolucion cuando se llama desde un pedido HTTP (no se
    puede colgar 90 s esperando a yt-dlp).
    """
    t0 = time.time()
    for it in items:
        if tope_seg is not None and (time.time() - t0) > tope_seg:
            print("  [cola-levyra] ids: corte por tiempo (%ds)" % tope_seg,
                  flush=True)
            break
        try:
            if not it.get("id") or not it.get("dur_real"):
                vid, dur = _yt_datos(it.get("q"))
                d = _leer()
                cola = _cola_actual(d)
                cambio = False
                if not vid:
                    # SIN ID NO HAY NADA QUE HACER: Levyra no lo puede abrir.
                    # Se le dan 2 chances (puede ser un fallo de red) y se saca.
                    for c in cola:
                        if c.get("q") == it.get("q"):
                            c["fallos"] = int(c.get("fallos") or 0) + 1
                            if c["fallos"] >= 2:
                                cola.remove(c)
                            cambio = True
                else:
                    for c in cola:
                        if c.get("q") == it.get("q") and not c.get("id"):
                            c["id"] = vid
                            cambio = True
                        if c.get("q") == it.get("q") and dur and not c.get("dur_real"):
                            c["dur_real"] = int(dur)
                            c["dur"] = int(dur)
                            cambio = True
                if cambio:
                    _guardar_cola(d.get("vibe") or "", cola, _hist_limpio(d))
        except Exception:  # noqa: BLE001
            pass


def _yt_id(q):
    """VIDEO ID de YouTube para 'Artista - Tema' (cacheado)."""
    return _yt_datos(q)[0]


def _yt_datos(q):
    """(video id, duracion real en seg) de YouTube para 'Artista - Tema'.

    POR QUE: la duracion que devuelve la IA es inventada, y Levyra mostraba
    0:00 en la lista importada. yt_dlp ya se usaba para el id: se pide la
    duracion en la misma corrida (`--print "%(id)s %(duration)s"`).
    """
    q = (q or "").strip()
    if not q:
        return "", 0
    cache = _YT_CACHE.get(q)
    if isinstance(cache, dict):
        return str(cache.get("id") or ""), int(cache.get("dur") or 0)
    # Formato viejo (solo el id, sin duracion): se vuelve a consultar para
    # completar la duracion y se guarda ya con los dos datos.
    previo = cache if isinstance(cache, str) else ""
    try:
        import subprocess
        import sys as _s
        r = subprocess.run(
            [_s.executable, "-m", "yt_dlp", "--no-warnings", "--skip-download",
             "--flat-playlist", "--print", "%(id)s\t%(duration)s\t%(channel)s",
             "ytsearch6:" + q],
            capture_output=True, text=True, timeout=90)
        filas = []
        for ln in (r.stdout or "").splitlines():
            p = ln.split("\t")
            if len(p) < 2 or not p[0].strip():
                continue
            try:
                d = int(float(p[1]))
            except ValueError:
                d = 0
            filas.append((p[0].strip(), d, p[2] if len(p) > 2 else ""))
        # CANAL OFICIAL PRIMERO: si el tema esta en el canal del artista, VEVO o
        # un sello, es la version que Levyra puede abrir (las subidas de usuarios
        # quedan "no disponible"). Si no hay, se usa la primera que entre en
        # duracion.
        vid, dur = "", 0
        for f_id, f_dur, f_canal in filas:
            if _canal_oficial(q, f_canal) and 45 <= f_dur <= 1200:
                vid, dur = f_id, f_dur
                break
        if not vid:
            for f_id, f_dur, f_canal in filas:
                if 45 <= f_dur <= 1200:
                    vid, dur = f_id, f_dur
                    break
        if not vid and filas:
            vid = filas[0][0]  # al menos el id; la duracion se ignora
        import re as _re
        if _re.match(r"^[A-Za-z0-9_-]{6,24}$", vid):
            _YT_CACHE[q] = {"id": vid, "dur": dur}
            _yt_guardar()
            return vid, dur
        print("  [yt] sin id para %r" % (q[:40],), flush=True)
    except Exception as exc:  # noqa: BLE001
        print("  [yt] fallo %r: %r" % (q[:30], exc), flush=True)
    return previo, 0


_AUDIO_CACHE = {}


def _url_audio(vid):
    """URL directa del audio (m4a) de un video, cacheada ~1 h.

    POR QUE: el extractor de Levyra en el celu no devuelve streams. Vera baja el
    audio y lo sirve por /audio/<id>; Levyra lo reproduce como archivo y listo.
    """
    import subprocess
    import sys as _s
    import time as _t
    vid = (vid or "").strip()
    if not vid:
        return ""
    c = _AUDIO_CACHE.get(vid)
    if c and c[1] > _t.time():
        return c[0]
    try:
        r = subprocess.run(
            [_s.executable, "-m", "yt_dlp", "--no-warnings", "--force-ipv4",
             "-f", "bestaudio[ext=m4a]/bestaudio", "-g",
             "https://www.youtube.com/watch?v=" + vid],
            capture_output=True, text=True, timeout=60)
        url = (r.stdout or "").strip().splitlines()[0].strip() if r.stdout else ""
        if url.startswith("http"):
            _AUDIO_CACHE[vid] = (url, _t.time() + 3000)
            return url
        print("  [audio] sin url para %s: %s" % (vid, (r.stderr or "")[:120]), flush=True)
    except Exception as exc:  # noqa: BLE001
        print("  [audio] fallo %s: %r" % (vid, exc), flush=True)
    return ""


def _vid_ok(vid):
    import re
    return bool(re.match(r"^[A-Za-z0-9_-]{6,24}$", vid or ""))


def _bajar_audio(vid, destino):
    """Baja el audio de un video a `destino` (m4a). Devuelve True si pudo."""
    import os
    import subprocess
    import sys as _s
    try:
        tmp = destino + ".part"
        r = subprocess.run(
            [_s.executable, "-m", "yt_dlp", "--no-warnings", "--force-ipv4",
             "-f", "bestaudio[ext=m4a]/bestaudio", "-o", tmp,
             "https://www.youtube.com/watch?v=" + vid],
            capture_output=True, text=True, timeout=240)
        if os.path.exists(tmp) and os.path.getsize(tmp) > 20000:
            os.replace(tmp, destino)
            print("  [audio] baje %s (%d bytes)" % (vid, os.path.getsize(destino)),
                  flush=True)
            return True
        print("  [audio] no pude bajar %s: %s" % (vid, (r.stderr or "")[-160:]),
              flush=True)
    except Exception as exc:  # noqa: BLE001
        print("  [audio] fallo %s: %r" % (vid, exc), flush=True)
    return False


def _canal_oficial(q, canal):
    """True si el canal es del artista, VEVO o un sello (no un upload suelto)."""
    import re
    import unicodedata

    def _n(x):
        x = "".join(c for c in unicodedata.normalize("NFD", (x or "").lower())
                    if unicodedata.category(c) != "Mn")
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", x).split())

    art = _n((q or "").split(" - ")[0])
    c = _n(canal)
    if len(art) > 3 and art in c:
        return True
    if "vevo" in c or c.endswith("topic"):
        return True
    return any(s in c for s in ("records", "rhino", "stax", "chess", "universal",
                                "sony", "atlantic", "concord", "craft", "official"))


def _link_levyra(titulo, temas):
    """Link `levyra://playlist?...` con los temas (id, titulo, artista, seg).

    El 4to campo (duracion en segundos) es EXTRA sobre el formato de Levyra:
    la version original lo ignora (decodifica los 3 primeros y listo) y la
    APK parcheada lo usa para que la lista no muestre 0:00.
    """
    import base64
    import zlib
    filas = []
    for t in temas:
        vid = t.get("id") or ""
        if not vid:
            continue
        q = t.get("q") or ""
        if " - " in q:
            art, tit = q.split(" - ", 1)
        else:
            art, tit = "", q
        tit = (tit or "").strip()[:90]
        art = (art or "").strip()[:90]
        try:
            seg = int(t.get("dur_real") or t.get("dur") or 0)
        except (TypeError, ValueError):
            seg = 0
        filas.append("%s\x1f%s\x1f%s\x1f%d" % (vid, tit, art, max(0, seg)))
    if not filas:
        return ""
    body = (titulo or "Vera")[:120] + "\n" + "\n".join(filas)
    doc = "LVP1\n%x\n%s" % (zlib.crc32(body.encode("utf-8")) & 0xFFFFFFFF, body)
    enc = base64.urlsafe_b64encode(
        zlib.compress(doc.encode("utf-8"), 9)).decode("ascii").rstrip("=")
    return "levyra://playlist?v=1&d=" + enc


def _programar_tope(tanda, gen=None):
    """AGREGA SOLA la tanda siguiente cuando ARRANCA el ultimo tema.

    Leandro: *"que agregue automaticamente a la playlist cuando cierra el tema
    N"*. La app no puede leer la sesion de Levyra, asi que el server lo calcula
    por duracion: espera (total - ultimo) y ahi avisa cambiando `ts`. La pagina
    lo ve cada 5 s y le manda la tanda nueva a Levyra MIENTRAS todavia suena el
    ultimo tema, asi no hay bache ni hay que pedir nada.

    `gen` es el id de la tanda: si en el medio se sirvio otra, este aviso queda
    viejo y no se manda (evita tandas duplicadas).
    """
    try:
        import threading as _th
        total = sum(_dur_de(t) for t in tanda)
        ultimo = _dur_de(tanda[-1]) if tanda else 0
        espera = max(10, total - ultimo)

        def _job():
            time.sleep(espera)
            d = _leer()
            if gen is not None and d.get("tanda_id") != gen:
                print("  [cola-levyra] tope: la tanda cambio, no aviso",
                      flush=True)
                return
            _bump_ts()
            print("  [cola-levyra] tope: aviso para la tanda siguiente",
                  flush=True)

        _th.Thread(target=_job, daemon=True).start()
        print("  [cola-levyra] tope programado en %ds" % espera, flush=True)
    except Exception:  # noqa: BLE001
        pass


def _pedir_tanda_ya(d, motivo=""):
    """Pide la tanda siguiente YA (throttle 30 s). Devuelve True si aviso."""
    if time.time() - float(d.get("tope_ts") or 0) < 30:
        return False
    d["tope_ts"] = time.time()
    _guardar(d)
    # SIN _bump_ts(): si se avisa aca, la app reproduce la lista EN EL
    # ACTO y se encima con el tema de cierre. Solo se PREPARA; entrega
    # entregar_siguiente() cuando la lista termino.
    print("  [cola-levyra] %s: pido la tanda siguiente"
          % (motivo or "hace falta"), flush=True)
    return True


def _marcar_pedido():
    """Deja marcado que Levyra tiene que pedir la tanda (para /pendiente)."""
    try:
        d = _leer()
        d["pedido"] = time.time()
        _guardar(d)
    except Exception:  # noqa: BLE001
        pass


def _tomar_pendiente():
    """True si hay un pedido sin atender (y lo marca como atendido)."""
    try:
        d = _leer()
        if float(d.get("pedido") or 0) > float(d.get("atendido") or 0):
            d["atendido"] = d.get("pedido")
            _guardar(d)
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _bump_ts():
    """Marca 'lista nueva' para que la pagina la mande a Levyra.

    Se usa cuando la radio llega al TOPE de la lista y pide otra tanda: recien
    ahi la playlist de Levyra crece (Leandro: *"si son 5 temas suena tema 5 y
    ahi recien agrega"*).
    """
    try:
        d = _leer()
        d["ts"] = time.time()
        _guardar(d)
    except Exception:  # noqa: BLE001
        pass


def _tanda(n=10, esperar=True):
    """Saca n temas CON video id de la cola y los marca como enviados.

    Devuelve (vibe, tanda) o None si todavia no hay suficientes temas con id.
    """
    d = _leer()
    vibe = (d.get("vibe") or "").strip()
    # NUNCA se arma la cola aca (la IA tarda 20-30 s). La mantiene el
    # `_refill_async` de fondo.
    cola = _cola_actual(d)
    # SI EL TOPE YA LA PREPARO, se usa esa tal cual (entrega instantanea).
    _prep = d.get("siguiente") or []
    if _prep and time.time() - float(d.get("siguiente_ts") or 0) < 300:
        _qs = {x.get("q") for x in _prep}
        cola = _prep + [x for x in cola if x.get("q") not in _qs]
        d["siguiente"] = []
        _guardar(d)
    # IDS A MANO ANTES DE SERVIR: la lista solo puede llevar temas con video id
    # (Levyra abre el video puntual). Si la cola se acaba de reponer, los ids
    # todavia no estan resueltos y la lista salia con UN SOLO tema: se resolvian
    # en 2do plano y el pedido por voz llegaba antes. Tardan ~1 s por tema.
    if esperar:
        con_id = [x for x in cola if x.get("id")]
        if len(con_id) < min(n, 5):
            faltan = [x for x in cola if not x.get("id")]
            if faltan:
                _resolver_ids(faltan[:max(0, n - len(con_id))], tope_seg=8)
                d = _leer()
                cola = _cola_actual(d)
    # SOLO los temas que YA tienen video id: sin id, Levyra importa la lista
    # VACIA (era el "error" que veia Leandro).
    tanda = [x for x in cola if x.get("id")][:n]
    # LISTA CORTA: si quedan temas esperando id, se contesta "armando" y el
    # cliente reintenta. Antes mandaba una lista de 1 tema y Levyra tocaba uno
    # solo (Leandro: *"falla encolar"*).
    if not tanda:
        # Se arma/complete en 2do plano y se le dice a la pagina que espere
        # (reintenta cada 3 s). OJO: si la cola esta VACIA tambien hay que
        # llamar al `_refill` (antes se quedaba en "0 de 0" para siempre).
        # Los ids se resuelven SIEMPRE: antes, con la cola corta, solo se pedia
        # refill y los temas que ya estaban quedaban sin id para siempre.
        import threading as _th
        if len(cola) < 3:
            _refill_async(vibe, 10)
        if cola:
            _th.Thread(target=_resolver_ids, args=(list(cola),),
                       daemon=True).start()
        return None, {"ok": False, "error": "armando (%d ids de %d temas)"
                      % (len(tanda), len(cola))}
    hist = _hist_limpio(d)
    hist = (hist + [t["q"] for t in tanda])[-80:]
    usados = {t["q"] for t in tanda}
    resto = [x for x in cola if x.get("q") not in usados]
    _guardar_cola(vibe, resto, hist, enviada=tanda)
    # LA TANDA ARRANCA POR EL PRIMERO: queda en vuelo para que /pendiente no
    # entregue otro tema encima mientras suena. Y `tope` se rearma.
    _dd = _leer()
    _ahora = time.time()
    _dur0 = _dur_de(tanda[0]) or DUR_DEF
    _dd["en_curso"] = {"q": tanda[0]["q"], "id": tanda[0].get("id") or "",
                       "dur": _dur0, "desde": _ahora, "hasta": _ahora + _dur0}
    _dd["enviada_idx"] = 0
    _dd["tope_ts"] = 0
    _dd["entrega_ts"] = _ahora
    _dd["tanda_id"] = _ahora
    _dd["lista_ts"] = _ahora
    _dd["tanda_viva"] = True
    _guardar(_dd)
    # AGREGAR SOLA LA SIGUIENTE cuando arranque el ultimo tema.
    _programar_tope(tanda, _ahora)
    _refill_async(vibe, n)
    # SIN tope por duracion (23/12): ese timer cambia el ts y la pagina manda
    # la lista, y la app la reproduce EN EL ACTO (se encimaba). El aviso sale de
    # PRECARGA (27/12): al servir una tanda se deja lista la siguiente en
    # `siguiente`. NO se toca `guardar_tanda`: si se escribiera aca, la pagina
    # guardaria la tanda de mas adelante y se saltearia una (se perdia el
    # "inicio de lista"). El guardado lo hace entregar_siguiente().
    try:
        _nsig = preparar_siguiente(n)
        if _nsig:
            _arr = (_leer().get("siguiente") or [{}])[0].get("q", "")
            print("  [cola-levyra] precargo la siguiente: %d temas | arranca %r"
                  % (_nsig, _arr[:40]), flush=True)
    except Exception as _eag:  # noqa: BLE001
        print("  [cola-levyra] no pude precargar: %r" % (_eag,), flush=True)
    return (vibe, tanda), None


def _dur_de(t):
    try:
        return max(0, int(t.get("dur_real") or t.get("dur") or 0))
    except (TypeError, ValueError):
        return 0


# ULTIMA TANDA SERVIDA (25/12): la pagina pide el M3U (para GUARDAR la lista en
# Levyra) y ~45 s despues el link `levyra://` (para QUE SUENE). Si cada pedido
# sacara temas nuevos, la playlist guardada no seria la que suena.
_ULTIMO = {"ts": 0.0, "vibe": "", "tanda": []}


def _tanda_servida(n, max_edad=300):
    """La tanda que se acaba de servir (M3U/link), si es reciente."""
    try:
        if _ULTIMO["tanda"] and time.time() - float(_ULTIMO["ts"] or 0) < max_edad:
            return _ULTIMO["vibe"], list(_ULTIMO["tanda"])[:n]
    except Exception:  # noqa: BLE001
        pass
    return None


def _recordar_tanda(vibe, tanda):
    _ULTIMO["ts"] = time.time()
    _ULTIMO["vibe"] = vibe
    _ULTIMO["tanda"] = list(tanda)


def m3u_de_la_cola(n=10, guardar=False):
    """La tanda como M3U (con `#EXTINF:<seg>,` REAL y la URL de YouTube).

    POR QUE M3U Y NO EL LINK `levyra://`: Levyra arma los temas de la lista
    compartida con `durationMs = 0` FIJO (`UniversalPlaylistImporter`), asi que
    la lista se veia "con caratula pero duracion cero" (Leandro, 17/12). Por el
    camino del archivo M3U (ACTION_VIEW + content://, lo hace la APK de Vera)
    Levyra SI lee el `#EXTINF` y muestra la duracion.
    """
    par = None
    if guardar:
        # EL M3U QUE GUARDA: la misma tanda que se mando por el link.
        _d = _leer()
        _gt = _d.get("guardar_tanda")
        if isinstance(_gt, list) and _gt and \
                (time.time() - float(_d.get("guardar_ts") or 0)) < 900:
            par = ((_d.get("vibe") or ""), list(_gt)[:n])
            _d.pop("guardar_tanda", None)
            print("  [cola-levyra] M3U de guardar servido: %d temas"
                  % len(_gt), flush=True)
            _guardar(_d)
    if par is None:
        par = _tanda_servida(n)
    if par is None:
        par, err = _tanda(n)
        if par is None:
            return err
        _recordar_tanda(par[0], par[1])
    vibe, tanda = par
    lineas = []
    for t in tanda:
        lineas.append("#EXTINF:%d,%s" % (_dur_de(t), t["q"]))
        lineas.append("https://www.youtube.com/watch?v=" + str(t["id"]))
    texto = "\n".join(lineas)
    texto = "#EXTM3U" + chr(10) + texto   # encabezado SIEMPRE
    print("  [cola-levyra] M3U: %d temas (%ds)"
          % (len(tanda), sum(_dur_de(t) for t in tanda)), flush=True)
    return {"ok": bool(texto), "link": texto,
            "temas": [t["q"] for t in tanda]}


def m3u_de_playlist_yt(url):
    """Arma un M3U (formato de coleccion) desde una lista de YouTube.

    POR QUE: Levyra reproduce bien las colecciones con URL directa, y ademas
    asi se puede traer una lista entera de YouTube sin pasar por el importador
    de playlists (que en el celu de Leandro no empareja nada).
    """
    import subprocess
    import sys as _s
    try:
        r = subprocess.run(
            [_s.executable, "-m", "yt_dlp", "--no-warnings", "--flat-playlist",
             "--print", "%(id)s\t%(duration)s\t%(title)s", url],
            capture_output=True, text=True, timeout=180)
        filas = []
        for ln in (r.stdout or "").splitlines():
            p = ln.split("\t")
            if len(p) < 3 or not p[0].strip():
                continue
            try:
                d = int(float(p[1]))
            except ValueError:
                d = 0
            filas.append((p[0].strip(), d, p[2]))
        if not filas:
            return {"ok": False, "error": (r.stderr or "lista vacia")[-160:]}
        lineas = ["#EXTM3U", "#PLAYLIST:YouTube"]
        for vid, dur, tit in filas[:60]:
            lineas.append("#EXTINF:%d,%s" % (dur, tit.strip()[:90]))
            lineas.append("https://www.youtube.com/watch?v=" + vid)
        return {"ok": True, "link": "\n".join(lineas) + "\n", "temas": len(filas)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": repr(exc)}


def iptv_m3u(n=10):
    """M3U con el formato de iptv-org (tvg-id, tvg-name, tvg-logo, group-title).

    Leandro: *"m3u decia copia formato y arma link m3u"*. Mismo formato que las
    listas de IPTV, pero cada entrada apunta al video de YouTube del tema.
    """
    par, err = _tanda(n)
    if par is None:
        d = _leer()
        env = [x for x in (d.get("enviada") or [])
               if isinstance(x, dict) and x.get("q")]
        if not env:
            return err
        par = ((d.get("vibe") or ""), env)
    vibe, tanda = par
    grupo = "Vera " + (vibe or "")[:40]
    lineas = ['#EXTM3U x-tvg-url=""']
    for t in tanda:
        vid = t.get("id") or ""
        if not vid:
            continue
        q = str(t.get("q") or "")
        dur = _dur_de(t)
        lineas.append(
            '#EXTINF:%d tvg-id="%s" tvg-name="%s" '
            'tvg-logo="https://i.ytimg.com/vi/%s/hqdefault.jpg" '
            'group-title="%s",%s' % (dur, vid, q, vid, grupo, q))
        lineas.append("https://www.youtube.com/watch?v=" + vid)
    return {"ok": True, "link": "\n".join(lineas) + "\n",
            "temas": [t["q"] for t in tanda]}


def coleccion_m3u(n=10, base="https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev"):
    """M3U con URLs DIRECTAS de audio (/audio/<id>), para Levyra "Colecciones".

    Levyra reproduce estas entradas como archivo: no pasa por su extractor de
    YouTube, que es el que se rompio en el celu de Leandro.
    """
    par, err = _tanda(n)
    if par is None:
        d = _leer()
        env = [x for x in (d.get("enviada") or [])
               if isinstance(x, dict) and x.get("q")]
        if not env:
            return err
        par = ((d.get("vibe") or ""), env)
    vibe, tanda = par
    lineas = ["#EXTM3U", "#PLAYLIST:Vera " + vibe[:40]]
    for t in tanda:
        if not t.get("id"):
            continue
        lineas.append("#EXTINF:%d,%s" % (_dur_de(t), t["q"]))
        lineas.append(base + "/audio/" + str(t["id"]))
    return {"ok": True, "link": "\n".join(lineas) + "\n",
            "temas": [t["q"] for t in tanda]}


def json_de_la_cola(n=10, con_dur=True):
    """La tanda como JSON para el importador de Levyra, **SIN video id**.

    POR QUE SIN ID (pedido de Leandro, 18/12): con id, Levyra abre ese video
    puntual y en el celu tira "fuente de audio no valida". Sin id, Levyra busca
    cada tema en SU catalogo y arma la lista con la cancion real (la misma que
    encuentra cuando le pedis un tema por voz), que es la que suena.
    """
    par, err = _tanda(n)
    if par is None:
        # SI NO HAY COLA, SE SIRVE LA ULTIMA TANDA: el link tiene que devolver
        # siempre la lista (Leandro lo abre desde el celu cuando quiere).
        d = _leer()
        env = [x for x in (d.get("enviada") or [])
               if isinstance(x, dict) and x.get("q")]
        if not env:
            return err
        par = ((d.get("vibe") or ""), env)
    vibe, tanda = par
    temas = []
    for t in tanda:
        q = str(t.get("q") or "")
        if " - " in q:
            art, tit = q.split(" - ", 1)
        else:
            art, tit = "", q
        item = {"title": tit.strip()[:120], "artist": art.strip()[:120]}
        # SIN DURACION (?sin_dur=1): si la duracion que mandamos no coincide con
        # la del catalogo, el emparejador de Levyra puede descartar el tema.
        if con_dur:
            item["duration"] = _dur_de(t)
        if t.get("id"):
            item["thumbnailUrl"] = ("https://i.ytimg.com/vi/%s/hqdefault.jpg"
                                    % t["id"])
        temas.append(item)
    doc = {"name": ("Vera " + vibe)[:120], "tracks": temas}
    print("  [cola-levyra] json: %d temas" % len(temas), flush=True)
    return {"ok": True, "link": json.dumps(doc, ensure_ascii=False),
            "temas": [t["q"] for t in tanda]}


def link_de_la_cola(n=10):
    """Link `levyra://playlist?...` (solo sirve con la APK parcheada)."""
    par = _tanda_servida(n)
    if par is None:
        par, err = _tanda(n)
        if par is None:
            return err
        _recordar_tanda(par[0], par[1])
    vibe, tanda = par
    link = _link_levyra("Vera " + vibe, tanda)
    # GUARDAR DESPUES (25/12): el link hace SONAR; el M3U (que es el que deja la
    # playlist guardada) se manda cuando la pagina vuelve a estar viva. Se
    # guarda la tanda para que ese M3U lleve LOS MISMOS temas.
    try:
        _d = _leer()
        _d["guardar_tanda"] = tanda
        _d["guardar_ts"] = time.time()
        _guardar(_d)
    except Exception:  # noqa: BLE001
        pass
    print("  [cola-levyra] link Levyra: %d temas (%d ids)"
          % (len(tanda), sum(1 for t in tanda if t.get("id"))), flush=True)
    return {"ok": bool(link), "link": link, "temas": [t["q"] for t in tanda]}


# ---------------------------------------------------------------- COLA UNICA
# EL ENCOLADO LO MANEJA SOLO EL SERVER, CON UN TEMA "EN VUELO" A LA VEZ.
#
# Es el patron de las colas de trabajo (SQS: visibility timeout + ack) y de los
# reproductores con cola en el servidor (MPD: `next` / `playlistinfo`):
#   - el server entrega UN tema y lo marca en vuelo hasta que se cumple su
#     duracion (`hasta`);
#   - mientras esta en vuelo contesta "sonando" y NO entrega otro;
#   - el cliente cierra el vuelo cuando termina (`/cola_siguiente`), cuando
#     avisa que no hay nada sonando (`/pendiente?suena=0`) o cuando arranca
#     otro tema (`/now_playing` -> confirmar()).
#
# POR QUE: antes se entregaba un tema en CADA pedido y la app los iba apilando
# en la playlist de Levyra ("agrego y suena" cada 2 s), uno encima del otro.
GRACIA = int(os.environ.get("COLA_GRACIA", "3"))
# CUANTOS TEMAS VAN POR DELANTE: mientras suena el tema N, la app ya tiene
# que tener estos agregados a la playlist de Levyra (los toca con autoplay).
BUFFER = int(os.environ.get("COLA_BUFFER", "20"))
# 20 y no 3: el sondeo de la app se corta cuando Levyra pasa adelante
# (la pagina se congela), asi que la unica ventana para llenar la
# playlist es mientras pregunta. Se manda todo lo que haya.
_CANDADO = threading.RLock()


def _en_vuelo(d=None):
    """El tema entregado que todavia no se cumple (None si no hay)."""
    d = d if d is not None else _leer()
    cur = d.get("en_curso")
    if not isinstance(cur, dict) or not cur.get("q"):
        return None
    if time.time() >= float(cur.get("hasta") or 0) + GRACIA:
        return None
    return cur


def _faltan(cur):
    try:
        return max(0, int(float(cur.get("hasta") or 0) - time.time()))
    except (TypeError, ValueError):
        return 0


def _sonando(cur):
    return {"ok": False, "hay": False, "sonando": True,
            "faltan": _faltan(cur), "q": str(cur.get("q") or "")}


def _entregar(d):
    """Saca UN tema de la cola y lo deja en vuelo. Candado ya tomado."""
    vibe = (d.get("vibe") or "").strip()
    cola = _cola_actual(d)
    idx = next((i for i, x in enumerate(cola) if x.get("id")), None)
    if idx is None:
        if cola:
            threading.Thread(target=_resolver_ids, args=(list(cola),),
                             daemon=True).start()
        elif vibe:
            _refill_async(vibe, 5)
        return {"ok": False, "hay": False, "sonando": False,
                "error": "armando (%d ids de %d temas)" % (0, len(cola))}
    item = cola.pop(idx)
    dur = _dur_de(item) or DUR_DEF
    ahora = time.time()
    d["cola"] = cola
    d["historial"] = (_hist_limpio(d) + [item["q"]])[-80:]
    # BUFFER: los temas de la misma ventana se ACUMULAN (la app los agrega a la
    # playlist de Levyra y suenan en orden con autoplay). Antes se pisaba
    # `enviada` con uno solo y por eso "solo mandaba uno".
    env = [x for x in (d.get("enviada") or []) if isinstance(x, dict)]
    d["enviada"] = (env + [item])[-12:]
    d["enviada_idx"] = len(d["enviada"]) - 1
    # BUFFER = temas entregados que todavia NO sonaron. Se descuenta con lo que
    # el cliente dice que suena, no con reloj: si adelanta a mano, se descuenta
    # igual y se manda el siguiente.
    buf = [x for x in (d.get("buffer") or []) if isinstance(x, dict)]
    buf.append({"q": item["q"], "id": item.get("id") or "", "dur": dur,
                "ts": ahora})
    d["buffer"] = buf[-12:]
    d["en_curso"] = {"q": item["q"], "id": item.get("id") or "",
                     "dur": dur, "desde": ahora, "hasta": ahora + dur}
    d["entrega_ts"] = ahora
    d["tanda_viva"] = False
    _guardar(d)
    print("  [cola-levyra] entrego: %r (%ds) | buffer %d | quedan %d"
          % (item["q"], dur, len(d.get("buffer") or []), len(cola)),
          flush=True)
    if len(cola) < 3 and vibe:
        _refill_async(vibe, 5)
    return {"ok": True, "hay": True, "q": item["q"], "dur": dur,
            "id": item.get("id") or "", "vibe": vibe}


def _idx_por_tiempo(d):
    """Que tema de la tanda deberia estar sonando, por reloj (sin /now_playing)."""
    env = d.get("enviada") or []
    cur = d.get("en_curso") or {}
    desde = float(cur.get("desde") or 0)
    if len(env) < 2 or not desde:
        return None
    acum = 0.0
    for i, x in enumerate(env):
        acum += _dur_de(x) or DUR_DEF
        if time.time() < desde + acum:
            return i
    return len(env) - 1


SILENCIO_SEG = int(os.environ.get("COLA_SILENCIO_SEG", "8"))


def reportar_sonando(suena, pos=None, dur=None):
    """El cliente avisa si hay musica sonando AHORA (isMusicActive/media session).

    EL SERVER SE GUIA POR ESTO, NO POR RELOJ: si el cliente dice que no suena
    nada, se entrega el tema siguiente en el acto. Cubre adelantar a mano,
    mover la barra hasta el final y el fin del tema. Si dice que suena, no se
    toca nada (el vuelo por duracion sigue mandando).
    """
    with _CANDADO:
        d = _leer()
        v = bool(suena)
        prev = d.get("suena") if isinstance(d.get("suena"), dict) else {}
        desde = (float(prev.get("desde") or 0) if prev.get("v") == v
                 else time.time())
        d["suena"] = {"v": v, "ts": time.time(), "desde": desde or time.time()}
        cur = d.get("en_curso")
        if isinstance(cur, dict) and cur.get("q"):
            # CON POSICION: si movio la barra, el fin se recalcula.
            try:
                if pos is not None and dur is not None:
                    falta = max(0.0, float(dur) - float(pos))
                    cur["hasta"] = time.time() + falta
                    d["en_curso"] = cur
            except (TypeError, ValueError):
                pass
        _guardar(d)
        return d["suena"]


def _ventana_viva(d, ahora=None):
    """True si todavia estan sonando los temas de la ventana (buffer)."""
    ahora = ahora if ahora is not None else time.time()
    return float(d.get("ventana_hasta") or 0) + GRACIA > ahora


def _hace_falta_lista(d):
    """True si hay que mandarle una LISTA nueva a Levyra.

    Lo decide el server, no la pagina: la pagina queda dormida cuando Levyra
    esta adelante y al volver pisaba el aviso con el valor guardado, asi que la
    tanda siguiente no se pedia nunca. Ahora la pagina consulta y obedece.
    """
    if time.time() - float(d.get("lista_ts") or 0) < 60:
        return False                      # recien se mando una: no spamear
    if not any(x.get("id") for x in _cola_actual(d)):
        return False
    env = d.get("enviada") or []
    if d.get("tanda_viva") and len(env) >= 2:
        idx = _idx_tanda(d)
        return idx is None or idx >= len(env) - 2
    # SIN TANDA VIVA: se esta sirviendo de a uno (respaldo). Se pide una lista
    # para que Levyra baje la tanda entera y no tema por tema.
    return bool(d.get("buffer"))


def _suena_ahora(d):
    """True/False si el cliente aviso hace poco si hay musica; None si no hay dato."""
    s = d.get("suena") or {}
    if not isinstance(s, dict) or s.get("v") is None:
        return None
    if time.time() - float(s.get("ts") or 0) > 30:
        return None
    return bool(s.get("v"))


def _hay_silencio(d):
    """True si el cliente reporto que NO suena nada y eso ya lleva un rato.

    - el reporte tiene que ser FRESCO (si el cliente dejo de avisar, manda el
      vuelo por duracion y no el ultimo "no suena" que quedo guardado);
    - el silencio tiene que haber EMPEZADO despues de la ultima entrega: un solo
      tema por episodio (si el cliente sigue diciendo "no suena" porque no pudo
      reproducir, no se drena la cola);
    - el margen evita reaccionar a la pausa entre dos temas o a un play/pause.
    """
    s = d.get("suena") or {}
    if not isinstance(s, dict) or s.get("v") is not False:
        return False
    ahora = time.time()
    if ahora - float(s.get("ts") or 0) > 30:
        return False
    desde = float(s.get("desde") or 0)
    if desde < float(d.get("entrega_ts") or 0):
        return False
    return (ahora - desde) >= SILENCIO_SEG


def _idx_tanda(d):
    """Que tema de la tanda deberia estar sonando: lo que avisa el cliente
    (`enviada_idx`) o, si no avisa, el reloj (`_idx_por_tiempo`).

    Se toma el MAYOR de los dos: si el cliente se queda callado, el reloj
    igual hace avanzar y la radio no se queda muda al final de la lista.
    """
    env = d.get("enviada") or []
    if len(env) < 2:
        return None
    vals = [x for x in (d.get("enviada_idx"), _idx_por_tiempo(d))
            if isinstance(x, int)]
    return max(vals) if vals else None


def _tanda_en_curso(d):
    """True si la tanda que se mando a Levyra todavia tiene temas por sonar."""
    env = d.get("enviada") or []
    if len(env) < 2:
        return False
    idx = _idx_tanda(d)
    if idx is None:
        return False
    return idx < len(env) - 2


def _buffer_limpio(d):
    """Buffer descontando lo que ya tendria que haber sonado (respaldo).

    Si el cliente avisa (`now_playing`) el buffer se descuenta por tema. Esto
    es SOLO por si no avisa nunca: un tema entregado hace mas de su duracion +
    180 s ya sono.
    """
    ahora = time.time()
    buf = [x for x in (d.get("buffer") or [])
           if isinstance(x, dict) and x.get("q")]
    while buf:
        x = buf[0]
        if ahora > float(x.get("ts") or 0) + (_dur_de(x) or DUR_DEF) + 180:
            buf.pop(0)
        else:
            break
    return buf


def parar_cola(motivo=""):
    """STOP EN LA COLA (01/01): deja de entregar temas.

    POR QUE: el sondeo del cliente (/pendiente) SIEMPRE entregaba el tema
    siguiente, asi que al decir "silencio" Levyra seguia recibiendo temas
    nuevos y parecia que el stop no funcionaba. La cola queda parada hasta
    que se pida musica de nuevo.
    """
    try:
        with _CANDADO:
            d = _leer()
            d["parada"] = True
            d["parada_ts"] = time.time()
            _guardar(d)
        print("  [cola-levyra] PARADA (%s)" % (motivo or "stop"), flush=True)
        return True
    except Exception as _ep:  # noqa: BLE001
        print("  [cola-levyra] no pude parar: %r" % (_ep,), flush=True)
        return False


def seguir_cola():
    """Reanuda la cola despues de parar_cola() (lo pide musica de nuevo)."""
    try:
        with _CANDADO:
            d = _leer()
            if d.pop("parada", None) or d.pop("parada_ts", None):
                _guardar(d)
                print("  [cola-levyra] SIGO", flush=True)
        return True
    except Exception:  # noqa: BLE001
        return False


def pendiente():
    """SONDEO del cliente: mantiene BUFFER temas por delante en la playlist.

    El buffer se descuenta con lo que el cliente dice que suena, asi que si
    adelanta a mano tambien se manda el siguiente: no se espera a que se
    cumpla ninguna suma de duraciones.
    """
    with _CANDADO:
        d = _leer()
        # PARADA (01/01): despues de "silencio" no se entrega NADA hasta que
        # se pida musica de nuevo. Sin esto Levyra recibia el tema siguiente
        # y parecia que el stop no habia funcionado.
        if d.get("parada"):
            return {"ok": False, "hay": False, "sonando": False,
                    "parada": True, "q": ""}
        # SIEMPRE SE LE DA UN TEMA (24/12): Levyra pide cada 20 s y lo AGREGA a
        # su cola con addToQueue. Antes se le contestaba "sonando" mientras
        # habia una tanda activa y por eso NUNCA encolaba nada. El unico tope es
        # el BUFFER (no se entrega mas de N por delante).
        if _tanda_en_curso(d):
            _quizas_pedir_tanda(d, _idx_por_tiempo(d))
        buf = _buffer_limpio(d)
        d["buffer"] = buf          # el respaldo por tiempo ya desconto
        if len(buf) >= BUFFER:
            return {"ok": False, "hay": False, "sonando": True, "faltan": 0,
                    "q": str(buf[0].get("q") or "")}
        return _entregar(d)


def tanda(n=8):
    """TANDA CON CRITERIO IA: varios temas de una, elegidos AHORA.

    La usa la APK cuando EMPIEZA el tema de cierre de la lista: pide la tanda
    completa y la suma a la playlist mientras todavia suena el tema, asi ya
    estan cuando termina (antes pedia uno por vez y llegaba tarde).

    Los temas salen de la cola que mantiene la IA con el historial al dia
    (vibra, sin repetir tema ni artista reciente). Si la cola esta corta, aca
    NO se espera al modelo: se pide de fondo y se entrega lo que ya hay, para
    que el pedido de la APK no se corte a mitad de camino.
    """
    try:
        n = max(1, min(MAX, int(n)))
    except (TypeError, ValueError):
        n = 8
    d = _leer()
    vibe = (d.get("vibe") or "").strip()
    if not vibe:
        return {"ok": False, "hay": False, "error": "no hay vibra"}
    # ARRANQUE PENDIENTE (M3U recien mandado): se devuelve ESA tanda, asi lo
    # que suena es exactamente lo que Levyra acaba de guardar.
    _at = d.get("arranque_tanda")
    if isinstance(_at, list) and _at:
        if (time.time() - float(d.get("arranque") or 0)) < 180:
            with _CANDADO:
                _d = _leer()
                _d.pop("arranque_tanda", None)
                _guardar(_d)
            _temas = [{"q": x.get("q") or "", "id": x.get("id") or "",
                       "dur": _dur_de(x) or DUR_DEF}
                      for x in _at[:n] if isinstance(x, dict) and x.get("q")]
            if _temas:
                print("  [tanda] arranque: %d temas (los del M3U)"
                      % len(_temas), flush=True)
                return {"ok": True, "hay": True, "vibe": vibe,
                        "temas": _temas}
    with _CANDADO:
        cola = _cola_actual(_leer())
    con_id = [x for x in cola if x.get("id")]
    if len(con_id) < n:
        if len(cola) < n + 2:
            _refill_async(vibe, n + 2)
        sin_id = [x for x in cola if not x.get("id")][:n]
        if sin_id:
            _resolver_ids(sin_id, tope_seg=8)
    # UN ARTISTA POR TANDA: la cola puede traer dos del mismo (la IA repite
    # artista entre pedidos). Se reordena para que los distintos salgan
    # primero y la tanda no suene repetida.
    with _CANDADO:
        d = _leer()
        vistos, orden, resto = set(), [], []
        for x in _cola_actual(d):
            a = _artista(x.get("q") or "").lower()
            if a and a in vistos:
                resto.append(x)
            else:
                orden.append(x)
                if a:
                    vistos.add(a)
        d["cola"] = orden + resto
        _guardar(d)
    temas = []
    for _ in range(n):
        with _CANDADO:
            r = _entregar(_leer())
        if not r.get("ok") or not r.get("q"):
            break
        temas.append({"q": r["q"], "id": r.get("id") or "",
                      "dur": r.get("dur") or DUR_DEF})
    if not temas:
        return {"ok": False, "hay": False, "error": "armando"}
    with _CANDADO:
        d = _leer()
        # EL PRIMERO DE LA TANDA ES EL QUE SIGUE: asi el reloj de respaldo y
        # /now_playing no se confunden con el ultimo que se entrego.
        ahora = time.time()
        d["en_curso"] = {"q": temas[0]["q"], "id": temas[0]["id"],
                         "dur": temas[0]["dur"], "desde": ahora,
                         "hasta": ahora + temas[0]["dur"]}
        d["tanda_viva"] = False
        _guardar(d)
    # OJO: aca la lista se llama . Antes decia  y eso apuntaba a
    # la FUNCION -> TypeError -> /tanda respondia 500 y la app no sumaba nada.
    print("  [cola-levyra] tanda: %d temas (vibra %r) | arranca %r"
          % (len(temas), vibe, (temas[0].get("q") or "")[:40]), flush=True)
    return {"ok": True, "hay": True, "vibe": vibe, "temas": temas}


def guardar_pendiente():
    """Hay una lista para GUARDAR en Levyra? (la que se mando por el link).

    `listo` = ya pasaron los 46 s que la APK exige entre dos envios.
    """
    d = _leer()
    gt = d.get("guardar_tanda")
    ts = float(d.get("guardar_ts") or 0)
    hay = isinstance(gt, list) and bool(gt) and (time.time() - ts) < 900
    # 27/12: LA PAGINA VE EL CIERRE Y NO HABIA ORDEN ARMADA. Si la lista esta
    # por cerrar, la orden se arma ACA MISMO (es el endpoint que la pagina
    # consulta cada 4 s). Antes solo la armaba el camino de now_playing.
    if not hay:
        try:
            # 27/12: ademas del reloj, cuenta el INDICE que reporta now_playing:
            # si el tema que suena es de los 2 ultimos, la lista esta cerrando.
            _env2 = d.get("enviada") or []
            _idx2 = d.get("enviada_idx")
            _cerca = (isinstance(_idx2, int) and len(_env2) >= 2
                      and _idx2 >= len(_env2) - 2)
            if (_hace_falta_lista(d) or _cerca) and preparar_siguiente(10):
                d = _leer()
                d["guardar_tanda"] = d.get("siguiente") or []
                d["guardar_ts"] = time.time() - 60
                d["guardar_pendiente"] = True
                _guardar(d)
                gt = d["guardar_tanda"]
                ts = d["guardar_ts"]
                hay = bool(gt)
                print("  [cola-levyra] cierre: armo la orden al consultar"
                      " (%d temas)" % len(gt), flush=True)
        except Exception as _egp:  # noqa: BLE001
            print("  [cola-levyra] no pude armar la orden: %r" % (_egp,), flush=True)
    return {"ok": True, "hay": hay, "listo": bool(hay and (time.time() - ts) > 46),
            "n": len(gt) if isinstance(gt, list) else 0}


def arranque():
    """MARCA DE "PLAYLIST NUEVA": la APK arranca a sonar apenas se arma.

    La pone `fijar_vibe` (voz: "poneme blues") y `armar` (/generar_cola). La
    APK la consulta cada 5 s y, si cambio, pide la tanda, deja la cola con esos
    temas y arranca a tocar. La primera vez cada app solo la anota (no arranca
    con una lista vieja).
    """
    d = _leer()
    try:
        ts = float(d.get("arranque") or 0)
    except (TypeError, ValueError):
        ts = 0.0
    # POR PEDIDO (27/12): la marca vence a los 2 minutos. Si no, al abrir la app
    # disparaba la playlist sola; ahora solo arranca cuando pedis musica.
    # (31/12: se revirtio el 'hay por cola' porque el APK lo tomaba como
    # playlist nueva en cada poll -> SALTABA DE TEMA.)
    hay = ts > 0 and (time.time() - ts) <= 120
    return {"ok": True, "hay": hay, "ts": ts,
            "vibe": (d.get("vibe") or "")}


def avanzar(edad_min=0):
    """El cliente dice que termino el tema: descuenta uno y entrega otro."""
    with _CANDADO:
        d = _leer()
        buf = _buffer_limpio(d)
        d["buffer"] = buf[1:]
        return _entregar(d)


def saltear():
    """Saltear a mano (voz, panel)."""
    return avanzar(0)


def preparar_siguiente(n=10):
    """Deja LISTA la tanda siguiente apenas now_playing avisa el tope.

    No la compromete (no toca `enviada` ni el historial): aparta los proximos
    n temas con id en `siguiente`. Cuando la pagina pide la lista, `_tanda`
    los usa tal cual -> entrega instantanea, sin otro viaje ni refill.
    """
    d = _leer()
    ahora = time.time()
    prev = d.get("siguiente") or []
    if prev and ahora - float(d.get("siguiente_ts") or 0) < 300:
        return len(prev)
    cola = _cola_actual(d)
    _env = set(x.get("q") for x in (d.get("enviada") or []) if isinstance(x, dict))
    tanda = [x for x in cola if x.get("id") and x.get("q") not in _env][:n]
    if len(tanda) < 3:
        _vib = (d.get("vibe") or "").strip()
        if _vib:
            _refill_async(_vib, n)
        return 0
    d["siguiente"] = tanda
    d["siguiente_ts"] = ahora
    _guardar(d)
    print("  [cola-levyra] tope: dejo lista la tanda siguiente (%d temas)"
          % len(tanda), flush=True)
    return len(tanda)

def borrar_ajeno(titulo):
    """Borra COMPLETAMENTE un tema que mando Levyra (no es de Vera).

    Se saca del historial, de la cola y de la tanda enviada, y se anula el
    guardado pendiente: no queda rastro en la playlist.
    """
    t = (titulo or "").strip()
    if not t:
        return False
    d = _leer()
    d["historial"] = [h for h in (d.get("historial") or [])
                      if not _mismo_tema(t, h)]
    d["cola"] = [x for x in (d.get("cola") or [])
                 if not _mismo_tema(t, x.get("q") or "")]
    d["enviada"] = [x for x in (d.get("enviada") or [])
                    if not _mismo_tema(t, x.get("q") or "")]
    d["guardar_tanda"] = []
    d["guardar_ts"] = 0
    d["guardar_pendiente"] = False
    _guardar(d)
    print("  [cola-levyra] BORRO el tema de Levyra %r" % (t[:40],), flush=True)
    return True


def entregar_siguiente(forzar=False):
    """Entrega la tanda preparada, SOLO cuando la lista ya termino.

    La app reproduce en el acto lo que recibe, asi que entregar antes del
    final se encima con el tema de cierre. Se entrega cuando now_playing dice
    que termino: dejo de sonar (`suena: false`) o sono un tema ajeno.
    """
    # AUTONOMO (27/12): el server NO depende de la app de voz. Entrega la
    # tanda igual; lo unico que mira es que la lista haya terminado.
    d = _leer()
    # Un solo envio por tanda (90 s): el tope y el fin de lista llaman los dos.
    if not forzar and time.time() - float(d.get("entrega_sig_ts") or 0) < 90:
        return False
    # NO GUARDAR EL AJENO (27/12): SIEMPRE, haya o no tanda lista. El tema de
    # Levyra suena y se va, pero no queda escrito en la playlist.
    d["guardar_tanda"] = []
    d["guardar_ts"] = 0
    d["guardar_pendiente"] = False
    _guardar(d)
    if not (d.get("siguiente") or []):
        preparar_siguiente(10)
        d = _leer()
    if not (d.get("siguiente") or []):
        return False
    d["entrega_sig_ts"] = time.time()
    # DE FONDO (27/12): se deja la tanda para GUARDAR/agregar. NO se toca `ts`
    # ni `lista_ts`: avisar por ahi hace que la app abra el link y salte de tema.
    d["guardar_tanda"] = d.get("siguiente") or []
    d["guardar_ts"] = time.time() - 60   # 46 s ya cumplidos: listo ya
    d["guardar_pendiente"] = True
    _guardar(d)
    print("  [cola-levyra] lista terminada: entrego la tanda siguiente (%d temas)"
          % len(d["siguiente"]), flush=True)
    return True

def _quizas_pedir_tanda(d, i):
    """Si quedan pocos temas de la tanda, avisa para que se pida la siguiente.

    Se avisa cambiando `ts`: la pagina lo ve cada 5 s y agrega la tanda nueva a
    la playlist de Levyra MIENTRAS todavia suenan estos. Asi el salteo a mano
    siempre tiene un tema siguiente y la radio no se corta.
    """
    env = d.get("enviada") or []
    if len(env) < 2 or not isinstance(i, int) or i < 0:
        return False
    if i < len(env) - 2:
        return False
    # Reintento cada 60 s: si la pagina estaba dormida, el proximo latido
    # vuelve a pedir la tanda.
    if time.time() - float(d.get("tope_ts") or 0) < 60:
        return False
    d["tope_ts"] = time.time()
    _guardar(d)
    _bump_ts()
    print("  [cola-levyra] quedan %d: pido la tanda siguiente"
          % (len(env) - i), flush=True)
    # TOPE DE LISTA (now_playing): se prepara la tanda YA, asi la entrega
    # cuando la pagina la pida es instantanea.
    try:
        preparar_siguiente(len(env) or 10)
        # ENTREGA ANTES (27/12): se manda ya, a 2 temas del final, para que Levyra
        # no tenga el hueco donde mete su radio.
        entregar_siguiente()
    except Exception as _eps:  # noqa: BLE001
        print("  [cola-levyra] preparar siguiente fallo: %r" % (_eps,), flush=True)
    return True


def confirmar(titulo):
    """Reconcilia con lo que el cliente dice que suena (`/now_playing`).

    - mismo tema que el que esta en vuelo -> renueva el vencimiento (es el ack);
    - otro tema de la tanda -> ese pasa a estar en vuelo (lo adelantaron);
    - un tema que no conozco -> no se toca nada (musica ajena).
    """
    t = (titulo or "").strip()
    while t.startswith("-"):
        t = t[1:].strip()
    if not t:
        return "sin titulo"
    with _CANDADO:
        d = _leer()
        # BUFFER: lo que el cliente dice que suena se descuenta (y todo lo
        # anterior, que ya no va a sonar). Asi el salteo a mano libera lugar y
        # el proximo pedido se lleva el siguiente tema.
        _buf = [x for x in (d.get("buffer") or []) if isinstance(x, dict)]
        for _i, _x in enumerate(_buf):
            if _mismo_tema(t, _x.get("q") or ""):
                d["buffer"] = _buf[_i + 1:]
                _guardar(d)
                print("  [cola-levyra] sono %r: buffer %d"
                      % (t[:32], len(d["buffer"])), flush=True)
                return "buffer"
        cur = _en_vuelo(d)
        if cur and _mismo_tema(t, cur.get("q") or ""):
            cur["hasta"] = time.time() + (_dur_de(cur) or DUR_DEF)
            d["en_curso"] = cur
            _guardar(d)
            _i = d.get("enviada_idx")
            if not isinstance(_i, int):
                _i = next((k for k, x in enumerate(d.get("enviada") or [])
                            if _mismo_tema(t, x.get("q") or "")), 0)
            _quizas_pedir_tanda(d, _i)   # 27/12: indice real, no None
            return "mismo"
        # LATIDO VIEJO: la pagina republica el ultimo tema cada 25 s. Si el que
        # ya se cumplio es el mismo, no se re-arma (sino la radio se queda un
        # tema entero sin avanzar).
        _raw = d.get("en_curso") or {}
        if not cur and _raw.get("q") and _mismo_tema(t, _raw.get("q") or ""):
            if (_suena_ahora(d) is True
                    and int(_raw.get("estiros") or 0) < 2):
                _raw["hasta"] = time.time() + (_dur_de(_raw) or DUR_DEF)
                _raw["estiros"] = int(_raw.get("estiros") or 0) + 1
                d["en_curso"] = _raw
                _guardar(d)
                return "mismo-estirado"
            return "viejo"
        env = [x for x in (d.get("enviada") or []) if isinstance(x, dict)]
        for i, x in enumerate(env):
            if _mismo_tema(t, x.get("q") or ""):
                ahora = time.time()
                dur = _dur_de(x) or DUR_DEF
                d["en_curso"] = {"q": x["q"], "id": x.get("id") or "",
                                 "dur": dur, "desde": ahora,
                                 "hasta": ahora + dur}
                d["enviada_idx"] = i
                _guardar(d)
                if _quizas_pedir_tanda(d, i):
                    return "tanda-tope"
                return "tanda"
    # IDENTIFICACION POR now_playing: si el tema que suena es de una tanda
    # ANTERIOR, no es ajeno: es vieja. Antes se marcaba "ajeno" y eso
    # disparaba correcciones sobre la lista equivocada.
    if any(_mismo_tema(t, h) for h in (d.get("historial") or [])):
        d["suena"] = t
        d["suena_ts"] = time.time()
        _guardar(d)
        return "vieja"
    d["suena"] = t
    d["suena_ts"] = time.time()
    _guardar(d)
    return "ajeno"


_yt_cargar()



def tanda_armada():
    """Entrega UN tema de la tanda YA ARMADA, sin tope de buffer.

    La usa /pendiente cuando pregunta LEVYRA (su GET): al empezar el tema de
    cierre la tanda siguiente ya esta armada y hay que darsela en el acto,
    aunque el buffer tenga sus 20 temas por delante.
    """
    with _CANDADO:
        d = _leer()
        gt = d.get("guardar_tanda")
        if not (isinstance(gt, list) and gt):
            return None
        it = gt.pop(0)
        d["guardar_tanda"] = gt
        _guardar(d)
        print("  [cola-levyra] levyra pidio en el cierre: %r de la tanda armada"
              % ((it.get("q") or "")[:36],), flush=True)
        return {"ok": True, "hay": True, "q": it.get("q") or "",
                "id": it.get("id") or "", "dur": _dur_de(it) or DUR_DEF,
                "vibe": (d.get("vibe") or "")}