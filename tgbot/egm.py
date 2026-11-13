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


def _llm(sistema, user, max_tokens=250):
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
        with urllib.request.urlopen(req, timeout=45) as r:
            return (json.loads(r.read().decode())["choices"][0]
                    ["message"].get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print(f"  [egm] llm fallo: {exc!r}")
        return None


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


def _generar_goldfish(texto, respuesta):
    """El ELEPHANT arma los Goldfish que hagan falta PARA ESTE pedido.

    No hay lista fija: el modelo decide cuantos criticos necesita y de que tipo,
    segun lo que haya que revisar. Devuelve [(nombre, persona), ...].
    """
    r = _llm(
        "Sos el ELEPHANT (el que tiene el contexto). Vas a armar el PANEL de "
        "revisores (Goldfish) para criticar una respuesta. Cada Goldfish es un "
        "especialista distinto, con OJOS FRESCOS (sin historial).\n"
        "Arma TODOS los revisores que hagan falta para cubrir el tema a fondo "
        "(los que necesite, sin tope; tipico 3-8). Cuanto mas complejo el tema, "
        "mas revisores. Ejemplos: critico, lector nuevo, esceptico, experto en "
        "agenda, psicologo, experto en plata, abogado, medico, verificador de "
        "datos, experto en seguridad, UX, costos, legal.\n"
        "Responde SOLO un JSON: [{\"nombre\":\"...\",\"persona\":\"que mira y "
        "que busca, en 1 linea\"}, ...]",
        f"Pedido del usuario: {texto}\n\nRespuesta a revisar:\n{respuesta}",
        max_tokens=900)
    if not r:
        return list(_PERSONAS.items())
    m = re.search(r"\[.*\]", r, re.S)
    if not m:
        return list(_PERSONAS.items())
    try:
        lista = json.loads(m.group(0))
    except ValueError:
        return list(_PERSONAS.items())
    out = []
    for g in lista:
        nom = str(g.get("nombre", "")).strip()[:40]
        per = str(g.get("persona", "")).strip()[:400]
        if nom and per:
            out.append((nom, per))
    return out or list(_PERSONAS.items())


def _debatir(texto, respuesta, criticas):
    """Los Goldfish se LEEN entre si y suman (o se refutan). Devuelve criticas extra."""
    if not criticas:
        return []
    r = _llm(
        "Sos un Goldfish. Otros Goldfish ya criticaron una respuesta. Lee sus "
        "criticas y agrega SOLO lo que NADIE dijo y que sea importante. Si ya "
        "esta todo cubierto, responde exactamente 'NADA'. Si aportas algo, una "
        "linea por critica nueva, empezando con '- '.",
        f"Respuesta:\n{respuesta}\n\nCriticas de los otros:\n" + "\n".join(criticas),
        max_tokens=250)
    if not r or "NADA" in r.strip().upper()[:20]:
        return []
    return [ln.strip()[2:].strip() for ln in r.splitlines()
            if ln.strip().startswith("- ") and len(ln.strip()) > 5]


def revisar(texto, respuesta, goldfish=None):
    """GOLDFISH: un PANEL de criticos revisa con ojos frescos. Devuelve (nueva, criticas).

    - Los Goldfish los GENERA el Elephant segun el pedido (no hay lista fija).
    - Despues DEBATEN: se leen entre si y suman lo que falte.
    - Si encuentran algo real, Vera corrige. Si no, queda igual.
    """
    if not _vale_revisar(texto, respuesta):
        return respuesta, []
    panel = goldfish if goldfish else _generar_goldfish(texto, respuesta)

    def _criticar_uno(item):
        nombre, persona = item
        r = _llm(
            persona + "\n\nSos un Goldfish con OJOS FRESCOS (no tenes historial). "
            "Responde en 1-2 lineas. Si NO hay problema, responde exactamente "
            "'OK'. Si HAY, decime el problema en una linea.",
            f"Lo que pidio el usuario: {texto}\n\nRespuesta de Vera:\n{respuesta}")
        if r and r.strip().upper() != "OK" and len(r.strip()) > 5:
            return f"[{nombre}] {r.strip()[:200]}"
        return None

    criticas = [c for c in _en_paralelo(_criticar_uno, list(panel)) if c]
    # Los Goldfish DEBATEN (se leen entre si).
    extra = _debatir(texto, respuesta, criticas)
    for e in extra:
        criticas.append(f"[debate] {e[:200]}")
    if not criticas:
        return respuesta, []
    corregida = _llm(
        "Sos Vera (argentina, rioplatense, corta). Te doy tu respuesta y las "
        "criticas de un panel de revisores. Reescribi la respuesta corrigiendo "
        "SOLO lo que haga falta. Si las criticas no aplican, deja igual. "
        "Responde SOLO la respuesta final, corta, sin explicar.",
        f"Respuesta original:\n{respuesta}\n\nCriticas:\n" + "\n".join(criticas))
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(EGM_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "pedido": texto[:200],
                                "goldfish": [n for n, _ in panel],
                                "original": respuesta[:300], "criticas": criticas,
                                "corregida": (corregida or "")[:300]},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
    # ENSEÑA: guardo las criticas como LECCIONES (que la automejora las use).
    try:
        import mejora as _mej
        _mej._agregar_leccion("\n".join(f"- (Goldfish) {c}" for c in criticas))
    except Exception:  # noqa: BLE001
        pass
    # APRENDE: guardo el caso con la correccion del Goldfish.
    try:
        import mejora as _mej
        _mej.registrar("egm", texto,
                       corregida if (corregida and len(corregida) > 10) else respuesta)
    except Exception:  # noqa: BLE001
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

    def _criticar_uno(item):
        nombre, persona = item
        r = _llm(
            persona + "\n\nSos un Goldfish con OJOS FRESCOS. Critica la IDEA del "
            "usuario (no lo animes: busca el pelo al huevo). En 2-3 lineas: el "
            "supuesto flojo, el riesgo, o el hueco que no penso. Si de verdad no "
            "ves nada, responde 'OK'.",
            f"LA IDEA DEL USUARIO:\n{idea}", max_tokens=300)
        if r and r.strip().upper() != "OK" and len(r.strip()) > 5:
            return {"goldfish": nombre, "critica": r.strip()[:400]}
        return None

    criticas = [c for c in _en_paralelo(_criticar_uno, list(panel)) if c]
    txt_criticas = [f"[{c['goldfish']}] {c['critica']}" for c in criticas]

    # El DEBATE y las PREGUNTAS dependen de las criticas, pero NO entre si:
    # van en paralelo (mismo resultado, menos espera).
    def _hacer_debate():
        return _debatir("idea del usuario", idea, txt_criticas)

    def _hacer_preguntas():
        rp = _llm(
            "Sos un Goldfish. Te doy una idea del usuario y las criticas que ya "
            "recibio. Escribi 3 PREGUNTAS concretas que la idea NO responde y que "
            "hay que contestar antes de arrancar. Una por linea, empezando con '- '.",
            f"IDEA:\n{idea}\n\nCriticas:\n" + "\n".join(txt_criticas),
            max_tokens=250)
        if not rp:
            return []
        return [ln.strip()[2:].strip() for ln in rp.splitlines()
                if ln.strip().startswith("- ")]

    extra, preguntas = _en_paralelo(lambda f: f(), [_hacer_debate, _hacer_preguntas])
    for e in extra:
        criticas.append({"goldfish": "debate", "critica": e})
    try:
        import mejora as _mej
        _mej._agregar_leccion("- (Goldfish, idea) El usuario piensa: " + idea[:150])
    except Exception:  # noqa: BLE001
        pass
    return {"panel": [n for n, _ in panel], "criticas": criticas,
            "preguntas": preguntas}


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
                "me conviene", "vale la pena", "como ves", "cómo ves")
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
