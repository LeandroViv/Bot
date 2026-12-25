"""MiroFish sin Docker: motor de enjambre completo, con piezas locales.

Que trae el MiroFish original (github.com/666ghj/MiroFish) y con que se
reemplaza aca:

  pieza original              reemplazo sin Docker
  --------------------------  ---------------------------------------------
  Zep Cloud (grafo+memoria)   SQLite + FTS5 (mirofish/grafo.py)
  Neo4j                       idem
  backend FastAPI + uv        las funciones de este paquete
  frontend Vue + build        voz/mirofish.html (vanilla JS, canvas)
  OASIS (Twitter/Reddit)      simulacion.py (feed dual, acciones, memoria)
  ReportAgent con tools       informe.py (grafo, stats, entrevistas)
  Docker Compose              nada: corre en el mismo python del server

API publica:
  crear(tema, material, n, rondas)  -> id de corrida (corre en segundo plano)
  simular(tema, ...)                -> corrida sincronica (compatibilidad)
  estado / lista / grafo / feed / informe / charlar / inyectar / render
"""
import json
import os
import sys
import threading
import traceback

from . import almacen, espontaneas
from . import grafo as mod_grafo, informe as mod_informe, llm
from . import ontologia, personas as mod_personas, render as mod_render
from . import simulacion, texto as mod_texto

__all__ = ["crear", "simular", "estado", "lista", "grafo", "feed", "contar",
           "informe",
           "charlar", "inyectar", "render", "disponible", "detalle", "borrar"]

PLATAFORMAS = ("twitter", "reddit")


def disponible():
    return llm.disponible()


def _guardar_en_acervo(run, tema, gente, datos):
    """Todo lo aprendido va al acervo compartido (voz/bot/agenda lo leen)."""
    markdown = datos.get("markdown") or ""
    stats = datos.get("estadisticas") or {}
    resumen = "%s — %d agentes, %d acciones, sentimiento %.2f. %s" % (
        tema, len(gente), stats.get("acciones", 0),
        stats.get("sentimiento_promedio", 0),
        " ".join(markdown.split())[:500])
    try:
        import acervo_compartido
        acervo_compartido.guardar("mirofish", resumen, "mirofish:" + run, nivel=2,
                                  cosechar=False)
        acervo_compartido.cosechar(markdown, "mirofish:" + run)
    except Exception:  # noqa: BLE001
        pass


def _grafo(run):
    return mod_grafo.Grafo(almacen.ruta(run, "grafo.db"))


def _fase(run, nombre, fn):
    almacen.marcar(run, nombre, "corriendo")
    resultado = fn()
    almacen.marcar(run, nombre, "ok")
    return resultado


