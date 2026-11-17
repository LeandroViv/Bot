"""SWARM DE GOLDFISH: cada agente jcode ES un panel de goldfish.

IDEA (del usuario): "el jcode permite emplear varios agentes simultaneos;
combinaria eso con los goldfish para potenciarlos: que cada agente sea un panel
de goldfish y se critiquen mutuamente. Eso en apk, bots y la agenda".

COMO FUNCIONA (DOS NIVELES de debate):
  NIVEL 1 (adentro): cada agente jcode es un PANEL COMPLETO de goldfish. Convoca
    su propio panel (3 angulos), los hace debatir y devuelve SU consenso.
  NIVEL 2 (afuera): los N paneles corren EN PARALELO (N procesos jcode a la vez,
    livianos porque jcode es Rust) y despues los consensos se CRITICAN ENTRE SI
    (egm.debatir_hasta_consenso) hasta que no aporten nada nuevo.

Sirve para CUALQUIER modulo: apk (voz), bots (tgbot) y agenda.
Si jcode no esta disponible, cae al panel de goldfish de `egm` (solo LLM).
"""
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, "/workspace/tgbot")

JCODE = os.path.expanduser("~/.local/bin/jcode")
MODELO = os.environ.get("JCODE_MODEL", "nvidia/nemotron-3.5-bolt-e4b")
PROV = os.environ.get("JCODE_PROV", "nvidia-nim")


def hay_jcode():
    return os.path.isfile(JCODE) or bool(shutil.which("jcode"))


def _env():
    e = dict(os.environ)
    e["JCODE_NO_TELEMETRY"] = "1"
    e["PATH"] = os.path.expanduser("~/.local/bin") + ":" + e.get("PATH", "")
    # carga las keys del usuario (NVIDIA etc) si no estan en el env
    try:
        for ln in open("/workspace/.env.voz"):
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                e.setdefault(k.strip(), v.strip().strip('"'))
    except OSError:
        pass
    return e


def _limpiar(txt):
    """Saca el 'pensamiento' crudo del modelo y deja el CONSENSO.

    jcode devuelve TODO lo que el modelo escribio, incluido su razonamiento
    (<|channel>thought ... 'I will proceed...'). Nos quedamos con lo que va desde
    'CONSENSO DEL PANEL:' (o el ultimo parrafo util si no lo puso).
    """
    t = (txt or "").strip()
    if not t:
        return ""
    # saco los marcadores de "canal de pensamiento" del modelo.
    for marca in ("<|channel>thought", "<|channel>", "<|end|>", "<|assistant|>"):
        t = t.replace(marca, " ")
    # si puso el CONSENSO, me quedo con eso (es lo que vale).
    up = t.upper()
    for clave in ("CONSENSO DEL PANEL:", "CONSENSO DEL PANEL", "CONSENSO:"):
        i = up.rfind(clave)
        if i >= 0:
            t = t[i + len(clave):]
            break
    else:
        # sin CONSENSO explicito: saco las lineas de razonamiento obvias.
        lineas = [ln for ln in t.splitlines()
                  if not ln.strip().lower().startswith(
                      ("i will", "i see", "the user", "i previously", "i need",
                       "let me", "okay", "sure,", "step "))]
        t = "\n".join(lineas)
    return t.strip()[:1500]


def _agente(pedido, persona, cwd=None, timeout=240, nombre=None):
    """Un agente jcode = un PANEL COMPLETO de goldfish.

    Cada agente convoca SU PROPIO panel (varios goldfish con angulos distintos),
    los hace debatir INTERNAMENTE y devuelve el CONSENSO de su panel. Despues los
    consensos de los N paneles se critican ENTRE SI (capa de afuera).
    """
    encargo = (
        f"Sos un PANEL COMPLETO de goldfish, coordinado por el rol '{persona}' "
        f"({persona_desc(persona)}).\n"
        "PROCEDIMIENTO OBLIGATORIO:\n"
        "1) Convoca 3 goldfish con angulos DISTINTOS y complementarios a tu rol "
        "(nombralos).\n"
        "2) Cada uno opina sobre el pedido desde su angulo (1-2 lineas).\n"
        "3) Hacelos debatir: que se critiquen entre si y descarten lo flojo.\n"
        "4) Cierra con 'CONSENSO DEL PANEL:' y la propuesta CONCRETA y APLICABLE.\n"
        "Se breve y concreto: la propuesta tiene que poder implementarse.\n\n"
        f"PEDIDO: {pedido}"
    )
    cmd = [JCODE, "-p", PROV, "--model", MODELO, "run", "--json", encargo]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           cwd=cwd or "/workspace", env=_env())
        txt = ""
        try:
            d = json.loads(r.stdout[r.stdout.index("{"):r.stdout.rindex("}") + 1])
            txt = (d.get("text") or "").strip()
        except Exception:  # noqa: BLE001
            txt = (r.stdout or "").strip()
        txt = _limpiar(txt)
        return {"texto": txt, "ok": bool(txt), "persona": nombre or persona}
    except subprocess.TimeoutExpired:
        return {"texto": "", "ok": False, "persona": nombre or persona, "error": "timeout"}
    except Exception as exc:  # noqa: BLE001
        return {"texto": "", "ok": False, "persona": nombre or persona, "error": repr(exc)}


