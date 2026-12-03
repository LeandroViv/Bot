"""CONVOCAR: un pedido -> el equipo que corresponde, con habilidades de verdad.

No es "otra opinion": segun el pedido se convoca
  * MATEMATICA / LOGICA -> paneles que proponen y SYMPY / Z3 que VERIFICAN,
  * CONSEJO             -> panel de goldfish + arbol de pensamientos,
  * OPINION / PREDICCION-> enjambre MiroFish (personas simuladas),
  * GENERAL             -> arbol + panel corto,
y todo lo aprendido se guarda en el acervo compartido.

Se puede llamar sincronico (`convocar`) o en segundo plano (`crear` + `estado`).
"""
import json
import os
import re
import sys
import threading
import time
import unicodedata
import uuid

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(RAIZ, "tgbot") not in sys.path:
    sys.path.insert(0, os.path.join(RAIZ, "tgbot"))
MEMORIA = os.path.join(RAIZ, "tgbot", "memoria", "convocar")
_LOCK = threading.Lock()
_ESTADO = {}

TIPOS = ("matematica", "logica", "cuantica", "consejo", "opinion",
         "codigo", "politica", "conducta", "meta", "general")


def _plano(texto):
    t = unicodedata.normalize("NFKD", texto or "")
    t = t.encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def clasificar(pedido):
    t = _plano(pedido)
    if any(k in t for k in ("mis cosas", "mi proyecto", "mi meta", "mi regla",
                            "mi objetivo", "mi conducta", "como me conviene",
                            "cómo me conviene", "quiero hacer", "mi vida",
                            "mis prioridades")):
        return "conducta"
    if any(k in t for k in ("constitucion", "constitución", "parlamento",
                            "republica", "república", "monarquia", "monarquía",
                            "votar una ley", "proyecto de ley", "gobierno",
                            "senado", "diputados", "reforma politica",
                            "reforma política", "politica", "política",
                            "aprobar una ley", "aprobá una ley", "ley que",
                            "sancionar", "sancioná", "promulgar")):
        return "politica"
    if re.search(r"\d\s*[\+\-\*/^=]|\b(calcul|resolv|demostr|derivad|integral|"
                 r"ecuacion|porcentaje|probabilidad|promedio|raiz de|logaritmo|"
                 r"descubri|descubrir|ley|patron|conjetura|teorema|regularidad)", t):
        return "matematica"
    if any(k in t for k in ("silogismo", "modus", "valido", "implica", "logica",
                            "razonamiento", "contradiccion", "tautologia",
                            "deduc", "demostra que")):
        return "logica"
    if any(k in t for k in ("aconsej", "que hago", "conviene", "deberia",
                            "recomend", "decision", "decidir", "me sirve")):
        return "consejo"
    if any(k in t for k in ("este flujo", "el flujo", "la convocatoria",
                            "este sistema", "automejora", "mejora el sistema",
                            "mejorar el sistema", "revisen el sistema",
                            "como mejorar", "cómo mejorar", "nuestro agente")):
        return "meta"
    if any(k in t for k in ("cuantica", "cuantum", "qubit", "circuito cuantico",
                            "entrelaz", "bell", "teleport", "superposicion",
                            "qiskit", "hadamard")):
        return "cuantica"
    if any(k in t for k in ("codigo", "codigo", "app", "aplicacion", "script",
                            "programa", "refactor", "optimiz", "rendimiento",
                            "eficiente", "cuello de botella", "bug", "revisa el",
                            "revisar el", "funcion")):
        return "codigo"
    if any(k in t for k in ("que opinas", "que pensas", "opinion", "reaccion",
                            "va a pasar", "prediccion", "futuro",
                            "como reaccionaria", "que pasaria")):
        return "opinion"
    return "general"


def _bloque_reglas(pedido):
    try:
        import sys
        agenda = os.path.join(RAIZ, "agenda")
        if agenda not in sys.path:
            sys.path.insert(0, agenda)
        import reglas  # type: ignore
        return reglas.bloque(pedido, limite=5)
    except Exception:  # noqa: BLE001
        return ""