def _correr(run, material_texto="", usar_egm=False, avisar=None):
    try:
        p = almacen.proyecto(run)
        tema = p.get("tema") or ""
        pedido = p.get("pedido") or tema
        cfg = p.get("config") or {}
        plataformas = tuple(cfg.get("plataformas") or PLATAFORMAS)
        modo = cfg.get("modo") or "auto"
        if modo == "auto":
            modo = "masivo" if int(cfg.get("agentes") or 6) > 40 else "chico"

        def ingesta():
            material = mod_texto.cargar(material_texto or tema)
            if not material.get("texto"):
                material = mod_texto.desde_texto(tema, "tema")
            trozos = mod_texto.trocear(material["texto"]) or [material["texto"] or tema]
            almacen.guardar(run, "material.json", {
                "titulo": material.get("titulo"), "origen": material.get("origen"),
                "texto": material["texto"][:20000], "trozos": trozos,
                "cuantos": len(trozos)})
            return {"trozos": len(trozos)}

        _fase(run, "ingesta", ingesta)
        material = almacen.leer(run, "material.json", {})
        trozos = material.get("trozos") or [tema]

        def fase_ontologia():
            onto = ontologia.generar("\n\n".join(trozos[:3]) or tema)
            almacen.guardar(run, "ontologia.json", onto)
            return onto

        _fase(run, "ontologia", fase_ontologia)

        def fase_grafo():
            g = _grafo(run)
            resumen = ontologia.construir(tema, trozos, g, max_trozos=10)
            resumen["estadisticas"] = g.estadisticas()
            return resumen

        construido = _fase(run, "grafo", fase_grafo)
        g = _grafo(run)
        contexto = g.contexto(tema, 8)

        def fase_personas():
            cuantos = int(cfg.get("agentes") or 6)
            entidades = g.todo()["nodos"]
            if modo == "masivo":
                gente = mod_personas.generar_masivo(
                    tema, contexto, cuantos, plataformas,
                    referentes=min(6, cuantos), semilla=cfg.get("semilla"),
                    entidades=entidades)
            else:
                gente = mod_personas.generar(tema, contexto, cuantos, plataformas)
            for persona in gente:
                persona["tema"] = tema
            almacen.guardar(run, "agentes.json", gente)
            banco = espontaneas.frases(tema, material.get("texto") or "")
            almacen.guardar(run, "frases.json", banco)
            return {"personas": len(gente), "frases": sum(len(v) for v in banco.values())}

        _fase(run, "personas", fase_personas)
        gente = almacen.leer(run, "agentes.json", [])
        if not gente:
            raise RuntimeError("no se pudieron generar personas")

        def fase_simulacion():
            inyecciones = almacen.leer(run, "inyecciones.json", {})
            ajustes = dict(cfg, tema=tema, modo=modo,
                           banco=almacen.leer(run, "frases.json", {}),
                           material=(material.get("texto") or "")[:4000])
            motor = simulacion.correr_masivo if modo == "masivo" else simulacion.correr
            resultado = motor(run, tema, gente, g, ajustes, inyecciones, avisar)
            almacen.guardar(run, "simulacion_resumen.json",
                            simulacion.estadisticas(resultado["eventos"]))
            return {"eventos": resultado["total"]}

        _fase(run, "simulacion", fase_simulacion)
        eventos = almacen.eventos(run)

        def fase_informe():
            datos = mod_informe.redactar(run, tema, pedido, g, gente, eventos)
            criticas = []
            if usar_egm and datos.get("markdown"):
                try:
                    import egm
                    corregido, criticas = egm.revisar(tema, datos["markdown"])
                    if corregido and len(corregido) > 200:
                        datos["markdown"] = corregido
                except Exception:  # noqa: BLE001
                    pass
            almacen.guardar(run, "informe.json", {
                "markdown": datos["markdown"], "estadisticas": datos["estadisticas"],
                "criticas_egm": criticas})
            with open(almacen.ruta(run, "informe.md"), "w", encoding="utf-8") as fh:
                fh.write(datos["markdown"])
            with open(almacen.ruta(run, "informe.html"), "w", encoding="utf-8") as fh:
                fh.write(mod_informe.a_html(datos["markdown"], "MiroFish · " + tema))
            _guardar_en_acervo(run, tema, gente, datos)
            return {"informe": len(datos["markdown"])}

        _fase(run, "informe", fase_informe)
        p = almacen.proyecto(run)
        p["estado"] = "listo"
        p["grafo"] = construido.get("estadisticas")
        almacen.guardar_proyecto(run, p)
        return True
    except Exception as exc:  # noqa: BLE001
        p = almacen.proyecto(run)
        p["estado"] = "error"
        p["error"] = "%s: %s" % (type(exc).__name__, exc)
        p["traza"] = traceback.format_exc()[-1500:]
        almacen.guardar_proyecto(run, p)
        return False


def crear(tema, material="", n=6, rondas=3, plataformas=PLATAFORMAS,
          usar_egm=False, modo="auto", turnos=None, llm_por_turno=None):
    tema = (tema or "").strip()
    if not tema:
        raise ValueError("falta el tema")
    run = almacen.crear(tema, pedido=tema, material=material, n=n, rondas=rondas,
                        plataformas=plataformas, modo=modo, turnos=turnos,
                        llm_por_turno=llm_por_turno)
    hilo = threading.Thread(target=_correr, args=(run, material, usar_egm), daemon=True)
    hilo.start()
    return run