def persona_desc(nombre):
    for n, d in PERSONAS:
        if n == nombre:
            return d
    return nombre


# PERSONAS de goldfish (cada agente mira desde un angulo distinto).
# Cada COORDINADOR arma su panel completo con este sesgo.
PERSONAS = [
    ("Esceptico", "tu panel desconfia de lo facil: buscan el error logico y lo que puede fallar"),
    ("Arquitecto", "tu panel mira la estructura: si encaja y no rompe lo que ya anda"),
    ("Lector Nuevo", "tu panel no conoce el proyecto: dice que no se entiende y que falta"),
    ("Verificador", "tu panel comprueba datos, bordes y casos raros"),
    ("Optimizador", "tu panel busca velocidad/eficiencia (SIMD, menos pasos)"),
    ("Popper", "tu panel busca un ejemplo que REFUTE la idea; si lo hay, la reformula"),
]


def _panel(n):
    """Elige n personas (rotando) para los agentes."""
    if n >= len(PERSONAS):
        return PERSONAS
    return PERSONAS[:n]


def _critica(objeto, que="propuesta", paneles=None):
    """CRITICA MUTUA entre los paneles (capa de afuera).

    Las criticas de arranque salen de lo que DIJO cada panel (no de las personas):
    cada panel arranca con una critica a OTRO panel. Despues el egm los hace
    debatir hasta el consenso.
    """
    try:
        import egm
        nombres = [p["persona"] for p in (paneles or [])] or [p[0] for p in PERSONAS[:3]]
        base = []
        for i, nom in enumerate(nombres):
            otro = nombres[(i + 1) % len(nombres)]
            base.append(f"- {nom}: critica la propuesta del panel '{otro}' "
                        "(que le parece flojo o incompleto)")
        return egm.debatir_hasta_consenso(objeto, base, que=que, max_rondas=3)
    except Exception as exc:  # noqa: BLE001
        return {"criticas": [], "error": repr(exc)}


def swarm(pedido, n=4, cwd=None, timeout=240, criticar=True):
    """LANZA n agentes jcode EN PARALELO (cada uno un goldfish) y los hace debatir.

    Devuelve {"agentes":[{persona,texto,ok}], "consenso":{...}, "texto": "..."}.
    """
    if not pedido or len(pedido) < 4:
        return {"error": "decime que queres hacer"}
    personas = _panel(n)
    if not hay_jcode():
        return {"error": "jcode no esta instalado", "agentes": []}
    # 1) WORKERS EN PARALELO: cada agente es un goldfish.
    with ThreadPoolExecutor(max_workers=min(len(personas), 8)) as ex:
        agentes = list(ex.map(lambda p: _agente(pedido, p[1], cwd, timeout, p[0]), personas))
    vivos = [a for a in agentes if a["ok"]]
    # 2) TEXTO: junto el CONSENSO de cada panel (uno por agente).
    partes = [f"[PANEL de {a['persona']}] {a['texto']}" for a in vivos]
    texto = "\n\n".join(partes) if partes else ""
    # 3) CRITICA MUTUA ENTRE PANELES (capa de afuera): los N paneles se critican.
    consenso = {}
    if criticar and texto:
        consenso = _critica(texto, que="consenso de los paneles", paneles=vivos)
    return {"agentes": agentes, "n": len(personas), "ok_n": len(vivos),
            "texto": texto, "consenso": consenso}


def render(r, canal="texto"):
    """Texto legible del swarm (para el bot/voz)."""
    if not r or r.get("error"):
        return f"No pude armar el swarm: {(r or {}).get('error', 'error')}"
    out = [f"🐠 SWARM DE GOLDFISH ({r['ok_n']}/{r['n']} agentes en paralelo)"]
    for a in r.get("agentes", []):
        estado = "ok" if a.get("ok") else (a.get("error") or "sin respuesta")
        out.append(f"- {a['persona']}: {estado}")
    c = r.get("consenso") or {}
    if c.get("criticas"):
        out.append(f"\nCriticas (rondas={c.get('rondas')}, consenso={c.get('consenso')}):")
        for x in c["criticas"][:6]:
            out.append(f"- {str(x).lstrip('- ').strip()}")
    if r.get("texto"):
        out.append("\n--- lo que propuso el panel ---\n" + r["texto"][:1200])
    return "\n".join(out)


if __name__ == "__main__":
    pedido = " ".join(sys.argv[1:]) or "decime en una frase que aporta un swarm de agentes"
    n = int(os.environ.get("SWARM_N", "3"))
    r = swarm(pedido, n=n, criticar=True)
    print(render(r))