def _bloque_acervo(pedido=""):
    try:
        import acervo_compartido
        return acervo_compartido.relevante(pedido, 6)
    except Exception:  # noqa: BLE001
        return ""


def _explicar(pedido, tipo, material):
    """Redacta la respuesta final con lo que trajeron las herramientas."""
    sistema = (
        "Sos Vera (argentina, rioplatense, clara y directa). Te doy resultados de "
        "herramientas para un pedido de tipo %s. Contesta en 4-8 lineas: el "
        "resultado primero, despues el porque. Si algo quedo VERIFICADO, decilo; "
        "si no, aclaralo. No inventes datos ni formulas que no esten." % tipo)
    cuerpo = ["PEDIDO: %s" % pedido]
    reglas = _bloque_reglas(pedido)
    if reglas:
        cuerpo.append("REGLAS QUE APLICAN:\n" + reglas[:900])
    try:
        import universidad
        pistas = universidad.pistas(pedido)
        if pistas:
            cuerpo.append(pistas[:1200])
    except Exception:  # noqa: BLE001
        pass
    try:
        import popper
        pistas = popper.pistas("agente", pedido, 3)
        if pistas:
            cuerpo.append("POPPER (reglas y refutaciones previas):\n"
                          + str(pistas)[:700])
    except Exception:  # noqa: BLE001
        pass
    acervo = _bloque_acervo(pedido)
    if acervo:
        cuerpo.append("ACERVO:\n" + acervo[:900])
    cuerpo.append("RESULTADOS DE LAS HERRAMIENTAS:\n" + (material or "")[:3000])
    try:
        import cerebro_llm
        salida = cerebro_llm.responder("\n\n".join(cuerpo))
        if salida:
            return salida.strip()
    except Exception:  # noqa: BLE001
        pass
    return (material or "").strip()[:1200]


def _guardar_acervo(tipo, texto, fuente):
    try:
        import acervo_compartido
        acervo_compartido.guardar(tipo, texto, fuente, nivel=2)
    except Exception:  # noqa: BLE001
        pass


def _universidad(pedido, profundo):
    """Lo que la universidad ya sabe + (si es profundo) un estudio nuevo."""
    partes, texto = {}, ""
    try:
        import universidad
        apuntes = universidad.apuntes_para(pedido) or ""
        texto = "\n".join(apuntes) if isinstance(apuntes, (list, tuple)) else str(apuntes)
        if profundo:
            r = universidad.estudiar(pedido, usar_web=True, profundo=True)
            partes["universidad"] = r
            extra = universidad.resumen(depto=None) or ""
            if isinstance(extra, (list, tuple)):
                extra = "\n".join(str(x) for x in extra)
            texto += "\n" + str(extra)[:800]
    except Exception as exc:  # noqa: BLE001
        partes["universidad"] = {"error": repr(exc)[:160]}
    return partes, texto


def _congreso(pedido, profundo):
    """Congreso de comisiones (solo en modo profundo): debate y destila conocimiento."""
    if not profundo:
        return {}, ""
    try:
        import congreso
        r = congreso.sesionar(pedido, usar_web=True)
        return {"congreso": r}, congreso.render(r)[:1500]
    except Exception as exc:  # noqa: BLE001
        return {"congreso": {"error": repr(exc)[:160]}}, ""


def _llm_corto(sistema, user, max_tokens=260):
    try:
        import mirofish
        return mirofish.llm.texto(sistema, user, max_tokens)
    except Exception:  # noqa: BLE001
        return ""


def _web_profunda(pedido, profundo):
    """Busqueda web a fondo (varias consultas) para los equipos."""
    if not profundo:
        return ""
    try:
        import universidad
        material = universidad._material(pedido, usar_web=True, profundo=True)
        return str(material or "")[:2500]
    except Exception:  # noqa: BLE001
        return ""


