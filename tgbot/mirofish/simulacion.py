"""Simulacion dual (Twitter + Reddit) con memoria temporal.

Reemplaza OASIS del MiroFish original: no hace falta levantar dos plataformas
reales, alcanza con un feed por plataforma donde cada agente publica, responde,
repostea, reacciona o sigue. La memoria de cada agente son sus acciones
anteriores + lo que el grafo sabe + lo que se esta diciendo.
"""
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import almacen, espontaneas, llm

ACCIONES = ("publicar", "responder", "repostear", "like", "dislike", "seguir", "nada")


def config(tema, n=6, rondas=3, plataformas=("twitter", "reddit"), horas=1,
           modo="auto", turnos=None, llm_por_turno=None, semilla=None):
    """`modo`: chico (LLM por agente), masivo (turnos) o auto (n > 40 -> masivo)."""
    if modo == "auto":
        modo = "masivo" if n > 40 else "chico"
    return {"tema": tema, "agentes": n, "rondas": rondas,
            "plataformas": list(plataformas), "horas_por_ronda": horas,
            "prob_base": 0.55, "hilos": 4, "modo": modo,
            "turnos": int(turnos or 6),
            "llm_por_turno": int(llm_por_turno or (8 if modo == "masivo" else n)),
            "semilla": semilla}


def _puntaje(ev):
    return (ev.get("likes", 0) + 2 * ev.get("reposteos", 0)
            + 2 * ev.get("respuestas", 0) - ev.get("dislikes", 0))


def _tendencia(eventos, k=5):
    publicados = [e for e in eventos if e.get("accion") in ("publicar", "responder")]
    return sorted(publicados, key=_puntaje, reverse=True)[:k]


def _contexto_tendencia(eventos, k=5):
    lineas = []
    for e in _tendencia(eventos, k):
        lineas.append("[%s] %s (%s): %s" % (e["id"], e["agente"],
                                            e["plataforma"], e["texto"][:180]))
    return "\n".join(lineas)


def _memoria(run, agente, plataforma, eventos):
    propios = [e for e in eventos
               if e.get("agente") == agente and e.get("plataforma") == plataforma]
    return [e["texto"][:200] for e in propios if e.get("texto")][-4:]


def _acervo_texto():
    try:
        import acervo_compartido
        return acervo_compartido.bloque()
    except Exception:  # noqa: BLE001
        return ""


def _pistas_texto(tema):
    try:
        import universidad
        return universidad.pistas(tema)
    except Exception:  # noqa: BLE001
        return ""


def _prompt(persona, plataforma, cfg, grafo, tendencia, memoria, inyecciones):
    perfil = (persona.get("perfiles") or {}).get(plataforma) or {}
    sistema = (
        "Sos %s (%s) en %s. %s Tu sesgo: %s. Tu interes: %s. "
        "Estas en una simulacion social de MiroFish sobre: %s. "
        "Elegi UNA accion creible para este momento. Estilo: %s."
        % (persona.get("nombre"), perfil.get("usuario", ""), plataforma,
           persona.get("persona"), persona.get("sesgo"),
           ", ".join(persona.get("intereses") or [])[:120], cfg["tema"],
           perfil.get("estilo", "")))
    partes = []
    if inyecciones:
        partes.append("PASO ALGO NUEVO (reacciona a esto):\n" +
                      "\n".join("- " + i for i in inyecciones))
    acervo = _acervo_texto()
    if acervo:
        partes.append("LO QUE VERA YA APRENDIO (usalo si viene al caso):\n"
                      + acervo[:800])
    pistas = _pistas_texto(cfg["tema"])
    if pistas:
        partes.append(pistas[:1000])
    contexto = grafo.contexto(cfg["tema"], 5) if grafo else ""
    if contexto:
        partes.append("DATOS DEL MUNDO:\n" + contexto[:900])
    if memoria:
        partes.append("LO QUE VOS YA DIJISTE:\n" + "\n".join("- " + m for m in memoria))
    if tendencia:
        partes.append("LO QUE SE ESTA DICIENDO:\n" + tendencia)
    partes.append(
        "Acciones posibles: publicar (post nuevo), responder (contestar un post), "
        "repostear, like, dislike, seguir (a otro agente), nada.\n"
        "Reglas: en la ronda 1 publica algo; en las rondas siguientes reacciona "
        "(like, dislike, repostear o responder) salvo que tengas una idea nueva. "
        "No repitas lo que ya dijiste. Si reaccionas, el objetivo TIENE que ser "
        "uno de los ids de arriba (ejemplo: p0003).\n"
        'Devolve JSON: {"accion":"...","texto":"...","titulo":"titular (solo reddit)",'
        '"objetivo":"p0003 o nombre del agente","sentimiento":-1.0,'
        '"tema":"de que habla"}')
    return sistema, "\n\n".join(partes)


