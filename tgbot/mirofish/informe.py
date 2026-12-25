"""ReportAgent: informe con herramientas (grafo, estadisticas, entrevistas).

El MiroFish original le da al agente un set de tools sobre el entorno
post-simulacion. Aca las herramientas son locales y el agente las elige en
un bucle corto antes de redactar.
"""
import html
import json
import re

from . import almacen, llm, simulacion

SECCIONES = ("Resumen ejecutivo", "Hallazgos", "Evolucion", "Actores clave",
             "Riesgos", "Prediccion", "Recomendaciones")

HERRAMIENTAS = {
    "grafo": "buscar en el grafo de conocimiento. args: {\"q\":\"consulta\"}",
    "estadisticas": "numeros de la simulacion (sentimiento, volumen, top posts). sin args",
    "entrevistar": "preguntarle a un agente. args: {\"agente\":\"nombre\",\"pregunta\":\"...\"}",
    "tendencias": "temas y hashtags mas repetidos. sin args",
}


def _herramienta(run, nombre, args, grafo, personas, eventos):
    if nombre == "grafo":
        return grafo.buscar(str((args or {}).get("q") or ""), 8)
    if nombre == "estadisticas":
        return simulacion.estadisticas(eventos)
    if nombre == "tendencias":
        temas = {}
        for e in eventos:
            for palabra in re.findall(r"#?\w{5,}", (e.get("texto") or "").lower()):
                temas[palabra] = temas.get(palabra, 0) + 1
        return {"temas": sorted(temas.items(), key=lambda x: -x[1])[:15]}
    if nombre == "entrevistar":
        pedido = args or {}
        buscado = str(pedido.get("agente") or "").lower()
        persona = next((p for p in personas
                        if buscado and buscado in p["nombre"].lower()), None)
        if not persona:
            return {"error": "no existe ese agente"}
        memoria = [e["texto"] for e in eventos
                   if e.get("agente") == persona["nombre"] and e.get("texto")][-5:]
        from . import personas as mod_personas
        respuesta = mod_personas.responder(
            persona, "twitter", pedido.get("pregunta") or "Que opinas?",
            memoria, grafo.contexto(persona.get("tema") or "", 4))
        return {"agente": persona["nombre"], "respuesta": respuesta}
    return {"error": "herramienta desconocida"}


def _fallback(tema, stats):
    return "\n".join([
        "## Resumen ejecutivo",
        "La simulacion sobre «%s» genero %d acciones y %d publicaciones."
        % (tema, stats["acciones"], stats["publicaciones"]),
        "",
        "## Hallazgos",
        "- Sentimiento promedio: %.2f (%d positivas, %d negativas, %d neutras)."
        % (stats["sentimiento_promedio"], stats["positivas"], stats["negativas"],
           stats["neutras"]),
        "- Plataformas: " + ", ".join("%s=%d" % kv for kv in stats["por_plataforma"].items()),
        "- Temas mas repetidos: " + ", ".join(
            list(stats["temas"].items())[:5] and
            ["%s (%d)" % kv for kv in list(stats["temas"].items())[:5]] or ["sin datos"]),
        "",
        "## Evolucion",
        "- Publicaciones por ronda: " + ", ".join(
            "%s=%d" % kv for kv in sorted(stats["por_ronda"].items())),
        "",
        "## Actores clave",
        "- " + ", ".join("%s (%d)" % kv for kv in
                         sorted(stats["por_agente"].items(), key=lambda x: -x[1])[:5]),
        "",
        "## Riesgos",
        "- Un sentimiento promedio %s sugiere %s."
        % ("negativo" if stats["sentimiento_promedio"] < -0.1 else "no negativo",
           "resistencia al tema" if stats["sentimiento_promedio"] < -0.1
           else "aceptacion moderada"),
        "",
        "## Prediccion",
        "- La conversacion %s en las proximas rondas. CONFIANZA: baja "
        "(informe generado sin modelo)." % (
            "se va a polarizar" if stats["negativas"] > stats["positivas"]
            else "se mantiene estable"),
        "",
        "## Recomendaciones",
        "- Repetir la simulacion con mas agentes y rondas para mayor confianza.",
    ])