def _mejora_cruzada(pedido, texto_a, texto_b):
    """Dos equipos distintos se critican y el rector sintetiza la mejora."""
    critica_a = _llm_corto(
        "Sos el EQUIPO A. Criticá en 3 puntos flojos concretos la propuesta del "
        "EQUIPO B (sin elogios ni repetir la tuya).",
        "PEDIDO: %s\n\nEQUIPO B:\n%s" % (pedido, texto_b[:1600]), 320)
    critica_b = _llm_corto(
        "Sos el EQUIPO B. Criticá en 3 puntos flojos concretos la propuesta del "
        "EQUIPO A (sin elogios ni repetir la tuya).",
        "PEDIDO: %s\n\nEQUIPO A:\n%s" % (pedido, texto_a[:1600]), 320)
    sintesis = _llm_corto(
        "Sos el RECTOR de dos equipos. Con la propuesta A, la B y sus criticas, "
        "escribi la version MEJORADA: que se conserva de cada una y que se corrige. "
        "6-8 lineas, concreto, sin vueltas.",
        "PEDIDO: %s\n\nA:\n%s\n\nB:\n%s\n\nCRITICA DE A A B:\n%s\n\n"
        "CRITICA DE B A A:\n%s" % (pedido, texto_a[:1200], texto_b[:1200],
                                    critica_a[:600], critica_b[:600]), 650)
    if len(sintesis.strip()) < 60:
        sintesis = (texto_a or "")[:400] + "\n" + (texto_b or "")[:400]
    _guardar_acervo("panel", "Mejora cruzada sobre %s\n%s" % (pedido, sintesis),
                    "convocar")
    return {"critica_a": critica_a.strip(), "critica_b": critica_b.strip(),
            "sintesis": sintesis.strip()}


def _popper_revision(pedido, respuesta, tipo, verificacion=None):
    """Conjetura -> contraejemplo -> reformulacion (metodo Popper)."""
    partes = {}
    try:
        import popper
    except Exception:  # noqa: BLE001
        return respuesta, partes
    if tipo in ("matematica", "logica"):
        # lo verificado se registra como conjetura que sobrevivio
        for h in (verificacion or {}).get("hallazgos", []):
            if (h.get("verificacion") or {}).get("ok") and h.get("afirma"):
                try:
                    popper.conjeturar("matematica", h["afirma"][:300],
                                      "verificado:" + h["verificacion"]["metodo"])
                except Exception:  # noqa: BLE001
                    pass
        return respuesta, partes
    regla = _llm_corto(
        "Sos Popper. Resume en UNA linea la afirmacion central (la 'regla') de "
        "esta respuesta. Sin explicar.", respuesta[:1500], 120)
    if len(regla.strip()) < 10:
        return respuesta, partes
    partes["popper_regla"] = regla.strip()[:300]
    contra = _llm_corto(
        "Sos Popper. Busca UN contraejemplo CONCRETO que refute la regla. Si no "
        "existe ninguno, responde exactamente 'NO HAY'. No expliques.",
        "PEDIDO: %s\nREGLA: %s" % (pedido, regla), 180)
    contra = (contra or "").strip()
    if contra and "NO HAY" not in contra.upper() and len(contra) > 12:
        partes["popper_contraejemplo"] = contra[:300]
        try:
            popper.refutar("agente", regla.strip()[:300], contra[:400],
                           "autocritica de convocar")
        except Exception:  # noqa: BLE001
            pass
        nueva = _llm_corto(
            "Sos Vera. Te doy una respuesta y un contraejemplo que la refuta. "
            "REFORMULA la conclusion para que el contraejemplo entre (no la "
            "defiendas). 4-6 lineas, concreto.",
            "RESPUESTA:\n%s\n\nCONTRAEJEMPLO:\n%s" % (respuesta[:1800], contra),
            420)
        if nueva and len(nueva) > 80:
            respuesta = nueva.strip()
            partes["popper_reformulada"] = True
    else:
        try:
            popper.conjeturar("agente", regla.strip()[:300], "convocar")
        except Exception:  # noqa: BLE001
            pass
    return respuesta, partes