def _decidir(persona, plataforma, cfg, grafo, tendencia, memoria, inyecciones):
    sistema, user = _prompt(persona, plataforma, cfg, grafo, tendencia, memoria,
                            inyecciones)
    return _normalizar(llm.objeto(sistema, user, 400, {}))


def _aplicar(evento, eventos, indice):
    """Suma la accion al feed y devuelve el evento ya numerado."""
    evento["id"] = "p%04d" % indice
    eventos.append(evento)
    if evento["accion"] == "responder" and evento.get("objetivo"):
        for otro in eventos:
            if otro.get("id") == evento["objetivo"]:
                otro["respuestas"] = otro.get("respuestas", 0) + 1
                break
    elif evento["accion"] == "repostear" and evento.get("objetivo"):
        for otro in eventos:
            if otro.get("id") == evento["objetivo"]:
                otro["reposteos"] = otro.get("reposteos", 0) + 1
                break
    elif evento["accion"] in ("like", "dislike") and evento.get("objetivo"):
        for otro in eventos:
            if otro.get("id") == evento["objetivo"]:
                clave = "likes" if evento["accion"] == "like" else "dislikes"
                otro[clave] = otro.get(clave, 0) + 1
                break
    return evento


def _objetivo_valido(accion, objetivo, eventos, plataforma):
    """Las reacciones necesitan un post real: si el modelo no lo da, va al top."""
    if accion not in ("like", "dislike", "repostear", "responder"):
        return objetivo
    candidatos = [e for e in eventos
                  if e.get("plataforma") == plataforma and e.get("texto")]
    ids = [e["id"] for e in candidatos]
    if objetivo in ids:
        return objetivo
    if not candidatos:
        return ""
    return max(candidatos, key=_puntaje)["id"]


def correr(run, tema, personas, grafo, cfg, inyecciones=None, avisar=None):
    eventos = []
    indice = 0
    inicio = datetime.now()
    total_rondas = max(1, int(cfg.get("rondas") or 3))
    for ronda in range(1, total_rondas + 1):
        nuevas = list((inyecciones or {}).get(ronda, []))
        for plataforma in cfg["plataformas"]:
            previos = [e for e in eventos if e.get("plataforma") == plataforma]
            tendencia = _contexto_tendencia(previos)
            tareas = []
            for persona in personas:
                prob = persona.get("actividad", 0.5) * cfg.get("prob_base", 0.55) * 2
                if ronda == 1 and not any(
                        e.get("agente") == persona["nombre"] and
                        e.get("plataforma") == plataforma for e in eventos):
                    prob = 1.0
                if random.random() > min(0.9, prob):
                    continue
                tareas.append((persona, _memoria(run, persona["nombre"], plataforma,
                                                 previos)))
            if not tareas:
                continue
            with ThreadPoolExecutor(max_workers=cfg.get("hilos", 4)) as pool:
                futuros = [(p, pool.submit(_decidir, p, plataforma, cfg, grafo,
                                           tendencia, mem, nuevas))
                           for p, mem in tareas]
                decididos = [(p, f.result()) for p, f in futuros]
            for persona, decision in decididos:
                if decision.get("accion") == "nada":
                    continue
                indice += 1
                hora = inicio + timedelta(hours=(ronda - 1) * cfg.get("horas_por_ronda", 1),
                                          minutes=random.randint(0, 55))
                evento = {
                    "id": "p%04d" % indice, "ronda": ronda,
                    "plataforma": plataforma, "agente": persona["nombre"],
                    "usuario": ((persona.get("perfiles") or {}).get(plataforma)
                                or {}).get("usuario", ""),
                    "accion": decision["accion"], "texto": decision.get("texto", ""),
                    "titulo": decision.get("titulo", ""),
                    "sentimiento": decision.get("sentimiento", 0),
                    "tema": decision.get("tema", ""), "objetivo": decision.get("objetivo", ""),
                    "hora": hora.isoformat(timespec="minutes"),
                    "likes": 0, "dislikes": 0, "reposteos": 0, "respuestas": 0,
                }
                evento["objetivo"] = _objetivo_valido(evento["accion"], evento["objetivo"],
                                                      eventos, plataforma)
                if evento["accion"] in ("like", "dislike", "repostear", "responder") \
                        and not evento["objetivo"]:
                    continue
                _aplicar(evento, eventos, indice)
                almacen.agregar_evento(run, evento)
                if evento.get("texto"):
                    grafo.episodio(evento["texto"], ronda, plataforma,
                                   persona["nombre"])
        if avisar:
            avisar("ronda %d/%d: %d acciones" % (ronda, total_rondas, len(eventos)))
    return {"eventos": eventos, "total": len(eventos), "rondas": total_rondas}