def simular(tema, texto=None, material=None, n=5, rondas=2, egm=False, modo="auto"):
    """Corrida sincronica (la usa la voz y el bot). Devuelve el dict de siempre."""
    tema = (tema or "").strip()
    if not tema:
        return {"error": "falta el tema"}
    fuente = material or texto or ""
    run = almacen.crear(tema, pedido=tema, material=fuente, n=n, rondas=rondas,
                        modo=modo)
    ok = _correr(run, fuente, egm)
    p = almacen.proyecto(run)
    if not ok:
        return {"error": p.get("error") or "fallo la simulacion", "run": run}
    datos = almacen.leer(run, "informe.json", {})
    g = _grafo(run)
    gente = almacen.leer(run, "agentes.json", [])
    eventos = almacen.eventos(run)
    posturas = {e["agente"]: e["texto"] for e in eventos if e.get("texto")}
    return {
        "tema": tema, "run": run,
        "semilla": {"entidades": [e["nombre"] for e in g.todo()["nodos"]],
                    "hechos": [a["hecho"] for a in g.todo()["aristas"] if a.get("hecho")],
                    "estadisticas": g.estadisticas()},
        "personas": gente,
        "rondas": [{"ronda": r} for r in range(1, int(rondas) + 1)],
        "posturas": posturas,
        "informe": datos.get("markdown", ""),
        "estadisticas": datos.get("estadisticas") or simulacion.estadisticas(eventos),
        "criticas_egm": datos.get("criticas_egm") or [],
    }


def render(r, canal="texto"):
    return mod_render.texto(r)


def estado(run):
    datos = almacen.estado(run)
    if datos.get("id"):
        datos["estadisticas"] = almacen.leer(run, "simulacion_resumen.json", {})
    return datos


def lista(limite=30):
    return almacen.lista(limite)


def grafo(run, q=None):
    g = _grafo(run)
    if q:
        return g.buscar(q, 12)
    datos = g.todo()
    datos["estadisticas"] = g.estadisticas()
    return datos


def feed(run, plataforma=None, ronda=None, limite=300, desde=None, orden=None):
    return almacen.eventos(run, plataforma, ronda, limite, desde=desde, orden=orden)


def contar(run):
    return almacen.contar_eventos(run)


def informe(run, formato="md"):
    p = almacen.proyecto(run)
    if formato == "html" and os.path.isfile(almacen.ruta(run, "informe.html")):
        with open(almacen.ruta(run, "informe.html"), encoding="utf-8") as fh:
            return fh.read()
    datos = almacen.leer(run, "informe.json", {})
    return {"tema": p.get("tema"), "markdown": datos.get("markdown", ""),
            "estadisticas": datos.get("estadisticas") or {},
            "criticas_egm": datos.get("criticas_egm") or []}


def charlar(run, agente, texto):
    gente = almacen.leer(run, "agentes.json", [])
    buscado = (agente or "").lower()
    persona = next((p for p in gente if buscado and buscado in p["nombre"].lower()), None)
    if not persona:
        return {"error": "no existe el agente %s" % agente}
    previos = almacen.charla(run, persona["nombre"])
    memoria = [e["texto"] for e in almacen.eventos(run, agente=persona["nombre"])
               if e.get("texto")][-6:]
    contexto = _grafo(run).contexto(texto or persona.get("tema") or "", 4)
    historia = "\n".join("%s: %s" % (t["quien"], t["texto"]) for t in previos[-8:])
    respuesta = mod_personas.responder(
        persona, "twitter", (historia + "\n" + texto) if historia else texto,
        memoria, contexto)
    almacen.charla(run, persona["nombre"],
                   {"quien": "usuario", "texto": texto})
    almacen.charla(run, persona["nombre"],
                   {"quien": persona["nombre"], "texto": respuesta})
    return {"agente": persona["nombre"], "respuesta": respuesta}


def charla_turnos(run, agente):
    """Historial de la charla con un agente (para la UI)."""
    gente = almacen.leer(run, "agentes.json", [])
    buscado = (agente or "").lower()
    persona = next((p for p in gente if buscado and buscado in p["nombre"].lower()), None)
    if not persona:
        return []
    return almacen.charla(run, persona["nombre"])


def inyectar(run, texto, ronda=None):
    return simulacion.inyectar(run, texto, ronda)


def detalle(run):
    p = almacen.proyecto(run)
    if not p:
        return {"error": "no existe la corrida %s" % run}
    gente = almacen.leer(run, "agentes.json", [])
    return {"proyecto": p, "estado": almacen.estado(run),
            "agentes": gente[:80], "total_agentes": len(gente),
            "material": {k: v for k, v in almacen.leer(run, "material.json", {}).items()
                         if k != "trozos"},
            "ontologia": almacen.leer(run, "ontologia.json", {})}


def borrar(run):
    import shutil
    destino = almacen.ruta(run)
    if os.path.isdir(destino) and os.path.abspath(destino).startswith(
            os.path.abspath(almacen.BASE)):
        shutil.rmtree(destino)
        return {"ok": True}
    return {"error": "no existe"}
