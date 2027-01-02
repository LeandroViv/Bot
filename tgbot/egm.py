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
    # ---- AGREGADAS del EGM oficial de Google (agents/*.md) ----
    # Se adaptaron de "revisar codigo" a "revisar lo que Vera le dice a Leandro".
    "catalizador": (
        "Sos un CATALIZADOR INVENTIVO (Goldfish), experto en TRIZ. Buscas los "
        "FALSOS COMPROMISOS: cuando la respuesta dice 'o esto o aquello' (o "
        "rapido o barato, o seguro o comodo) y en realidad hay una tercera "
        "salida. Proponé el camino que resuelve la contradiccion en vez de "
        "elegir un lado. Decí tambien el costo de esa salida."
    ),
    "practico": (
        "Sos un JEFE DE OBRA PRAGMATICO (Goldfish): vos tenes que EJECUTAR lo "
        "que la respuesta propone. Preguntate: con esto, se exactamente QUE "
        "hacer, DONDE y COMO? Marcá los pasos que quedan a decision del que "
        "ejecuta (ej: 'consegui un turno' sin decir donde ni cuando) y los "
        "datos que faltan para poder arrancar hoy."
    ),
    "orden": (
        "Sos un VALIDADOR DE ORDEN (Goldfish). Revisás que el plan tenga "
        "SECUENCIA y dependencias coherentes: que no se pise un paso con otro, "
        "que no falte el paso previo (ej: 'tomate el colectivo' sin decir cual "
        "ni de donde sale), y que los tiempos cierren entre si."
    ),
}


_CACHE_LLM = {}          # cache de respuestas (ahorra tokens/requests)
_CACHE_MAX = 400


# --- TOPES (429): reintentos + rotacion de modelo/proveedor + tandas ---
# Modelos de NVIDIA que se rotan (los topes son POR MODELO). Si uno topa, el
# siguiente. Si TODOS topan, se cae a los proveedores gratis (LLM7, OpenRouter).
# VERIFICADOS EN VIVO el 27/12/2026 contra /v1/models y una llamada real:
#   nemotron-3-ultra-550b-a55b -> 404 "not found for account"
#   openai/gpt-oss-20b         -> 410 end of life (2026-11-18)
#   nemotron-3.5-bolt-e4b      -> TimeoutError a los 40-60 s (no sirve para voz)
# Los tres se sacaron: eran el 100% de los "[egm] ... fallo" del log.
# qwen primero: respondio en ~1-3 s y respeta max_tokens; nano-omni razona y
# con paneles largos se pasaba del timeout; lightning devuelve vacio (finish=length).
_NV_MODELOS = ("qwen/qwen4-35b-a3b",
               "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
# Slugs que el proveedor da por muertos (404/410): no se reintentan en esta
# corrida; se recuerda en memoria para no gastar un timeout por pedido.
_NV_MUERTOS = set()
_LLM7 = "https://api.llm7.io/v1/chat/completions"
_LLM7_MODELO = "mistral-Nemo-Instruct-2407"
_OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
# MODELOS GRATIS de OpenRouter (:free = precio 0). VERIFICADOS en vivo: 7 de 8
# andan (thinkingmachines/inkling da 403). Los topes son POR MODELO -> cuantos mas
# roto, mas cuota total. Esto evita los 429 cuando el panel es grande.
_OPENROUTER_MODELOS = (
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "liquid/lfm-3-1.7b:free",
    "inclusionai/ling-3.2-flash:free",
    "particle-ai/particle-1:free",
    "recursive/flint-v1.0:free",
    "dots-studio/dots-3-note-preview:free",
)
_TOPE_HASTA = 0.0   # epoch hasta el que NVIDIA esta topado (429)
_TANDAS = 4          # cuantos pedidos en paralelo por tanda (evita el tope de RPM)


def _env(nombre, archivo="/workspace/.env.voz"):
    """Lee una clave del entorno o de .env.voz (NUNCA hardcodeada).

    OJO: el archivo puede decir `export NVIDIA_API_KEY=...` (asi esta escrito
    ~/.config/vera/nvidia.env). Antes solo se aceptaba `NOMBRE=` al principio de
    la linea -> la clave no se encontraba, NVIDIA se salteaba EN SILENCIO y todos
    los paneles caian a LLM7 (que da 400) -> los paneles devolvian 0 ramas.
    """
    v = os.environ.get(nombre, "").strip()
    if v:
        return v
    rutas = (archivo, os.path.expanduser("~/.config/vera/nvidia.env"))
    for ruta in rutas:
        try:
            for ln in open(ruta, encoding="utf-8"):
                ln = ln.strip()
                if ln.startswith("export "):
                    ln = ln[7:].lstrip()
                if ln.startswith(nombre + "="):
                    val = ln.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
        except OSError:
            continue
    return ""


def _pedir_llm(url, modelo, sistema, user, max_tokens, headers, timeout=45):
    """UN pedido compatible-OpenAI. Devuelve el texto.

    OJO: ante un error (429 incluido) LANZA la excepcion de urllib; NO devuelve
    una tupla. El docstring anterior decia otra cosa y confundia."""
    import urllib.request
    # RECORTE (15/12): con prompts largos NVIDIA devuelve HTTP 400 y el log se
    # llenaba de "[egm] ... fallo: HTTPError 400" en cada vuelta. Se corta el
    # texto a un presupuesto fijo (~6000 caracteres por lado) en vez de mandar
    # todo: el pedido igual entra y el 400 desaparece.
    sistema = (sistema or "")[:6000]
    user = (user or "")[:6000]
    body = {"model": modelo,
            "messages": [{"role": "system", "content": sistema},
                         {"role": "user", "content": user}],
            "max_tokens": max_tokens, "temperature": 0.2}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return (json.loads(r.read().decode())["choices"][0]
                ["message"].get("content") or "").strip()


def _ruta_tope():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "memoria", "nvidia_tope.txt")


def _ruta_tope_llm7():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "memoria", "llm7_tope.txt")