# --- modo masivo: turnos ---------------------------------------------------
# Miles de agentes: en cada turno solo unos pocos piensan con el LLM (una sola
# llamada en lote); el resto reacciona con reglas de persona y contagio.

def _frase(banco, signo, rng, tema):
    """Frase para el agente que no piensa: sale del banco generado por corrida."""
    opciones = (banco or {}).get(signo) or []
    if opciones:
        return rng.choice(opciones)
    # emergencia sin LLM ni material: frase armada con el tema
    arranque = {"pro": "Puede servir:", "contra": "No me cierra:",
                "neutro": "Habria que ver:"}[signo]
    return "%s %s" % (arranque, tema or "el tema")


def _plantilla(persona, rng, tema, signo, banco=None):
    base = float(persona.get("sentimiento_base") or 0)
    if signo is None:
        signo = "pro" if base > 0.15 else "contra" if base < -0.15 else "neutro"
    return _frase(banco, signo, rng, tema)


def _normalizar(dato):
    """Valida la accion que devuelve el modelo (compartido con el modo chico)."""
    if not isinstance(dato, dict):
        return {"accion": "nada"}
    accion = str(dato.get("accion") or "").strip().lower()
    if accion not in ACCIONES:
        accion = "publicar" if dato.get("texto") else "nada"
    texto = str(dato.get("texto") or "").strip()
    if accion in ("publicar", "responder", "repostear") and len(texto) < 8:
        accion = "nada"
    try:
        sentimiento = max(-1.0, min(1.0, float(dato.get("sentimiento") or 0)))
    except (TypeError, ValueError):
        sentimiento = 0.0
    return {"accion": accion, "texto": texto[:700],
            "titulo": str(dato.get("titulo") or "")[:160],
            "objetivo": str(dato.get("objetivo") or "")[:80],
            "sentimiento": round(sentimiento, 2),
            "tema": str(dato.get("tema") or "")[:120]}


def _llm_turno(muestra, plataforma, cfg, grafo, tendencia, memoria, inyecciones, tema):
    """UNA llamada al LLM para todos los agentes del turno."""
    if not muestra:
        return []
    filas = []
    for i, persona in enumerate(muestra, 1):
        mem = memoria.get(persona["nombre"]) or []
        filas.append("%d) %s | %s | %s | intereses: %s | memoria: %s" % (
            i, persona["nombre"], persona.get("profesion"), persona.get("sesgo"),
            ", ".join(persona.get("intereses") or [])[:60],
            (" / ".join(mem[-2:])[:110] if mem else "nada")))
    estilo = ("mensajes cortos con hashtags" if plataforma == "twitter"
              else "titulo y cuerpo de foro")
    sistema = (
        "Sos el motor de simulacion social de MiroFish en %s. Para CADA agente "
        "elegi UNA accion creible segun su perfil y lo que se dice. Acciones: "
        "publicar, responder, repostear, like, dislike, seguir, nada. Estilo: %s. "
        "No repitas textos entre agentes." % (plataforma, estilo))
    partes = ["TEMA: %s" % tema]
    if inyecciones:
        partes.append("PASO ALGO NUEVO:\n" + "\n".join("- " + i for i in inyecciones))
    acervo = _acervo_texto()
    if acervo:
        partes.append("LO QUE VERA YA APRENDIO:\n" + acervo[:700])
    pistas = _pistas_texto(tema)
    if pistas:
        partes.append(pistas[:900])
    contexto = grafo.contexto(tema, 4) if grafo else ""
    if contexto:
        partes.append("DATOS DEL MUNDO:\n" + contexto[:700])
    partes.append("AGENTES:\n" + "\n".join(filas))
    if tendencia:
        partes.append("LO QUE SE DICE:\n" + tendencia)
    partes.append(
        'Devolve JSON: {"acciones":[{"agente":"...","accion":"...","texto":"...",'
        '"objetivo":"p0003","sentimiento":0.0,"titulo":"solo reddit"}]}')
    dato = llm.objeto(sistema, "\n\n".join(partes), 110 * len(muestra) + 250,
                      {"acciones": []})
    acciones = dato.get("acciones") if isinstance(dato, dict) else None
    if not isinstance(acciones, list):
        return []
    por_nombre = {p["nombre"].lower(): p for p in muestra}
    salida = []
    for accion in acciones:
        if not isinstance(accion, dict):
            continue
        persona = por_nombre.get(str(accion.get("agente") or "").strip().lower())
        if persona:
            salida.append((persona, _normalizar(accion)))
    return salida


