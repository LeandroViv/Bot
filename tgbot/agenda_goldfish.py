"""GOLDFISH QUE VIGILAN LA AGENDA: revisan si un evento tiene SENTIDO antes de
que se guarde. Si el horario es ridiculo (madrugada, choca con el laburo, dura
un segundo, es un dia imposible...), el panel lo critica y AVISA.

Idea del usuario: "deberian haber actuado los goldfish cuando me agendo un
horario ridiculo". Antes la agenda aplicaba el evento sin mirar.

No hardcodea el juicio: le pasa el evento, las FRANJAS FIJAS y lo ya agendado
al panel, y deja que decida. Devuelve un veredicto utilizable:
  {"ok": bool, "motivo": "...", "criticas": [...]}
"""
import json
import os
import time

BASE = "/workspace/agenda"
EVENTOS = os.path.join(BASE, "eventos.json")
FRANJAS = os.path.join(BASE, "franjas.json")

# Horas "humanas" fuera de las cuales un evento comun es sospechoso (no se
# RECHAZA solo por esto: se le avisa al panel, que decide con contexto).
MADRUGADA_DESDE = 0
MADRUGADA_HASTA = 5


def _leer(ruta, por_defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return por_defecto


def _min(hhmm):
    try:
        h, m = str(hhmm).split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def _contexto(evento):
    """Arma el contexto que ve el panel: el evento, las franjas y lo agendado."""
    evs = _leer(EVENTOS, [])
    frs = _leer(FRANJAS, [])
    f = evento.get("fecha", "")
    mismo_dia = [e for e in evs if e.get("fecha") == f]
    lineas = [f"EVENTO A REVISAR: {f} {evento.get('hora','')} "
              f"{evento.get('titulo','')}"]
    if frs:
        fl = "; ".join(f"{x.get('nombre')} {x.get('desde')}-{x.get('hasta')} "
                       f"(dias {x.get('dias')})" for x in frs[:8])
        lineas.append(f"FRANJAS FIJAS (laburo/compromisos que se repiten): {fl}")
    if mismo_dia:
        ml = "; ".join(f"{e.get('hora','')} {e.get('titulo','')}"
                       for e in mismo_dia[:8])
        lineas.append(f"YA AGENDADO ESE DIA: {ml}")
    return "\n".join(lineas)


def revisar(evento, con_panel=True):
    """Revisa si el evento es ABSURDO (bloquea) o solo CONFLICTIVO (avisa).

    Dos niveles, a proposito:
      - "ok": False  -> ABSURDO (madrugada, hora ilegible, duracion imposible).
        NO se guarda.
      - "avisos": [...] -> CONFLICTO razonable (encima del laburo, encima de
        otro evento). SE GUARDA IGUAL, pero se avisa. Antes el panel rechazaba
        cualquier cosa y frenaba horarios que estaban bien.
    """
    if not isinstance(evento, dict):
        return {"ok": False, "motivo": "evento invalido", "criticas": [], "avisos": []}
    h = evento.get("hora") or ""
    m = _min(h)
    if h and m is None:
        return {"ok": False, "motivo": f"la hora '{h}' no se entiende",
                "criticas": [], "avisos": []}
    if m is not None and MADRUGADA_DESDE <= m // 60 < MADRUGADA_HASTA:
        return {"ok": False,
                "motivo": f"las {h} son de madrugada, eso no es un horario humano",
                "criticas": [f"Un evento a las {h} es de madrugada."], "avisos": []}
    if not con_panel:
        return {"ok": True, "motivo": "", "criticas": [], "avisos": []}
    # PANEL: solo decide si es ABSURDO. Los conflictos NO bloquean, se avisan.
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import egm as _eg
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "motivo": f"sin panel ({exc!r})",
                "criticas": [], "avisos": []}
    ctx = _contexto(evento)
    try:
        r = _eg._llm(
            "Sos un Goldfish que revisa la AGENDA de Leandro. Te doy un EVENTO y "
            "el contexto. Decidi si el horario es ABSURDO o IMPOSIBLE (3 de la "
            "madrugada, una duracion imposible, una fecha/hora que no existe) "
            "-> responde 'NO: <motivo>'.\n"
            "Si el horario es RAZONABLE aunque CHOQUE con el laburo u otro evento "
            "(eso es solo un conflicto, no un absurdo) -> responde 'OK'.\n"
            "Ante la duda, responde OK. Responde SOLO 'OK' o 'NO: <motivo>'.",
            ctx, max_tokens=150)
        if r and r.strip().upper().startswith("NO"):
            motivo = r.split(":", 1)[1].strip() if ":" in r else r.strip()
            # La opinion del panel es un AVISO, NO un bloqueo: bloquear solo lo
            # determinista (madrugada/hora ilegible). Asi no frena horarios que
            # estan bien (antes rechazaba "reunion 11:00" por choque con el laburo).
            return {"ok": True, "motivo": "", "criticas": [],
                    "avisos": [f"[Agenda] {motivo[:200]}"]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "motivo": f"panel fallo ({exc!r})",
                "criticas": [], "avisos": []}
    return {"ok": True, "motivo": "", "criticas": [], "avisos": []}


def conflictos(evento):
    """AVISOS (no bloquean): choques con franjas fijas o con otros eventos."""
    avisos = []
    h = evento.get("hora") or ""
    m = _min(h)
    if m is None:
        return avisos
    fecha = evento.get("fecha", "")
    try:
        import datetime as _dt
        dia = _dt.datetime.strptime(fecha, "%Y-%m-%d").isoweekday()
    except ValueError:
        dia = None
    for fr in _leer(FRANJAS, []):
        if dia and dia not in (fr.get("dias") or []):
            continue
        a, b = _min(fr.get("desde")), _min(fr.get("hasta"))
        if a is None or b is None:
            continue
        if a <= m < b:
            avisos.append(f"choca con {fr.get('nombre')} ({fr.get('desde')}-"
                          f"{fr.get('hasta')})")
    for e in _leer(EVENTOS, []):
        if e.get("fecha") != fecha:
            continue
        a, b = _min(e.get("hora")), _min(e.get("hasta")) or None
        if a is None:
            continue
        if b is None:
            b = a + 60
        if a <= m < b and (e.get("titulo") or "") != (evento.get("titulo") or ""):
            avisos.append(f"choca con \"{e.get('titulo')}\" ({e.get('hora')})")
    return avisos[:4]


def criticar(evento):
    """Version que SIEMPRE da las criticas del panel (para mostrar al usuario)."""
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import egm as _eg
    except Exception:  # noqa: BLE001
        return revisar(evento, con_panel=False)
    ctx = _contexto(evento)
    try:
        res = _eg.criticar_idea(
            f"Agendar este evento: {ctx}. ¿Tiene sentido el horario?", cuantos=3)
        criticas = [f"[{c.get('goldfish')}] {c.get('critica')}"
                    for c in (res.get("criticas") or [])][:5]
        return {"ok": not criticas, "motivo": "", "criticas": criticas,
                "consenso": res.get("consenso")}
    except Exception:  # noqa: BLE001
        return revisar(evento, con_panel=False)


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 4:
        ev = {"fecha": sys.argv[1], "hora": sys.argv[2],
              "titulo": " ".join(sys.argv[3:])}
        print(revisar(ev))
    else:
        print("uso: agenda_goldfish.py <fecha> <hora> <titulo>")
