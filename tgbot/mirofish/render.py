"""Texto para voz/chat (lo que se manda por el bot o la PWA)."""


def texto(r, canal="texto"):
    if not isinstance(r, dict):
        return "MiroFish: respuesta invalida"
    if r.get("error"):
        return "MiroFish: " + str(r["error"])
    lineas = ["MiroFish · %s" % (r.get("tema") or "")]
    gente = r.get("personas") or []
    if gente:
        lineas.append("Personas: " + ", ".join(
            str(p.get("nombre") or p) for p in gente))
    semilla = r.get("semilla") or {}
    if semilla.get("entidades"):
        lineas.append("Grafo: %d entidades, %d hechos" % (
            len(semilla["entidades"]), len(semilla.get("hechos") or [])))
    stats = r.get("estadisticas") or {}
    if stats.get("publicaciones") is not None:
        lineas.append("Simulacion: %s acciones, sentimiento %.2f" % (
            stats.get("acciones"), stats.get("sentimiento_promedio") or 0))
    informe = (r.get("informe") or "").strip()
    lineas.append(informe if informe else "(sin informe)")
    if r.get("criticas_egm"):
        lineas.append("Revision EGM: %d observaciones" % len(r["criticas_egm"]))
    return "\n".join(lineas)[:1800]
