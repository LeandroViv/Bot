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
def _acervo(pedido):
    """El ACERVO acumulado para que CADA plantel lo consulte al armarse.

    Incluye lo que descubrieron las leyes/silogismos/reglas (`abstraer_mas`) Y
    **lo que estudiaron los departamentos de la universidad**. FALLO REAL
    (28/11): solo se inyectaba `abstraer_mas`; los apuntes de la facultad NO
    llegaban nunca a los goldfish espontaneos. Leandro: *"quiero ver si se
    activo la universidad de goldfish para que lo usen los goldfish
    espontaneos"* -> la respuesta era NO.
    """
    partes = []
    try:
        import abstraer_mas as _am
        _r = _am.resumen(pedido, maxn=8)
        if _r:
            partes.append(_r)
    except Exception:  # noqa: BLE001
        pass
    # UNIVERSIDAD: lo que ya se estudio sobre este tema (por facultad).
    try:
        import universidad as _uni
        # OJO: `apuntes_para()` devuelve una LISTA de hechos, no texto. Con el
        # `+` directo tiraba TypeError y la universidad no llegaba NUNCA
        # (medido 28/11: "universidad no disponible: TypeError").
        _ap = _uni.apuntes_para(pedido, max_deptos=2, max_hechos=6)
        if _ap:
            if isinstance(_ap, (list, tuple)):
                _ap = "\n".join("- " + str(h) for h in _ap)
            partes.append("\n=== LO QUE YA ESTUDIO LA FACULTAD SOBRE ESTO "
                          "(usalo; no lo contradigas) ===\n" + str(_ap))
    except Exception as _eu:  # noqa: BLE001
        print("  [swarm] universidad no disponible: %r" % (_eu,))
    return "\n".join(p for p in partes if p)