def redactar(run, tema, pedido, grafo, personas, eventos, pasos=4):
    stats = simulacion.estadisticas(eventos)
    bitacora = []
    catalogo = "\n".join("- %s: %s" % kv for kv in HERRAMIENTAS.items())
    for _ in range(max(1, pasos)):
        dato = llm.objeto(
            "Sos el ReportAgent de MiroFish. Tenes herramientas para investigar "
            "la simulacion ya terminada. Elegi UNA por paso o termina.\n" + catalogo +
            '\nDevolve {"herramienta":"...","args":{...}} o {"listo":true}.',
            "PEDIDO: %s\nTEMA: %s\nAGENTES: %s\nYA CONSULTASTE:\n%s"
            % (pedido, tema, ", ".join(p["nombre"] for p in personas[:25]),
               json.dumps(bitacora, ensure_ascii=False)[:1500]), 250, {})
        if not isinstance(dato, dict) or dato.get("listo"):
            break
        nombre = str(dato.get("herramienta") or "")
        if nombre not in HERRAMIENTAS:
            break
        resultado = _herramienta(run, nombre, dato.get("args"), grafo, personas, eventos)
        bitacora.append({"herramienta": nombre, "args": dato.get("args"),
                         "resultado": resultado})
    try:
        import acervo_compartido
        acervo = acervo_compartido.bloque()
    except Exception:  # noqa: BLE001
        acervo = ""
    cuerpo = llm.texto(
        "Sos el ReportAgent de MiroFish. Escribi un informe en markdown, en "
        "espaniol, concreto y sin inventar datos. Secciones exactas: " +
        ", ".join("## " + s for s in SECCIONES) +
        ". En Prediccion inclui 'CONFIANZA: alta/media/baja'.",
        "PEDIDO: %s\nTEMA: %s\nESTADISTICAS: %s\nACERVO:\n%s\n"
        "DATOS DE HERRAMIENTAS:\n%s"
        % (pedido, tema, json.dumps(stats, ensure_ascii=False)[:1200],
           (acervo or "")[:900],
           json.dumps(bitacora, ensure_ascii=False)[:3000]), 1100)
    if len(cuerpo) < 200:
        cuerpo = _fallback(tema, stats)
    return {"markdown": cuerpo, "estadisticas": stats, "bitacora": bitacora}


def a_html(markdown, titulo=""):
    """Markdown minimo -> HTML (titulos, listas, parrafos, negritas)."""
    salida, en_lista = [], False
    for linea in (markdown or "").splitlines():
        limpia = html.escape(linea.strip())
        if limpia.startswith("### "):
            if en_lista:
                salida.append("</ul>")
                en_lista = False
            salida.append("<h3>%s</h3>" % limpia[4:])
        elif limpia.startswith("## "):
            if en_lista:
                salida.append("</ul>")
                en_lista = False
            salida.append("<h2>%s</h2>" % limpia[3:])
        elif limpia.startswith(("- ", "* ")):
            if not en_lista:
                salida.append("<ul>")
                en_lista = True
            salida.append("<li>%s</li>" % limpia[2:])
        elif not limpia:
            if en_lista:
                salida.append("</ul>")
                en_lista = False
        else:
            if en_lista:
                salida.append("</ul>")
                en_lista = False
            salida.append("<p>%s</p>" % limpia)
    if en_lista:
        salida.append("</ul>")
    cuerpo = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", "\n".join(salida))
    return ("<!doctype html><meta charset='utf-8'><title>%s</title>"
            "<style>body{font:16px/1.6 system-ui;max-width:820px;margin:40px auto;"
            "padding:0 16px;color:#1b1b1b}h2{margin-top:1.6em;border-bottom:1px solid "
            "#ddd;padding-bottom:.2em}</style><h1>%s</h1>%s"
            % (html.escape(titulo), html.escape(titulo), cuerpo))
