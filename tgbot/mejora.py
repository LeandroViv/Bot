"""Razonamiento que se AUTOMEJORA, compartido por los bots y la agenda.

La idea (la secuencia):
  1. ANTES de responder, Vera lee las LECCIONES que saco de correcciones
     parecidas y las aplica.
  2. Responde, y el caso queda guardado (canal, pedido, respuesta).
  3. Si el usuario la corrige ("no era eso", "esta mal"), marca el caso y
     destila una LECCION.
  4. `autocriticar()` revisa los casos recientes y saca reglas nuevas solas.

Como los TRES canales (voz, Telegram, agenda) pasan por el mismo cerebro, todos
comparten las lecciones: lo que aprende en uno, lo aplica en los otros.

Archivos:
  memoria/mejora.jsonl  -> los casos (pedido, respuesta, canal, si lo corrigieron)
  memoria/mejora.md     -> las LECCIONES destiladas (se acumulan, legibles)
"""
import json
import os
import re
import time

BASE = "/workspace/tgbot/memoria"
REGISTRO = os.path.join(BASE, "mejora.jsonl")
LECCIONES = os.path.join(BASE, "mejora.md")
TOPE = 400          # maximo de casos guardados (no llena la capacidad)

# Frases con las que Leandro suele CORREGIR a Vera.
_CORRECCIONES = (
    "no era", "no es eso", "te equivocaste", "esta mal", "está mal", "mal eso",
    "no entendiste", "flojo", "eso no", "no te pedi", "no te pedí", "corregi",
    "corregí", "no dije", "me confundiste", "otra vez", "de nuevo mal",
    "no funciona", "no anda", "esta roto", "está roto",
    # "me estas entendiendo mal": es una CORRECCION de que entendio cualquier cosa.
    "entendiendo mal", "entendés mal", "entendes mal", "entiendes mal",
    "me entendiste mal", "no me entendiste", "no me estas entendiendo",
    "no me estás entendiendo", "no es lo que dije", "no es lo que pedi",
    "no es lo que pedí", "nada que ver", "estas mezclando", "estás mezclando",
    "no tiene nada que ver", "que decis", "qué decís", "no te pedi eso",
    "no te pedí eso", "no quise decir", "malinterpretaste", "no es eso che",
)


def _leer():
    try:
        out = []
        for ln in open(REGISTRO, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
        return out
    except OSError:
        return []


def _escribir(lista):
    os.makedirs(BASE, exist_ok=True)
    lista = lista[-TOPE:]        # FIFO: no crece sin limite
    tmp = REGISTRO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for c in lista:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    os.replace(tmp, REGISTRO)


def leer_lecciones():
    try:
        return open(LECCIONES, encoding="utf-8").read().strip()
    except OSError:
        return ""


def _agregar_leccion(texto):
    """Agrega lecciones NUEVAS (no repite las que ya estan).

    Acumular esta bien; repetir la misma regla 10 veces no. Se compara sin
    acentos ni mayusculas y se saltea la que ya existe.
    """
    texto = (texto or "").strip()
    if not texto:
        return 0
    import unicodedata

    def _plano(s):
        return "".join(c for c in unicodedata.normalize("NFD", s.lower())
                       if unicodedata.category(c) != "Mn").strip(" -.")

    ya = {_plano(x) for x in _lecciones_todas()}
    nuevas = []
    for ln in texto.splitlines():
        ln = ln.strip()
        if not ln.startswith("- "):
            continue
        if _plano(ln[2:]) in ya:
            continue
        nuevas.append(ln)
        ya.add(_plano(ln[2:]))
    if not nuevas:
        return 0
    os.makedirs(BASE, exist_ok=True)
    with open(LECCIONES, "a", encoding="utf-8") as f:
        f.write(f"\n## {time.strftime('%Y-%m-%d %H:%M')}\n" + "\n".join(nuevas) + "\n")
    return len(nuevas)


def _palabras(s):
    """Palabras significativas (sin stopwords ni acentos), para comparar."""
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                if unicodedata.category(c) != "Mn")
    ws = re.findall(r"[a-zñ]{4,}", s)
    stop = {"para", "como", "cuando", "donde", "porque", "esto", "esta", "esos",
            "esas", "quiere", "podes", "puedo", "tenes", "tengo", "hacer", "decir"}
    return {w for w in ws if w not in stop}


