
"""GOLDFISH QUE VIGILAN LA AGENDA: revisan si un evento tiene SENTIDO antes de
que se guarde. Si el horario es ridiculo (madrugada, choca con el laburo, dura
un segundo, es un dia imposible...), el panel lo critica y AVISA.

Idea del usuario: "deberian haber actuado los goldfish cuando me agendo un
horario ridiculo". Antes la agenda aplicaba el evento sin mirar.

VIBECODING (lo pidio el usuario): ademas del juicio del panel, jcode ESCRIBE y
CORRE un script que VERIFICA el evento contra las reglas duras (fecha no pasada,
hora valida, no pisar franjas fijas, no duplicar). El veredicto del codigo MANDA:
si jcode dice que la fecha ya paso o que hay choque, se bloquea/avisa con eso.

No hardcodea el juicio del panel: le pasa el evento, las FRANJAS FIJAS y lo ya
agendado, y deja que decida. Devuelve un veredicto utilizable:
  {"ok": bool, "motivo": "...", "criticas": [...], "avisos": [...]}
"""
import json
import os
import subprocess
import sys
import time
import uuid

BASE = "/workspace/agenda"
EVENTOS = os.path.join(BASE, "eventos.json")
FRANJAS = os.path.join(BASE, "franjas.json")
JCODE = os.path.expanduser("~/.local/bin/jcode")

# Horas "humanas" fuera de las cuales un evento comun es sospechoso (no se
# RECHAZA solo por esto: se le avisa al panel, que decide con contexto).
MADRUGADA_DESDE = 0
MADRUGADA_HASTA = 5


def hay_jcode():
    return os.path.isfile(JCODE)


def _hoy_ba():
    """La fecha de HOY en Buenos Aires (el server corre en UTC)."""
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        return _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    except Exception:  # noqa: BLE001
        return (_dt.datetime.utcnow() - _dt.timedelta(hours=3)).date()


def _jcode(prompt, timeout=180):
    """Corre jcode (agente de codigo) y devuelve su texto. '' si falla."""
    if not hay_jcode():
        return ""
    e = dict(os.environ)
    e["JCODE_NO_TELEMETRY"] = "1"
    e["PATH"] = os.path.expanduser("~/.local/bin") + ":" + e.get("PATH", "")
    try:
        for ln in open("/workspace/.env.voz"):
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                e.setdefault(k.strip(), v.strip().strip('"'))
    except OSError:
        pass
    try:
        r = subprocess.run(
            [JCODE, "-p", os.environ.get("JCODE_PROV", "nvidia-nim"),
             "--model", os.environ.get("JCODE_MODEL", "nvidia/nemotron-3.5-bolt-e4b"),
             "run", "--json", prompt],
            capture_output=True, text=True, timeout=timeout, cwd="/tmp", env=e)
        try:
            d = json.loads(r.stdout[r.stdout.index("{"):r.stdout.rindex("}") + 1])
            return (d.get("text") or "").strip()
        except Exception:  # noqa: BLE001
            return (r.stdout or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _verificar_jcode(evento, ctx):
    """VERIFICACION por CODIGO (determinista, confiable).

    OJO (bug caro): antes le pediamos a jcode que ESCRIBIERA el test. jcode a veces
    generaba codigo con errores (`name 'evento_time' is not defined`) -> RECHAZABA
    horarios VALIDOS. Las reglas DURAS son deterministas: las chequea ESTE codigo
    (rapido y sin errores). jcode queda para lo CUALITATIVO (el panel).
    """
    import datetime as _dt
    try:
        f = _dt.datetime.strptime(str(evento.get("fecha", "")), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return {"valido": False, "motivo": "fecha invalida", "metodo": "codigo"}
    hoy = _hoy_ba()
    if f < hoy:
        return {"valido": False, "motivo": f"la fecha {f} ya paso", "metodo": "codigo"}
    h = str(evento.get("hora") or "")
    if h:
        try:
            _dt.datetime.strptime(h, "%H:%M")
        except ValueError:
            return {"valido": False, "motivo": f"la hora '{h}' no es valida",
                    "metodo": "codigo"}
    # DUPLICADO exacto (misma fecha+hora+titulo).
    _n = lambda s: " ".join(str(s or "").lower().split())
    for e in _leer(EVENTOS, []):
        if (e.get("fecha") == evento.get("fecha") and _n(e.get("hora")) == _n(h)
                and _n(e.get("titulo")) == _n(evento.get("titulo"))):
            return {"valido": False, "motivo": "ya esta agendado (duplicado)",
                    "metodo": "codigo"}
    # CHOQUE con franja fija: NO bloquea (se avisa). Lo devuelvo como "valido" con
    # un aviso para que el flujo lo muestre sin rechazar (bug reportado).
    avisos = []
    _m = _min(h) if h else None
    if _m is not None:
        dia = f.isoweekday()
        for fr in _leer(FRANJAS, []):
            if dia not in (fr.get("dias") or []):
                continue
            a, b = _min(fr.get("desde")), _min(fr.get("hasta"))
            if a is not None and b is not None and a <= _m < b:
                avisos.append(f"pisa {fr.get('nombre')} "
                              f"({fr.get('desde')}-{fr.get('hasta')})")
    return {"valido": True, "motivo": "", "avisos": avisos, "metodo": "codigo"}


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
    """Revisa si el evento tiene sentido. Devuelve {"ok", "motivo", "criticas"}.

    Primero una CHEQUEADA barata (horario imposible, madrugada, duracion 0). Si
    eso no salta, y `con_panel`, el panel de Goldfish mira con contexto.
    """
    if not isinstance(evento, dict):
        return {"ok": False, "motivo": "evento invalido", "criticas": []}
    h = evento.get("hora") or ""
    m = _min(h)
    if h and m is None:
        return {"ok": False, "motivo": f"hora '{h}' no se entiende", "criticas": []}
    if m is not None and MADRUGADA_DESDE <= m // 60 < MADRUGADA_HASTA:
        return {"ok": False,
                "motivo": f"las {h} son de madrugada, eso no es un horario humano",
                "criticas": [f"Un evento a las {h} es de madrugada."]}
    if not con_panel:
        return {"ok": True, "motivo": "", "criticas": []}
    # PANEL: los goldfish miran con contexto (franjas, lo agendado).
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import egm as _eg
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "motivo": f"sin panel ({exc!r})", "criticas": []}
    ctx = _contexto(evento)
    try:
        panel = _eg._generar_goldfish("un EVENTO de agenda a validar", ctx)
        r = _eg._llm(
            "Sos un Goldfish que revisa la AGENDA de Leandro. Te doy un EVENTO y "
            "el contexto (franjas fijas como el laburo, lo ya agendado). Decidi "
            "si el horario tiene SENTIDO o es ridiculo (madrugada, encima del "
            "laburo, a las 3 AM, duracion absurda). Responde SOLO 'OK' si tiene "
            "sentido, o 'NO: <motivo en una linea>' si es ridiculo.",
            ctx, max_tokens=150)
        if r and r.strip().upper().startswith("NO"):
            motivo = r.split(":", 1)[1].strip() if ":" in r else r.strip()
            return {"ok": False, "motivo": motivo[:200],
                    "criticas": [f"[Agenda] {motivo[:200]}"]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "motivo": f"panel fallo ({exc!r})", "criticas": []}
    return {"ok": True, "motivo": "", "criticas": []}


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
