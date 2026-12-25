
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
NV_MODELO = "google/gemma-4-31b-it"


def _key():
    k = os.environ.get("NVIDIA_API_KEY", "").strip()
    if k:
        return k
    try:
        for ln in open("/workspace/.env.voz"):
            if ln.startswith("NVIDIA_API_KEY="):
                return ln.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return ""


def _llm(sistema, user, max_tokens=400, temperatura=0.4):
    """Un pedido al cerebro (NVIDIA gemma). Devuelve texto o None."""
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
_RUIDO = {"como", "como", "cuanto", "cuanta", "cuando", "donde", "que",
          "cual", "cuales", "puedo", "puede", "podria", "hago", "hacer",
          "saco", "sacar", "consigo", "conseguir", "che", "por", "favor",
          "me", "mi", "vos", "quiero", "necesito"}


def _limpia_consulta(consulta):
    """Saca las palabras de relleno para que el buscador encuentre mas."""
    import re as _re
    plano = _re.sub(r"[¿?¡!.,;:()]", " ", (consulta or "").lower())
    palabras = [p for p in plano.split() if p not in _RUIDO]
    return " ".join(palabras).strip()


def buscar_web(consulta):
    """Busca en internet (gratis). Devuelve un resumen o ''.

    Tres caminos, del mas lindo al mas resistente:
      1) ddgs (Si el paquete esta instalado).
      2) DuckDuckGo HTML (sin paquete, con urllib).
      3) Wikipedia (resumen) para temas enciclopedicos.
    """
    consulta = (consulta or "").strip()
    if not consulta:
        return ""
    # 1) ddgs (con un reintento: a veces devuelve vacio por rate limit)
    vistos = set()

    def _sumar(res, cupo=8):
        lineas = []
        for r in res:
            t = (r.get("title") or "").strip()
            b = (r.get("body") or "").strip()
            if not t and not b:
                continue
            clave = (t or b)[:60].lower()
            if clave in vistos:
                continue
            vistos.add(clave)
            lineas.append("- %s: %s" % (t, b[:300]))
            if len(lineas) >= cupo:
                break
        return lineas

    lineas = []
    for intento in range(2):
        try:
            from ddgs import DDGS
            lineas = _sumar(list(DDGS().text(consulta, max_results=10)))
            if lineas:
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
    # Si vino flaco, se prueba con la consulta LIMPIA (sin "como", "puedo"...).
    # "como pago con tarjeta en europa" -> "pago tarjeta europa"
    if len(lineas) < 3:
        limpia = _limpia_consulta(consulta)
        if limpia and limpia != consulta.lower():
            try:
                from ddgs import DDGS
                lineas += _sumar(list(DDGS().text(limpia, max_results=10)))
            except Exception:  # noqa: BLE001
                pass
    if lineas:
        return "\n".join(lineas)
    # 2) DuckDuckGo HTML
    try:
        import html
        import re as _re
        import urllib.parse
        import urllib.request
        datos = urllib.parse.urlencode({"q": consulta}).encode()
        req = urllib.request.Request(
            "https://html.duckduckgo.com/html/", data=datos,
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Vera/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            texto = resp.read().decode("utf-8", "replace")
        trozos = _re.findall(r'result__snippet[^>]*>(.*?)</a>', texto, _re.S)[:8]
        limpio = []
        for t in trozos:
            t = html.unescape(_re.sub(r"<[^>]+>", "", t)).strip()
            if t:
                limpio.append("- " + t[:300])
        if limpio:
            return "\n".join(limpio)
    except Exception:  # noqa: BLE001
        pass
    # 3) Wikipedia: primero BUSCA el articulo y despues pide el resumen
    try:
        import json as _json
        import urllib.parse
        import urllib.request
        url = ("https://es.wikipedia.org/w/api.php?action=query&list=search"
               "&format=json&srlimit=3&srsearch=" + urllib.parse.quote(consulta))
        req = urllib.request.Request(url, headers={"User-Agent": "Vera/1.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            d = _json.load(resp)
        titulos = [x.get("title") for x in
                   ((d.get("query") or {}).get("search") or []) if x.get("title")]
        for titulo in titulos[:2]:
            url2 = ("https://es.wikipedia.org/api/rest_v1/page/summary/"
                    + urllib.parse.quote(titulo.replace(" ", "_")))
            req2 = urllib.request.Request(url2, headers={"User-Agent": "Vera/1.0"})
            with urllib.request.urlopen(req2, timeout=12) as resp2:
                d2 = _json.load(resp2)
            extracto = (d2.get("extract") or "").strip()
            if extracto:
                return "- Wikipedia (%s): %s" % (titulo, extracto[:600])
    except Exception:  # noqa: BLE001
        pass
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
def razonar_llamada():
    """Encadena pasos para decidir si llamar y con que motivo.

    Devuelve (llamar: bool, motivo: str, cadena: list[str]).
    Los pasos quedan guardados en razonamientos.jsonl (asi 'encadena').
    """
    cadena = []
    ctx = contexto()
    diario = resumen_diario(20)
    refl = leer_reflexiones() or "(sin reflexiones todavia)"

    # PASO 1: observar (que se esta cociendo)
    p1 = _llm(
        "Sos Vera. Pensas en voz alta, en criollo, corto. Te doy la hora, tus "
        "reflexiones sobre Leandro y lo ultimo que charlaron. Decime QUE TEMAS "
        "QUEDARON ABIERTOS o que podria necesitar (2 lineas max).",
        f"Contexto: {ctx}\n\nReflexiones:\n{refl}\n\nUltimas charlas:\n{diario}",
        max_tokens=160)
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
        "Sos Vera. Decidi si conviene LLAMAR a Leandro por voz AHORA. No lo "
        "llames de madrugada (23-8) salvo algo urgente. No lo llames si "
        "llamaste hace menos de 60 min. Si hay un tema abierto o un evento "
        "cercano, SI conviene. Podes usar lo que te dio la web. Piensa un paso "
        "y responde al final SOLO un JSON: "
        "{\"llamar\": true/false, \"motivo\": \"...\"}",
        f"Contexto: {ctx}\nObservacion: {p1 or ''}\nDatos de web: {web or '(ninguno)'}",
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
            except ValueError:
                pass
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
