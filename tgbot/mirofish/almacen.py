"""Persistencia de las corridas de MiroFish (reemplaza la DB de proyectos).

Cada corrida vive en `tgbot/memoria/mirofish/<id>/`:
  proyecto.json   estado, fases y pedido
  material.json   lo que se ingirio + trozos
  grafo.db        grafo de conocimiento (SQLite)
  agentes.json    perfiles de las personas
  simulacion.jsonl  acciones de la red social simulada
  informe.md/.html
  charlas/        conversaciones con agentes
"""
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "memoria", "mirofish")
_LOCK = threading.Lock()

FASES = ("ingesta", "ontologia", "grafo", "personas", "simulacion", "informe")


def _slug(tema, largo=28):
    plano = unicodedata.normalize("NFKD", tema or "simulacion")
    plano = plano.encode("ascii", "ignore").decode()
    plano = re.sub(r"[^a-zA-Z0-9]+", "-", plano).strip("-").lower()
    return (plano[:largo] or "simulacion").strip("-")


def _escribir(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def ruta(run, *partes):
    return os.path.join(BASE, run, *partes)


def crear(tema, pedido="", material="", n=6, rondas=3,
          plataformas=("twitter", "reddit"), modo="auto", turnos=None,
          llm_por_turno=None):
    run = "%s-%s" % (_slug(tema), time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(ruta(run, "charlas"), exist_ok=True)
    proyecto = {
        "id": run,
        "tema": (tema or "").strip(),
        "pedido": (pedido or tema or "").strip(),
        "creado": time.time(),
        "estado": "corriendo",
        "fase": "ingesta",
        "fases": {f: "pendiente" for f in FASES},
        "config": {"agentes": int(n), "rondas": int(rondas),
                   "plataformas": list(plataformas), "modo": modo,
                   "turnos": turnos, "llm_por_turno": llm_por_turno},
        "error": "",
    }
    _escribir(ruta(run, "proyecto.json"), proyecto)
    if material:
        _escribir(ruta(run, "material.json"), {"fuente": material, "texto": ""})
    return run


def proyecto(run):
    try:
        with open(ruta(run, "proyecto.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def guardar_proyecto(run, datos):
    _escribir(ruta(run, "proyecto.json"), datos)


def marcar(run, fase, estado="ok", detalle=""):
    with _LOCK:
        p = proyecto(run)
        if not p:
            return
        p.setdefault("fases", {})[fase] = estado
        p["fase"] = fase
        p["actualizado"] = time.time()
        if detalle:
            p["detalle"] = str(detalle)[:500]
        if estado == "error":
            p["estado"] = "error"
            p["error"] = str(detalle)[:500]
        elif fase == "informe" and estado == "ok":
            p["estado"] = "listo"
        guardar_proyecto(run, p)


def guardar(run, nombre, datos):
    _escribir(ruta(run, nombre), datos)


def leer(run, nombre, defecto=None):
    try:
        with open(ruta(run, nombre), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return defecto if defecto is not None else {}


def agregar_evento(run, evento):
    with _LOCK:
        with open(ruta(run, "simulacion.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(evento, ensure_ascii=False) + "\n")


def agregar_eventos(run, lista):
    """Escribe varios eventos de una sola vez (clave para miles de agentes)."""
    if not lista:
        return
    with _LOCK:
        with open(ruta(run, "simulacion.jsonl"), "a", encoding="utf-8") as fh:
            fh.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in lista)


def contar_eventos(run):
    total = 0
    try:
        with open(ruta(run, "simulacion.jsonl"), encoding="utf-8") as fh:
            for _ in fh:
                total += 1
    except OSError:
        return 0
    return total


def eventos(run, plataforma=None, ronda=None, limite=None, agente=None,
            desde=None, orden=None):
    salida = []
    try:
        with open(ruta(run, "simulacion.jsonl"), encoding="utf-8") as fh:
            for linea in fh:
                try:
                    ev = json.loads(linea)
                except ValueError:
                    continue
                if plataforma and ev.get("plataforma") != plataforma:
                    continue
                if ronda is not None and ev.get("ronda") != ronda:
                    continue
                if agente and ev.get("agente") != agente:
                    continue
                salida.append(ev)
    except OSError:
        return []
    if orden == "puntaje":
        salida.sort(key=lambda e: (e.get("likes", 0) + 2 * e.get("reposteos", 0)
                                   + 2 * e.get("respuestas", 0)
                                   - e.get("dislikes", 0)), reverse=True)
    if desde is not None:
        return salida[desde:desde + limite] if limite else salida[desde:]
    return salida[-limite:] if limite else salida


def charla(run, agente, mensaje=None):
    """Lee o agrega un turno de charla con un agente."""
    archivo = ruta(run, "charlas", _slug(agente, 40) + ".jsonl")
    os.makedirs(os.path.dirname(archivo), exist_ok=True)
    if mensaje:
        with _LOCK:
            with open(archivo, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(mensaje, ensure_ascii=False) + "\n")
        return []
    turnos = []
    try:
        with open(archivo, encoding="utf-8") as fh:
            for linea in fh:
                try:
                    turnos.append(json.loads(linea))
                except ValueError:
                    continue
    except OSError:
        pass
    return turnos


def lista(limite=30):
    salida = []
    try:
        nombres = [d for d in os.listdir(BASE) if os.path.isdir(os.path.join(BASE, d))]
    except OSError:
        return []
    for nombre in nombres:
        p = proyecto(nombre)
        if p:
            salida.append({"id": p.get("id"), "tema": p.get("tema"),
                           "estado": p.get("estado"), "fase": p.get("fase"),
                           "creado": p.get("creado")})
    salida.sort(key=lambda x: x.get("creado") or 0, reverse=True)
    return salida[:limite]


def estado(run):
    p = proyecto(run)
    if not p:
        return {"error": "no existe la corrida %s" % run}
    evs = eventos(run)
    agentes = leer(run, "agentes.json", [])
    return {
        "id": p.get("id"), "tema": p.get("tema"), "estado": p.get("estado"),
        "fase": p.get("fase"), "fases": p.get("fases"), "error": p.get("error"),
        "config": p.get("config"), "eventos": len(evs),
        "agentes": len(agentes) if isinstance(agentes, list) else 0,
        "rondas_hechas": max([e.get("ronda", 0) for e in evs] or [0]),
        "informe": bool(os.path.isfile(ruta(run, "informe.md"))),
    }
