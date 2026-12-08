"""Patron ELEPHANT-GOLDFISH (EGM) aplicado a Vera.

Tomado del plugin oficial de Google (github.com/google/elephant-goldfish-model).
La idea: **Elephant** acumula el contexto y arma la respuesta; **Goldfish** la
revisa SIN el historial (ojos frescos) y marca los supuestos que se colaron.

Como lo aplicamos a Vera (bot de charla, no agente de codigo):
- ANTES de mandar una respuesta importante, un "Goldfish" la critica con ojos
  frescos (sin el historial) y, si encuentra un supuesto flojo, se corrige.
- Se usa en respuestas LARGAS o delicadas (agenda, consejos, pedidos), no en un "hola".

Diferencia con `abstraer`/`mejora`: esos APRENDEN. Este CRITICA en el momento.
"""
import concurrent.futures as _cf
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
EGM_LOG = os.path.join(BASE, "egm_revisiones.jsonl")

# Personas del EGM (adaptadas a un bot de voz). La clave de todas: "Goldfish
# isolation" -> opinan SIN el historial, como alguien recien llegado.
_PERSONAS = {
    "comprension": (
        "Sos un LECTOR NUEVO (Goldfish) que recien llega. No sabes nada previo. "
        "Lee la respuesta de Vera y marca lo que NO se entiende sin contexto: "
        "referencias vagas, supuestos no dichos, datos que faltan."
    ),
    "critica": (
        "Sos un CRITICO HOSTIL (Goldfish). Desconfias de las afirmaciones sin "
        "prueba. Mira la respuesta y busca: datos inventados, promesas que no se "
        "pueden cumplir, riesgos que no se mencionan."
    ),
    "zoom_out": (
        "Sos un ARQUITECTO ESCEPTICO (Goldfish) que mira desde arriba. Busca: "
        "respuestas largas de mas, vueltas innecesarias, algo que se podria "
        "decir en una frase. Pensa en simple."
    ),
}


_CACHE_LLM = {}          # cache de respuestas (ahorra tokens/requests)
_CACHE_MAX = 400


def _llm(sistema, user, max_tokens=250):
    import urllib.request
    # BATCH/CACHE: si ya pedimos EXACTAMENTE lo mismo, devolvemos lo guardado.
    # Ahorra tokens y requests (ej: reintentos, mismos prompts de panel).
    clave = (sistema[:400], user[:800], max_tokens)
    if clave in _CACHE_LLM:
        return _CACHE_LLM[clave]
    key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not key:
        try:
            with open("/workspace/.env.voz", encoding="utf-8") as fh:
                lineas = fh.readlines()
            for ln in lineas:
                ln = ln.strip()
                if ln.startswith("export "):
                    ln = ln[7:]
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
        with urllib.request.urlopen(req, timeout=45) as r:
            resp = (json.loads(r.read().decode())["choices"][0]
                    ["message"].get("content") or "").strip()
        if len(_CACHE_LLM) > _CACHE_MAX:
            _CACHE_LLM.clear()
        _CACHE_LLM[clave] = resp
        return resp
    except Exception as exc:  # noqa: BLE001
        print(f"  [egm] llm fallo: {exc!r}")
        return None


def _material_para(asunto, extra=""):
    """Material de apoyo para el asunto: fuentes de expertos de la universidad."""
    try:
        import universidad
        pistas = universidad.pistas(asunto)
        if pistas:
            return asunto, (pistas + "\n" + (extra or ""))[:2000]
    except Exception:  # noqa: BLE001
        pass
    return asunto, extra