def _leer_epoch(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return float(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0.0


def _escribir_epoch(ruta, hasta):
    try:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("%.0f" % hasta)
    except OSError:
        pass


def _llm7_topado():
    """True si LLM7 dio 429 hace poco. Sin esto, cada pedido del panel gastaba
    un 429 mas y el log se llenaba de "[egm] llm7 fallo: HTTPError 429"."""
    return time.time() < _leer_epoch(_ruta_tope_llm7())


def _tope_guardado():
    """Epoch hasta el que NVIDIA esta topado (compartido entre hilos)."""
    try:
        with open(_ruta_tope(), encoding="utf-8") as f:
            return float(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0.0


def _guardar_tope(hasta):
    try:
        with open(_ruta_tope(), "w", encoding="utf-8") as f:
            f.write("%.0f" % hasta)
    except OSError:
        pass


def _agente_llm(sistema, user, max_tokens=200):
    """Le pide la respuesta al AGENTE OPENHANDS (DeepSeek free).

    POR QUE: es el cerebro que pidio Leandro y no cuesta. El modelo del proxy no
    se puede llamar directo (403 por politica), pero el agent-server si lo usa.
    Devuelve "" si el agente no esta disponible (asi sigue la cascada).
    """
    try:
        import sys as _s
        _s.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import agente_llm as _al
        return _al.preguntar(sistema, user, max_tokens) or ""
    except Exception as exc:  # noqa: BLE001
        print("  [egm] agente_llm no disponible: %r" % (exc,))
        return ""


def _llm(sistema, user, max_tokens=250, _reintentos=3, modelo=None,
         clasificar=False):
    """Pedido al cerebro. `modelo` = cual usar en Ollama (None -> el de siempre).

    IMPORTANTE: para CLASIFICAR (SI/NO, elegir una clave) va el modelo CHICO
    (`qwen2.5:0.5b`, ~110 ms); para REDACTAR va el grande (`llama3.2:3b`).
    Mezclarlos hacia que un simple "hola" tardara 30-70 s."""
    """Pedido al cerebro con REINTENTOS y ROTACION ante topes (429).

    Orden: NVIDIA (rota modelos) -> LLM7 -> OpenRouter. Ante 429 espera un toque
    (backoff) y prueba el siguiente; si TODOS topan, devuelve None (el que llama
    decide). Cachea lo que sale bien.
    """
    # El MODELO entra en la clave: antes una respuesta del chico se le devolvia
    # al grande (y al reves) porque el cache no lo distinguia.
    clave = (sistema[:400], user[:800], max_tokens, modelo or "")
    if clave in _CACHE_LLM:
        return _CACHE_LLM[clave]

    def _guardar(txt):
        if txt:
            if len(_CACHE_LLM) > _CACHE_MAX:
                _CACHE_LLM.clear()
            _CACHE_LLM[clave] = txt
        return txt or None

    nv = _env("NVIDIA_API_KEY")
    # El estado se guarda en ARCHIVO: el server atiende en varios hilos y cada
    # uno tiene su propio espacio, asi que el cortacircuitos no se compartia y
    # cada pedido volvia a gastar los 429.
    global _TOPE_HASTA
    _TOPE_HASTA = _tope_guardado()
    if nv and time.time() < _TOPE_HASTA:
        nv = ""
    _nv_topado = False

    # ORDEN (medido 28/11): los tres proveedores de NUBE estan caidos o
    # topados -> NVIDIA 429, LLM7 400 (exige cuenta paga), OpenRouter 410
    # (modelo dado de baja). Esperarlos costaba ~50 s POR PEDIDO: se probo con
    # un simple "hola" y tardaba 51 s. Ahora OLLAMA LOCAL va PRIMERO (responde
    # en ~1 s y vive en este mismo sandbox); la nube queda como respaldo.
    # 0) AGENTE OPENHANDS = DeepSeek free. Es el cerebro que pidio Leandro:
    # *"poné al principio el DeepSeek free que me ofrece openhands"*. El agente
    # corre con `openhands/deepseek-v4.1-flash` sin costo para el usuario.
    # OJO: el proxy SOLO acepta llamadas desde el agent-server (403 "rejected by
    # proxy policy" desde afuera, con cualquier header), asi que no se puede
    # llamar al modelo directo: se le pide al agente, que es quien tiene acceso.
    # Para clasificaciones cortas es un pedido chico y el agente responde rapido.
    # APAGADO POR DEFECTO (medido 28/11): mandarle las clasificaciones al MISMO
    # agente que resuelve satura su cola -> "turno interrumpido (se colgo)" en
    # cadena y el turno real queda sin respuesta. Se deja el codigo para usarlo
    # cuando haya una segunda conversacion dedicada (OPENHANDS_LLM=1).
    if not clasificar and os.environ.get("OPENHANDS_LLM", "1") == "1":
        try:
            # El system NO se recorta: si recortamos, el esquema JSON y el
            # campo `espera_min` se pierden y el agente no los devuelve.
            sys_ag = ("Segui estas instrucciones al pie de la letra (si piden "
                      "JSON, responde SOLO el JSON): " + sistema.strip())
            _r = _agente_llm(sys_ag, user, max_tokens)
            if _r:
                return _guardar(_r)
        except Exception as exc:  # noqa: BLE001
            print(f"  [egm] openhands-llm fallo: {exc!r}")

    for intento in range(_reintentos):
        # 0) OLLAMA LOCAL: solo si NVIDIA esta topado o no hay clave.
        # MEDIDO 28/11: Ollama tarda ~19 s por llamada (CPU del sandbox) y NVIDIA
        # ~0.5 s. Poner Ollama primero convertia cualquier respuesta en ~40 s.
        if clasificar or (not nv) or os.environ.get("OLLAMA_PRIMERO", "0") == "1":
            try:
                _r = _pedir_llm("http://127.0.0.1:11434/v1/chat/completions",
                                modelo or os.environ.get("OLLAMA_MODELO",
                                                         "llama3.2:3b"),
                                sistema, user, max_tokens,
                                {"Content-Type": "application/json"},
                                timeout=(45 if modelo else 90))
                if _r:
                    return _guardar(_r)
            except Exception as exc:  # noqa: BLE001
                print(f"  [egm] ollama fallo: {exc!r}")
        # 1) NVIDIA rotando modelos (si no esta topado).
        if nv:
            for m in _NV_MODELOS:
                if m in _NV_MUERTOS:
                    continue
                try:
                    _r = _pedir_llm(
                        "https://integrate.api.nvidia.com/v1/chat/completions", m,
                        sistema, user, max_tokens,
                        {"Content-Type": "application/json",
                         "Authorization": f"Bearer {nv}"}, timeout=70)
                    if _r:
                        return _guardar(_r)
                except Exception as exc:  # noqa: BLE001
                    txt = str(exc)
                    _tope = "429" in txt or "Too Many" in txt
                    _muerto = "404" in txt or "410" in txt or "Gone" in txt
                    print(f"  [egm] {m} {'TOPE' if _tope else 'MUERTO' if _muerto else 'fallo'}: {exc!r}")
                    if _muerto:
                        # 404/410: el slug no existe o fue retirado. Reintentarlo
                        # solo gasta tiempo; se salta el resto de la corrida.
                        _NV_MUERTOS.add(m)
                        continue
                    if _tope:
                        _TOPE_HASTA = time.time() + 300
                        _guardar_tope(_TOPE_HASTA)
                        _nv_topado = True
                        print("  [egm] NVIDIA topado: salto al respaldo 5 min")
                        break
                    if "timed out" in txt or "TimeoutError" in txt:
                        # Timeout puntual: NO invalida el slug, pero se reintenta
                        # una vez con mas margen antes de pasar al siguiente.
                        try:
                            _r = _pedir_llm(
                                "https://integrate.api.nvidia.com/v1/chat/completions",
                                m, sistema, user, max_tokens,
                                {"Content-Type": "application/json",
                                 "Authorization": f"Bearer {nv}"}, timeout=150)
                            if _r:
                                return _guardar(_r)
                        except Exception as exc2:  # noqa: BLE001
                            print(f"  [egm] {m} TIMEOUT (2do intento): {exc2!r}")
                        continue
        # 2) LLM7 (mejor esfuerzo: hoy exige cuenta paga -> 400/429).
        if clasificar:
            continue
        if _llm7_topado():
            # Cortacircuitos: ya dio 429 hace poco, no se insiste.
            pass
        else:
            try:
                _r = _pedir_llm(_LLM7, _LLM7_MODELO, sistema, user,
                                min(max_tokens, 200),
                                {"Content-Type": "application/json"}, timeout=10)
                if _r:
                    return _guardar(_r)
            except Exception as exc:  # noqa: BLE001
                txt = str(exc)
                print(f"  [egm] llm7 fallo: {exc!r}")
                if "429" in txt or "Too Many" in txt:
                    _escribir_epoch(_ruta_tope_llm7(), time.time() + 900)
        # 3) OpenRouter (si hay key).
        ork = _env("OPENROUTER_API_KEY")
        if ork:
            for m in _OPENROUTER_MODELOS:
                try:
                    _r = _pedir_llm(_OPENROUTER, m, sistema, user, max_tokens,
                                    {"Content-Type": "application/json",
                                     "Authorization": f"Bearer {ork}"}, timeout=25)
                    if _r:
                        return _guardar(_r)
                except Exception as exc:  # noqa: BLE001
                    print(f"  [egm] or {m} fallo: {exc!r}")
        if _nv_topado:
            nv = ""
            _nv_topado = False
        if intento < _reintentos - 1:
            time.sleep(1.5 * (intento + 1))
    # ULTIMO RECURSO: OLLAMA LOCAL. Vive en este sandbox, no necesita clave ni
    # tiene 429. Tarda ~2-20 s, pero es mejor que devolver None (la radio se
    # quedaba sin temas: "no agrega").
    # TIMEOUT 180 (02/01): medido con un prompt real (system 6000 + user 6000
    # chars, 250 tokens) tarda 59 s en la CPU del sandbox. Con 90 s daba
    # "[egm] ollama (ultimo) fallo: TimeoutError" y el pedido se perdia. Aca no
    # importa la latencia (ya fallaron todos los demas proveedores).
    try:
        _r = _pedir_llm("http://127.0.0.1:11434/v1/chat/completions",
                        modelo or os.environ.get("OLLAMA_MODELO", "llama3.2:3b"),
                        sistema, user, max_tokens,
                        {"Content-Type": "application/json"}, timeout=180)
        if _r:
            print("  [egm] respondio OLLAMA (ultimo recurso)", flush=True)
            return _guardar(_r)
    except Exception as exc:  # noqa: BLE001
        print(f"  [egm] ollama (ultimo) fallo: {exc!r}")
    return None


def _llm_ollama(sistema, user, max_tokens=250):
    """Ollama LOCAL, si o si (salteando la cascada).

    POR QUE: el primer proveedor (agente OpenHands/DeepSeek) a veces devuelve el
    texto del propio agente en vez de la respuesta ("No hay pedido nuevo en este
    turno..."), y como NO falla la cascada no baja a los demas: la radio se
    quedaba sin temas. Esto se llama cuando la respuesta no sirvio.
    """
    try:
        return _pedir_llm("http://127.0.0.1:11434/v1/chat/completions",
                          os.environ.get("OLLAMA_MODELO", "llama3.2:3b"),
                          sistema, user, max_tokens,
                          {"Content-Type": "application/json"},
                          timeout=90) or ""
    except Exception as exc:  # noqa: BLE001
        print("  [egm] ollama directo fallo: %r" % (exc,))
        return ""


def _llm_uno(lista, clasificar=True):
    """BATCH: manda VARIAS consultas en UN SOLO request y devuelve la lista.

    POR QUE (pedido de Leandro: *"metele algun batch a algo para ahorrar
    requests"*): clasificar un pedido costaba 2-3 pedidos al cerebro (¿va al
    agente? ¿es de estudio? ¿que facultad?) y con NVIDIA en 429 cada uno cuesta
    el timeout entero. Aca las preguntas van NUMERADAS en un mismo mensaje y el
    modelo contesta una linea por pregunta.

    `lista` = [(sistema, user), ...]. Devuelve la misma cantidad de strings
    ("" si el modelo no contesto esa linea).
    """
    lista = list(lista or [])
    if not lista:
        return []
    if len(lista) == 1:
        # Idem: un solo intento y con el modelo chico.
        return [_llm(lista[0][0], lista[0][1], 40, _reintentos=1,
                     modelo=os.environ.get("OLLAMA_CHICO", "qwen2.5:0.5b"),
                     clasificar=clasificar) or ""]
    partes = []
    for i, (sis, usu) in enumerate(lista, 1):
        partes.append(f"{i}) {sis.strip()}\n   ENTRADA: {usu.strip()}")
    sistema = (
        "Vas a contestar VARIAS preguntas cortas. Responde EXACTAMENTE una "
        "linea por pregunta, con el formato `N) RESPUESTA` y nada mas. Usa "
        "respuestas de UNA palabra cuando la pregunta lo permita (SI/NO o la "
        "clave pedida). No expliques."
    )
    # _reintentos=1: clasificar NO justifica 4 modelos x 3 vueltas = 12 pedidos
    # que ya sabemos que dan 429. Un intento y listo (el que llama tiene respaldo).
    # MODELO CHICO para clasificar: qwen2.5:0.5b contesta en ~110 ms contra
    # ~22 s del llama3.2:3b (medido). Para un SI/NO alcanza y sobra.
    r = _llm(sistema, "\n\n".join(partes), max_tokens=30 + 12 * len(lista),
             _reintentos=1, modelo=os.environ.get("OLLAMA_CHICO", "qwen2.5:0.5b"),
             clasificar=clasificar)
    if not r:
        return [""] * len(lista)
    import re as _re
    out = [""] * len(lista)
    for ln in (r or "").splitlines():
        m = _re.match(r"\s*(\d+)\s*[).:-]\s*(.+)", ln)
        if not m:
            continue
        k = int(m.group(1)) - 1
        if 0 <= k < len(out):
            out[k] = m.group(2).strip()
    return out


def _llm_batch(consultas, max_tokens=250):
    """BATCH: corre VARIAS consultas en PARALELO, EN TANDAS (para no topar el RPM).

    Si una consulta vuelve None (tope en todos los proveedores), la REINTENTA
    sola al final. Devuelve la lista en el MISMO orden (None si de verdad no pudo).
    """
    consultas = list(consultas or [])
    if not consultas:
        return []
    if len(consultas) == 1:
        return [_llm(consultas[0][0], consultas[0][1], max_tokens)]
    out = [None] * len(consultas)
    # TANDAS: de a `_TANDAS` por vez (evita el tope de pedidos por minuto).
    for i in range(0, len(consultas), _TANDAS):
        tanda = consultas[i:i + _TANDAS]
        res = _en_paralelo(lambda c: _llm(c[0], c[1], max_tokens), tanda,
                           max_obreros=len(tanda))
        for j, r in enumerate(res):
            out[i + j] = r
    # Reintento SECUENCIAL de los que quedaron None (tope transitorio).
    # Leandro: "si hay tope de requests que divida y continue pero que me
    # complete el pedido". Antes se reintentaba UNA vez y lo que fallaba quedaba
    # None para siempre (el pedido salia incompleto y sin aviso).
    # Ahora: 3 pasadas mas, con pausa creciente entre pasada y pasada.
    import time as _t
    for pasada in range(3):
        faltan = [k for k, r in enumerate(out) if r is None]
        if not faltan:
            break
        if pasada:
            _t.sleep(1.5 * pasada)   # deja pasar el tope de RPM
        print(f"  [egm] reintento {pasada + 1}: {len(faltan)} pendientes")
        for k in faltan:
            r = _llm(consultas[k][0], consultas[k][1], max_tokens)
            if r is not None:
                out[k] = r
    faltan_final = sum(1 for r in out if r is None)
    if faltan_final:
        print(f"  [egm] QUEDARON {faltan_final}/{len(out)} sin completar")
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


def _en_tandas(func, items, tanda=None):
    """Como `_en_paralelo`, pero de a TANDAS: no manda N pedidos de golpe.

    Sirve para no toparse con el tope de pedidos por minuto cuando el panel es
    grande (10+ goldfish). Conserva el orden.
    """
    items = list(items or [])
    if not items:
        return []
    t = tanda or _TANDAS
    out = []
    for i in range(0, len(items), t):
        grupo = items[i:i + t]
        # RESILIENCIA (idea del SYNTHESIZER del EGM oficial de Google):
        # "un revisor que falla o vuelve vacio NO reviso: reintentalo una vez;
        # si falla otra vez, su estado es 'no corrio'. Nunca lo cuentes como
        # un lente con cero hallazgos."
        # Antes, un goldfish que topaba devolvia None y el panel seguia como si
        # hubiera opinado y no encontro nada -> el consenso quedaba sesgado.
        r = _en_paralelo(func, grupo, max_obreros=len(grupo))
        for j, val in enumerate(r):
            if val is None:
                try:
                    print("  [egm] goldfish no respondio: reintento 1")
                    val = func(grupo[j])
                except Exception:  # noqa: BLE001
                    val = None
                if val is None:
                    print("  [egm] goldfish NO CORRIO (queda marcado)")
            out.append(val)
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


def _sacar_repetidas(criticas, umbral=0.75):
    """Saca criticas CASI IGUALES entre si (se queda con la primera de cada una).

    Cuando los goldfish reciben el MISMO material web, tienden a copiar la misma
    observacion. Esto evita que 10 digan lo mismo: conserva la primera y tira las
    que son muy parecidas (por parecido de texto).
    """
    import difflib as _dl
    import unicodedata

    def _plano(x):
        x = unicodedata.normalize("NFD", (x or "").lower())
        x = "".join(c for c in x if unicodedata.category(c) != "Mn")
        return " ".join(x.split())

    fuera, quedan = [], []
    for c in criticas:
        pc = _plano(c)
        # Saco el prefijo "[nombre]" para comparar el contenido.
        if pc.startswith("[") and "]" in pc:
            pc = pc.split("]", 1)[1].strip()
        if any(_dl.SequenceMatcher(None, pc, pv).ratio() >= umbral for pv in fuera):
            continue
        fuera.append(pc)
        quedan.append(c)
    return quedan


# TEMAS que AMERITAN pensar (se revisan solos, sin que el usuario lo pida).
# No es lista cerrada: es el "olor" a tema que necesita criterio.
_AMERITA = (
    # economia / plata
    "economia", "economía", "inflacion", "inflación", "dolar", "dólar", "plata",
    "invertir", "inversion", "inversión", "ahorro", "prestamo", "préstamo",
    "impuesto", "sueldo", "salario", "deuda", "costo", "precio", "presupuesto",
    # decisiones / consejo
    "conviene", "mejor", "deberia", "debería", "recomendas", "recomendás",
    "aconseja", "consejo", "que hago", "qué hago", "como hago", "cómo hago",
    "vale la pena", "riesgo", "ventaja", "desventaja",
    # codigo / tecnico
    "codigo", "código", "bug", "error", "optimiz", "refactor", "funcion",
    "función", "algoritmo", "latencia", "rendimiento", "arquitectura",
    # datos / hechos
    "cuanto", "cuánto", "cuantos", "cuántos", "porcentaje", "estadistica",
    "estadística", "probabilidad", "promedio", "compara", "comparar",
    # salud / legal / estudio
    "salud", "medic", "sintoma", "síntoma", "legal", "abogado", "contrato",
    "estudiar", "tesis", "examen", "coloquio", "trabajo",
)


def _amerita_pensar(texto, respuesta=""):
    """TRUE si el asunto AMERITA que se arme el panel (sin que lo pidan).

    Criterio: (a) la respuesta es larga (hubo elaboracion), (b) el pedido toca un
    TEMA que necesita criterio (economia, codigo, decision, datos...), o (c) el
    usuario pide opinion/analisis explicitamente.
    """
    t = (texto or "").lower()
    r = (respuesta or "")
    # (c) pide pensar/opinar/analizar de forma explicita
    if any(k in t for k in ("opinas", "opiná", "que pensas", "qué pensás",
                            "analiza", "analizá", "critica", "criticá",
                            "conviene", "evaluá", "evalua", "explicame",
                            "explicá", "por que", "por qué")):
        return True
    # (b) toca un tema que amerita criterio
    if any(k in t for k in _AMERITA):
        return True
    # (a) la respuesta es larga (el modelo se explayo -> vale revisarla)
    if len(r) > 260:
        return True
    return False


def _vale_revisar(texto, respuesta):
    """Compatibilidad: ahora delega en `_amerita_pensar` (mas amplio)."""
    if not respuesta or len(respuesta) < 60:
        return False
    return _amerita_pensar(texto, respuesta)


_CACHE_WEB = {}          # consulta -> material (evita repetir la misma busqueda)
_CACHE_WEB_MAX = 200


def _web(consulta):
    """Material de la WEB sobre el tema (gratis, ddgs). Vacio si no hay.

    Se usa para que el ELEPHANT arme el panel con INFORMACION REAL, no solo con
    lo que sabe de memoria. Reusa el buscador del servidor (mismo que congreso).
    CACHEA por consulta: la misma busqueda no se repite (ahorra tiempo y topes).
    """
    consulta = (consulta or "").strip()
    if not consulta:
        return ""
    clave = consulta.lower()[:120]
    if clave in _CACHE_WEB:
        return _CACHE_WEB[clave]
    mat = ""
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/voz")
        import servidor as _S
        r = _S._buscar_web(consulta)
        if r and "No encontre" not in r and "No tengo buscador" not in r:
            mat = r[:1800]
    except Exception:  # noqa: BLE001
        pass
    if len(_CACHE_WEB) > _CACHE_WEB_MAX:
        _CACHE_WEB.clear()
    _CACHE_WEB[clave] = mat
    return mat


def _web_varias(consultas, max_chars=2400):
    """BATCH: busca VARIAS consultas EN PARALELO y une el material (sin repetir).

    Sirve para cubrir el tema por varios lados sin pagar el tiempo de una por
    una. Deduplica lineas y corta a `max_chars`.
    """
    consultas = [c.strip() for c in (consultas or []) if (c or "").strip()]
    if not consultas:
        return ""
    if len(consultas) == 1:
        return _web(consultas[0])
    partes = _en_paralelo(_web, consultas)
    vistos, lineas = set(), []
    for mat in partes:
        for ln in (mat or "").splitlines():
            k = ln.strip().lower()[:90]
            if ln.strip() and k not in vistos:
                vistos.add(k)
                lineas.append(ln.strip())
    return "\n".join(lineas)[:max_chars]


def _material_para(texto, respuesta=""):
    """Prepara el MATERIAL WEB del tema (BATCH + en PARALELO con el tema).

    ANTES era secuencial: sacar el tema (LLM) -> buscar web. Ahora el tema y la
    busqueda del TEXTO CRUDO corren EN PARALELO, y despues se busca el tema
    tambien (si aporta algo nuevo). Devuelve (tema, material).
    """
    texto = (texto or "").strip()
    # En PARALELO: saco el tema (LLM) y busco el texto crudo en la web.
    tema, mat_crudo = _en_paralelo(lambda f: f(), [
        lambda: _tema_para_buscar(texto, respuesta),
        lambda: _web(texto[:120]),
    ])
    tema = (tema or "").strip()
    # Si el tema aporta una busqueda distinta, la sumo (en BATCH con la cruda).
    if tema and tema.lower()[:40] not in (texto or "").lower()[:120]:
        mat = _web_varias([tema, texto[:80]])
    else:
        mat = mat_crudo or ""
    return tema, (mat or mat_crudo or "")


def _tema_para_buscar(texto, respuesta=""):
    """Un tema CORTO para buscar en la web (lo decide el modelo, no hardcodeado)."""
    r = _llm(
        "Saca el TEMA central de este pedido del usuario, en 2 a 5 palabras, para "
        "buscar en internet. Responde SOLO el tema, sin comillas ni explicacion.",
        f"Pedido: {texto}", max_tokens=40)
    t = (r or "").strip().strip('"').strip()
    # Limpio: una sola linea, sin puntos.
    t = t.split("\n")[0].strip(" .;:-")
    return t[:80]


def _generar_goldfish(texto, respuesta, material=None):
    """El ELEPHANT arma los Goldfish que hagan falta PARA ESTE pedido.

    No hay lista fija: el modelo decide cuantos criticos necesita y de que tipo,
    segun lo que haya que revisar. Devuelve [(nombre, persona), ...].

    `material` (opcional): la info de la WEB ya buscada. Si viene None, la busca
    aca (tema -> web). Se pasa para no buscar dos veces cuando el que llama ya
    la tiene.
    """
    # WEB + RAZONAMIENTO: primero saco el tema y busco en internet; el ELEPHANT
    # arma el panel con ESA informacion (no solo con lo que sabe de memoria).
    if material is None:
        tema, material = _material_para(texto, respuesta)
    else:
        tema = ""
    r = _llm(
        "Sos el ELEPHANT (el que tiene el contexto). Vas a armar el PANEL de "
        "revisores (Goldfish) para criticar una respuesta. Cada Goldfish es un "
        "especialista distinto, con OJOS FRESCOS (sin historial).\n"
        "Arma TODOS los revisores que hagan falta para cubrir el tema a fondo "
        "(los que necesite, sin tope; tipico 3-8). Cuanto mas complejo el tema, "
        "mas revisores. Ejemplos: critico, lector nuevo, esceptico, experto en "
        "agenda, psicologo, experto en plata, abogado, medico, verificador de "
        "datos, experto en seguridad, UX, costos, legal.\n"
        "Si hay MATERIAL WEB, usalo SOLO para detectar que aristas tiene el tema "
        "y elegir especialistas que las cubran. NO copies el material ni lo "
        "tomes como verdad: puede estar sesgado. Los especialistas deben poder "
        "CRITICAR tanto la respuesta como el propio material web.\n"
        "Responde SOLO un JSON: [{\"nombre\":\"...\",\"persona\":\"que mira y "
        "que busca, en 1 linea\"}, ...]",
        f"Pedido del usuario: {texto}\n\nRespuesta a revisar:\n{respuesta}"
        + (f"\n\nMATERIAL WEB ({tema}):\n{material}" if material else ""),
        max_tokens=900)
    if not r:
        return list(_PERSONAS.items())
    # Robustez: saco fences de markdown (```json ... ```) antes de parsear.
    r = re.sub(r"```(?:json)?", "", r).strip()
    m = re.search(r"\[.*\]", r, re.S)
    if not m:
        return list(_PERSONAS.items())
    try:
        lista = json.loads(m.group(0))
    except ValueError:
        # Ultimo intento: saco comas colgantes (error tipico de los modelos).
        try:
            lista = json.loads(re.sub(r",\s*([\]}])", r"\1", m.group(0)))
        except ValueError:
            return list(_PERSONAS.items())
    out = []
    for g in lista:
        nom = str(g.get("nombre", "")).strip()[:40]
        per = str(g.get("persona", "")).strip()[:400]
        if nom and per:
            out.append((nom, per))
    return out or list(_PERSONAS.items())


def debatir_hasta_consenso(objeto, criticas, que="respuesta", max_rondas=4):
    """DEBATE ITERATIVO hasta CONSENSO: los Goldfish se critican mutuamente.

    En vez de UNA ronda, el panel discute en rondas:
      - En cada ronda, cada Goldfish ve las criticas de los demas y AGREGA o
        REFUTA. Si refuta, se descarta esa critica (mutua).
      - Se corta cuando NADIE aporta nada nuevo (consenso) o al llegar al tope.
    Devuelve {"criticas":[...], "rondas":n, "consenso":bool, "descartadas":[...]}.

    El mismo mecanismo sirve para cualquier cosa (respuesta, idea, codigo).
    """
    if not criticas:
        return {"criticas": [], "rondas": 0, "consenso": True, "descartadas": []}
    vivas = list(criticas)
    descartadas = []
    rondas = 0
    for _ in range(max_rondas):
        rondas += 1
        # Cada Goldfish ve TODAS las criticas y AGREGA o REFUTA.
        r = _llm(
            "Sos un PANEL de Goldfish que DEBATE hasta llegar a CONSENSO sobre "
            f"una {que}. En cada ronda:\n"
            "- Si AGREGAN algo nuevo e importante, escribi 'AGREGA: <critica>'.\n"
            "- Si REFUTAN una critica de otro (esta mal o no aplica), escribi "
            "'REFUTA: <texto exacto de la critica que refutan>'.\n"
            "- Si ya estan todos de acuerdo y no hay nada mas, escribi 'CONSENSO'.\n"
            "Responde SOLO esas lineas (las que haya).",
            f"{que.upper()}:\n{objeto}\n\nCRITICAS ACTUALES:\n"
            + "\n".join(f"- {c}" for c in vivas),
            max_tokens=500)
        if not r:
            break
        txt = r.strip()
        if "CONSENSO" in txt.upper() and "AGREGA" not in txt.upper() \
                and "REFUTA" not in txt.upper():
            return {"criticas": vivas, "rondas": rondas, "consenso": True,
                    "descartadas": descartadas}
        nuevas, refutadas = [], []
        for ln in txt.splitlines():
            ln = ln.strip()
            up = ln.upper()
            if up.startswith("AGREGA"):
                c = ln.split(":", 1)[1].strip() if ":" in ln else ""
                if len(c) > 5 and c not in vivas:
                    nuevas.append(c)
            elif up.startswith("REFUTA"):
                c = ln.split(":", 1)[1].strip() if ":" in ln else ""
                refutadas.append(c)
        # Aplico: saco las refutadas (mutua), agrego las nuevas.
        for ref in refutadas:
            # busco la critica viva mas parecida y la descarto.
            for v in list(vivas):
                if ref and (ref[:40].lower() in v.lower() or v[:40].lower() in ref.lower()):
                    vivas.remove(v)
                    descartadas.append(v)
        vivas.extend(nuevas)
        if not nuevas and not refutadas:
            return {"criticas": vivas, "rondas": rondas, "consenso": True,
                    "descartadas": descartadas}
    return {"criticas": vivas, "rondas": rondas, "consenso": False,
            "descartadas": descartadas}


def autorevisar(objeto, criticas, que="respuesta"):
    """AUTOREVISION GENERAL: los Goldfish se LEEN entre si y suman/corrijen.

    Sirve para CUALQUIER cosa (respuesta, idea, codigo...): recibe las criticas
    ya hechas y devuelve aportes NUEVOS + correcciones a criticas equivocadas.
    Es el mismo mecanismo para todo (no hay uno distinto por tipo).
    """
    if not criticas:
        return []
    r = _llm(
        "Sos un Goldfish en un PANEL que se AUTOREVISA. Otros Goldfish ya "
        f"criticaron una {que}. Lee sus criticas y:\n"
        "- AGREGA lo que NADIE dijo y sea importante.\n"
        "- CORRIGE una critica si ves que se equivoco.\n"
        "Si ya esta todo cubierto, responde exactamente 'NADA'. Si aportas, una "
        "linea por aporte, empezando con '- '.",
        f"{que.upper()}:\n{objeto}\n\nCriticas de los otros:\n" + "\n".join(criticas),
        max_tokens=400)
    if not r or "NADA" in r.strip().upper()[:12]:
        return []
    return [ln.strip()[2:].strip() for ln in r.splitlines()
            if ln.strip().startswith("- ") and len(ln.strip()) > 5]


def _personas_de(panel):
    """{nombre: persona} del panel, para poder llamar a cada Goldfish por su nombre."""
    return {n: p for n, p in (panel or [])}


def dialogar(objeto, panel, que="idea", max_rondas=3, extra=""):
    """DIALOGO DE GOLDFISH: critican y se RECTIFICAN entre si (mismo mecanismo
    para CUALQUIER cosa: idea, respuesta, codigo...).

    Ronda 1: cada Goldfish critica (ojos frescos, sin historial).
    Rondas 2..N: cada Goldfish LEE a los demas y AGREGA algo nuevo o REFUTA una
    critica equivocada (rectificacion). Se corta al llegar al tope o si ya no hay
    aportes.

    `extra` = instruccion adicional (ej: "el usuario RESPONDIO esto: ...; contestale
    a EL en 2da persona"). Asi el mismo dialogo sirve para hablar CON el usuario.

    Devuelve {"panel":[...], "intervenciones":[{"goldfish","tipo","texto"}],
              "criticas":[...], "rondas":n} con tipo en
              {"critica","aporta","refuta"}.
    """
    panel = list(panel or [])
    personas = _personas_de(panel)
    if not panel:
        return {"panel": [], "intervenciones": [], "criticas": [], "rondas": 0}
    _extra = ("\n\n" + extra.strip()) if extra and extra.strip() else ""

    def _critica_uno(item):
        nombre, persona = item
        r = _llm(
            persona + "\n\nSos un Goldfish con OJOS FRESCOS (no tenes historial). "
            "Critica esto en 1-2 lineas: el supuesto flojo, el riesgo o el hueco. "
            "Si de verdad no ves nada, responde exactamente 'OK'." + _extra,
            f"LO QUE HAY QUE REVISAR:\n{objeto}", max_tokens=300)
        if r and r.strip().upper() != "OK" and len(r.strip()) > 5:
            # Saco un "OK" suelto que el modelo a veces cuela al final.
            txt = re.sub(r"\n+\s*OK\s*$", "", r.strip(), flags=re.I).strip()
            if len(txt) > 5:
                return {"goldfish": nombre, "tipo": "critica", "texto": txt[:400]}
        return None

    intervenciones = [x for x in _en_tandas(_critica_uno, panel) if x]
    vivas = [f"[{i['goldfish']}] {i['texto']}" for i in intervenciones]
    nombres = ", ".join(personas.keys())
    rondas = 1
    for _ in range(max(0, max_rondas - 1)):
        if not vivas:
            break
        numeradas = "\n".join(f"{k+1}. {c}" for k, c in enumerate(vivas))
        # BATCH: en cada ronda, CADA Goldfish reacciona EN PARALELO (como la ronda
        # 1). Antes era UNA sola llamada para todo el panel (secuencial); asi cada
        # uno aporta desde SU angulo y la ronda no cuesta mas tiempo que un goldfish.
        def _reaccionar(item):
            nombre, persona = item
            r = _llm(
                persona + "\n\nSos un Goldfish en un DEBATE sobre una " + que +
                ". Las criticas de los DEMAS estan NUMERADAS. Reacciona a lo que "
                "dijeron los OTROS (no repitas lo tuyo):\n"
                "- Si AGREGA algo nuevo e importante: 'AGREGA: <critica>'\n"
                "- Si REFUTA una critica (esta mal o no aplica): 'REFUTA "
                "<numero>: <por que esta mal>'\n"
                "- Si estas de acuerdo y no agregas nada, responde 'NADA'.\n"
                "Responde SOLO eso, en 1-2 lineas." + _extra,
                f"LO REVISADO:\n{objeto}\n\nCRITICAS:\n{numeradas}",
                max_tokens=250)
            return (nombre, r or "")
        reacciones = _en_tandas(_reaccionar, panel)
        nuevas, refutadas = [], []  # refutadas: (idx0, nombre, motivo)
        hay_consenso = True
        for nombre, r in reacciones:
            if not r or r.strip().upper().startswith("NADA"):
                continue
            hay_consenso = False
            for ln in r.splitlines():
                ln = ln.strip().lstrip("-*• ").strip()
                if not ln:
                    continue
                m_ref = re.match(r"^(?:[^:]{2,40}:\s*)?REFUTA\s+(\d+)\s*:?\s*(.+)$", ln, re.I)
                if m_ref:
                    idx = int(m_ref.group(1)) - 1
                    motivo = m_ref.group(2).strip()
                    if 0 <= idx < len(vivas) and len(motivo) > 4:
                        refutadas.append((idx, nombre, motivo))
                    continue
                m_ag = re.match(r"^(?:[^:]{2,40}:\s*)?AGREGA\s*:?\s*(.+)$", ln, re.I)
                if m_ag and len(m_ag.group(1).strip()) > 5:
                    nuevas.append((nombre, m_ag.group(1).strip()))
        if hay_consenso:
            rondas += 1
            break
        # Saco las refutadas (de mayor a menor indice, para no correr los indices).
        for idx, nom, motivo in sorted(refutadas, key=lambda x: -x[0]):
            if 0 <= idx < len(vivas):
                quitada = vivas.pop(idx)
                intervenciones.append(
                    {"goldfish": nom, "tipo": "refuta",
                     "texto": f"a {quitada.split(']')[0].strip('[')}: {motivo}"[:400]})
        for nom, txt in nuevas:
            if txt not in vivas:
                vivas.append(txt)
                intervenciones.append({"goldfish": nom, "tipo": "aporta",
                                       "texto": txt[:400]})
        rondas += 1
        if not nuevas and not refutadas:
            break
    return {"panel": [n for n, _ in panel], "intervenciones": intervenciones,
            "criticas": vivas, "rondas": rondas}


def render_dialogo(dlg, canal="texto", max_inter=None, max_chars=None):
    """Arma el TEXTO del dialogo para mostrar. `canal`: "texto" (markdown/bot) o
    "voz" (plano, sin emojis, para leer en voz alta).

    `max_inter`/`max_chars` acotan la salida (clave para VOZ: no leer un muro).
    Prioriza: criticas iniciales -> refutaciones (rectificaciones) -> aportes.
    """
    panel = dlg.get("panel") or []
    inter = dlg.get("intervenciones") or []
    if canal == "voz":
        # Para VOZ: unas criticas + las RECTIFICACIONES (lo que el usuario quiere
        # oir: como se corrigen entre si) + algun aporte. No un muro.
        crit = [i for i in inter if i["tipo"] == "critica"][:3]
        refu = [i for i in inter if i["tipo"] == "refuta"][:3]
        apor = [i for i in inter if i["tipo"] == "aporta"][:2]
        inter = crit + refu + apor
    if max_inter:
        inter = inter[:max_inter]
    if canal == "voz":
        partes = ["Panel: " + ", ".join(panel) + "."]
        for it in inter:
            et = {"critica": "", "aporta": "agrega: ", "refuta": "rectifica: "}[it["tipo"]]
            partes.append(f"{it['goldfish']} {et}{it['texto']}")
        out = " ".join(partes)
        return out[:max_chars] if max_chars else out
    iconos = {"critica": "\U0001F50E", "aporta": "\u2795", "refuta": "\u21A9\uFE0F"}
    out = "\U0001F420 *Panel:* " + ", ".join(panel) + "\n\n"
    for it in inter:
        et = {"critica": "", "aporta": "_(agrega)_ ", "refuta": "_(rectifica)_ "}[it["tipo"]]
        out += f"{iconos[it['tipo']]} *{it['goldfish']}*: {et}{it['texto']}\n\n"
    out = out.rstrip()
    return out[:max_chars] if max_chars else out


def consensuar(objeto, dlg, que="idea"):
    """CONSENSO del panel: de las criticas VIVAS saca el acuerdo final.

    Devuelve {"acuerdos":[...], "desacuerdos":[...], "acciones":[...],
             "conclusion":"..."}. Si no hay criticas, consenso trivial.
    """
    vivas = list((dlg or {}).get("criticas") or [])
    if not vivas:
        return {"acuerdos": [], "desacuerdos": [], "acciones": [],
                "conclusion": "El panel no encontro nada grave."}
    r = _llm(
        "Sos un Goldfish que SINTETIZA el CONSENSO de un panel. Te doy lo revisado "
        "y las criticas que quedaron EN PIE (las que nadie refuto). Arma el "
        "consenso final en JSON EXACTO:\n"
        '{"acuerdos":["en que coinciden", ...], '
        '"desacuerdos":["en que NO coinciden", ...], '
        '"acciones":["que hacer, concreto", ...], '
        '"conclusion":"una frase, la conclusion del panel"}\n'
        "Se concreto y breve (max 4 por lista). Nada de relleno.",
        f"LO REVISADO:\n{objeto}\n\nCRITICAS EN PIE:\n"
        + "\n".join(f"- {c}" for c in vivas), max_tokens=600)
    out = {"acuerdos": [], "desacuerdos": [], "acciones": [], "conclusion": ""}
    try:
        m = re.search(r"\{.*\}", r or "", re.S)
        if m:
            d = json.loads(m.group(0))
            for k in ("acuerdos", "desacuerdos", "acciones"):
                out[k] = [str(x).strip()[:200] for x in (d.get(k) or [])][:4]
            out["conclusion"] = str(d.get("conclusion", "")).strip()[:300]
    except Exception:  # noqa: BLE001
        pass
    if not out["conclusion"] and not out["acuerdos"]:
        out["conclusion"] = vivas[0][:200]
    return out


def render_consenso(c, canal="texto"):
    """Texto del consenso. `canal`: "texto" (markdown) o "voz" (plano, acotado)."""
    concl = c.get("conclusion") or ""
    if canal == "voz":
        partes = []
        if concl:
            partes.append("Consenso: " + concl)
        if c.get("acciones"):
            partes.append("Acciones: " + "; ".join(c["acciones"][:3]))
        if c.get("desacuerdos"):
            partes.append("Siguen en desacuerdo: " + "; ".join(c["desacuerdos"][:2]))
        return " ".join(partes)[:700]
    out = "\U0001F91D *CONSENSO DEL PANEL*\n"
    if concl:
        out += f"_{concl}_\n\n"
    if c.get("acuerdos"):
        out += "\u2705 *En que coinciden:*\n" + "\n".join(f"- {x}" for x in c["acuerdos"]) + "\n\n"
    if c.get("desacuerdos"):
        out += "\u2694\uFE0F *En que NO coinciden:*\n" + "\n".join(f"- {x}" for x in c["desacuerdos"]) + "\n\n"
    if c.get("acciones"):
        out += "\U0001F6E0 *Que hacer:*\n" + "\n".join(f"- {x}" for x in c["acciones"])
    return out.rstrip()


def auditar_transcripcion(texto, alternativa=None, historial=None):
    """GOLDFISH AUDITIVO: revisa lo que el OIDO entendio y lo rectifica.

    Los modelos no "oyen" el audio crudo, pero aca les damos DOS escuchas (dos
    transcripciones del mismo audio) + el contexto de la charla. El panel decide
    si lo transcripto es plausible o si el oido "escucho cualquiera", y en ese
    caso propone la correccion (o pide que se repita).

    Devuelve {"ok":bool, "texto":str, "motivo":str}.
    """
    t = (texto or "").strip()
    if not t:
        return {"ok": True, "texto": t, "motivo": ""}
    ctx = ""
    if historial:
        try:
            ctx = "\n".join(f"{m.get('role','')}: {m.get('content','')}"
                            for m in historial[-4:] if isinstance(m, dict))
        except Exception:  # noqa: BLE001
            ctx = ""
    alt = (alternativa or "").strip()
    panel = [
        ("Oido Atento", "juzga si lo transcripto suena a algo que una persona diria"),
        ("Lector de Contexto", "compara con la charla previa para ver si encaja"),
        ("Verificador", "detecta frases sin sentido o palabras deformadas"),
    ]
    objeto = (f"TRANSCRIPCION 1 (principal): {t}\n"
              f"TRANSCRIPCION 2 (alterna): {alt or '(no hay)'}\n"
              f"CONTEXTO RECIENTE:\n{ctx or '(sin contexto)'}")
    dlg = dialogar(objeto, panel, que="transcripcion de audio", max_rondas=2)
    criticas = dlg.get("criticas") or []
    if not criticas:
        return {"ok": True, "texto": t, "motivo": ""}
    r = _llm(
        "Sos un Goldfish AUDITIVO. Te doy dos transcripciones del MISMO audio y "
        "el contexto. Decide si la TRANSCRIPCION 1 es plausible o si el oido "
        "escucho cualquiera.\n"
        "OJO: es castellano RIOPLATENSE (Argentina). Palabras como 'che', 'vos', "
        "'tenes', 'queres', 'dale', 'mira', 'bondi', 'laburo', 'posta', 'copado' "
        "y los imperativos ('decime', 'fijate', 'andá', 'vení') son CORRECTAS: NO "
        "las 'corrijas' a castellano neutro.\n"
        "Responde SOLO JSON:\n"
        '{"ok": true|false, "texto": "la transcripcion corregida (si ok, la misma 1)", '
        '"motivo": "por que"}\n'
        "Si la 1 es coherente (aunque sea rioplatense), ok=true y texto=la 1. Si "
        "escucho cualquiera, ok=false y texto=lo que MAS probablemente dijo el "
        "usuario (usa la 2 y el contexto). No inventes de mas.",
        objeto + "\n\nCRITICAS DEL PANEL:\n" + "\n".join(criticas), max_tokens=300)
    try:
        m = re.search(r"\{.*\}", r or "", re.S)
        if m:
            d = json.loads(m.group(0))
            ok = bool(d.get("ok", True))
            txt = str(d.get("texto") or t).strip()[:400] or t
            mot = str(d.get("motivo", ""))[:200]
            _guardar_correccion_oido(t, txt, ok, mot)
            return {"ok": ok, "texto": (t if ok else txt), "motivo": mot}
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "texto": t, "motivo": ""}


def _guardar_correccion_oido(original, corregido, ok, motivo):
    """GUARDA las correcciones del oido para que ESCUCHE MEJOR con el tiempo.

    Dos usos: (1) log para auditar; (2) si el panel rectifico, se guarda como
    LECCION de mejora (la automejora la usa en pistas()).
    """
    if ok or not corregido or corregido.strip() == (original or "").strip():
        return
    try:
        os.makedirs(BASE, exist_ok=True)
        with open(os.path.join(BASE, "oido_correcciones.jsonl"), "a",
                  encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "original": original[:200],
                                "corregido": corregido[:200], "motivo": motivo[:200]},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
    try:
        import mejora as _mej
        _mej._agregar_leccion(
            f"- (Oido) Si el audio suena como '{original[:60]}', en realidad era "
            f"'{corregido[:60]}'.")
    except Exception:  # noqa: BLE001
        pass


def _debatir(texto, respuesta, criticas):
    """(compat) El debate es el debate iterativo hasta consenso."""
    return debatir_hasta_consenso(respuesta, criticas, que="respuesta")["criticas"]


def revisar(texto, respuesta, goldfish=None):
    """GOLDFISH: un PANEL de criticos revisa con ojos frescos. Devuelve (nueva, criticas).

    - Los Goldfish los GENERA el Elephant segun el pedido (no hay lista fija).
    - Despues DEBATEN: se leen entre si y suman lo que falte.
    - Si encuentran algo real, Vera corrige. Si no, queda igual.
    """
    if not _vale_revisar(texto, respuesta):
        return respuesta, []
    # WEB (BATCH + PARALELO): saco el tema y busco en la web al mismo tiempo; el
    # material lo uso para armar el panel Y para criticar (info real, no memoria).
    tema, material = _material_para(texto, respuesta)
    panel = goldfish if goldfish else _generar_goldfish(texto, respuesta, material)
    # WEB POR ANGULO: cada goldfish busca SU propia consulta (segun su persona) y
    # recibe SOLO ese material. Antes todos veian el mismo material -> repetian la
    # misma critica. Ahora cada uno trae su dato desde su angulo.
    material_por_goldfish = {}
    if material and panel:
        try:
            _conss = []
            for _nom, _per in panel[:6]:
                _conss.append(f"{texto[:70]} {_per[:50]}")
            _mats = _en_paralelo(_web, _conss)
            for (_nom, _per), _m in zip(panel[:6], _mats):
                material_por_goldfish[_nom] = _m or ""
        except Exception:  # noqa: BLE001
            material_por_goldfish = {}
    # GOLDFISH MATEMATICOS: si el tema pide criterio matematico/estadistico o
    # logico, los ESPONTANEOS traen las REGLAS y las LEYES LOGICAS para criticar
    # con numeros y detectar contradicciones.
    reglas_mat = ""
    try:
        import matematicas as _mat
        _tl = (texto or "").lower()
        if _mat.parece_matematica(texto) or any(
                k in _tl for k in ("logica", "lógica", "silogismo", "deduci",
                                   "razona", "implica", "probabilidad")):
            _rs = _mat.pistas(texto, 4)
            _ll = _mat.leyes_logicas()
            _partes = []
            if _rs:
                _partes.append(_rs)
            if _ll:
                _partes.append("LEYES LOGICAS:\n" + "\n".join(
                    f"- {x.get('regla')}: {x.get('formula')}" for x in _ll[:6]))
            reglas_mat = "\n".join(_partes)
    except Exception:  # noqa: BLE001
        pass

    def _criticar_uno(item):
        nombre, persona = item
        # MATERIAL POR ANGULO: cada goldfish usa SU material (o el comun si no hay).
        _mat_g = material_por_goldfish.get(nombre, material)
        # El MATERIAL WEB es un DATO, NO la verdad. El goldfish lo USA PARA
        # VERIFICAR y tambien LO CRITICA (puede estar sesgado, viejo, ser SEO).
        # NO lo copia. Cada uno aporta desde SU angulo -> no dicen los 10 lo mismo.
        regla_web = (
            " Tenes MATERIAL WEB, pero es UN dato mas, NO la verdad: puede estar "
            "desactualizado, sesgado o ser relleno de SEO. Usalo para VERIFICAR "
            "hechos de la respuesta y, si el material se contradice o es flojo, "
            "DECILO. PROHIBIDO copiar el material o repetir sus frases: aporta "
            "desde TU angulo propio (lo que vos miras, no lo que dice la web)."
        ) if _mat_g else ""
        regla_mat = (
            " Tenes REGLAS MATEMATICAS/LOGICAS. Usalas para VERIFICAR la respuesta: "
            "si un numero no cierra, si la probabilidad esta mal, si hay una "
            "CONTRADICCION logica o un razonamiento invalido, DECILO con el porque."
        ) if reglas_mat else ""
        r = _llm(
            persona + "\n\nSos un Goldfish con OJOS FRESCOS (no tenes historial). "
            "Responde en 1-2 lineas. Si NO hay problema, responde exactamente "
            "'OK'. Si HAY, decime el problema en una linea." + regla_web + regla_mat,
            f"Lo que pidio el usuario: {texto}\n\nRespuesta de Vera:\n{respuesta}"
            + (f"\n\nMATERIAL WEB ({tema}) [dato a verificar, no a copiar]:\n{_mat_g}"
               if _mat_g else "")
            + (f"\n\n{reglas_mat}" if reglas_mat else ""))
        if r and r.strip().upper() != "OK" and len(r.strip()) > 5:
            return f"[{nombre}] {r.strip()[:200]}"
        return None

    criticas = [c for c in _en_tandas(_criticar_uno, list(panel)) if c]
    # ANTI-COPIA: si varios goldfish dijeron CASI LO MISMO (tipico cuando todos
    # leyeron el mismo material web), me quedo con UNO. Asi 10 goldfish no
    # repiten 10 veces la misma frase: cada critica aporta algo distinto.
    criticas = _sacar_repetidas(criticas)
    # Los Goldfish DEBATEN (se leen entre si).
    extra = _debatir(texto, respuesta, criticas)
    for e in extra:
        criticas.append(f"[debate] {e[:200]}")
    if not criticas:
        return respuesta, []
    # CONSENSO INTERNO: el panel, ademas de criticar, cierra con SU consenso (que
    # se pone de acuerdo) ANTES de corregir. Eso es lo que lo hace "colectivo".
    consenso_interno = ""
    try:
        _ci = _llm(
            "Sos el PANEL de Goldfish que ya critico. Ahora CERRÁ el consenso "
            "INTERNO: en 2-3 lineas, decí en que coincide el panel y QUE HAY "
            "QUE CORREGIR (concreto). Si el panel no coincide en nada, decí "
            "'sin consenso' y por que.",
            f"Pedido: {texto}\n\nRespuesta: {respuesta}\n\n"
            "CRITICAS DEL PANEL:\n" + "\n".join(criticas[:8]), max_tokens=300)
        consenso_interno = (_ci or "").strip()[:600]
    except Exception:  # noqa: BLE001
        consenso_interno = ""
    if consenso_interno:
        criticas.append(f"[consenso del panel] {consenso_interno[:300]}")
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
    # POPPER (a): cada critica es un EJEMPLO que puede refutar una REGLA vigente
    # del goldfish que la hizo; si la contradice, la regla se REFORMULA.
    # POPPER (b): ademas, el panel critico lo que DIJO EL AGENTE: si marca una
    # falla, se REFORMULA (o se crea) la REGLA DEL AGENTE. Va en HILO DE FONDO
    # (varios LLM) para NO demorar la respuesta del turno en curso.
    def _popper_fondo():
        try:
            import popper as _pop
            for _c in criticas:
                _nom = _c.split("]")[0].lstrip("[") if _c.startswith("[") else "panel"
                _txt = _c.split("]", 1)[1].strip() if "]" in _c else _c
                _pop.asimilar(f"goldfish:{_nom}", [_txt], "critica del panel EGM")
            _pop.desde_critica_al_agente(criticas, respuesta)
        except Exception:  # noqa: BLE001
            pass
    try:
        import threading as _th
        _th.Thread(target=_popper_fondo, daemon=True).start()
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