def _regla(persona, plataforma, tendencia, rng, memoria, tema, banco=None):
    """Reaccion sin LLM: opinion propia + contagio de lo que se dice."""
    base = float(persona.get("sentimiento_base") or 0)
    propios = memoria.get(persona["nombre"]) or []
    actividad = float(persona.get("actividad") or 0.5)
    if not propios and rng.random() < 0.25 + actividad * 0.35:
        return {"accion": "publicar", "texto": _plantilla(persona, rng, tema, None, banco),
                "sentimiento": round(max(-1, min(1, base + rng.uniform(-0.15, 0.15))), 2),
                "tema": tema}
    if not tendencia:
        return {"accion": "nada"}
    orden = sorted(tendencia,
                   key=lambda e: abs(base - float(e.get("sentimiento") or 0))
                   + rng.random() * 0.4)
    # 70% busca con quien coincidir; el resto va a discutir con el opuesto
    if rng.random() < 0.7:
        objetivo = orden[0]
    else:
        objetivo = orden[-1] if rng.random() < 0.6 else rng.choice(tendencia)
    acuerdo = 1 - min(1.0, abs(base - float(objetivo.get("sentimiento") or 0)) / 1.5)
    dado = rng.random()
    if acuerdo > 0.72:
        if dado < 0.55:
            return {"accion": "like", "objetivo": objetivo["id"], "sentimiento": base}
        if dado < 0.8:
            return {"accion": "repostear", "objetivo": objetivo["id"], "sentimiento": base}
        return {"accion": "responder", "objetivo": objetivo["id"],
                "texto": _plantilla(persona, rng, tema, "pro", banco),
                "sentimiento": base}
    if acuerdo < 0.5:
        if dado < 0.5:
            return {"accion": "dislike", "objetivo": objetivo["id"], "sentimiento": base}
        if dado < 0.82:
            return {"accion": "responder", "objetivo": objetivo["id"],
                    "texto": _plantilla(persona, rng, tema, "contra", banco),
                    "sentimiento": base}
        return {"accion": "nada"}
    if dado < 0.45:
        return {"accion": "like", "objetivo": objetivo["id"], "sentimiento": base}
    if dado < 0.6:
        return {"accion": "dislike", "objetivo": objetivo["id"], "sentimiento": base}
    return {"accion": "nada"}