def _autocritica(pedido, respuesta):
    """Goldfish con ojos frescos: revisan la respuesta antes de entregarla."""
    criticas = []
    try:
        import egm
        corregida, criticas = egm.revisar(pedido, respuesta)
        if corregida and len(corregida) > 80:
            return corregida.strip(), criticas
    except Exception:  # noqa: BLE001
        pass
    return respuesta, criticas


def _resumen_verificado(inv):
    lineas = []
    for h in (inv or {}).get("hallazgos") or []:
        if (h.get("verificacion") or {}).get("ok"):
            lineas.append("✔ %s — %s (%s)" % (
                h.get("afirma") or h.get("nombre") or "verificado",
                (h.get("verificacion") or {}).get("detalle", "")[:120],
                (h.get("verificacion") or {}).get("metodo", "")))
    return "\n".join(lineas[:4])


def _math(pedido, n_equipo, profundo):
    partes, lineas, verificado = {}, [], False
    try:
        import metodo_verificar as mv
        inv = mv.investigar(pedido, n_equipo=n_equipo)
        partes["verificacion"] = inv
        lineas.append(mv.render(inv))
        verificado = bool(inv.get("verificados"))
        _guardar_acervo("logica" if inv.get("tipo") == "z3" else "definicion",
                        "Verificado (%s): %s" % (inv.get("tipo"), inv.get("asunto")),
                        "convocar")
    except Exception as exc:  # noqa: BLE001
        partes["verificacion"] = {"error": repr(exc)[:200]}
        lineas.append("No pude correr el verificador: %r" % (exc,))
    if profundo:
        try:
            import arbol_pensamiento as arbol
            plan = arbol.pensar(pedido, n_ramas=2, n_equipo=2)
            partes["arbol"] = plan
            lineas.append(arbol.render(plan)[:1200])
            _guardar_acervo("arbol", "Plan para: %s\n%s" % (pedido, arbol.render(plan)),
                            "convocar")
        except Exception:  # noqa: BLE001
            pass
    return partes, "\n\n".join(lineas), verificado


def _panel(pedido, profundo):
    try:
        import swarm
        panel = swarm.swarm(pedido, n_paneles=2 if profundo else 1,
                            n_equipo=3, timeout=90, criticar=profundo,
                            web=profundo)
        texto = swarm.render(panel, "texto")
        _guardar_acervo("panel", "Panel sobre %s\n%s" % (pedido, texto), "convocar")
        return panel, texto
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc)[:200]}, "El panel no pudo reunirse: %r" % (exc,)


def _arbol(pedido, n_ramas=2, n_equipo=2):
    try:
        import arbol_pensamiento as arbol
        plan = arbol.pensar(pedido, n_ramas=n_ramas, n_equipo=n_equipo)
        texto = arbol.render(plan)
        _guardar_acervo("arbol", "Arbol sobre %s\n%s" % (pedido, texto), "convocar")
        return plan, texto
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc)[:200]}, "El arbol no pudo crecer: %r" % (exc,)


def _enjambre(pedido):
    try:
        import mirofish
        sim = mirofish.simular(pedido, n=6, rondas=1, modo="chico")
        texto = mirofish.render(sim)
        _guardar_acervo("mirofish", "Enjambre sobre %s\n%s" % (pedido, texto),
                        "convocar")
        return sim, texto
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc)[:200]}, "El enjambre no pudo simular: %r" % (exc,)


def _programar_nuevo(pedido):
    """Genera un archivo NUEVO (app/funcion) y lo verifica por sintaxis."""
    try:
        import mirofish
        dato = mirofish.llm.objeto(
            "Sos un programador senior. Escribi UN archivo Python completo y "
            "autocontenido que resuelva el pedido (sin dependencias raras). "
            'Devolve JSON: {"archivo":"nombre.py","codigo":"...",'
            '"explicacion":"1 linea"}',
            "PEDIDO: " + pedido, 2000, {})
        codigo = str(dato.get("codigo") or "")
        if len(codigo) < 60:
            return {"error": "no pude generar el archivo"}
        compile(codigo, "<propuesta>", "exec")
        nombre = re.sub(r"[^a-z0-9_]+", "_",
                        str(dato.get("archivo") or "propuesta.py").lower())[:40]
        if not nombre.endswith(".py"):
            nombre += ".py"
        carpeta = os.path.join(MEMORIA, "propuestas")
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, nombre)
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(codigo)
        return {"archivo": ruta, "codigo": codigo,
                "explicacion": str(dato.get("explicacion") or "")[:300],
                "verificado": True}
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc)[:200]}