def _generar_goldfish(asunto, extra="", material="", n=5):
    """GOLDFISH ESPONTANEOS: nombres y angulos que surgen del asunto.

    Se guia por las FUENTES DE EXPERTOS de la universidad (no por lo generico).
    Devuelve [(nombre, persona), ...] o [] si el modelo no puede.
    """
    _tema, material = _material_para(asunto, material)
    sistema = (
        "Sos el ELEFANTE de Google (Elephant-Goldfish). Inventá %d GOLDFISH "
        "DIFERENTES para revisar el asunto: cada uno con un NOMBRE corto que "
        "describa su angulo (no 'Experto 1') y una PERSONA de una linea con su "
        "especialidad concreta. Guiate por las FUENTES DE EXPERTOS: los angulos "
        "tienen que ser especificos del tema, no genericos. "
        "Devolve solo lineas 'NOMBRE | persona', sin numerar." % n)
    try:
        salida = _llm(sistema, "ASUNTO: %s\n\nFUENTES DE EXPERTOS:\n%s"
                      % (asunto, (material or "")[:1500]), max_tokens=500)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for linea in (salida or "").splitlines():
        linea = linea.strip().lstrip("-*• ").strip()
        if "|" not in linea:
            continue
        nombre, persona = [x.strip() for x in linea.split("|", 1)]
        if 2 <= len(nombre) <= 40 and len(persona) > 8:
            out.append((nombre[:40], persona[:200]))
        if len(out) >= n:
            break
    return out


def _llm_batch(consultas, max_tokens=250, tandas=2):
    """BATCH: corre VARIAS consultas (sistema, user) en PARALELO. Ahorra tiempo.

    Si hay tope de requests, los que fallan se reintentan en tandas mas chicas
    (el pedido se completa igual).
    """
    import time
    if not consultas:
        return []
    if len(consultas) == 1:
        return [_llm(consultas[0][0], consultas[0][1], max_tokens)]
    respuestas = _en_paralelo(lambda c: _llm(c[0], c[1], max_tokens),
                              list(consultas))
    faltan = [i for i, r in enumerate(respuestas) if not r]
    for ronda in range(max(0, tandas)):
        if not faltan:
            break
        time.sleep(1.0 * (ronda + 1))
        for i in faltan:
            respuestas[i] = _llm(consultas[i][0], consultas[i][1], max_tokens)
        faltan = [i for i in faltan if not respuestas[i]]
    return respuestas


def _criticar_batch(texto, respuesta, panel):
    """BATCH: UN solo llamado critica desde TODOS los angulos del panel.

    En vez de N llamadas (una por Goldfish), le pido al modelo que haga de todo
    el panel junto y devuelva una critica por cada angulo. Mismo resultado,
    **1 llamada** en vez de N -> mucho menos latencia y tokens.
    """
    if not panel:
        return []
    angulos = "\n".join(f"- {n}: {p}" for n, p in panel)
    r = _llm(
        "Sos un PANEL de revisores (Goldfish) con OJOS FRESCOS (sin historial). "
        "Te doy una respuesta y la lista de angulos a revisar. Critica la "
        "respuesta DESDE TODOS esos angulos a la vez. Por cada angulo donde HAYA "
        "un problema, una linea EXACTA asi: 'ANGULO: <problema>'. Si un angulo no "
        "tiene nada, saltealo. No inventes problemas. Se breve (1 linea por angulo).",
        f"Lo que pidio el usuario: {texto}\n\nRespuesta a revisar:\n{respuesta}\n\n"
        f"ANGULOS A REVISAR:\n{angulos}",
        max_tokens=800)
    if not r:
        return []
    out = []
    for ln in r.splitlines():
        ln = ln.strip().lstrip("-*• ").strip()
        if len(ln) > 6 and ":" in ln:
            out.append(f"[{ln[:200]}")
        elif len(ln) > 6:
            out.append(f"[panel] {ln[:200]}")
    return out


def _criticar_batch_idea(idea, panel):
    """BATCH: UN llamado critica la IDEA desde todos los angulos del panel."""
    if not panel:
        return []
    angulos = "\n".join(f"- {n}: {p}" for n, p in panel)
    r = _llm(
        "Sos un PANEL de revisores (Goldfish) con OJOS FRESCOS. Te doy una IDEA "
        "del usuario y los angulos a revisar. Critica la idea DESDE TODOS esos "
        "angulos (no lo animes: busca el pelo al huevo). Por cada angulo con un "
        "problema, una linea EXACTA: 'ANGULO: <supuesto flojo, riesgo o hueco>'. "
        "Si un angulo no tiene nada, saltealo. Breve (1 linea por angulo).",
        f"LA IDEA DEL USUARIO:\n{idea}\n\nANGULOS:\n{angulos}", max_tokens=900)
    if not r:
        return []
    out = []
    for ln in r.splitlines():
        ln = ln.strip().lstrip("-*• ").strip()
        if len(ln) < 7:
            continue
        if ":" in ln:
            nom, txt = ln.split(":", 1)
            out.append({"goldfish": nom.strip()[:40], "critica": txt.strip()[:400]})
        else:
            out.append({"goldfish": "panel", "critica": ln[:400]})
    return out


