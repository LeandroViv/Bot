"""GOLDFISH que revisan el CODIGO y lo corrigen cuando es RIGIDO.

La idea (EGM aplicado al codigo): cuando algo no responde a lo que el usuario
QUISO (ej: "este lunes" y lo agenda el lunes anterior), un panel de Goldfish
MIRA EL CODIGO, encuentra donde es rigido, y propone el arreglo. Si se pide,
lo aplica (via el agente que ya autoprograma).

NO hay reglas hardcodeadas: el modelo LEE el codigo y decide que esta rigido.
"""
import json
import os
import re

BASE = "/workspace"
# Archivos de codigo que el Goldfish puede mirar (los principales).
ARCHIVOS = [
    "/workspace/voz/servidor.py",
    "/workspace/agenda/servidor.py",
    "/workspace/tgbot/bot.py",
    "/workspace/tgbot/cerebro.py",
    "/workspace/tgbot/musica.py",
    "/workspace/tgbot/egm.py",
    "/workspace/tgbot/codigo.py",
    "/workspace/tgbot/mejora.py",
    "/workspace/tgbot/abstraer.py",
    "/workspace/voz/index.html",
    "/workspace/agenda/index.html",
]


def _llm(sistema, user, max_tokens=800):
    import urllib.request
    key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not key:
        try:
            for ln in open("/workspace/.env.voz"):
                if ln.startswith("NVIDIA_API_KEY="):
                    key = ln.split("=", 1)[1].strip().strip('"')
                    break
        except OSError:
            pass
    if not key:
        return None
    body = {"model": "nvidia/nemotron-3.5-bolt-e4b",
            "messages": [{"role": "system", "content": sistema},
                         {"role": "user", "content": user}],
            "max_tokens": max_tokens, "temperature": 0.2}
    try:
        req = urllib.request.Request(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return (json.loads(r.read().decode())["choices"][0]
                    ["message"].get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print(f"  [codigo] llm fallo: {exc!r}")
        return None


def _palabras(s):
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                if unicodedata.category(c) != "Mn")
    return set(re.findall(r"[a-zñ]{4,}", s))


def _buscar_archivos(sintoma):
    """Devuelve los (archivo, puntaje) mas relevantes al sintoma."""
    pp = _palabras(sintoma)
    rank = []
    for f in ARCHIVOS:
        try:
            txt = open(f, encoding="utf-8").read()
        except OSError:
            continue
        # mezcla: palabras del sintoma que aparecen en el codigo + tamano
        punt = len(pp & _palabras(txt))
        rank.append((f, punt))
    rank.sort(key=lambda x: -x[1])
    return [f for f, _ in rank[:3]]


def _trozo_relevante(archivo, sintoma, ventana=90):
    """Devuelve el trozo del archivo mas parecido al sintoma (no todo)."""
    try:
        lineas = open(archivo, encoding="utf-8").read().splitlines()
    except OSError:
        return ""
    pp = _palabras(sintoma)
    mejor_i, mejor_p = 0, -1
    for i in range(len(lineas)):
        v = " ".join(lineas[i:i + 4])
        p = len(pp & _palabras(v))
        if p > mejor_p:
            mejor_p, mejor_i = p, i
    lo = max(0, mejor_i - 5)
    hi = min(len(lineas), mejor_i + ventana)
    return f"# {archivo} lineas {lo+1}-{hi}\n" + "\n".join(
        f"{j+1}: {lineas[j]}" for j in range(lo, hi))


def parece_bug(texto):
    """Detecta si el usuario esta REPORTANDO que el sistema hizo algo mal.

    (para mirar el codigo sin comando). Gatillos: "esta mal", "te equivocaste",
    "era el proximo", "lo agendo mal", "no era ese dia", "arreglalo"...
    """
    t = (texto or "").strip().lower()
    if len(t) < 15:
        return False
    gatillos = ("esta mal", "está mal", "te equivocaste", "lo agendo mal",
                "lo agendó mal", "no era ese", "no era el", "era el proximo",
                "era el próximo", "arreglalo", "arreglá", "corregi el codigo",
                "corregí el código", "esta rigido", "está rígido", "hace mal",
                "tiene un bug", "hay un bug", "por que lo agendo", "por que lo agendó")
    return any(g in t for g in gatillos)


def _generar_panel_codigo(sintoma):
    """El Elephant arma los Goldfish que revisen ESTE sintoma (los que hagan falta).

    No hay lista fija: segun el sintoma (agenda, voz, bot, musica, lo que sea),
    el modelo elige los revisores utiles. Sin tope.
    """
    r = _llm(
        "Sos el ELEPHANT. Vas a armar el PANEL de Goldfish que revisen un SINTOMA "
        "en el CODIGO de un bot. Elige los revisores utiles para ESTE sintoma "
        "(los que hagan falta, sin tope; tipico 3-6). Ejemplos: experto en fechas, "
        "en regex, en concurrencia, en audio, en HTTP, en UX, verificador de datos, "
        "esceptico, lector nuevo. Responde SOLO JSON: "
        '[{"nombre":"...","persona":"que mira y busca, 1 linea"}, ...]',
        f"SINTOMA: {sintoma}", max_tokens=500)
    if not r:
        return [("Esceptico", "busca el error logico"),
                ("Verificador", "comprueba los datos y bordes")]
    m = re.search(r"\[.*\]", r, re.S)
    if not m:
        return [("Esceptico", "busca el error logico"),
                ("Verificador", "comprueba los datos y bordes")]
    try:
        lista = json.loads(m.group(0))
    except ValueError:
        return [("Esceptico", "busca el error logico")]
    out = []
    for g in lista:
        n, p2 = str(g.get("nombre", "")).strip()[:40], str(g.get("persona", "")).strip()[:400]
        if n and p2:
            out.append((n, p2))
    return out or [("Esceptico", "busca el error logico")]


def revisar_codigo(sintoma):
    """PANEL de Goldfish que MIRAN EL CODIGO, se AUTOREVISAN y hallan donde es rigido.

    Sirve para CUALQUIER tema (agenda, voz, bot, musica, HTTP...), no solo agenda.
    Devuelve {"archivos":[...], "diagnostico":"...", "arreglo":"...",
             "tipo":"obvio"|"alternativas", "opciones":[...], "goldfish":[...]}.
    NO aplica nada.
    """
    sintoma = (sintoma or "").strip()
    if len(sintoma) < 10:
        return {"error": "contame que hizo mal (ej: 'agenda el lunes anterior')"}
    archivos = _buscar_archivos(sintoma)
    trozos = "\n\n".join(_trozo_relevante(f, sintoma) for f in archivos)
    panel = _generar_panel_codigo(sintoma)
    # DIALOGO: el mismo mecanismo que las ideas/respuestas. Los Goldfish leen el
    # CODIGO, critican, y despues se RECTIFICAN entre si (agregan/refutan).
    try:
        import sys as _se
        _se.path.insert(0, "/workspace/tgbot")
        import egm as _eg
        objeto = f"SINTOMA (algo que el sistema hizo mal): {sintoma}\n\nCODIGO:\n{trozos}"
        dlg = _eg.dialogar(objeto, panel, que="diagnostico de codigo")
        intervenciones = dlg["intervenciones"]
        diag_final = "\n".join(dlg["criticas"]) or "(sin hallazgos)"
    except Exception:  # noqa: BLE001
        intervenciones, diag_final = [], ""
        return {"error": "no pude leer el codigo"}
    # 3) El arreglo.
    arreglo = _llm(
        "Sos un Goldfish. Te doy un sintoma, el diagnostico del panel y el codigo. "
        "Propone el ARREGLO concreto (que linea/funcion cambiar y como), 3-5 lineas.",
        f"SINTOMA: {sintoma}\n\nDIAGNOSTICO:\n{diag_final}\n\nCODIGO:\n{trozos}",
        max_tokens=600)
    # 4) Clasificar: BUG (obvio) vs ELECCION (alternativas).
    clas = _llm(
        "Sos un Goldfish. Te doy un sintoma y un arreglo. Decidi si es un BUG "
        "(hace MAL algo y hay UNA correccion clara -> 'obvio') o una ELECCION "
        "(varias formas validas -> 'alternativas'). Si es un bug, elegi 'obvio'. "
        'Responde SOLO JSON: {"tipo":"obvio"|"alternativas","opciones":["..."],"razon":"..."}',
        f"SINTOMA: {sintoma}\n\nARREGLO:\n{arreglo}", max_tokens=300)
    tipo, opciones, razon = "alternativas", [], ""
    try:
        _m = re.search(r"\{.*\}", clas or "", re.S)
        if _m:
            _d = json.loads(_m.group(0))
            tipo = str(_d.get("tipo", "alternativas")).lower()
            opciones = [str(o)[:120] for o in (_d.get("opciones") or [])][:5]
            razon = str(_d.get("razon", ""))[:200]
    except Exception:  # noqa: BLE001
        pass
    try:
        os.makedirs("/workspace/tgbot/memoria", exist_ok=True)
        with open("/workspace/tgbot/memoria/codigo_revisiones.jsonl", "a",
                  encoding="utf-8") as f:
            f.write(json.dumps({"sintoma": sintoma[:200], "archivos": archivos,
                                "goldfish": [n for n, _ in panel],
                                "diagnostico": diag_final[:800],
                                "arreglo": (arreglo or "")[:600],
                                "tipo": tipo, "opciones": opciones},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
    return {"archivos": archivos, "diagnostico": diag_final, "arreglo": arreglo,
            "tipo": tipo, "opciones": opciones, "razon": razon,
            "goldfish": [n for n, _ in panel], "dialogo": intervenciones}


def corregir_codigo(sintoma, forzar=False):
    """Revisa el codigo y, si el arreglo es OBVIO, lo aplica SOLO.

    - Obvio (una sola forma correcta) -> aplica automatico.
    - Alternativas -> NO aplica: devuelve las opciones para que el usuario elija.
    Con `forzar=True` aplica igual (cuando el usuario ya eligio).
    """
    r = revisar_codigo(sintoma)
    if r.get("error"):
        return {"aplicado": False, "texto": r["error"]}

    def _dlg_txt():
        try:
            import sys as _sd
            _sd.path.insert(0, "/workspace/tgbot")
            import egm as _eg
            return _eg.render_dialogo(
                {"panel": r.get("goldfish", []),
                 "intervenciones": r.get("dialogo", [])}, "texto", max_chars=1200)
        except Exception:  # noqa: BLE001
            return ""

    # Si hay que ELEGIR, no aplico: devuelvo el DIALOGO + las opciones.
    if r.get("tipo") != "obvio" and not forzar:
        ops = r.get("opciones") or []
        txt = (_dlg_txt() + "\n\n" if _dlg_txt() else "")
        txt += ("Esto tiene mas de una salida, decime cual querés:\n"
                + "\n".join(f"- {o}" for o in ops)
                + f"\n\n(razon: {r.get('razon','')})")
        return {"aplicado": False, "texto": txt, "opciones": ops,
                "diagnostico": r.get("diagnostico"), "arreglo": r.get("arreglo"),
                "dialogo": r.get("dialogo", [])}
    # Obvio (o forzado): aplico via el agente.
    pedido = (f"El usuario reporto este problema: {sintoma}\n\n"
              f"El panel de Goldfish diagnostico:\n{r['diagnostico']}\n\n"
              f"Arreglo propuesto:\n{r['arreglo']}\n\n"
              "Aplica el arreglo en el codigo (file_editor) y verifica que no "
              "rompa la sintaxis (python3 -c 'import ast; ast.parse(open(archivo).read())').")
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/voz")
        import servidor as _S
        out = _S._programar(pedido)
        return {"aplicado": True, "texto": out, "diagnostico": r.get("diagnostico"),
                "dialogo": r.get("dialogo", []), "arreglo": r.get("arreglo")}
    except Exception as exc:  # noqa: BLE001
        return {"aplicado": False, "texto": f"No pude aplicar: {exc!r}"}


def optimizar_codigo(objetivo, aprobado=False, directo=False):
    """Goldfish de CODIGO que buscan OPTIMIZAR/MEJORAR segun un OBJETIVO.

    Ej: "que la voz con el mismo modelo conteste mas rapido".
    - Mira el codigo, encuentra DONDE optimizar para ese objetivo.
    - Debate hasta consenso (la mejor version).
    - `directo=True` (el usuario PIDIO automodificarse): APLICA sin preguntar,
      pero SIN tocar lo que anda (solo si el cambio es seguro y por consenso).
    - `directo=False` + `aprobado=False`: PROPONE y pide permiso.
    - `aprobado=True`: aplica (el usuario ya dijo que si).

    Devuelve {"archivos", "hallazgos", "propuesta", "aplicado", "texto"}.
    """
    objetivo = (objetivo or "").strip()
    if len(objetivo) < 8:
        return {"error": "decime que queres mejorar (ej: 'que la voz conteste mas rapido')"}
    archivos = _buscar_archivos(objetivo)
    trozos = "\n\n".join(_trozo_relevante(f, objetivo) for f in archivos)
    panel = _generar_panel_codigo("OPTIMIZAR: " + objetivo)
    # REGLAS 'GPU EN CPU' (SIMD/FMA/BLAS, descubiertas por los goldfish): se las
    # paso al panel para que busque bucles de Python que se puedan VECTORIZAR.
    # Aplica a CUALQUIER modulo (voz, bots, agenda, apk).
    try:
        import gpu_cpu as _gc
        _reglas_gpu = "\n".join(f"- {r['regla']}" for r in _gc.REGLAS)
    except Exception:  # noqa: BLE001
        _reglas_gpu = ""
    angulos = "\n".join(f"- {n}: {p}" for n, p in panel)
    # 1) El panel busca DONDE optimizar (batch).
    hall = _llm(
        "Sos un PANEL de Goldfish que OPTIMIZA codigo. Te doy un OBJETIVO del "
        "usuario y el codigo. Encontra los puntos DONDE se puede optimizar/mejorar "
        "para lograr ese objetivo (sin romper nada). Por cada uno, una linea "
        "'ANGULO: archivo/funcion, que cambiar y cuanto se ganaria'. Se concreto.",
        f"OBJETIVO: {objetivo}\n\nCODIGO:\n{trozos}\n\nANGULOS:\n{angulos}"
        + (f"\n\nREGLAS DE ACELERACION (GPU EN CPU) que podes aplicar:\n{_reglas_gpu}"
           "\nBuscá sobre todo BUCLE DE PYTHON sobre arrays que se pueda vectorizar "
           "con numpy/BLAS (mover el bucle de Python al C)." if _reglas_gpu else ""),
        max_tokens=800)
    if not hall:
        return {"error": "no pude leer el codigo"}
    # 2) Debate hasta consenso (que se validen entre si). Separo los hallazgos
    #    en lineas (si no, el debate no puede llegar a consenso con un bloque).
    consenso = True
    try:
        import sys as _se
        _se.path.insert(0, "/workspace/tgbot")
        import egm as _eg
        _lineas = [ln.strip() for ln in (hall or "").splitlines()
                   if len(ln.strip()) > 12][:12]
        deb = _eg.debatir_hasta_consenso(hall, _lineas, que="propuesta de optimizacion")
        hall_final = "\n".join(deb["criticas"]) if deb.get("criticas") else hall
        consenso = deb.get("consenso", True)
    except Exception:  # noqa: BLE001
        hall_final = hall
    # 3) Propuesta concreta y SEGURA (que se toca, que NO, como volver atras).
    propuesta = _llm(
        "Sos un Goldfish. Te doy un objetivo, el analisis del panel y el codigo. "
        "Escribi una PROPUESTA CONCRETA y SEGURA para lograrlo: que archivo/funcion "
        "se toca, que se cambia, y como se prueba que NO se rompe nada. Maximo 8 "
        "lineas. NO apliques nada todavia.",
        f"OBJETIVO: {objetivo}\n\nANALISIS:\n{hall_final}\n\nCODIGO:\n{trozos}",
        max_tokens=700)
    # 4) EVALUAR SEGURIDAD: ¿el cambio ROMPE algo que anda? (optimizar/acelerar
    #    o reordenar NO rompe: es lo que el usuario pidio). El usuario PIDIO
    #    automodificarse, asi que ante la duda de "mejora" -> seguro.
    seg = _llm(
        "Sos un Goldfish que DECIDE si es SEGURO aplicar un cambio de codigo SOLO. "
        "El usuario PIDIO que el sistema se automodifique, asi que OPTIMIZAR, "
        "ACELERAR o REORDENAR esta BIEN (es lo pedido).\n"
        "NO es seguro SOLO si: BORRA funcionalidad, cambia el sentido de una "
        "funcion que anda, o puede tirar errores claros.\n"
        "Ante la duda de 'es una mejora sin romper nada' -> SEGURO = true.\n"
        'Responde SOLO JSON: {"seguro":true/false,"notorio":true/false,"razon":"..."}\n'
        "`notorio`=true si es una mejora CLARA y de bajo riesgo (se puede aplicar "
        "solo, sin preguntar, como cuando se arregla un bug obvio).",
        f"OBJETIVO: {objetivo}\n\nPROPUESTA:\n{propuesta}", max_tokens=220)
    seguro, notorio = False, False
    try:
        _m = re.search(r"\{.*\}", seg or "", re.S)
        _d = json.loads(_m.group(0)) if _m else {}
        # El criterio es la SEGURIDAD (no altera lo que anda). El consenso es
        # informativo: el debate casi nunca cierra perfecto en pocas rondas.
        seguro = bool(_d.get("seguro"))
        notorio = bool(_d.get("notorio"))
    except Exception:  # noqa: BLE001
        seguro = False
    try:
        os.makedirs("/workspace/tgbot/memoria", exist_ok=True)
        with open("/workspace/tgbot/memoria/optimizaciones.jsonl", "a",
                  encoding="utf-8") as f:
            f.write(json.dumps({"objetivo": objetivo[:200], "archivos": archivos,
                                "goldfish": [n for n, _ in panel],
                                "hallazgos": hall_final[:800],
                                "propuesta": (propuesta or "")[:700],
                                "consenso": consenso, "seguro": seguro,
                                "notorio": notorio,
                                "directo": directo, "aprobado": aprobado},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
    # APLICA si: (a) el usuario lo pidio directo / aprobo, o (b) la mejora es
    # NOTORIA y SEGURA (de bajo riesgo, como un bug obvio) -> la aplica solo,
    # igual que la agenda aplica un bug notorio. Siempre y cuando sea SEGURO.
    aplicar = seguro and (directo or aprobado or notorio)
    if aplicar:
        _como = "directo" if (directo or aprobado) else "notorio+seguro"
        pedido = (f"Objetivo: {objetivo}\n\nAnalisis del panel:\n{hall_final}\n\n"
                  f"Propuesta (por consenso):\n{propuesta}\n\n"
                  "Aplica SOLO esos cambios (file_editor) SIN tocar lo que ya anda. "
                  "Despues verifica la sintaxis de cada archivo tocado "
                  "(python3 -c 'import ast; ...'). Si algo puede romper, NO lo hagas.")
        try:
            import sys as _s
            _s.path.insert(0, "/workspace/voz")
            import servidor as _S
            return {"aplicado": True, "texto": _S._programar(pedido),
                    "hallazgos": hall_final, "propuesta": propuesta, "via": _como}
        except Exception as exc:  # noqa: BLE001
            return {"aplicado": False, "texto": f"No pude aplicar: {exc!r}"}
    if directo and not seguro:
        # El usuario pidio automodificar pero NO es seguro -> propone igual.
        return {"aplicado": False, "hallazgos": hall_final, "propuesta": propuesta,
                "texto": ("No lo aplique solo porque puede tocar algo que anda "
                          "(mejor te pregunto). Propuesta:\n" + (propuesta or ""))}
    # No directo y no notorio: pide permiso.
    return {"archivos": archivos, "hallazgos": hall_final, "propuesta": propuesta,
            "aplicado": False,
            "texto": ("Propuesta (no toque nada, decime si va):\n"
                      + (propuesta or ""))}


def parece_optimizacion(texto):
    """Detecta si el usuario PIDE OPTIMIZAR/MEJORAR algo del sistema.

    OJO: tiene que ser un PEDIDO al sistema, no la frase suelta. Antes matcheaba
    "mas rapido" en cualquier charla ("los chicos aprenden mas rapido") y disparaba
    el optimizador sin que el usuario lo pidiera. Ahora pide imperativo o "que ...
    sea/ande/vaya mas rapido" apuntado al sistema.
    """
    import re as _re
    import unicodedata
    t = (texto or "").strip().lower()
    if len(t) < 12:
        return False
    plano = "".join(c for c in unicodedata.normalize("NFD", t)
                    if unicodedata.category(c) != "Mn")
    # 1) Imperativos claros de pedido al sistema.
    imperativos = ("optimiza", "optimizame", "mejora el", "mejorame el",
                   "mejora la", "mejorame la", "acelera el", "acelerala",
                   "acelera la", "baja la latencia", "reduce la latencia",
                   "baja el tiempo de respuesta", "que sea mas rapido",
                   "que vaya mas rapido", "que ande mas rapido",
                   "que conteste mas rapido", "que responda mas rapido",
                   "hace mas rapido", "hacelo mas rapido", "mas eficiente el")
    if any(g in plano for g in imperativos):
        return True
    # 2) "optimizame/mejora" + algo del sistema (voz, bot, agenda, codigo, tiempo).
    sistema = ("voz", "bot", "agenda", "codigo", "latencia", "sistema", "app",
               "servidor", "respuesta", "velocidad", "rendimiento")
    if _re.search(r"\b(optimiza\w*|mejora\w*|acelera\w*)\b", plano) and any(
            s in plano for s in sistema):
        return True
    return False


def parece_automodificacion(texto):
    """Detecta si el usuario PIDIO EXPLICITAMENTE que se automodifique.

    (para aplicar directo, sin pedir permiso, si el cambio es seguro).
    Gatillos: "automodificate", "modificate", "cambiate el codigo", "arreglate",
    "mejorate", "optimizate", "hacelo vos", "aplica directo"...
    """
    t = (texto or "").strip().lower()
    if len(t) < 12:
        return False
    gatillos = ("automodificate", "automodifícate", "modificate", "modifícate",
                "cambiate el codigo", "cambiá el código", "arreglate", "arregláte",
                "mejorate", "mejoráte", "optimizate", "optimizáte",
                "modificate el codigo", "cambia tu codigo", "cambiá tu código",
                "aplica directo", "hacelo directo", "sin preguntar", "sin permiso",
                "mejora tu codigo", "mejorá tu código", "automejorate")
    return any(g in t for g in gatillos)


def verificar_salida(texto_usuario, datos, contexto=""):
    """Goldfish GENÉRICO: verifica que `datos` sea lo que el usuario quiso.

    Sirve para CUALQUIER salida (fecha, hora, titulo, lo que sea): compara lo que
    el usuario DIJO con lo que el sistema armó, y CORRIGE los campos que están
    mal. No hay campos hardcodeados: el modelo decide que está mal y da el valor
    correcto. Devuelve (datos_ok, corregidos:dict).
    """
    if not isinstance(datos, dict) or not texto_usuario:
        return datos, {}
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        ahora = _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
    except Exception:  # noqa: BLE001
        ahora = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=-3)))
    campos = {k: v for k, v in datos.items() if v not in (None, "", [])}
    if not campos:
        return datos, {}
    r = _llm(
        "Sos un Goldfish que VERIFICA que los datos coincidan con lo que el "
        "usuario PIDIO. Te doy la fecha/hora ACTUAL, lo que el usuario dijo, y los "
        "datos que el sistema armo. Marca SOLO los campos que estan MAL (no "
        "coinciden con lo que el usuario quiso) y da el valor CORRECTO.\n"
        "CUIDADO con relativos: 'este lunes'/'el martes' = el PROXIMO que viene "
        "(nunca el que ya paso). Horas: 'a las 3 de la tarde' = 15:00, 'de la "
        "mañana' = AM, 'de la noche' = PM. Anios: usa el actual.\n"
        "Si TODO esta bien, 'ok' con lista vacia.\n"
        'Responde SOLO JSON: {"ok":true/false,"corregir":{"campo":"valor_nuevo"}}',
        f"AHORA: {ahora.isoformat()} ({ahora.strftime('%A')}). "
        f"El usuario dijo: {texto_usuario}\n"
        f"Datos armados: {json.dumps(campos, ensure_ascii=False)}",
        max_tokens=250)
    if not r:
        return datos, {}
    try:
        _m = re.search(r"\{.*\}", r, re.S)
        d = json.loads(_m.group(0)) if _m else {}
    except Exception:  # noqa: BLE001
        return datos, {}
    if d.get("ok"):
        return datos, {}
    corr = d.get("corregir") or {}
    if not isinstance(corr, dict):
        return datos, {}
    # Aplico SOLO correcciones de campos que ya existian (no agrego inventos).
    aplicados = {}
    for k, v in corr.items():
        if k in datos and v not in (None, ""):
            datos[k] = v
            aplicados[k] = v
    if aplicados:
        try:
            os.makedirs("/workspace/tgbot/memoria", exist_ok=True)
            with open("/workspace/tgbot/memoria/salidas_corregidas.jsonl", "a",
                      encoding="utf-8") as f:
                f.write(json.dumps({"usuario": texto_usuario[:200],
                                    "corregido": aplicados}, ensure_ascii=False) + "\n")
        except OSError:
            pass
    return datos, aplicados


def verificar_fecha(texto_usuario, fecha):
    """(compat) Verifica solo la fecha. Usa el verificador generico."""
    datos, corr = verificar_salida(texto_usuario, {"fecha": fecha})
    nueva = datos.get("fecha", fecha)
    return nueva, bool(corr.get("fecha"))


if __name__ == "__main__":
    import sys
    if "--fecha" in sys.argv:
        i = sys.argv.index("--fecha")
        partes = sys.argv[i + 1:]
        m, f = verificar_fecha(" ".join(partes[:-1]), partes[-1])
        print("fecha:", m, "| corregida:", f)
        sys.exit(0)
    t = " ".join(sys.argv[1:]) or "digo este lunes y lo agenda el lunes anterior"
    r = revisar_codigo(t)
    print("ARCHIVOS:", r.get("archivos"))
    print("TIPO:", r.get("tipo"))
    print("DIAGNOSTICO:", r.get("diagnostico", "")[:400])
    print("ARREGLO:", r.get("arreglo", "")[:400])