def _cuantica(pedido, profundo):
    """Circuito cuantico simulado (numpy) + lectura de resultados."""
    partes, lineas = {}, []
    try:
        import cuantica
        spec = cuantica.desde_pedido(pedido)
        r = cuantica.simular(spec.get("qubits") or 2, spec.get("pasos") or [])
        partes["cuantica"] = {"spec": spec, "resultado": r}
        lineas.append(cuantica.render(r))
        if spec.get("explicacion"):
            lineas.append(str(spec["explicacion"])[:300])
        _guardar_acervo("cuantica", "Circuito cuantico para %s\n%s" % (
            pedido, cuantica.render(r)), "convocar")
        verificado = bool(r.get("verificado"))
    except Exception as exc:  # noqa: BLE001
        partes["cuantica"] = {"error": repr(exc)[:200]}
        lineas.append("La simulacion cuantica fallo: %r" % (exc,))
        verificado = False
    if profundo:
        panel, texto = _panel(pedido, False)
        partes["panel"] = panel
        lineas.append(texto)
    return partes, "\n\n".join(lineas), verificado


def _mapa_flujo():
    """Resumen legible del propio flujo (modulos + funciones) para revisarlo."""
    piezas = []
    rutas = ("tgbot/convocar.py", "tgbot/mirofish/__init__.py",
             "tgbot/mirofish/simulacion.py", "tgbot/mirofish/personas.py",
             "tgbot/mirofish/informe.py", "tgbot/universidad.py",
             "tgbot/swarm.py", "tgbot/arbol_pensamiento.py",
             "tgbot/metodo_verificar.py", "tgbot/cuantica.py",
             "tgbot/acervo_compartido.py")
    for rel in rutas:
        ruta = os.path.join(RAIZ, rel)
        try:
            with open(ruta, encoding="utf-8") as fh:
                texto = fh.read()
        except OSError:
            continue
        doc = ""
        m = re.search(r'"""(.*?)"""', texto, re.S)
        if m:
            doc = " ".join(m.group(1).split())[:120]
        funciones = re.findall(r"^def (\w+)", texto, re.M)[:12]
        piezas.append("- %s: %s | %s" % (rel, doc, ", ".join(funciones)))
    return "\n".join(piezas)


def _flujo_politico():
    """Lo que manda la constitucion (si esta disponible)."""
    try:
        import politica
        return politica.flujo()
    except Exception:  # noqa: BLE001
        return {}


def _conducta(pedido, profundo):
    """Consejo personal: mira tus elementos y reglas (aparte de la republica)."""
    partes, lineas = {}, []
    try:
        import conducta
        evaluacion = conducta.evaluar(pedido)
        partes["conducta"] = evaluacion
        lineas.append(conducta.render(evaluacion))
        panel, texto = _panel(pedido, profundo)
        partes["panel"] = panel
        lineas.append(texto)
        _guardar_acervo("leccion", "Conducta: %s -> %s" % (
            pedido, " ".join(lineas)[:600]), "conducta")
        verificado = False
    except Exception as exc:  # noqa: BLE001
        partes["conducta"] = {"error": repr(exc)[:200]}
        lineas.append("No pude leer tus cosas: %r" % (exc,))
        verificado = False
    return partes, "\n\n".join(lineas), verificado