def _parecido(a, b):
    """Solapamiento de palabras (0..1)."""
    pa, pb = _palabras(a), _palabras(b)
    if not pa or not pb:
        return 0.0
    return len(pa & pb) / len(pa | pb)


def _es_correccion(texto):
    t = (texto or "").lower()
    return any(c in t for c in _CORRECCIONES)


def registrar(canal, pedido, respuesta):
    """Guarda el caso. Si el pedido es una CORRECCION, marca el anterior."""
    lista = _leer()
    if _es_correccion(pedido) and lista:
        # Marco el ultimo caso del mismo canal como corregido y saco la leccion.
        for c in reversed(lista):
            if c.get("canal") == canal and not c.get("corregido"):
                c["corregido"] = True
                c["correccion"] = pedido[:300]
                _agregar_leccion(
                    f"- En '{canal}', cuando pidio: \"{c.get('pedido','')[:120]}\" "
                    f"conteste: \"{c.get('respuesta','')[:120]}\" y me corrigio: "
                    f"\"{pedido[:120]}\". Proxima vez, tener en cuenta eso.")
                # POPPER: la correccion es un EJEMPLO que refuta una REGLA,
                # pero NO cuenta sola: un CONSENSO DE GOLDFISH la tiene que
                # ACEPTAR (debaten y deciden). Si acepta, se REFORMULA la regla
                # que contradice o se CONJETURA una nueva; si no, no se toca nada.
                # Va en un HILO DE FONDO: el panel debate (varios LLM) y NO puede
                # demorar la respuesta del turno en curso.
                _ctx = (f"pedido: {c.get('pedido','')[:200]}"
                        f" | respuesta: {c.get('respuesta','')[:200]}")

                def _popper_en_fondo():
                    try:
                        import popper as _pop
                        _pop.desde_correccion(canal, pedido, contexto=_ctx)
                    except Exception:  # noqa: BLE001
                        pass

                try:
                    import threading as _th
                    _th.Thread(target=_popper_en_fondo, daemon=True).start()
                except Exception:  # noqa: BLE001
                    pass
                break
    lista.append({"t": time.time(), "canal": canal,
                  "pedido": (pedido or "")[:500],
                  "respuesta": (respuesta or "")[:500],
                  "corregido": False})
    _escribir(lista)


def _lecciones_todas():
    """TODAS las lecciones acumuladas, una por item (no las ultimas 6).

    Cada linea '- ...' de mejora.md es una leccion. Se devuelven todas, sin
    tirar las viejas: asi lo aprendido hace meses sigue disponible.
    """
    lec = leer_lecciones()
    return [ln.strip()[2:].strip() for ln in lec.splitlines()
            if ln.strip().startswith("- ") and len(ln.strip()) > 4]