def _en_paralelo(func, items, max_obreros=8):
    """Corre `func` sobre cada item EN PARALELO, conservando el orden.

    Sin tope de Goldfish, un panel grande = muchos `_llm` seguidos -> latencia.
    Los criticos son independientes entre si (ojos frescos, no se leen todavia),
    asi que van en paralelo: mismo resultado, mucho menos tiempo. El DEBATE sigue
    siendo secuencial (depende de que ya esten todas las criticas).
    """
    if not items:
        return []
    if len(items) == 1:
        return [func(items[0])]
    with _cf.ThreadPoolExecutor(max_workers=min(max_obreros, len(items))) as ex:
        futuros = [ex.submit(func, it) for it in items]
        return [f.result() for f in futuros]


def _vale_revisar(texto, respuesta):
    """Solo revisa respuestas que valen la pena (largas o delicadas)."""
    if not respuesta or len(respuesta) < 100:
        return False
    t = (texto or "").lower()
    claves = ("agenda", "turno", "anota", "recorda", "recordá", "llamame",
              "consejo", "que hago", "como hago", "buscame", "busca", "hacer",
              "mañana", "manana", "tengo")
    return any(k in t for k in claves) or len(respuesta) > 150


def revisar(texto, respuesta):
    """GOLDFISH: critica la respuesta con ojos frescos. Devuelve (nueva, criticas).

    Si el Goldfish encuentra un problema REAL, devuelve una respuesta corregida.
    Si no, devuelve la misma. `criticas` es la lista de lo que encontro.
    """
    if not _vale_revisar(texto, respuesta):
        return respuesta, []
    criticas = []
    for nombre, persona in _PERSONAS.items():
        r = _llm(
            persona + "\n\nResponde en 1-2 lineas. Si NO hay problema, responde "
            "exactamente 'OK'. Si HAY, decime el problema en una linea.",
            f"Lo que pidio el usuario: {texto}\n\nRespuesta de Vera:\n{respuesta}")
        if r and r.strip().upper() != "OK" and len(r.strip()) > 5:
            criticas.append(f"[{nombre}] {r.strip()[:200]}")
    if not criticas:
        return respuesta, []
    corregida = _llm(
        "Sos Vera (argentina, rioplatense, corta). Te doy tu respuesta y las "
        "criticas de un revisor con ojos frescos. Reescribi la respuesta "
        "corrigiendo SOLO lo que haga falta. Si las criticas no aplican, deja "
        "igual. Responde SOLO la respuesta final, corta, sin explicar.",
        f"Respuesta original:\n{respuesta}\n\nCriticas:\n" + "\n".join(criticas))
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(EGM_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "pedido": texto[:200],
                                "original": respuesta[:300], "criticas": criticas,
                                "corregida": (corregida or "")[:300]},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
    if corregida and 10 < len(corregida) < len(respuesta) * 2:
        return corregida.strip(), criticas
    return respuesta, criticas