def _politica(pedido, profundo):
    """Sesion legislativa: proyecto -> judicial -> debate -> voto -> sancion."""
    partes, lineas = {}, []
    try:
        import politica
        if "ronda" in _plano(pedido):
            tema = re.sub(r"\b(corre|corré|corra|una|otra|ronda|politica|política|"
                          r"mas|más|de|eso|che)\b", " ", pedido, flags=re.I)
            r = politica.ronda(" ".join(tema.split()) or None, debate=profundo)
            texto = politica.render_ronda(r)
            partes["politica"] = r
            lineas.append(texto)
            _guardar_acervo("leccion", texto, "politica")
            return partes, "\n\n".join(lineas), True
        r = politica.sesionar(pedido, debate=profundo)
        partes["politica"] = r
        lineas.append(politica.render(r))
        _guardar_acervo("ley" if r.get("sancionada") else "leccion",
                        politica.render(r), "politica")
        verificado = bool(r.get("sancionada"))
    except Exception as exc:  # noqa: BLE001
        partes["politica"] = {"error": repr(exc)[:200]}
        lineas.append("La sesion politica fallo: %r" % (exc,))
        verificado = False
    return partes, "\n\n".join(lineas), verificado


def _meta(pedido, profundo, aplicar):
    """Goldfish + personas se reunen a revisar y mejorar ESTE flujo."""
    partes, lineas = {}, []
    mapa = _mapa_flujo()
    partes["mapa"] = mapa
    tema = ("mejorar el flujo de convocatorias de Vera: goldfish, universidad, "
            "arbol de decisiones, MiroFish, verificacion y acervo")
    panel, texto_panel = _panel(
        "Revisen este flujo y propongan mejoras concretas.\n" + mapa
        + "\n\nPEDIDO: " + pedido, profundo)
    partes["panel"] = panel
    lineas.append(texto_panel)
    enjambre, texto_sim = _enjambre(tema)
    partes["enjambre"] = enjambre
    lineas.append(texto_sim)
    mejora = _mejora_cruzada(pedido, texto_panel, texto_sim)
    partes["mejora"] = mejora
    lineas.append("MEJORA CRUZADA:\n" + mejora["sintesis"])
    _guardar_acervo("leccion", "Mejora del flujo (%s): %s" % (
        pedido, mejora["sintesis"][:700]), "convocar")
    if aplicar:
        prop = _programar_nuevo("Implementar esta mejora en el flujo: "
                                + mejora["sintesis"])
        partes["propuesta"] = {k: v for k, v in prop.items() if k != "codigo"}
        if not prop.get("error"):
            lineas.append("ARCHIVO NUEVO: " + str(prop.get("archivo")))
    return partes, "\n\n".join(lineas), False


def _codigo(pedido, archivo, profundo, aplicar):
    """Revisa/optimiza codigo: propone un cambio verificado y convoca revisores."""
    partes, lineas = {}, []
    try:
        import vibecoding as vb
        prop = vb.proponer(pedido, archivo)
        partes["propuesta"] = {k: v for k, v in prop.items() if not k.startswith("_")}
        if prop.get("error"):
            lineas.append("No pude editar un archivo existente: " + str(prop["error"]))
            if any(k in _plano(pedido) for k in ("crea", "crear", "nueva",
                                                 "nuevo", "app", "programa",
                                                 "hace", "hacer")):
                nuevo = _programar_nuevo(pedido)
                partes["nuevo_archivo"] = {k: v for k, v in nuevo.items()
                                           if k != "codigo"}
                if nuevo.get("error"):
                    lineas.append("Tampoco pude crear el archivo: " + nuevo["error"])
                else:
                    lineas.append("ARCHIVO NUEVO %s (sintaxis OK):\n%s" % (
                        nuevo["archivo"], nuevo["codigo"][:1200]))
                    if aplicar:
                        partes["aplicado"] = True
                        lineas.append("APLICADO (guardado en %s)" % nuevo["archivo"])
        else:
            lineas.append("PROPUESTA para %s\nBUSCAR:\n%s\nREEMPLAZAR:\n%s" % (
                prop.get("archivo"), (prop.get("buscar") or "")[:700],
                (prop.get("reemplazar") or "")[:900]))
            if aplicar:
                ok, detalle = vb.aplicar(prop)
                partes["aplicado"] = bool(ok)
                lineas.append(("APLICADO: " if ok else "NO APLICADO: ") + detalle)
            else:
                lineas.append("(no se aplico: es una propuesta para revisar)")
    except Exception as exc:  # noqa: BLE001
        partes["propuesta"] = {"error": repr(exc)[:200]}
        lineas.append("El editor no pudo trabajar: %r" % (exc,))
    panel, texto = _panel(pedido, profundo)
    partes["panel"] = panel
    lineas.append(texto)
    _guardar_acervo("leccion", "Revision de codigo (%s): %s" % (
        pedido, " ".join(lineas)[:700]), "convocar")
    return partes, "\n\n".join(lineas), False


