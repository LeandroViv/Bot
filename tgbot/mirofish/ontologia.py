"""Ontologia y extraccion del grafo (fases 1 y 2 del MiroFish original).

`ontology_generator` define que tipos de entidad/relacion existen en el
material; `graph_builder` los extrae trozo por trozo y los vuelca al grafo.
"""
from . import llm

ONTOLOGIA_DEFECTO = {
    "entidades": [
        {"tipo": "persona", "descripcion": "individuo con nombre o rol publico",
         "atributos": ["rol", "postura"]},
        {"tipo": "organizacion", "descripcion": "empresa, institucion u ONG",
         "atributos": ["rubro", "alcance"]},
        {"tipo": "lugar", "descripcion": "ciudad, pais, zona",
         "atributos": ["region"]},
        {"tipo": "evento", "descripcion": "hecho con fecha o consecuencia",
         "atributos": ["fecha", "efecto"]},
        {"tipo": "tema", "descripcion": "concepto, politica, producto o discusion",
         "atributos": ["estado"]},
    ],
    "relaciones": [
        {"tipo": "afecta", "descripcion": "una entidad cambia la situacion de otra"},
        {"tipo": "opina_sobre", "descripcion": "postura de una entidad frente a un tema"},
        {"tipo": "depende_de", "descripcion": "relacion de dependencia"},
        {"tipo": "parte_de", "descripcion": "pertenencia"},
    ],
}


def generar(texto):
    dato = llm.objeto(
        "Sos el generador de ONTOLOGIA de MiroFish. Del material deduci que "
        "tipos de entidades y de relaciones hay. Devolve JSON con la forma: "
        '{"entidades":[{"tipo":"...","descripcion":"...","atributos":["..."]}],'
        '"relaciones":[{"tipo":"...","descripcion":"..."}]}. Maximo 6 tipos de '
        "entidad y 6 de relacion, en espaniol, sin repetir.",
        "MATERIAL:\n" + (texto or "")[:2500], 700, ONTOLOGIA_DEFECTO)
    if not isinstance(dato, dict) or not dato.get("entidades"):
        return ONTOLOGIA_DEFECTO
    dato.setdefault("relaciones", ONTOLOGIA_DEFECTO["relaciones"])
    return dato


def _tipos(ontologia):
    return ", ".join(e.get("tipo", "") for e in ontologia.get("entidades", []))


def _prompt_extractor(ontologia):
    return (
        "Sos el extractor de GRAFO de MiroFish. Del fragmento saca entidades y "
        "relaciones REALES (no inventes). Tipos de entidad: %s. Tipos de "
        "relacion: %s. Escribi una linea por dato, con este formato exacto y sin "
        "nada mas:\nENTIDAD | nombre | tipo | resumen de una linea\n"
        "RELACION | origen | destino | tipo | hecho de una linea\n"
        "Maximo 8 entidades y 6 relaciones." % (
            _tipos(ontologia),
            ", ".join(r.get("tipo", "") for r in ontologia.get("relaciones", []))))


def construir(tema, trozos, grafo, max_trozos=10, hilos=4):
    """Extrae en paralelo y vuelca al grafo. Devuelve un resumen de lo cargado."""
    ontologia = generar("\n\n".join(trozos[:3]) or tema)
    elegidos = trozos[:max_trozos]
    sistema = _prompt_extractor(ontologia)
    extraidos = llm.lineas_lote(
        [(sistema, "TEMA: %s\nFRAGMENTO:\n%s" % (tema, t)) for t in elegidos],
        700, hilos)

    entidades = aristas = 0
    permitidos = {e.get("tipo", "").lower(): e.get("tipo", "")
                  for e in ontologia.get("entidades", [])}
    for trozo, filas in zip(elegidos, extraidos):
        grafo.episodio(trozo, ronda=0, plataforma="documento", agente="material")
        for fila in filas:
            clase = fila[0].upper()
            if clase.startswith("ENTIDAD") and len(fila) >= 3:
                tipo = permitidos.get(fila[2].lower(), "tema")
                if grafo.entidad(fila[1], tipo,
                                 fila[3] if len(fila) > 3 else ""):
                    entidades += 1
            elif clase.startswith("RELACION") and len(fila) >= 4:
                grafo.entidad(fila[1])
                grafo.entidad(fila[2])
                grafo.arista(fila[1], fila[2], fila[3],
                             fila[4] if len(fila) > 4 else "")
                aristas += 1
    return {"ontologia": ontologia, "entidades": entidades, "aristas": aristas,
            "trozos": len(elegidos)}
