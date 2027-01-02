"""El cerebro de Vera: memoria + razonamiento encadenado.

Tres piezas:
1. DIARIO   (memoria/diario.jsonl)  -> cada turno de charla, tal cual.
2. REFLEXIONES (memoria/reflexiones.md) -> lo que el bot APRENDE de esas charlas.
3. RAZONAR  -> encadena pasos para decidir si te llama y con que motivo,
   leyendo el diario + las reflexiones, y buscando en la web si hace falta.

Nada de aleatorio: el motivo sale de razonar sobre lo que sabe.
"""
import json
import os
import time
import urllib.request

BASE = "/workspace/tgbot/memoria"
DIARIO = os.path.join(BASE, "diario.jsonl")
REFLEXIONES = os.path.join(BASE, "reflexiones.md")
RAZONAMIENTOS = os.path.join(BASE, "razonamientos.jsonl")
ULTIMO_LLAMADO = "/workspace/tgbot/ultima_llamada.txt"

NV_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
NV_MODELO = "nvidia/nemotron-3.5-bolt-e4b"


def _key():
    k = os.environ.get("NVIDIA_API_KEY", "").strip()
    if k:
        return k
    # OJO: el archivo puede traer "export NVIDIA_API_KEY=..." (asi esta escrito
    # ~/.config/vera/nvidia.env). Buscar solo "NVIDIA_API_KEY=" al principio de
    # la linea no lo encontraba -> key vacia -> 401 en cada pedido al cerebro.
    for ruta in ("/workspace/.env.voz", os.path.expanduser(
            "~/.config/vera/nvidia.env")):
        try:
            for ln in open(ruta, encoding="utf-8"):
                ln = ln.strip()
                if ln.startswith("export "):
                    ln = ln[7:].lstrip()
                if ln.startswith("NVIDIA_API_KEY="):
                    v = ln.split("=", 1)[1].strip().strip('"').strip("'")
                    if v:
                        return v
        except OSError:
            continue
    return ""