def convocar(pedido, tipo=None, profundo=False, n_equipo=3, archivo=None,
             aplicar=False):
    """Resuelve el pedido con el equipo correcto. Devuelve dict con `respuesta`."""
    pedido = (pedido or "").strip()
    if not pedido:
        return {"error": "falta el pedido"}
    tipo = (tipo or clasificar(pedido)).lower()
    if tipo not in TIPOS:
        tipo = clasificar(pedido)
    leyes = _flujo_politico()
    if leyes.get("profundo"):
        profundo = True
    partes, material, verificado = {}, "", False
    partes["constitucion"] = {k: leyes.get(k) for k in
                              ("sistema", "verificar", "dos_equipos", "web",
                               "autocritica", "popper", "rondas")}
    partes_uni, texto_uni = _universidad(pedido, profundo)
    partes.update(partes_uni)
    partes_con, texto_con = _congreso(pedido, profundo)
    partes.update(partes_con)
    if tipo in ("matematica", "logica"):
        partes, material, verificado = _math(pedido, n_equipo, profundo)
    elif tipo == "cuantica":
        partes, material, verificado = _cuantica(pedido, profundo)
    elif tipo == "codigo":
        partes, material, verificado = _codigo(pedido, archivo, profundo, aplicar)
    elif tipo == "politica":
        partes, material, verificado = _politica(pedido, profundo)
    elif tipo == "conducta":
        partes, material, verificado = _conducta(pedido, profundo)
    elif tipo == "meta":
        partes, material, verificado = _meta(pedido, profundo, aplicar)
    if tipo in ("consejo", "opinion", "general") and leyes.get("dos_equipos", True):
        texto_a = texto_b = ""
        if tipo == "consejo":
            partes["equipo_a"], texto_a = _panel(pedido, profundo)
            partes["equipo_b"], texto_b = _arbol(pedido)
            partes["panel"], partes["arbol"] = partes["equipo_a"], partes["equipo_b"]
        elif tipo == "opinion":
            partes["equipo_a"], texto_a = _enjambre(pedido)
            partes["equipo_b"], texto_b = _panel(pedido, False)
            partes["enjambre"], partes["panel"] = partes["equipo_a"], partes["equipo_b"]
        else:
            partes["equipo_a"], texto_a = _arbol(pedido)
            partes["equipo_b"], texto_b = _panel(pedido, False)
            partes["arbol"], partes["panel"] = partes["equipo_a"], partes["equipo_b"]
        if texto_a and texto_b:
            mejora = _mejora_cruzada(pedido, texto_a, texto_b)
            partes["mejora"] = mejora
            material = (texto_a + "\n\n" + texto_b + "\n\nMEJORA CRUZADA:\n"
                        + mejora["sintesis"])
        else:
            material = texto_a or texto_b
    elif tipo in ("consejo", "opinion", "general"):
        # la constitucion permite un solo equipo
        partes["equipo_unico"], material = _panel(pedido, profundo)
    if tipo in ("consejo", "general", "opinion"):
        try:
            import conducta
            personales = conducta.render(conducta.evaluar(pedido))
            if personales:
                material = personales + "\n\n" + material
                partes["conducta"] = conducta.evaluar(pedido)
        except Exception:  # noqa: BLE001
            pass
    web = _web_profunda(pedido, profundo)
    if web:
        partes["web_profunda"] = len(web)
    material_equipos = material
    material = "\n\n".join(x for x in (texto_uni, texto_con, web, material) if x)
    respuesta = _explicar(pedido, tipo, material)
    if len(respuesta) < 250 and material_equipos.strip():
        respuesta = respuesta.strip() + "\n\n" + material_equipos.strip()[:700]
    criticas = []
    if tipo not in ("matematica", "logica", "cuantica", "politica"):
        respuesta, criticas = _autocritica(pedido, respuesta)
    partes["criticas"] = criticas
    if tipo != "politica":
        respuesta, partes_popper = _popper_revision(
            pedido, respuesta, tipo, partes.get("verificacion"))
    else:
        partes_popper = {}
    partes.update(partes_popper)
    if tipo in ("matematica", "logica", "cuantica") and verificado and len(respuesta) < 220:
        resumen = _resumen_verificado(partes.get("verificacion"))
        if resumen:
            respuesta = resumen + "\n\n" + respuesta
    _guardar_acervo("leccion", "Convocatoria (%s) sobre %s: %s" % (
        tipo, pedido, respuesta[:600]), "convocar")
    return {"pedido": pedido, "tipo": tipo, "profundo": bool(profundo),
            "verificado": verificado, "respuesta": respuesta,
            "criticas": criticas,
            "archivo": archivo, "aplicado": bool(partes.get("aplicado")),
            "partes": partes, "cuando": time.strftime("%Y-%m-%dT%H:%M:%S")}