def criticar_idea(idea, cuantos=3):
    """GOLDFISH que critican TU idea (no una respuesta de Vera).

    El usuario tira una idea/plan/proyecto y el sistema arma un panel de
    criticos que la destripan con respeto: supuestos flojos, riesgos, huecos.
    Devuelve {"panel":[...], "criticas":[...], "preguntas":[...]}.
    """
    idea = (idea or "").strip()
    if len(idea) < 15:
        return {"error": "contame un poco mas de la idea (2-3 lineas)"}
    panel = _generar_goldfish(
        "una IDEA del usuario (criticar la idea, no una respuesta)", idea)

    # El DIALOGO: critican y se RECTIFICAN entre si (mismo mecanismo que el codigo).
    dlg = dialogar(idea, panel, que="idea")

    def _hacer_consenso():
        # CONSENSO: de las criticas en pie saco el acuerdo final (el "filtro").
        return consensuar(idea, dlg, que="idea")

    def _hacer_preguntas():
        rp = _llm(
            "Sos un Goldfish. Te doy una idea del usuario y las criticas que ya "
            "recibio. Escribi 3 PREGUNTAS concretas que la idea NO responde y que "
            "hay que contestar antes de arrancar. Una por linea, empezando con '- '.",
            f"IDEA:\n{idea}\n\nCriticas:\n" + "\n".join(dlg.get("criticas", [])),
            max_tokens=250)
        if not rp:
            return []
        return [ln.strip()[2:].strip() for ln in rp.splitlines()
                if ln.strip().startswith("- ")]

    # BATCH: el consenso y las preguntas NO dependen entre si -> en PARALELO.
    cons, preguntas = _en_paralelo(lambda f: f(), [_hacer_consenso, _hacer_preguntas])

    criticas = []
    for it in dlg["intervenciones"]:
        if it["tipo"] == "critica":
            criticas.append({"goldfish": it["goldfish"], "critica": it["texto"]})
    # Los aportes/rectificaciones del debate se muestran como criticas tambien.
    for it in dlg["intervenciones"]:
        if it["tipo"] != "critica":
            criticas.append({"goldfish": it["goldfish"],
                             "critica": f"({it['tipo']}) {it['texto']}"})
    try:
        import mejora as _mej
        _mej._agregar_leccion("- (Goldfish, idea) El usuario piensa: " + idea[:150])
    except Exception:  # noqa: BLE001
        pass
    return {"panel": dlg["panel"], "criticas": criticas, "preguntas": preguntas,
            "dialogo": dlg["intervenciones"], "rondas": dlg["rondas"],
            "consenso": cons}


def parece_idea(texto):
    """Detecta si el usuario esta TIRANDO UNA IDEA (para criticarla sin comando).

    No es por palabras clave rigidas: mira si el texto describe un plan/proyecto/
    idea propia (varios de: 'quiero', 'voy a', 'mi idea', 'estoy pensando',
    'que te parece si', 'se me ocurre'...). Devuelve True/False.
    """
    t = (texto or "").strip().lower()
    if len(t) < 30:
        return False
    gatillos = ("quiero hacer", "quiero armar", "quiero crear", "quiero lanzar",
                "voy a hacer", "voy a armar", "voy a crear", "estoy pensando",
                "se me ocurre", "mi idea es", "mi plan es", "que te parece si",
                "tengo una idea", "podriamos hacer", "podríamos hacer",
                "quiero empezar", "quiero montar", "quiero invertir en",
                "me conviene", "vale la pena", "como ves", "cómo ves",
                # Pedidos de OPINION sobre CUALQUIER tema (politica, etc.).
                "que opinas de", "qué opinás de", "que opina de", "que pensas de",
                "qué pensás de", "que piensas de", "tu opinion sobre",
                "tu opinión sobre", "que opinas sobre", "qué opinás sobre")
    return any(g in t for g in gatillos)


if __name__ == "__main__":
    import sys
    if "--idea" in sys.argv:
        i = sys.argv.index("--idea")
        r = criticar_idea(" ".join(sys.argv[i + 1:]))
        print("PANEL:", r.get("panel"))
        for c in r.get("criticas", []):
            print(f"  [{c['goldfish']}] {c['critica'][:150]}")
        print("PREGUNTAS:")
        for p in r.get("preguntas", []):
            print("  -", p[:120])
        sys.exit(0)
    if "--ver" in sys.argv:
        try:
            for ln in open(EGM_LOG, encoding="utf-8").read().splitlines()[-5:]:
                d = json.loads(ln)
                print("PEDIDO:", d["pedido"][:60])
                for c in d["criticas"]:
                    print("   critica:", c[:90])
        except OSError:
            print("(sin revisiones todavia)")
    else:
        t = " ".join(sys.argv[1:]) or "que tengo que hacer mañana"
        print(revisar(t, "Mañana tenes el coloquio a las 16. Anda preparando."))