def pistas(pedido, canal=None, n=6):
    """Lecciones + casos corregidos PARECIDOS al pedido, como texto para el prompt.

    Esto es lo que hace que se AUTOMEJORE: antes de responder, mira que le
    corrigieron en pedidos parecidos y lo tiene en cuenta.

    Usa TODO lo acumulado (no solo lo ultimo): rankea por parecido con el pedido
    y manda las `n` mas relevantes. Si hay pocas, van todas.
    """
    partes = []
    lista = _leer()

    # 1) Casos corregidos parecidos (lo mas valioso: la correccion textual).
    corregidos = [c for c in lista if c.get("corregido") and c.get("correccion")]
    corregidos.sort(key=lambda c: _parecido(pedido, c.get("pedido", "")), reverse=True)
    utiles = [c for c in corregidos if _parecido(pedido, c.get("pedido", "")) >= 0.15][:n]
    for c in utiles:
        partes.append(f"- Antes, con un pedido parecido (\"{c.get('pedido','')[:90]}\"), "
                      f"me corrigieron: \"{c.get('correccion','')[:110]}\".")

    # 2) TODAS las lecciones acumuladas, rankeadas por parecido con el pedido.
    todas = _lecciones_todas()
    if todas:
        ranked = sorted(todas, key=lambda L: _parecido(pedido, L), reverse=True)
        # las n mas parecidas + un par de las ultimas (lo reciente importa).
        elegidas, vistas = [], set()
        for L in ranked[:n] + todas[-2:]:
            if L not in vistas:
                vistas.add(L)
                elegidas.append(L)
        if elegidas:
            partes.append("LECCIONES que ya saque:\n" + "\n".join(f"- {L}" for L in elegidas))

    if not partes:
        return ""
    return ("\n\nAPRENDIZAJES (tenelos en cuenta, salen de correcciones tuyas):\n"
            + "\n".join(partes))


def _llm(sistema, user, max_tokens=300):
    """Pedido al cerebro (NVIDIA), reusando el del bot si esta."""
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
            "max_tokens": max_tokens, "temperature": 0.4}
    try:
        req = urllib.request.Request(
            "https://integrate.api.nvidia.com/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=50) as r:
            return (json.loads(r.read().decode())["choices"][0]
                    ["message"].get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print(f"  [mejora] llm fallo: {exc!r}")
        return None


def autocriticar():
    """Revisa los casos recientes y saca 1-2 reglas nuevas SOLO (se automejora).

    Mira: casos corregidos sin leccion, y los pedidos que mas se repiten. De ahi
    destila reglas de comportamiento y las acumula en mejora.md.
    """
    lista = _leer()[-40:]
    if not lista:
        return None
    corregidos = [c for c in lista if c.get("corregido")][-8:]
    if not corregidos:
        return None
    casos = "\n".join(
        f"- canal {c.get('canal')} | pedido: {c.get('pedido','')[:100]} | "
        f"conteste: {c.get('respuesta','')[:100]} | me corrigio: {c.get('correccion','')[:100]}"
        for c in corregidos)
    previas = leer_lecciones() or "(ninguna todavia)"
    r = _llm(
        "Sos Vera. Estas REVISANDO tus errores para mejorar. Te doy casos donde te "
        "corrigieron y tus reglas previas. Sacá 1 o 2 REGLAS DE COMPORTAMIENTO "
        "nuevas y cortas (que hacer la proxima vez), que NO repitan las previas. "
        "Formato: una linea por regla, empezando con '- '.",
        f"Reglas previas:\n{previas}\n\nCasos donde me corrigieron:\n{casos}\n\n"
        "Que reglas nuevas saco?", max_tokens=220)
    if not r:
        return None
    lineas = [ln for ln in r.splitlines() if ln.strip().startswith("- ")]
    if not lineas:
        return None
    _agregar_leccion("\n".join(lineas))
    return "\n".join(lineas)


if __name__ == "__main__":
    import sys
    if "--autocriticar" in sys.argv:
        print(autocriticar() or "(nada nuevo)")
    elif "--lecciones" in sys.argv:
        print(leer_lecciones() or "(sin lecciones todavia)")
    elif "--pistas" in sys.argv:
        i = sys.argv.index("--pistas")
        ped = sys.argv[i + 1] if len(sys.argv) > i + 1 else ""
        print(pistas(ped) or "(sin pistas)")
    elif "--casos" in sys.argv:
        for c in _leer()[-10:]:
            print(f"[{c.get('canal')}] {c.get('pedido','')[:70]} -> "
                  f"{c.get('respuesta','')[:50]} {'(CORREGIDO)' if c.get('corregido') else ''}")
    else:
        print("uso: mejora.py --autocriticar | --lecciones | --pistas <pedido> | --casos")