def render(r):
    if not r:
        return "no pude convocar a nadie"
    if r.get("error"):
        return "Convocatoria: " + str(r["error"])
    cabecera = "Convocatoria %s%s" % (
        r.get("tipo", ""), " (verificado)" if r.get("verificado") else "")
    return ("%s\n%s" % (cabecera, (r.get("respuesta") or "").strip()))[:1600]


def _guardar_disco(cid, datos):
    os.makedirs(MEMORIA, exist_ok=True)
    ruta = os.path.join(MEMORIA, cid + ".json")
    with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    os.replace(ruta + ".tmp", ruta)


def _correr(cid, pedido, tipo, profundo, archivo=None, aplicar=False):
    try:
        r = convocar(pedido, tipo, profundo, archivo=archivo, aplicar=aplicar)
    except Exception as exc:  # noqa: BLE001
        r = {"error": repr(exc)[:300], "pedido": pedido}
    with _LOCK:
        _ESTADO[cid].update({"estado": "listo" if not r.get("error") else "error",
                             "resultado": r, "fin": time.time()})
        datos = dict(_ESTADO[cid])
    _guardar_disco(cid, datos)


def crear(pedido, tipo=None, profundo=False, archivo=None, aplicar=False):
    """Convocatoria en segundo plano. Devuelve el id."""
    cid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5]
    with _LOCK:
        _ESTADO[cid] = {"id": cid, "pedido": pedido, "tipo": tipo or clasificar(pedido),
                        "estado": "corriendo", "inicio": time.time()}
    hilo = threading.Thread(target=_correr,
                            args=(cid, pedido, tipo, profundo, archivo, aplicar),
                            daemon=True)
    hilo.start()
    return cid


def estado(cid):
    with _LOCK:
        if cid in _ESTADO:
            return dict(_ESTADO[cid])
    try:
        with open(os.path.join(MEMORIA, cid + ".json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"error": "no existe la convocatoria %s" % cid}


def lista(limite=20):
    with _LOCK:
        datos = [dict(v) for v in _ESTADO.values()]
    datos.sort(key=lambda x: x.get("inicio") or 0, reverse=True)
    return datos[:limite]


def recoger(pedido=None):
    """Devuelve la ultima convocatoria LISTA (y opcionalmente del mismo tema)."""
    with _LOCK:
        listos = [v for v in _ESTADO.values() if v.get("estado") == "listo"]
    if not listos:
        return None
    listos.sort(key=lambda x: x.get("fin") or 0, reverse=True)
    if pedido:
        clave = _plano(pedido)
        for item in listos:
            if clave and clave[:40] in _plano(item.get("pedido")):
                return dict(item)
    return dict(listos[0])