def _engagement(nuevos, rng):
    """Alcance: los posts de gente con mas influencia juntan mas reacciones."""
    for ev in nuevos:
        if ev.get("accion") not in ("publicar", "responder"):
            continue
        alcance = 4 + int(50 * float(ev.get("influye") or 0.15))
        ev["likes"] = ev.get("likes", 0) + rng.randint(0, alcance)
        ev["dislikes"] = ev.get("dislikes", 0) + rng.randint(0, max(1, alcance // 4))
        ev["reposteos"] = ev.get("reposteos", 0) + rng.randint(0, max(1, alcance // 7))


def _evento(persona, plataforma, accion, ronda, hora, eventos, numero, rng):
    if accion.get("accion") == "nada":
        return None
    objetivo = _objetivo_valido(accion.get("accion"), accion.get("objetivo") or "",
                                eventos, plataforma)
    if accion.get("accion") in ("like", "dislike", "repostear", "responder") \
            and not objetivo:
        return None
    return {
        "id": "p%05d" % numero, "ronda": ronda, "plataforma": plataforma,
        "agente": persona["nombre"],
        "usuario": ((persona.get("perfiles") or {}).get(plataforma) or {}).get("usuario", ""),
        "accion": accion["accion"], "texto": accion.get("texto", ""),
        "titulo": accion.get("titulo", ""),
        "sentimiento": accion.get("sentimiento", 0),
        "tema": accion.get("tema", ""), "objetivo": objetivo,
        "hora": hora, "likes": 0, "dislikes": 0, "reposteos": 0, "respuestas": 0,
        "influye": persona.get("influencia", 0.15),
    }


def correr_masivo(run, tema, personas, grafo, cfg, inyecciones=None, avisar=None):
    """Simulacion por turnos para miles de agentes.

    Por ronda y plataforma hay UNA sola llamada al LLM (en lote, en paralelo
    entre plataformas) para los agentes "que piensan"; el resto actua en
    oleadas con reglas de persona + contagio. El costo del LLM no crece con la
    cantidad de agentes: 100 o 5000 cuestan lo mismo.
    """
    rng = random.Random(cfg.get("semilla") if cfg.get("semilla") is not None
                        else hash(tema) & 0xFFFF)
    eventos, memoria = [], {}
    indice = 0
    inicio = datetime.now()
    total_rondas = max(1, int(cfg.get("rondas") or 3))
    oleadas = max(1, int(cfg.get("turnos") or 6))
    por_turno = max(0, int(cfg.get("llm_por_turno") or 10))
    horas = cfg.get("horas_por_ronda", 1)
    plataformas = cfg["plataformas"]
    banco = cfg.get("banco") or espontaneas.frases(tema, cfg.get("material", ""))
    reparto = {pl: [p for p in personas
                    if (p.get("plataforma_preferida") or pl) == pl] or list(personas)
               for pl in plataformas}

    for ronda in range(1, total_rondas + 1):
        nuevas = list((inyecciones or {}).get(str(ronda), []))
        # 1) los que piensan: una llamada por plataforma, en paralelo
        tareas = []
        for plataforma in plataformas:
            previos = [e for e in eventos if e.get("plataforma") == plataforma]
            agentes = reparto[plataforma]
            muestra = (rng.sample(agentes, min(por_turno, len(agentes)))
                       if por_turno else [])
            tareas.append((plataforma, muestra,
                           _contexto_tendencia(previos, 6)))
        if any(t[1] for t in tareas):
            with ThreadPoolExecutor(max_workers=len(tareas)) as pool:
                pensados = list(pool.map(
                    lambda t: _llm_turno(t[1], t[0], cfg, grafo, t[2], memoria,
                                         nuevas, tema), tareas))
        else:
            pensados = [[] for _ in tareas]

        # 2) aplicar lo pensado y despues las oleadas de reglas
        for (plataforma, _muestra, _), decididos in zip(tareas, pensados):
            agentes = reparto[plataforma]
            hora = (inicio + timedelta(hours=(ronda - 1) * horas)
                    ).isoformat(timespec="minutes")
            hechos, nuevos = set(), []
            for persona, accion in decididos:
                evento = _evento(persona, plataforma, accion, ronda, hora,
                                 eventos, indice + 1, rng)
                if not evento:
                    continue
                indice += 1
                _aplicar(evento, eventos, indice)
                hechos.add(persona["nombre"])
                if evento.get("texto"):
                    memoria.setdefault(persona["nombre"], []).append(
                        evento["texto"][:200])
                nuevos.append(evento)
            _engagement(nuevos, rng)
            almacen.agregar_eventos(run, nuevos)

            for oleada in range(1, oleadas + 1):
                tendencia = _tendencia(
                    [e for e in eventos if e.get("plataforma") == plataforma], 8)
                hora = (inicio + timedelta(
                    hours=(ronda - 1) * horas + oleada * horas / oleadas)
                ).isoformat(timespec="minutes")
                nuevos = []
                for persona in agentes:
                    if persona["nombre"] in hechos:
                        continue
                    objetivo_ronda = min(0.92, float(persona.get("actividad") or 0.5)
                                         * 1.15)
                    prob = 1 - (1 - objetivo_ronda) ** (1.0 / oleadas)
                    if rng.random() > prob:
                        continue
                    accion = _regla(persona, plataforma, tendencia, rng, memoria,
                                    tema, banco)
                    evento = _evento(persona, plataforma, accion, ronda, hora,
                                     eventos, indice + 1, rng)
                    if not evento:
                        continue
                    indice += 1
                    _aplicar(evento, eventos, indice)
                    if evento.get("texto"):
                        memoria.setdefault(persona["nombre"], []).append(
                            evento["texto"][:200])
                    nuevos.append(evento)
                _engagement(nuevos, rng)
                almacen.agregar_eventos(run, nuevos)
            if avisar:
                avisar("ronda %d/%d (%s): %d acciones"
                       % (ronda, total_rondas, plataforma, len(eventos)))
        virales = sorted([e for e in eventos if e.get("ronda") == ronda
                          and e.get("texto")], key=_puntaje, reverse=True)[:3]
        for evento in virales:
            grafo.episodio(evento["texto"], ronda, evento["plataforma"],
                           evento["agente"])
        if avisar:
            avisar("ronda %d/%d: %d acciones" % (ronda, total_rondas, len(eventos)))
    return {"eventos": eventos, "total": len(eventos), "rondas": total_rondas}


def inyectar(run, texto, ronda=None):
    """Variable del 'ojo de Dios': entra al feed desde la ronda indicada."""
    p = almacen.proyecto(run)
    cfg = p.get("config") or {}
    archivo = almacen.leer(run, "inyecciones.json", {})
    if not isinstance(archivo, dict):
        archivo = {}
    destino = int(ronda or (cfg.get("rondas") or 1))
    archivo.setdefault(str(destino), []).append(texto)
    almacen.guardar(run, "inyecciones.json", archivo)
    almacen.agregar_evento(run, {
        "id": "sys%02d" % len(almacen.eventos(run)),
        "ronda": destino, "plataforma": "sistema", "agente": "SISTEMA",
        "accion": "inyeccion", "texto": texto, "sentimiento": 0,
        "hora": datetime.now().isoformat(timespec="minutes"),
        "likes": 0, "dislikes": 0, "reposteos": 0, "respuestas": 0,
    })
    return {"ok": True, "ronda": destino, "texto": texto}


def estadisticas(eventos):
    publicados = [e for e in eventos if e.get("accion") in ("publicar", "responder")]
    sentimientos = [e.get("sentimiento", 0) for e in publicados]
    por_ronda, por_plataforma, por_agente = {}, {}, {}
    for e in publicados:
        por_ronda[e.get("ronda")] = por_ronda.get(e.get("ronda"), 0) + 1
        por_plataforma[e.get("plataforma")] = por_plataforma.get(e.get("plataforma"), 0) + 1
        por_agente[e.get("agente")] = por_agente.get(e.get("agente"), 0) + 1
    temas = {}
    for e in publicados:
        if e.get("tema"):
            temas[e["tema"]] = temas.get(e["tema"], 0) + 1
    top = sorted(publicados, key=_puntaje, reverse=True)[:8]
    activos = sorted(por_agente.items(), key=lambda x: -x[1])
    return {
        "acciones": len(eventos), "publicaciones": len(publicados),
        "agentes_distintos": len(por_agente),
        "sentimiento_promedio": round(sum(sentimientos) / len(sentimientos), 2)
        if sentimientos else 0,
        "positivas": sum(1 for s in sentimientos if s > 0.2),
        "negativas": sum(1 for s in sentimientos if s < -0.2),
        "neutras": sum(1 for s in sentimientos if -0.2 <= s <= 0.2),
        "por_ronda": por_ronda, "por_plataforma": por_plataforma,
        "por_agente": dict(activos[:15]), "temas": dict(sorted(
            temas.items(), key=lambda x: -x[1])[:12]),
        "top": [{"id": e.get("id"), "agente": e.get("agente"),
                 "plataforma": e.get("plataforma"),
                 "texto": (e.get("texto") or "")[:300], "puntaje": _puntaje(e)}
                for e in top],
    }
