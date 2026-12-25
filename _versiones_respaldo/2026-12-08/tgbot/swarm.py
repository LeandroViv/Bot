
"""SWARM DE GOLDFISH: varios PANELES con el MISMO plantel de goldfish.

IDEA (del usuario): "panel A y panel B... que tengan goldfish con NOMBRES
IDENTICOS entre paneles (los dos con Analista Financiero Experto, Inversor
Conservador, Especialista en Riesgo Cambiario, Planificador de Objetivos,
Psicólogo Financiero o lo que surja espontaneo). Si hay cuota, que divida requests
o batchee, pero que el proceso se realice".

COMO FUNCIONA (esto es lo nuevo):
  1. Se ELIGE UN PLANTEL (los goldfish espontaneos segun el asunto) — una vez.
     El MISMO plantel se usa en TODOS los paneles -> cada goldfish se puede
     COMPARAR entre paneles (Analista de A vs Analista de B).
  2. Cada PANEL es un equipo completo con esos mismos goldfish, y cada uno da su
     version (consenso interno del panel).
  3. Los consensos de los paneles se CRITICAN ENTRE SI (capa de afuera).
  4. CUOTA: los pedidos van en TANDAS (batch) con reintentos y rotacion de
     proveedores -> el proceso SE HACE aunque haya topes (mas lento, pero termina).

Sirve para cualquier modulo: apk (voz), bots (tgbot) y agenda.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/workspace/tgbot")


# ---------------- el PLANTEL (una vez, para todos los paneles) ----------------
def plantel(asunto, n=5):
    """Los goldfish ESPONTANEOS para este asunto (nombre + persona). El MISMO
    plantel se usa en todos los paneles, asi los nombres coinciden.

    Usa el Elephant de `egm` (que ya genera goldfish con nombre segun el tema) y,
    si no puede, cae a un plantel por defecto.
    """
    try:
        import egm as _eg
        tema, material = "", ""
        try:
            tema, material = _eg._material_para(asunto, "")
        except Exception:  # noqa: BLE001
            pass
        g = _eg._generar_goldfish(asunto, "", material)
        if g:
            return [{"nombre": nom, "persona": per} for nom, per in g[:n]]
    except Exception:  # noqa: BLE001
        pass
    # Plantel por defecto (si el Elephant no pudo): angulos genericos.
    return [
        {"nombre": "Esceptico", "persona": "busca el error logico y lo que puede fallar"},
        {"nombre": "Verificador", "persona": "comprueba datos, bordes y casos raros"},
        {"nombre": "Experto del tema", "persona": "mira el fondo del asunto"},
        {"nombre": "Lector Nuevo", "persona": "dice que no se entiende o que falta"},
        {"nombre": "Popper", "persona": "busca un ejemplo que refute la idea"},
    ][:n]


# ---------------- UN PANEL (equipo completo con ESE plantel) ----------------
def _panel_uno(pedido, equipo, etiqueta, timeout=240):
    """Un panel = el equipo completo (mismos nombres que los demas paneles).

    Cada goldfish del equipo opina (en paralelo, en tandas) y despues el panel
    cierra su CONSENSO INTERNO. Devuelve {"panel":etiqueta,"voces":[...],
    "consenso":"..."}.
    """
    import egm as _eg
    # Cada goldfish opina desde su angulo (BATCH: en tandas, con reintentos).
    consultas = []
    for g in equipo:
        consultas.append((
            f"Sos '{g['nombre']}' ({g['persona']}). Estas en el PANEL '{etiqueta}'. "
            "Opina en 2-3 lineas, concreto y desde TU angulo. Si no tenes nada "
            "que aportar, decí 'sin aporte'.",
            f"PEDIDO: {pedido}"))
    voces = _eg._llm_batch(consultas, max_tokens=300)
    voces = [(equipo[i]["nombre"], (v or "").strip()) for i, v in enumerate(voces)]
    # CONSENSO INTERNO del panel (el equipo se pone de acuerdo).
    cuerpo = "\n".join(f"- {n}: {t[:300]}" for n, t in voces if t)
    consenso = ""
    try:
        consenso = _eg._llm(
            f"Sos el PANEL '{etiqueta}'. El equipo opino (mismos roles que los "
            "otros paneles). Cerrá el CONSENSO INTERNO del panel: en 3-4 lineas, "
            "la postura CONJUNTA y concreta. Si no hay acuerdo, decilo.",
            f"PEDIDO: {pedido}\n\nVOCES DEL EQUIPO:\n{cuerpo}", max_tokens=400)
        consenso = (consenso or "").strip()
    except Exception:  # noqa: BLE001
        consenso = ""
    return {"panel": etiqueta, "voces": voces, "consenso": consenso}


def swarm(pedido, n_paneles=3, n_equipo=5, timeout=240, criticar=True, equipo=None, web=True):
    """N PANELES con el MISMO plantel de goldfish, y despues se critican entre si.

    - `equipo`: si se pasa, se usa ESE plantel (mismos nombres) en todos los paneles.
      Si no, se elige el plantel espontaneo UNA vez y se reusa.
    - CUOTA: cada panel corre sus voces en TANDAS (`_llm_batch`) y el _llm ya rota
      proveedores -> el proceso se completa aunque haya topes.
    """
    if not pedido or len(pedido) < 4:
        return {"error": "decime que queres hacer"}
    # ACCESO A WEB: los goldfish opinan con datos frescos, no de memoria.
    datos_web = ""
    if web:
        try:
            import cerebro as _cb
            datos_web = _cb.buscar_web(pedido) or ""
        except Exception:  # noqa: BLE001
            datos_web = ""
    consulta = pedido if not datos_web else (
        pedido + "\n\nDATOS DE LA WEB (usar solo los que vengan al caso; "
        "si contradicen lo que sabes, gana la web):\n" + datos_web)
    # REGLAS LOGICAS/MATEMATICAS: se aplican a cualquier razonamiento.
    try:
        import sys as _sys
        _agenda = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agenda")
        _agenda = os.path.abspath(_agenda)
        if _agenda not in _sys.path:
            _sys.path.insert(0, _agenda)
        import reglas as _reg  # type: ignore
        bloque_reglas = _reg.bloque(consulta)
        if bloque_reglas:
            consulta = consulta + "\n\n" + bloque_reglas
    except Exception:  # noqa: BLE001
        pass
    eq = equipo or plantel(pedido, n=n_equipo)
    etiquetas = [chr(ord("A") + i) for i in range(n_paneles)]
    # Los paneles corren EN PARALELO (cada uno es un equipo completo).
    with ThreadPoolExecutor(max_workers=min(n_paneles, 4)) as ex:
        paneles = list(ex.map(lambda et: _panel_uno(consulta, eq, et, timeout), etiquetas))
    # TEXTO: el consenso de cada panel (con su etiqueta).
    partes = [f"[PANEL {p['panel']}] {p['consenso'] or '(sin consenso)'}" for p in paneles]
    texto = "\n\n".join(partes)
    # CRITICA MUTUA ENTRE PANELES.
    consenso = {}
    if criticar and texto.strip():
        try:
            import egm as _eg
            base = []
            for i, p in enumerate(paneles):
                otro = paneles[(i + 1) % len(paneles)]["panel"]
                base.append(f"- PANEL {p['panel']}: critica la postura del PANEL {otro}")
            consenso = _eg.debatir_hasta_consenso(texto, base,
                                                 que="consenso de los paneles", max_rondas=3)
        except Exception as exc:  # noqa: BLE001
            consenso = {"error": repr(exc)}
    return {"equipo": eq, "paneles": paneles, "n_paneles": n_paneles,
            "texto": texto, "consenso": consenso, "web": bool(datos_web)}


def render(r, canal="texto"):
    """Texto legible del swarm."""
    if not r or r.get("error"):
        return f"No pude armar el swarm: {(r or {}).get('error', 'error')}"
    eq = r.get("equipo") or []
    out = [f"🐠 SWARM: {r['n_paneles']} paneles con el MISMO plantel "
           f"({len(eq)} goldfish)"]
    out.append("Plantel (igual en todos los paneles): " +
               ", ".join(g["nombre"] for g in eq))
    for p in r.get("paneles", []):
        ok = sum(1 for _, t in p["voces"] if t and t.lower() != "sin aporte")
        out.append(f"\n=== PANEL {p['panel']} ({ok}/{len(p['voces'])} voces) ===")
        if p.get("consenso"):
            out.append(p["consenso"][:500])
    c = r.get("consenso") or {}
    if c.get("criticas"):
        out.append(f"\n=== CRITICA MUTUA ENTRE PANELES (rondas={c.get('rondas')}) ===")
        for x in c["criticas"][:6]:
            out.append(f"- {str(x).lstrip('- ').strip()[:180]}")
    return "\n".join(out)


if __name__ == "__main__":
    ped = " ".join(sys.argv[1:]) or "conviene invertir en plazo fijo o en dolares"
    n = int(os.environ.get("SWARM_PANELES", "2"))
    e = int(os.environ.get("SWARM_EQUIPO", "4"))
    print(render(swarm(ped, n_paneles=n, n_equipo=e)))