def _panel_uno(pedido, equipo, etiqueta, timeout=240):
    """Un panel = el equipo completo (mismos nombres que los demas paneles).

    Cada goldfish del equipo opina (en paralelo, en tandas) y despues el panel
    cierra su CONSENSO INTERNO. Devuelve {"panel":etiqueta,"voces":[...],
    "consenso":"..."}.
    """
    import egm as _eg
    # ACERVO: cada plantel CONSULTA lo ya descubierto (leyes, silogismos, reglas).
    _ac = _acervo(pedido)
    # Cada goldfish opina desde su angulo (BATCH: en tandas, con reintentos).
    consultas = []
    for g in equipo:
        consultas.append((
            f"Sos '{g['nombre']}' ({g['persona']}). Estas en el PANEL '{etiqueta}'. "
            "Opina en 2-3 lineas, concreto y desde TU angulo. Si no tenes nada "
            "que aportar, decí 'sin aporte'."
            + ("\n\nACERVO QUE YA DESCUBRIMOS (usalO si aplica):" + _ac if _ac else ""),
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


def _superar(pedido, equipo, etiqueta, base, ronda, timeout=240):
    """Un panel que SUPERA al anterior: recibe el consenso previo y lo MEJORA.

    El usuario: "que los paneles critiquen y vayan superando paneles anteriores".
    Aca el equipo NO parte de cero: ve el consenso de la ronda anterior, lo CRITICA
    y produce una version SUPERADORA (mas completa/concreta). Asi cada ronda mejora
    la anterior en vez de repetirla.
    """
    import egm as _eg
    _ac = _acervo(pedido)
    consultas = []
    for g in equipo:
        consultas.append((
            f"Sos '{g['nombre']}' ({g['persona']}), en el panel '{etiqueta}' "
            f"(ronda {ronda}). Te doy la propuesta de la ronda ANTERIOR. Tu trabajo: "
            "CRITICARLA y SUPERARLA (mejorarla, completar lo que falta, corregir lo "
            "flojo). NO la repitas: aporta algo NUEVO y mejor. 2-3 lineas."
            + ("\n\nACERVO QUE YA DESCUBRIMOS (usalO si aplica):" + _ac if _ac else ""),
            f"PEDIDO: {pedido}\n\nPROPUESTA ANTERIOR (a superar):\n{base[:1200]}"))
    voces = _eg._llm_batch(consultas, max_tokens=300)
    voces = [(equipo[i]["nombre"], (v or "").strip()) for i, v in enumerate(voces)]
    cuerpo = "\n".join(f"- {n}: {t[:300]}" for n, t in voces if t)
    consenso = ""
    try:
        consenso = _eg._llm(
            f"Sos el PANEL '{etiqueta}' (ronda {ronda}). Te doy la propuesta ANTERIOR "
            "y las criticas de tu equipo. Escribi la VERSION SUPERADORA: concreta, "
            "completa y mejor que la anterior (no la repitas). 3-4 lineas.",
            f"PEDIDO: {pedido}\n\nANTERIOR:\n{base[:1000]}\n\nCRITICAS:\n{cuerpo}",
            max_tokens=400)
        consenso = (consenso or "").strip()
    except Exception:  # noqa: BLE001
        consenso = ""
    return {"panel": etiqueta, "voces": voces, "consenso": consenso, "ronda": ronda}


def swarm(pedido, n_paneles=3, n_equipo=5, timeout=240, criticar=True, equipo=None,
          superar=True):
    """N PANELES con el MISMO plantel de goldfish, que se CRITICAN y se SUPERAN.

    - `equipo`: si se pasa, se usa ESE plantel (mismos nombres) en todos los paneles.
    - `superar=True` (lo pidio el usuario): los paneles van EN CADENA -> cada uno
      recibe el consenso del anterior y produce una version SUPERADORA. Asi el
      resultado final es mejor que cualquiera de los paneles por separado.
    - CUOTA: cada panel corre sus voces en TANDAS (`_llm_batch`) y el _llm ya rota
      proveedores -> el proceso se completa aunque haya topes.
    """
    if not pedido or len(pedido) < 4:
        return {"error": "decime que queres hacer"}
    eq = equipo or plantel(pedido, n=n_equipo)
    etiquetas = [chr(ord("A") + i) for i in range(n_paneles)]
    if superar:
        # EN CADENA: A -> B supera a A -> C supera a B...
        paneles = []
        base = ""
        for i, et in enumerate(etiquetas):
            if not base:
                p = _panel_uno(pedido, eq, et, timeout)
            else:
                p = _superar(pedido, eq, et, base, i + 1, timeout)
            paneles.append(p)
            base = p.get("consenso") or base
    else:
        # EN PARALELO (comportamiento viejo).
        with ThreadPoolExecutor(max_workers=min(n_paneles, 4)) as ex:
            paneles = list(ex.map(lambda et: _panel_uno(pedido, eq, et, timeout), etiquetas))
    # TEXTO: el consenso de cada panel (con su etiqueta).
    partes = [f"[PANEL {p['panel']}{' r' + str(p['ronda']) if p.get('ronda') else ''}] "
              f"{p['consenso'] or '(sin consenso)'}" for p in paneles]
    texto = "\n\n".join(partes)
    # CRITICA MUTUA ENTRE PANELES.
    consenso = {}
    if criticar and texto.strip():
        try:
            import egm as _eg
            base = []
            for i, p in enumerate(paneles):
                otro = paneles[(i + 1) % len(paneles)]
                base.append(
                    f"- PANEL {p['panel']} dice: \"{(p.get('consenso') or '')[:200]}\" "
                    f"-> critica CONCRETA a la postura del PANEL {otro['panel']} "
                    f"(\"{(otro.get('consenso') or '')[:200]}\")")
            consenso = _eg.debatir_hasta_consenso(texto, base,
                                                 que="consenso de los paneles", max_rondas=3)
        except Exception as exc:  # noqa: BLE001
            consenso = {"error": repr(exc)}
    return {"equipo": eq, "paneles": paneles, "n_paneles": n_paneles,
            "texto": texto, "consenso": consenso}


def render(r, canal="texto"):
    """Texto legible del swarm."""
    if not r or r.get("error"):
        return f"No pude armar el swarm: {(r or {}).get('error', 'error')}"
    eq = r.get("equipo") or []
    out = [f"🐠 SWARM: {r['n_paneles']} paneles con el MISMO plantel "
           f"({len(eq)} goldfish)"]
    out.append("Plantel (igual en todos los paneles): " +
               ", ".join(g["nombre"] for g in eq))
    ult = (r.get("paneles") or [{}])[-1]
    if ult.get("consenso"):
        out.append(f"\n=== RESULTADO FINAL (PANEL {ult['panel']}"
                   f"{', superador r' + str(ult['ronda']) if ult.get('ronda') else ''}) ===")
        out.append(ult["consenso"][:900])
    for p in r.get("paneles", []):
        ok = sum(1 for _, t in p["voces"] if t and t.lower() != "sin aporte")
        etq = f"ronda {p['ronda']}" if p.get("ronda") else "base"
        out.append(f"\n=== PANEL {p['panel']} ({etq}, {ok}/{len(p['voces'])} voces) ===")
        if p.get("consenso"):
            out.append(p["consenso"][:400])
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