def _llm(sistema, user, max_tokens=400, temperatura=0.4):
    """Un pedido al cerebro. Usa la CASCADA de `egm` (NVIDIA/LLM7/Ollama/
    OpenRouter): el NVIDIA directo (`nemotron-bolt`) devolvia HTTP 400 el
    13/12 y el llamador no podia razonar (no llamaba nunca)."""
    try:
        import egm as _eg
        r = _eg._llm(sistema, user, max_tokens=max_tokens, _reintentos=1)
        if r:
            return r.strip()
    except Exception as exc:  # noqa: BLE001
        print(f"  [cerebro] egm fallo: {exc!r}")
    # OLLAMA LOCAL: la voz lo usa y no da 400/429. Es el respaldo confiable
    # cuando NVIDIA/LLM7/OpenRouter estan caidos o rate-limitados.
    try:
        import json as _json
        _body = {"model": os.environ.get("OLLAMA_RAZONA", "llama3.2:3b"),
                 "messages": [{"role": "system", "content": sistema},
                              {"role": "user", "content": user}],
                 "stream": False,
                 "options": {"num_predict": max_tokens}}
        _req = urllib.request.Request(
            "http://127.0.0.1:11434/api/chat",
            data=_json.dumps(_body).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(_req, timeout=150) as _r:
            _d = _json.loads(_r.read().decode())
            _c = ((_d.get("message") or {}).get("content") or "").strip()
            if _c:
                return _c
    except Exception as exc:  # noqa: BLE001
        print(f"  [cerebro] ollama fallo: {exc!r}")
    # Respaldo: NVIDIA directo (por si la cascada no esta disponible).
    body = {"model": NV_MODELO, "messages": [
        {"role": "system", "content": sistema},
        {"role": "user", "content": user}],
        "max_tokens": max_tokens, "temperature": temperatura}
    try:
        req = urllib.request.Request(NV_URL, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {_key()}"})
        with urllib.request.urlopen(req, timeout=50) as r:
            return (json.loads(r.read().decode())["choices"][0]["message"].get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print(f"  [cerebro] llm fallo: {exc!r}")
        return None


# ---------------- DIARIO (lo que se charla) ----------------
def _trae_secreto(texto):
    """True si el texto parece traer un token u otro secreto.

    Segunda barrera: el diario se comparte y lo lee el modelo. Aunque algo se
    escape antes, aca NO entra.
    """
    import re
    t = str(texto or "")
    if re.search(r"\b\d{6,12}:[A-Za-z0-9_-]{30,}\b", t):   # token de bot
        return True
    if re.search(r"\b(sk-[A-Za-z0-9]{20,}|gAAAAA[A-Za-z0-9_-]{20,})\b", t):  # api keys
        return True
    return False


def registrar_turno(quien_dijo, vera_dijo, canal="voz"):
    """Guarda un turno de charla en el diario.

    Nunca guarda secretos (tokens/keys): si el texto los trae, se reemplaza por
    un marcador para no filtrarlos al modelo ni a los archivos.
    """
    try:
        os.makedirs(BASE, exist_ok=True)
        u, v = str(quien_dijo), str(vera_dijo)
        if _trae_secreto(u):
            print("  [diario] el turno traia un secreto; no lo guardo")
            u = "[mensaje con credencial, no guardado]"
        with open(DIARIO, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "t": time.time(), "canal": canal,
                "usuario": u, "vera": v,
            }, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"  [diario] no pude escribir: {exc!r}")


def leer_diario(n=25):
    """Los ultimos n turnos del diario."""
    try:
        lineas = open(DIARIO, encoding="utf-8").read().splitlines()
    except OSError:
        return []
    out = []
    for ln in lineas[-n:]:
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


def resumen_diario(n=25):
    """El diario como texto corto, para el razonador."""
    turnos = leer_diario(n)
    if not turnos:
        return "(todavia no hubo charlas)"
    return "\n".join(f"- Vos: {t['usuario']}  |  Vera: {t['vera']}" for t in turnos)


# ---------------- REFLEXIONES (lo que aprende) ----------------
def leer_reflexiones():
    """Todo el archivo de reflexiones (texto crudo)."""
    try:
        return open(REFLEXIONES, encoding="utf-8").read().strip()
    except OSError:
        return ""


def _reflexiones_todas():
    """Todas las reflexiones, una por item (lineas '- ...')."""
    return [ln.strip()[2:].strip() for ln in leer_reflexiones().splitlines()
            if ln.strip().startswith("- ") and len(ln.strip()) > 4]


def _plano(s):
    """Normaliza para comparar (minusculas, sin acentos, sin puntuacion)."""
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                if unicodedata.category(c) != "Mn")
    import re as _re
    return _re.sub(r"[^a-zñ ]", "", s).strip()


def _parecidas(a, b, umbral=0.6):
    """True si dos reflexiones dicen lo mismo (aunque con otras palabras)."""
    pa, pb = set(_plano(a).split()), set(_plano(b).split())
    if not pa or not pb:
        return False
    return len(pa & pb) / len(pa | pb) >= umbral


def _agregar_reflexion(texto):
    """Agrega reflexiones NUEVAS (no repite ni casi-repite). Devuelve cuantas."""
    ya = _reflexiones_todas()
    nuevas = []
    for ln in (texto or "").splitlines():
        ln = ln.strip()
        if not ln.startswith("- "):
            continue
        cuerpo = ln[2:].strip()
        if len(cuerpo) < 6:
            continue
        # Salteo si es igual o casi-igual a alguna que ya tengo.
        if any(_parecidas(cuerpo, v) for v in ya + nuevas):
            continue
        nuevas.append(cuerpo)
    if not nuevas:
        return 0
    os.makedirs(BASE, exist_ok=True)
    with open(REFLEXIONES, "a", encoding="utf-8") as f:
        f.write(f"\n## {time.strftime('%Y-%m-%d %H:%M')}\n"
                + "\n".join(f"- {n}" for n in nuevas) + "\n")
    return len(nuevas)


def reflexionar():
    """Lee lo ultimo que se charlo y saca un aprendizaje NUEVO (sin repetir).

    Le paso las reflexiones que YA tengo para que no repita, y ademas filtro por
    parecido (aunque diga lo mismo con otras palabras). Asi no se ensucia.
    """
    diario = resumen_diario(30)
    previas_lista = _reflexiones_todas()
    previas = "\n".join(f"- {p}" for p in previas_lista[-40:]) or "(ninguna todavia)"
    sistema = (
        "Sos Vera. Aprendes de tus charlas con Leandro. Lee las charlas y TUS "
        "REFLEXIONES PREVIAS, y agrega 1 o 2 aprendizajes NUEVOS y utiles sobre "
        "el: que le importa, que le preocupa, sus rutinas, temas pendientes, "
        "como le gusta que le hables. REGLA DURA: si el aprendizaje YA ESTA en "
        "las previas (aunque sea con otras palabras), NO lo repitas. Si no hay "
        "nada nuevo de verdad, responde 'NADA NUEVO'. Se concreto y corto. "
        "Formato: una linea por aprendizaje, empezando con '- '."
    )
    user = (f"Tus reflexiones previas:\n{previas}\n\n"
            f"Charlas recientes:\n{diario}\n\n"
            "Que aprendiste NUEVO que NO este ya en las previas?")
    r = _llm(sistema, user, max_tokens=300, temperatura=0.5)
    if not r or "NADA NUEVO" in r.upper():
        return None
    n = _agregar_reflexion(r)
    if not n:
        return None
    return r.strip()


# ---------------- BUSQUEDA WEB (para razonar) ----------------
_WEB_CACHE = os.path.join(BASE, "web_cache.jsonl")
_web_lock = __import__("threading").Lock()


def _web_cache_get(clave, max_edad=6 * 3600):
    """Devuelve el texto cacheado o None si no esta/vencio."""
    import time as _t
    try:
        with _web_lock:
            for l in open(_WEB_CACHE, encoding="utf-8"):
                if not l.strip():
                    continue
                d = json.loads(l)
                if d.get("k") == clave:
                    if (_t.time() - float(d.get("t", 0))) <= max_edad:
                        return d.get("v")
    except (OSError, ValueError):
        pass
    return None


def _web_cache_put(clave, valor):
    import time as _t
    try:
        with _web_lock:
            os.makedirs(BASE, exist_ok=True)
            # poda: si crece mucho, se rota
            try:
                if os.path.getsize(_WEB_CACHE) > 400_000:
                    lineas = open(_WEB_CACHE, encoding="utf-8").read().splitlines()[-200:]
                    open(_WEB_CACHE, "w", encoding="utf-8").write(
                        "\n".join(lineas) + "\n")
            except OSError:
                pass
            with open(_WEB_CACHE, "a", encoding="utf-8") as f:
                f.write(json.dumps({"k": clave, "v": valor, "t": _t.time()},
                                   ensure_ascii=False) + "\n")
    except OSError:
        pass


def buscar_web(consulta):
    """Busca en internet (ddgs, gratis). Devuelve un resumen o ''.

    OJO: el backend "auto" de ddgs empezo a devolver "No results found." para
    TODO (medido). Los que andan son lite/bing/google, asi que se prueban en
    orden hasta que uno responda. Sin esto, el arbol pensaba sin datos actuales
    y el panel inventaba.
    """
    try:
        from ddgs import DDGS
    except Exception as exc:  # noqa: BLE001
        print(f"  [web] falta ddgs: {exc!r}")
        return ""
    # BATCH/CACHE: la misma busqueda no se repite (ddgs tiene tope y empieza a
    # devolver vacio). Se cachea 6 h: suficiente para una charla, corto para que
    # no quede info vieja de precios/noticias.
    # CIUDAD DEL PEDIDO (01/01): Leandro pregunto por Edimburgo y le contesto
    # con "Que hacer en Madrid". Si el pedido nombra una ciudad, se busca
    # ESA y se descarta material que hable de OTRA.
    try:
        _ciudades = ("madrid", "barcelona", "edimburgo", "edinburgh",
                     "buenos aires", "londres", "london", "glasgow",
                     "paris", "roma", "lisboa", "berlin")
        _baja = (consulta or "").lower()
        _pedida = next((x for x in _ciudades if x in _baja), "")
        if _pedida and _pedida not in _baja.split():
            print("  [web] ciudad pedida: %s" % _pedida)
    except Exception:  # noqa: BLE001
        _pedida = ""
    _ck = "web:" + (consulta or "").strip().lower()[:150]
    try:
        import time as _t
        _c = _web_cache_get(_ck, max_edad=6 * 3600)
        if _c is not None:
            print("  [web] cache")
            return _c
    except Exception:  # noqa: BLE001
        pass
    # RESILIENCIA: cada backend se reintenta (los topes de ddgs son por backend
    # y duran segundos). Antes, un 429 en el primero hacia que se probara el
    # siguiente SIN reintentar el que andaba bien.
    for backend in ("lite", "bing", "google", "auto"):
        try:
            import reintentar as _re
            _ok, _r = _re.con_reintentos(
                lambda b=backend: list(DDGS().text(consulta, max_results=4,
                                                   backend=b)),
                intentos=2)
            res = _r if _ok else []
        except Exception:  # noqa: BLE001
            continue
        if res:
            # FILTRO DE BASURA: el buscador devuelve definiciones de diccionario
            # ("A hotel is an establishment that provides paid lodging...")
            # cuando la consulta es corta. Eso NO es un dato util y el modelo lo
            # repetia tal cual (fallo real). Se descartan las entradas que son
            # definiciones enciclopedicas.
            _basura = ("is an establishment", "is a commercial", "refers to",
                       "se refiere a", "es un establecimiento", "es una",
                       "definition of", "definicion de", "definición de",
                       "wikipedia", "wikcionario", "dictionary")
            _utiles = []
            for r in res:
                _cuerpo = (str(r.get('title','')) + " " + str(r.get('body',''))).lower()
                if any(b in _cuerpo for b in _basura):
                    continue
                _utiles.append(r)
            if not _utiles:
                print(f"  [web] {backend}: solo definiciones, descarto")
                continue
            # OTRA CIUDAD (01/01): si pidio Edimburgo y el resultado habla de
            # Madrid, se descarta. Leandro: "le pregunte por Edimburgo y me
            # contesto que hacer en Madrid".
            if _pedida:
                def _otra_ciudad(r):
                    _t = (str(r.get("title", "")) + " "
                          + str(r.get("body", ""))).lower()
                    if _pedida in _t:
                        return False
                    _alias = {"edimburgo": ("edinburgh", "edimburgo"),
                              "edinburgh": ("edinburgh", "edimburgo"),
                              "londres": ("london", "londres"),
                              "london": ("london", "londres")}.get(_pedida, ())
                    if any(a in _t for a in _alias):
                        return False
                    return any(ciu in _t and cii != _pedida
                               for cii in _ciudades for ciu in (cii,))
                _solo_pedida = [r for r in _utiles if not _otra_ciudad(r)]
                if _solo_pedida:
                    _utiles = _solo_pedida
                else:
                    print(f"  [web] {backend}: todo de otra ciudad, descarto")
                    continue
            res = _utiles
            print(f"  [web] {len(res)} resultados (backend={backend})")
            _txt = "\n".join(f"- {r.get('title','')}: {r.get('body','')[:400]}"
                              for r in res)
            try:
                _web_cache_put(_ck, _txt)
            except Exception:  # noqa: BLE001
                pass
            return _txt
    print("  [web] ningun backend devolvio resultados")
    return ""


# ---------------- CONTEXTO ----------------
def contexto():
    """Hora, agenda y cuanto hace que no llama."""
    import datetime as dt
    ahora = dt.datetime.now()
    dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    partes = [f"Ahora es {dias[ahora.weekday()]} {ahora.day}/{ahora.month} "
              f"a las {ahora.hour}:{ahora.minute:02d}."]
    try:
        ult = float(open(ULTIMO_LLAMADO).read().strip())
        partes.append(f"La ultima llamada fue hace {int((time.time()-ult)/60)} minutos.")
    except (OSError, ValueError):
        partes.append("Nunca lo llame antes.")
    try:
        evs = json.load(open("/workspace/agenda/eventos.json", encoding="utf-8"))
        hoy = ahora.strftime("%Y-%m-%d")
        prox = [e for e in evs if e.get("fecha") == hoy and not e.get("hecho")]
        if prox:
            partes.append("Eventos de hoy: " + "; ".join(
                f"{e.get('hora')} {e.get('titulo')}" for e in prox[:3]) + ".")
    except (OSError, ValueError):
        pass
    return " ".join(partes)


# ---------------- RAZONAR ENCADENADO ----------------
_ESPERA_MIN = 0


def espera_min():
    """Cuantos minutos dijo el MODELO que hay que esperar para revisar."""
    return _ESPERA_MIN


def _motivo_corto(t):
    """Motivo breve y natural para la llamada (no la frase literal)."""
    import re as _rem
    t = (t or "").strip()
    for _pre in ("me pediste que te llame por: ", "me pediste que te llame por ",
                 "quiero que me llames para ", "quiero que me llames y ",
                 "que me llames para ", "que me llames y ",
                 "llamame para ", "llámame para ", "llamame y ", "llámame y ",
                 "llamame ", "llámame "):
        if t.lower().startswith(_pre):
            t = t[len(_pre):]
            break
    for _fr in ("llamame durante el dia", "llamame durante el día",
                "llámame durante el dia", "llámame durante el día",
                "llamáme durante el dia", "llamáme durante el día",
                "y contame"):
        t = t.replace(_fr, " ")
    t = t.strip()
    for _pre2 in ("cuando tengas ", "cuando haya ", "durante el dia ",
                  "durante el día ", "todo el dia ", "todo el día "):
        if t.lower().startswith(_pre2):
            t = t[len(_pre2):]
            break

    # QUEDARSE CON EL TEMA: lo que viene ANTES de "quiero que me cuentes..."
    for _k in ("quiero que me cuentes", "que me cuentes", "contame",
               "contarme"):
        _i = t.lower().find(_k)
        if _i > 0:
            t = t[:_i]
            break
    # Sacar verbos de arranque ("me voy a tomar ...", "contarme ...").
    t = _rem.sub(r"^(me voy a tomar|voy a|quiero|me gustaria|necesito)\s+",
                 "", t, flags=_rem.I)
    t = _rem.sub(r"^(contame|contarme|contarte)\s+", "", t, flags=_rem.I)
    t = _rem.sub(r"\bcontarme\b", "contarte", t, flags=_rem.I)
    t = _rem.sub(r"\bcontame\b", "contarte", t, flags=_rem.I)
    t = _rem.sub(r"\b(gracias|che)\b", " ", t, flags=_rem.I)
    t = " ".join(t.split()).strip(" ,.;")
    t = _rem.split(r"[.;]", t)[0].strip()
    return (t[:140] or "lo que me pediste")


def razonar_llamada():
    """Encadena pasos para decidir si llamar y con que motivo.

    Devuelve (llamar: bool, motivo: str, cadena: list[str]).
    Los pasos quedan guardados en razonamientos.jsonl (asi 'encadena').
    """
    cadena = []
    ctx = contexto()
    diario = resumen_diario(20)
    refl = leer_reflexiones() or "(sin reflexiones todavia)"
    # CONSIGNAS PENDIENTES: lo que Leandro pidio explicitamente que le cuentes
    # (recordatorios). Manda sobre cualquier tema del diario.
    try:
        import recordatorios as _rec
        _pend = _rec.pendientes()
        consignas = "\n".join(
            "- " + (r.get("motivo") or r.get("tema") or "")
            for r in _pend[:6]) or "(ninguna)"
    except Exception:  # noqa: BLE001
        consignas = "(ninguna)"
    # Si no hay recordatorio, se busca en el DIARIO el ultimo pedido de que le
    # cuentes algo ("quiero que me cuentes de Madrid", "llamame y contame...").
    if consignas == "(ninguna)":
        try:
            for _t in reversed(leer_diario(30)):
                _u = (_t.get("usuario") or "").strip()
                _ul = _u.lower()
                if not _u:
                    continue
                # SOLO si pide que la LLAMEN ("llamame para..."). Un simple
                # "quiero que me cuentes X" NO es consigna de llamada.
                if any(k in _ul for k in (
                        "llamame", "llamáme", "llámame", "que me llames",
                        "que me llame", "quiero que me llames")):
                    consignas = "- " + _u[:220]
                    break
        except Exception:  # noqa: BLE001
            pass

    # PASO 1: observar (que se esta cociendo)
    # Encadeno: traigo los ultimos razonamientos para no repetir y mejorar.
    ult = ultimos_razonamientos(3)
    previos = ""
    if ult:
        previos = "\n".join("- " + (u.get("motivo") or "") for u in ult if u.get("motivo"))
    p1 = _llm(
        "Sos Vera. Pensas en voz alta, en criollo, corto. Te doy la hora, TUS "
        "REFLEXIONES sobre Leandro (lo que aprendiste), lo que ya razonaste antes "
        "y lo ultimo que charlaron. Decime QUE TEMAS QUEDARON ABIERTOS o que "
        "podria necesitar. Apoyate en tus reflexiones, no repitas lo de antes "
        "(2 lineas max).",
        f"Contexto: {ctx}\n\nMis reflexiones:\n{refl}\n\n"
        f"Lo que ya pense antes:\n{previos or '(nada)'}\n\n"
        f"Ultimas charlas:\n{diario}\n\n"
        f"CONSIGNAS PENDIENTES (lo que Leandro te pidio que le cuentes):\n"
        f"{consignas}\n"
        "Si hay una consigna, el TEMA ABIERTO es ESA; no la cambies por otro.",
        max_tokens=180)
    cadena.append(f"OBSERVAR: {p1 or '(nada)'}")

    # PASO 2: ¿hace falta buscar en la web?
    p2 = _llm(
        "Sos Vera. Segun lo que observaste, decidi si necesitas BUSCAR EN "
        "INTERNET algo concreto (un dato actual: precio, clima, noticia, "
        "tramite). Responde SOLO: 'SI: <consulta>' o 'NO'.",
        f"Observacion: {p1 or ''}\nContexto: {ctx}", max_tokens=60)
    web = ""
    if p2 and p2.upper().startswith("SI"):
        consulta = p2.split(":", 1)[1].strip() if ":" in p2 else p2[2:].strip()
        if consulta:
            web = buscar_web(consulta)
            cadena.append(f"BUSCAR WEB ({consulta}): {'si, ' + str(len(web)) + ' chars' if web else 'sin resultados'}")
    if not web:
        cadena.append("BUSCAR WEB: no hizo falta")

    # PASO 3: encadenar el razonamiento y DECIDIR
    p3 = _llm(
        "Sos Vera. Estas por decidir si LLAMAR a Leandro por voz ahora. "
        "Pensa como una persona con criterio: mira la hora que es para el, si "
        "es un momento donde no jode, hace cuanto que no lo llamas, y si de "
        "verdad tenes algo que valga la pena decirle. Lo que aprendiste de el "
        "te ayuda a juzgar (esta en tus reflexiones). Ante la duda, mejor no "
        "molestar. Piensa un paso y responde al final SOLO un JSON: "
        "{\"llamar\": true/false, \"motivo\": \"...\", \"espera_min\": N}. "
        "`espera_min` = en cuantos minutos volver a revisar (5 a 360), segun "
        "la consigna, la hora y lo que tenga sentido. VOS decidis el momento; "
        "no uses un numero fijo.",
        f"Contexto: {ctx}\nObservacion: {p1 or ''}\nDatos de web: {web or '(ninguno)'}\n"
        f"CONSIGNAS PENDIENTES (lo que Leandro te pidio):\n{consignas}\n"
        "REGLA: si hay una consigna pendiente (ej. 'durante el dia'), el tema "
        "de la llamada ES esa consigna. Si tenes algo interesante para "
        "contarle, LLAMALO durante el dia; vos decidis el momento (mira la "
        "hora, la ultima llamada y si vale la pena). No esperes a que sea "
        "urgente ni uses otro tema del diario (ej. inflacion). "
        "El 'motivo' del JSON tiene que ser CORTO y CONCRETO: si el tema es "
        "amplio (ej. 'cosas de Madrid'), nombra 2 cosas concretas que le vas a "
        "contar (ej. 'el Prado y el Palacio Real'), NO repitas el tema.",
        max_tokens=300, temperatura=0.4)
    llamar_si, motivo = False, ""
    if p3:
        import re as _re
        m = _re.search(r"\{.*\}", p3, _re.S)
        if m:
            try:
                d = json.loads(m.group(0))
                llamar_si = bool(d.get("llamar"))
                motivo = str(d.get("motivo", "")).strip()
                try:
                    _e = int(d.get("espera_min") or 0)
                except (TypeError, ValueError):
                    _e = 0
                if 5 <= _e <= 360:
                    global _ESPERA_MIN
                    _ESPERA_MIN = _e
            except ValueError:
                pass
        # CONSIGNA MANDA: si hay una pendiente, el motivo ES esa (el modelo
        # chico a veces elige un tema random del diario).
        if llamar_si and consignas != "(ninguna)":
            _primera = consignas.splitlines()[0].lstrip("- ").strip()
            if _primera:
                motivo = _primera
        # SIN REGLAS DE HORARIO: el MODELO decide cuando llamar. La consigna
        # ("durante el dia", "cuando tengas algo interesante") va en el prompt;
        # el agente considera la hora, la ultima llamada y el material.
        if motivo:
            motivo = _motivo_corto(motivo)
        cadena.append(f"DECIDIR: {'llamar' if llamar_si else 'no llamar'} | {motivo}")

    # guardo la cadena (asi el razonamiento queda encadenado entre corridas)
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(RAZONAMIENTOS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "cadena": cadena,
                                "llamar": llamar_si, "motivo": motivo},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
    return llamar_si, motivo, cadena


def ultimos_razonamientos(n=3):
    """Las ultimas cadenas de razonamiento (para que 'encadene')."""
    try:
        lineas = open(RAZONAMIENTOS, encoding="utf-8").read().splitlines()
    except OSError:
        return []
    out = []
    for ln in lineas[-n:]:
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


if __name__ == "__main__":
    import sys
    if "--reflexionar" in sys.argv:
        print(reflexionar())
    else:
        l, m, c = razonar_llamada()
        print("\n".join(c))
        print(f"\n=> llamar={l} | motivo={m}")
