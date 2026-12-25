"""Agenda con calendario: eventos por dia, persistencia en disco y API.

Reconstruccion de la agenda que se perdio con el sandbox. Guarda los eventos en
un JSON (sobrevive a los reciclados) y sirve una pagina con vista de mes y de dia.

Endpoints:
  GET    /                -> la pagina
  GET    /api/eventos     -> todos los eventos
  POST   /api/eventos     -> crea uno  {"fecha":"2026-11-10","hora":"15:30",
                                        "titulo":"...", "nota":"..."}
  PATCH  /api/eventos     -> edita  {"id":"...", ...campos}
  DELETE /api/eventos     -> borra  {"id":"..."}
  GET    /api/ics         -> exporta a iCalendar (para Google Calendar)
  GET    /api/franjas     -> franjas recurrentes (semana a semana)
  POST   /api/franjas     -> crea una  {"nombre":"Laburo","desde":"09:00",
                                        "hasta":"16:00","dias":[1,5]}
  DELETE /api/franjas     -> borra  {"id":"..."}
  GET    /salud           -> {"ok":true}
"""


import json
import os
# ZONA HORARIA DE BUENOS AIRES (el sandbox corre en UTC).
os.environ.setdefault("TZ", "America/Argentina/Buenos_Aires")
try:
    import time as _tz_time
    _tz_time.tzset()
except Exception:  # noqa: BLE001
    pass
import time
import uuid
import urllib.request as _ur
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PUERTO = int(os.environ.get("PUERTO", "12000"))
AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.environ.get("AGENDA_DATOS", "/workspace/agenda/eventos.json")
DATOS_FRANJAS = os.environ.get("AGENDA_FRANJAS", "/workspace/agenda/franjas.json")
TOKEN = os.environ.get("AGENDA_TOKEN", "").strip()  # vacio = sin auth
PAGINA = os.path.join(AQUI, "index.html")
TEXTOS = os.environ.get("AGENDA_TEXTOS", "/workspace/agenda/textos.json")
# El cerebro (Vera) vive en el server de voz. La pestaña Chat le pregunta a el.
CEREBRO_URL = os.environ.get("CEREBRO_URL", "http://127.0.0.1:12001").rstrip("/")

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def leer_franjas():
    try:
        with open(DATOS_FRANJAS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def escribir_franjas(fr):
    os.makedirs(os.path.dirname(DATOS_FRANJAS), exist_ok=True)
    tmp = DATOS_FRANJAS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(fr, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATOS_FRANJAS)


def normalizar_franja(f):
    """Normaliza una FRANJA. Dos tipos:
      - SEMANAL (por defecto): se repite cada semana -> usa `dias` (1=lun..7=dom).
      - CON FECHA (`fecha` = AAAA-MM-DD): puntual, solo ese dia -> NO usa `dias`.
    """
    nombre = (f.get("nombre") or "").strip()
    desde = (f.get("desde") or "").strip()
    hasta = (f.get("hasta") or "").strip()
    fecha = (f.get("fecha") or "").strip()
    if not nombre or not desde or not hasta:
        return None
    try:
        for h in (desde, hasta):
            datetime.strptime(h, "%H:%M")
    except ValueError:
        return None
    # CON FECHA: puntual. Valido la fecha y NO pido dias.
    if fecha:
        try:
            d = datetime.strptime(fecha, "%Y-%m-%d")
        except ValueError:
            return None
        return {"id": f.get("id") or uuid.uuid4().hex[:12], "nombre": nombre,
                "desde": desde, "hasta": hasta, "fecha": fecha,
                "dias": [d.isoweekday()],
                "creado": f.get("creado") or time.time()}
    # SEMANAL: necesita dias.
    dias = f.get("dias") or []
    dias = [int(d) for d in dias if str(d).isdigit() and 1 <= int(d) <= 7]
    if not dias:
        return None
    return {"id": f.get("id") or uuid.uuid4().hex[:12], "nombre": nombre,
            "desde": desde, "hasta": hasta, "dias": sorted(set(dias)),
            "creado": f.get("creado") or time.time()}


def leer():
    try:
        with open(DATOS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def escribir(eventos):
    os.makedirs(os.path.dirname(DATOS), exist_ok=True)
    tmp = DATOS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(eventos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATOS)


def _leer_textos():
    """Los TEXTOS OBLIGATORIOS guardados (los carga el usuario desde la agenda).

    Va en su propio archivo para no mezclarlos con los eventos: cada texto
    tiene sus paginas y de ahi sale el plan de lectura.
    """
    try:
        with open(TEXTOS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _escribir_textos(textos):
    os.makedirs(os.path.dirname(TEXTOS), exist_ok=True)
    tmp = TEXTOS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(textos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, TEXTOS)


def _plan_lectura(datos):
    """Reparte TODOS los textos segun sus paginas y DEVUELVE el plan.

    No escribe nada: el que llama decide si lo aplica (asi se puede ver el plan
    antes de pisar la agenda). Reemplaza al endpoint que el prompt del agente
    daba por hecho y que no existia (404).
    """
    textos = _leer_textos()
    if not textos:
        return {"error": "no hay textos obligatorios cargados"}
    desde = (datos.get("desde") or "").strip()
    hasta = (datos.get("hasta") or "").strip()
    try:
        d_ini = datetime.strptime(desde, "%Y-%m-%d").date()
        d_fin = datetime.strptime(hasta, "%Y-%m-%d").date()
    except ValueError:
        return {"error": "faltan desde/hasta (AAAA-MM-DD)"}
    if d_fin < d_ini:
        return {"error": "hasta es anterior a desde"}
    hora = (datos.get("hora") or "18:00").strip()
    dias_sem = datos.get("dias_semana") or [1, 2, 3, 4, 5, 6]
    dias_sem = {int(x) for x in dias_sem if str(x).isdigit() and 1 <= int(x) <= 7}
    min_pag = float(datos.get("minutos_por_pagina") or 2.5)
    # Dias no disponibles -> se excluyen.
    fuera = set()
    for r in (datos.get("no_disponible") or []):
        try:
            a = datetime.strptime(r.get("desde"), "%Y-%m-%d").date()
            b = datetime.strptime(r.get("hasta"), "%Y-%m-%d").date()
        except (ValueError, TypeError):
            continue
        d = a
        while d <= b:
            fuera.add(d.isoformat())
            d += timedelta(days=1)

    # Minutos por texto = paginas * minutos_por_pagina, redondeado a 30 y
    # partido en sesiones de 180 min como maximo (una sesion de 5 horas no se
    # sostiene: medido con Popper, 120 pag -> 300 min en un solo dia).
    total = 0
    bloques = []
    for t in textos:
        pag = int(t.get("paginas") or 0)
        _min = max(30, int(round(pag * min_pag / 30.0)) * 30) if pag else 60
        total += _min
        tit = (t.get("corto") or t.get("titulo") or "texto")[:80]
        _partes = max(1, -(-_min // 180))
        for k in range(_partes):
            bloques.append({"titulo": tit, "min": -(-_min // _partes),
                            "parte": k + 1, "partes": _partes})
    textos = bloques

    dias = []
    d = max(d_ini, _hoy_ba())
    while d <= d_fin and len(dias) < 400:
        if d.isoweekday() in dias_sem and d.isoformat() not in fuera:
            dias.append(d)
        d += timedelta(days=1)
    if not dias:
        return {"error": "no queda ningun dia habil en ese rango"}

    # Se reparte en ORDEN, llenando cada dia hasta 180 min.
    plan, i, usado = [], 0, 0
    for dia in dias:
        if i >= len(textos):
            break
        t = textos[i]
        if usado and usado + t["min"] > 180:
            usado = 0
            continue
        _ini = _min_hhmm(hora) or 18 * 60
        _fin = _ini + t["min"]
        _tit = t["titulo"]
        if t["partes"] > 1:
            _tit += " (parte %d/%d)" % (t["parte"], t["partes"])
        plan.append({"fecha": dia.isoformat(), "hora": hora,
                     "hasta": "%02d:%02d" % (_fin // 60, _fin % 60),
                     "titulo": ("Lectura: " + _tit)[:80]})
        usado += t["min"]
        i += 1
    if i < len(textos):
        return {"error": "no alcanzan los dias: faltan %d textos"
                         % (len(textos) - i), "plan": plan}
    return {"plan": plan, "textos": len(textos), "minutos": total}


def _leer_textos_para_agente():
    """Lo que ve el agente: cada texto con sus paginas y el total."""
    textos = _leer_textos()
    if not textos:
        return {"textos": [], "aviso": "no hay textos obligatorios cargados"}
    salida = [{"titulo": t.get("corto") or t.get("titulo"),
               "paginas": t.get("paginas")} for t in textos]
    return {"textos": salida, "total": len(textos),
            "paginas": sum(int(t.get("paginas") or 0) for t in textos)}


def _hoy_ba():
    """La fecha de HOY en Buenos Aires (el server corre en UTC)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    except Exception:  # noqa: BLE001
        return (datetime.utcnow() - timedelta(hours=3)).date()


def _fecha_pasada(fecha):
    """True si la fecha (AAAA-MM-DD) es ANTERIOR a hoy. None si no se entiende."""
    try:
        d = datetime.strptime(fecha, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None
    return d < _hoy_ba()


def _resolver_fecha(pedido):
    """Resuelve fechas habladas ("el sabado", "manana", "el 20") a AAAA-MM-DD.

    Lo hace el CODIGO, no el modelo: asi nunca inventa el anio ni el dia.
    NUNCA devuelve una fecha ANTERIOR a hoy (si el dia ya paso, va al proximo
    mes/dia; jamas al anio que viene por un numero que en realidad era la HORA).
    """
    import re as _re
    hoy = _hoy_ba()
    t = (pedido or "").lower()
    _iso = _re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if _iso:
        try:
            f = datetime(int(_iso.group(1)), int(_iso.group(2)), int(_iso.group(3))).date()
            return f.strftime("%Y-%m-%d")
        except ValueError:
            pass
    dias = {"lunes":0,"martes":1,"miercoles":2,"miércoles":2,"jueves":3,
            "viernes":4,"sabado":5,"sábado":5,"domingo":6}
    if "pasado manana" in t or "pasado mañana" in t:
        return (hoy + timedelta(days=2)).strftime("%Y-%m-%d")
    if "manana" in t or "mañana" in t:
        return (hoy + timedelta(days=1)).strftime("%Y-%m-%d")
    if "hoy" in t:
        return hoy.strftime("%Y-%m-%d")
    for nombre, idx in dias.items():
        if nombre in t:
            delta = (idx - hoy.weekday()) % 7
            if "que viene" in t or "proximo" in t or "próximo" in t:
                delta = delta or 7
            return (hoy + timedelta(days=delta)).strftime("%Y-%m-%d")
    # OJO (bug caro): NO hay que DESCARTAR todo cuando hay una hora. Antes, si el
    # pedido traia "a las 10", devolvia None -> "el 30 de noviembre a las 10" perdia
    # la fecha y la agenda inventaba cualquier cosa. Ahora SACO la hora del texto y
    # sigo buscando la fecha en lo que queda.
    t = _re.sub(r"\ba las?\s*\d{1,2}([:.]\d{2})?\s*(hs?|horas?|de la (mañana|tarde|noche|madrugada))?", " ", t)
    t = _re.sub(r"\b\d{1,2}\s*:\s*\d{2}\s*(hs?)?", " ", t)
    t = _re.sub(r"\s+", " ", t).strip()
    meses = {"enero":1,"febrero":2,"marzo":3,"abril":4,"mayo":5,"junio":6,
             "julio":7,"agosto":8,"septiembre":9,"octubre":10,"noviembre":11,
             "diciembre":12}
    m = _re.search(r"(?:el|del)\s+(\d{1,2})(?:\s+de\s+(\w+))?", t)
    if not m:
        m = _re.search(r"(\d{1,2})\s+de\s+(\w+)", t)
        if m and (not m.group(2) or m.group(2) not in meses):
            m = None
    if m:
        dia = int(m.group(1))
        if not (1 <= dia <= 31):
            return None
        mes = hoy.month
        if m.group(2) and m.group(2) in meses:
            mes = meses[m.group(2)]
        if m.group(2) and m.group(2) in meses:
            try:
                f = datetime(hoy.year, mes, dia).date()
            except ValueError:
                return None
            if f < hoy:
                try:
                    f = f.replace(year=hoy.year + 1)
                except ValueError:
                    return None
            return f.strftime("%Y-%m-%d")
        for _salto in range(0, 13):
            _mes = mes + _salto
            _a = hoy.year + (_mes - 1) // 12
            _mm = (_mes - 1) % 12 + 1
            try:
                f = datetime(_a, _mm, dia).date()
            except ValueError:
                continue
            if f >= hoy:
                return f.strftime("%Y-%m-%d")
        return None
    return None


def _proponer_horario_local(texto):
    """Un hueco CERCANO (desde hoy) para cuando el pedido NO trae fecha y el modelo
    invento una lejana. Devuelve AAAA-MM-DD o ""."""
    import datetime as _dt
    hoy = _hoy_ba()
    for salto in range(1, 8):
        d = hoy + _dt.timedelta(days=salto)
        if d.weekday() < 6:          # lunes-sabado
            return d.strftime("%Y-%m-%d")
    return hoy.strftime("%Y-%m-%d")


def _resolver_hora(pedido):
    """La HORA que dijo el usuario ("a las 10", "a las 3 de la tarde", "16:00")
    -> "HH:MM" en 24h, o "" si no dijo hora. La HORA del pedido MANDA sobre la
    que inventa el modelo (bug: pedi 10:00 y agendo 16:00)."""
    import re as _re
    t = (pedido or "").lower()
    m = _re.search(r"\b(\d{1,2})\s*:\s*(\d{2})", t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    m = _re.search(r"\ba las?\s*(\d{1,2})(?:\s*y\s*(\d{1,2}))?\s*"
                   r"(hs?|horas?|de la (?:mañana|tarde|noche|madrugada))?", t)
    if not m:
        m = _re.search(r"\b(\d{1,2})\s*(hs|horas)\b", t)
    if not m:
        return ""
    hh = int(m.group(1))
    mm = int(m.group(2)) if (m.lastindex and m.lastindex >= 2 and
                             str(m.group(2) or "").isdigit()) else 0
    franja = (m.group(m.lastindex) or "") if m.lastindex else ""
    # "de la tarde/noche" -> +12 (si no es 12).
    if "tarde" in franja or "noche" in franja:
        if 1 <= hh <= 11:
            hh += 12
    if not (0 <= hh <= 23):
        return ""
    return f"{hh:02d}:{mm:02d}"


def _siguiente_valida(fecha):
    """Corre una fecha PASADA al mismo dia del MES SIGUIENTE (o a mañana si no se
    puede). Devuelve AAAA-MM-DD, o None si `fecha` no se entiende."""
    try:
        d = datetime.strptime(fecha, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None
    hoy = _hoy_ba()
    if d >= hoy:
        return d.strftime("%Y-%m-%d")
    # Mismo dia del mes siguiente (hasta 3 meses), y si no, mañana.
    for salto in range(1, 4):
        m = d.month + salto
        a = d.year + (m - 1) // 12
        mm = (m - 1) % 12 + 1
        try:
            cand = datetime(a, mm, d.day).date()
        except ValueError:
            continue
        if cand >= hoy:
            return cand.strftime("%Y-%m-%d")
    return (hoy + timedelta(days=1)).strftime("%Y-%m-%d")


def _duplicado(ev, evs):
    """True si ya hay un evento igual (misma fecha, hora y titulo normalizado)."""
    def _n(s):
        return " ".join(str(s or "").lower().split())
    for e in evs:
        if (e.get("fecha") == ev.get("fecha")
                and _n(e.get("hora")) == _n(ev.get("hora"))
                and _n(e.get("titulo")) == _n(ev.get("titulo"))):
            return True
    return False


def normalizar(ev):
    """Deja un evento con los campos esperados y validados."""
    fecha = (ev.get("fecha") or "").strip()
    try:
        datetime.strptime(fecha, "%Y-%m-%d")
    except ValueError:
        return None
    titulo = (ev.get("titulo") or "").strip()
    if not titulo:
        return None
    return {
        "id": ev.get("id") or uuid.uuid4().hex[:12],
        "fecha": fecha,
        "hora": (ev.get("hora") or "").strip(),
        "titulo": titulo,
        "nota": (ev.get("nota") or "").strip(),
        "hecho": bool(ev.get("hecho")),
        "creado": ev.get("creado") or time.time(),
    }


def a_ics(eventos):
    """Exporta a iCalendar, para importar en Google/Apple Calendar."""
    lin = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//agenda//ES//"]
    for e in eventos:
        f = e["fecha"].replace("-", "")
        if e.get("hora"):
            hhmm = e["hora"].replace(":", "")
            lin += ["BEGIN:VEVENT", f"UID:{e['id']}@agenda",
                    f"DTSTART:{f}T{hhmm}00", f"DTEND:{f}T{hhmm}59"]
        else:
            sig = datetime.strptime(e["fecha"], "%Y-%m-%d") + timedelta(days=1)
            lin += ["BEGIN:VEVENT", f"UID:{e['id']}@agenda",
                    f"DTSTART;VALUE=DATE:{f}",
                    f"DTEND;VALUE=DATE:{sig.strftime('%Y%m%d')}"]
        lin.append(f"SUMMARY:{e['titulo']}")
        if e.get("nota"):
            lin.append("DESCRIPTION:" + e["nota"].replace("\n", "\\n"))
        lin.append("END:VEVENT")
    lin.append("END:VCALENDAR")
    return "\r\n".join(lin) + "\r\n"


def _resolver_fecha_futura(pedido):
    """Resuelve la fecha aunque este en el FUTURO LEJANO ("el 3 de marzo" -> el 3/3
    del anio que VIENE si ya paso, no de este). Devuelve date o None."""
    import re as _re
    t = (pedido or "").lower()
    meses = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5,
             "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9,
             "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
    m = _re.search(r"\b(\d{1,2})\s+de\s+([a-záéíóúñ]+)", t)
    if m and m.group(2) in meses:
        dia, mes = int(m.group(1)), meses[m.group(2)]
    else:
        # Formato CORTO "3/3" o "3-3" (dia/mes).
        m2 = _re.search(r"\b(\d{1,2})\s*[/-]\s*(\d{1,2})\b", t)
        if not m2:
            return None
        dia, mes = int(m2.group(1)), int(m2.group(2))
        if not (1 <= mes <= 12 and 1 <= dia <= 31):
            return None
    hoy = _hoy_ba()
    for anio in (hoy.year, hoy.year + 1, hoy.year + 2):
        try:
            d = datetime(anio, mes, dia).date()
        except ValueError:
            continue
        if d >= hoy:
            return d
    return None


def _distribuir_lectura(mensaje):
    """PLANIFICADOR DE DISTRIBUCION (lo que el usuario pedia y el harness no hacia).

    "distribuime la lectura de los textos del programa de aca al 3 de marzo" ->
    reparte N SESIONES (una por semana) DESDE HOY hasta esa fecha, en dias libres.
    Devuelve la lista de sugeridos [{fecha,hora,titulo}] o [] si no aplica.
    """
    import re as _re
    t = (mensaje or "").lower()
    # Tiene que pedir DISTRIBUIR/REPARTIR/PLANIFICAR algo hasta una fecha.
    if not any(k in t for k in ("distribu", "reparti", "repartí", "planifica",
                                "organiza", "agenda la lectura", "plan de lectura",
                                "planificame")):
        return []
    hasta = _resolver_fecha_futura(t)
    if not hasta:
        return []
    hoy = _hoy_ba()
    if hasta <= hoy:
        return []
    # Que cosa: saco el "programa de X" / "los textos de X" del pedido.
    _m = _re.search(r"(?:los\s+textos|la\s+lectura|el\s+programa)\s+(?:de(?:l)?\s+)?(.+)", t)
    materia = (_m.group(1) if _m else "el programa")
    materia = _re.split(r"\b(?:desde|de aca|hasta|al)\b", materia)[0].strip(" ,.")
    materia = materia[:60] or "el programa"
    # Cuantas sesiones: una por SEMANA hasta la fecha (min 2, max 20).
    dias_tot = (hasta - hoy).days
    n_ses = max(2, min(20, dias_tot // 7))
    # Reparto UNIFORME: cada (dias_tot / n_ses) dias, a las 10:00, en dia habil.
    paso = dias_tot / float(n_ses)
    out = []
    for i in range(1, n_ses + 1):
        d = hoy + timedelta(days=int(round(paso * i)))
        # Ajusto al proximo dia habil (lun-vie) si cae finde.
        while d.weekday() >= 5 and d < hasta:
            d = d + timedelta(days=1)
        if d > hasta:
            d = hasta
        out.append({"fecha": d.strftime("%Y-%m-%d"), "hora": "10:00",
                    "titulo": f"Lectura {materia} ({i}/{n_ses})"[:80]})
    return out


def _textos_del_programa(texto):
    """Saca los TEXTOS (con nombre real) de un programa pegado o de un PDF.

    Acepta:
      - el texto PLANO de la bibliografia (lineas "Apellido, Nombre (AAAA). Titulo")
      - lineas numeradas ("1. Autor (2019) - Titulo")
    Devuelve [{"corto": "...", "completo": "..."}].
    """
    import re as _re
    # SOLO la BIBLIOGRAFIA OBLIGATORIA: corto en "complementaria" (lo pidio el
    # usuario: los textos del programa, no la bibliografia de ampliacion).
    _t = texto or ""
    # Recorro BLOQUE POR BLOQUE: arranco a juntar SOLO despues de "obligatoria" y
    # CORT0 al llegar a "complementaria". Asi no entra la fundamentacion ni la
    # bibliografia de ampliacion.
    _oblig, _comp = [], []
    _estado = "fuera"
    for _l in _t.splitlines():
        _lo = _l.lower()
        if "bibliograf" in _lo and "obligatoria" in _lo:
            _estado = "oblig"; continue
        if "bibliograf" in _lo and "complementaria" in _lo:
            _estado = "fuera"; continue
        if _estado == "oblig":
            _oblig.append(_l)
    _t = "\n".join(_oblig) if _oblig else _t
    lineas = [l.strip() for l in _t.splitlines()]
    textos, buf = [], ""
    # Un texto NUEVO empieza con "Apellido, ... (AAAA)" o "N. Apellido (AAAA)".
    nuevo = _re.compile(r"^[A-ZÁÉÍÓÚÑ][^,]{1,45},\s*[^\[]*?\((\d{4})\)")
    num = _re.compile(r"^\d{1,2}[\.\-)]\s*[A-ZÁÉÍÓÚÑ][^,]{1,60}.*\((\d{4})\)")
    for l in lineas:
        if not l:
            continue
        if nuevo.match(l) or num.match(l):
            if buf.strip():
                textos.append(_re.sub(r"\s+", " ", buf.strip()))
            buf = l
        else:
            buf += " " + l
    if buf.strip():
        textos.append(_re.sub(r"\s+", " ", buf.strip()))

    out = []
    for t in textos:
        m = _re.match(r"^(?:\d{1,2}[\.\-)]\s*)?([^,]{2,45}),\s*(.+?)\s*\((\d{4})\)\.?\s*(.*)", t)
        if m:
            autor, anio, tit = m.group(1).strip(), m.group(3), _re.sub(r"\s+", " ", m.group(4))
            tit = tit.split(". ")[0][:70].strip(" .")
            out.append({"corto": f"{autor} ({anio}) — {tit}", "completo": t})
        elif len(t) > 40:
            out.append({"corto": t[:95], "completo": t})
    return out


def _agenda_ocupada(evs):
    """Devuelve por FECHA las franjas ocupadas [(ini_min, fin_min), ...]."""
    ocup = {}
    for e in evs:
        f = e.get("fecha", "")
        a = _min_hhmm(e.get("hora"))
        if a is None:
            continue
        b = _min_hhmm(e.get("hasta")) or (a + 60)
        ocup.setdefault(f, []).append((a, b))
    # Franjas fijas (semanales)
    try:
        for fr in leer_franjas():
            ocup.setdefault("__franjas__", []).append(fr)
    except Exception:  # noqa: BLE001
        pass
    return ocup


def _min_hhmm(h):
    try:
        a, b = str(h).split(":")
        return int(a) * 60 + int(b)
    except (ValueError, AttributeError):
        return None


def _franjas_de(dia_iso):
    """Las franjas fijas del dia de la semana de `dia_iso` -> [(a,b,nombre)]."""
    import datetime as _dt
    try:
        wd = _dt.date.fromisoformat(dia_iso).isoweekday()
    except ValueError:
        return []
    out = []
    for fr in leer_franjas():
        if wd in (fr.get("dias") or []):
            a = _min_hhmm(fr.get("desde"))
            b = _min_hhmm(fr.get("hasta"))
            if a is not None and b is not None:
                out.append((a, b, fr.get("nombre", "")))
    return out


def _distribuir_textos(textos, hasta, minutos=90, hora_pref="18:00"):
    """Reparte UN TEXTO POR SESION desde hoy hasta `hasta`, EVITANDO las franjas.

    - Un texto por dia (nunca dos el mismo dia).
    - Respeta franjas fijas y eventos ya agendados: si `hora_pref` choca, busca
      el proximo hueco libre del dia (de 8 a 22, en bloques de 30 min).
    - Devuelve [{fecha, hora, hasta, titulo}].
    """
    import datetime as _dt
    hoy = _hoy_ba()
    dias = []
    d = hoy + _dt.timedelta(days=1)
    while d <= hasta and len(dias) < 400:
        dias.append(d)
        d = d + _dt.timedelta(days=1)
    if not dias:
        return []
    # Reparto: si hay mas dias que textos, dejo margen al final (repaso).
    n = len(textos)
    if n == 0:
        return []
    # Separo los dias uniformemente (asi queda tiempo hasta el examen).
    picks = []
    if n == 1:
        picks = [dias[len(dias) // 3]]
    else:
        paso = (len(dias) - 1) / float(n - 1) if n > 1 else 0
        for i in range(n):
            picks.append(dias[int(round(paso * i))])
    evs = leer()
    ocupado = {}
    for e in evs:
        f = e.get("fecha", "")
        a = _min_hhmm(e.get("hora"))
        if a is not None:
            b = _min_hhmm(e.get("hasta")) or (a + 60)
            ocupado.setdefault(f, []).append((a, b))

    plan = []
    for t, dia in zip(textos, picks):
        f = dia.strftime("%Y-%m-%d")
        bloques = ocupado.get(f, []) + [(a, b) for a, b, _nm in _franjas_de(f)]
        h = _min_hhmm(hora_pref) or 18 * 60
        # Busco el primer hueco de `minutos` desde hora_pref, de 8 a 22.
        elegido = None
        for cand in range(h, 22 * 60 - minutos + 1, 30):
            fin = cand + minutos
            if all(fin <= a or cand >= b for a, b in bloques):
                elegido = cand
                break
        if elegido is None:      # ese dia no hay hueco: pruebo 8-22 completo
            for cand in range(8 * 60, 22 * 60 - minutos + 1, 30):
                fin = cand + minutos
                if all(fin <= a or cand >= b for a, b in bloques):
                    elegido = cand
                    break
        if elegido is None:
            continue
        plan.append({"fecha": f,
                     "hora": f"{elegido // 60:02d}:{elegido % 60:02d}",
                     "hasta": f"{(elegido + minutos) // 60:02d}:"
                              f"{(elegido + minutos) % 60:02d}",
                     "titulo": f"Leer: {t['corto']}"[:110]})
    return plan


def _api_modelo():
    """Lo que el planificador sin harness necesita del servidor (nada duplicado)."""
    return {"hoy": _hoy_ba, "leer": leer, "escribir": escribir,
            "normalizar": normalizar, "franjas": leer_franjas,
            "fecha_futura": _resolver_fecha_futura}


def chatear(mensaje, adjuntos=None, historial=None):
    """MODO: el MODELO decide (default) o el harness viejo de regex.

    AGENDA_MODO=harness vuelve al comportamiento anterior. Si el modelo no
    coopera (todos los cerebros topados), cae al harness: nunca queda sin
    contestar.
    """
    # AGENTE primero: es el que resuelve de verdad (lee la agenda con curl,
    # decide y escribe). `modelo.py` se perdio con el sandbox, asi que sin esto
    # siempre caia al harness viejo y contestaba "Listo." sin agendar nada.
    if os.environ.get("AGENDA_MODO", "agente").lower() != "harness":
        try:
            import sys as _sa
            _sa.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import agente as _ag
            r = _ag.resolver(mensaje, canal="agenda")
            if r:
                print("  [agenda] resuelto por el AGENTE (OpenHands)")
                return r
            print("  [agenda] el agente no devolvio nada -> harness")
        except Exception as _exc:  # noqa: BLE001
            print(f"  [agenda] agente fallo ({_exc!r}) -> harness")
    if os.environ.get("AGENDA_MODO", "modelo").lower() not in ("harness", "agente"):
        try:
            import sys as _sm
            _sm.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import modelo as _mod
            r = _mod.planificar(mensaje, adjuntos, historial, _api_modelo())
            # Si el modelo dijo "charla" (no es de agenda), sigue el camino
            # normal: la agenda tambien conversa, no solo agenda.
            if r and str(r.get("accion") or "").lower() not in (
                    "charla", "ninguna", "no_aplica"):
                return r
            print("  [agenda] el modelo no coopero -> harness")
        except Exception as _exc:  # noqa: BLE001
            print(f"  [agenda] modo modelo fallo ({_exc!r}) -> harness")
    return _chatear_harness(mensaje, adjuntos, historial)


def _chatear_harness(mensaje, adjuntos=None, historial=None):
    """Le pregunta a Vera (el cerebro del server de voz) con la agenda de contexto.

    `adjuntos` es una lista de {"nombre":..., "texto":...} (el contenido de los
    archivos que adjunto el usuario, ya leidos como texto en el navegador).
    Devuelve {"respuesta":..., "eventos_sugeridos":[...]}.
    """
    # DISTRIBUCION (lo pidio el usuario: "distribuime la lectura ... hasta el 3/3").
    # El modelo NO entiende "repartir en varias sesiones" -> lo arma el CODIGO.
    # DISTRIBUCION POR TEXTO (lo que el usuario pedia): si adjunto el programa
    # (PDF o texto) y pide distribuir hasta una fecha, reparte UNO POR TEXTO con
    # su NOMBRE REAL y respetando las franjas/eventos.
    _plan = []
    _hasta = _resolver_fecha_futura(mensaje)
    if _hasta and any(k in (mensaje or "").lower() for k in (
            "distribu", "reparti", "repartí", "planifica", "organiza", "plan de")):
        _fuente = ""
        for a in (adjuntos or [])[:3]:
            _fuente += "\n" + str(a.get("texto") or "")
        if not _fuente.strip():
            _fuente = mensaje or ""
        _textos = _textos_del_programa(_fuente)
        # Si el pedido mismo trae los textos numerados, tambien sirve.
        if len(_textos) < 2:
            _textos = _textos_del_programa(mensaje or "")
        if len(_textos) >= 2:
            _min_por = 90
            import re as _re_m
            _mm = _re_m.search(r"(\d{1,3})\s*(?:min|minutos)", (mensaje or "").lower())
            if _mm:
                _min_por = max(30, min(240, int(_mm.group(1))))
            _hp = "18:00"
            _mh = _re_m.search(r"a\s+las\s+(\d{1,2})(?:[:.](\d{2}))?\s*(hs?|horas)?",
                               (mensaje or "").lower())
            if _mh:
                _h = int(_mh.group(1))
                _mi = int(_mh.group(2) or 0)
                if "tarde" in (mensaje or "").lower() and 1 <= _h <= 11:
                    _h += 12
                if 6 <= _h <= 22:
                    _hp = f"{_h:02d}:{_mi:02d}"
            _plan = [dict(x, origen="texto")
                     for x in _distribuir_textos(_textos, _hasta, _min_por, _hp)]
            print(f"  [agenda] distribucion por TEXTO: {len(_textos)} textos -> "
                  f"{len(_plan)} sesiones")
    if not _plan:
        _plan = _distribuir_lectura(mensaje)
    if _plan:
        creados, rechazados, avisados = [], [], []
        evs = leer()
        for sug in _plan:
            f, h, tt = sug["fecha"], sug["hora"], sug["titulo"]
            if _fecha_pasada(f):
                continue
            if any(e.get("fecha") == f and e.get("hora", "") == h
                   and e.get("titulo", "").lower() == tt.lower() for e in evs):
                continue
            ev = normalizar({"fecha": f, "hora": h, "titulo": tt, "nota": "por Vera"})
            if ev:
                evs.append(ev); creados.append(ev)
        if creados:
            escribir(evs)
        _dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
        _meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                  "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
        lineas = [f"Listo, te reparti en {len(creados)} sesiones "
                  f"(hasta el {_hasta.day}/{_hasta.month}):"]
        for e in creados:
            try:
                d = datetime.strptime(e["fecha"], "%Y-%m-%d").date()
                _tf = f" {e['hora']}-{e.get('hasta','')}" if e.get("hasta") else f" a las {e['hora']}"
                lineas.append(f"  • {_dias[d.weekday()]} {d.day} de "
                              f"{_meses[d.month-1]}{_tf} — {e['titulo']}")
            except Exception:  # noqa: BLE001
                lineas.append(f"  • {e['fecha']} {e['hora']} — {e['titulo']}")
        return {"respuesta": "\n".join(lineas), "eventos_sugeridos": _plan,
                "eventos_creados": creados, "eventos_rechazados": [],
                "eventos_avisados": []}
    # CRITICAR IDEA: sin comando. Si el usuario tira una idea, va al panel EGM.
    _t = (mensaje or "").lower()
    try:
        import sys as _s
        _s.path.insert(0, "/workspace/tgbot")
        import egm as _eg
        import critica as _cr
        # CRITICA MUTUA (dialogo con el usuario): abrir, contestar o cerrar+consenso.
        _clave = "agenda"
        if _cr.activa(_clave) and _cr.quiere_cerrar(mensaje):
            _r = _cr.cerrar_txt(_clave, "texto")
            if _r:
                return {"respuesta": _r["texto"], "eventos_sugeridos": [],
                        "eventos_creados": []}
        if _cr.parece_critica(mensaje):
            _r = _cr.abrir(_clave, mensaje, "texto")
            if _r.get("error"):
                return {"respuesta": _r["error"], "eventos_sugeridos": [],
                        "eventos_creados": []}
            return {"respuesta": _r["texto"] +
                    "\n\n_Contestame y el panel te responde a vos. "
                    "Deci *cerrar* cuando quieras el consenso._",
                    "eventos_sugeridos": [], "eventos_creados": []}
        if _cr.activa(_clave):
            _r = _cr.responder_txt(_clave, mensaje, "texto")
            if _r:
                _extra = "\n\n_Deci *cerrar* para ver el consenso._" if _r.get("cerrar") else ""
                return {"respuesta": _r["texto"] + _extra, "eventos_sugeridos": [],
                        "eventos_creados": []}
        _expl = any(k in _t for k in ("criticame", "critica mi idea", "criticá mi idea",
                                      "destrozame la idea", "que opinas de mi idea"))
        if _expl or _eg.parece_idea(mensaje):
            _idea = mensaje
            for _g in ("criticame", "critica mi idea", "criticá mi idea",
                       "destrozame la idea", "que opinas de mi idea"):
                _idea = _idea.lower().replace(_g, "").strip(" ,.:")
            _r = _eg.criticar_idea(_idea)
            if _r and not _r.get("error"):
                _dlg = {"panel": _r.get("panel", []),
                        "intervenciones": _r.get("dialogo", [])}
                _out = _eg.render_dialogo(_dlg, "texto")
                if _r.get("consenso"):
                    _out += "\n\n" + _eg.render_consenso(_r["consenso"], "texto")
                if _r.get("preguntas"):
                    _out += "\n\n**Preguntas que tu idea no responde:**\n" + \
                            "\n".join(f"- {p}" for p in _r["preguntas"])
                return {"respuesta": _out, "eventos_sugeridos": [],
                        "eventos_creados": []}
    except Exception as _exc:  # noqa: BLE001
        print(f"  [egm] {_exc!r}")
    try:
        evs = sorted(leer(), key=lambda e: (e.get("fecha", ""), e.get("hora", "")))
        franjas = leer_franjas()
    except Exception:  # noqa: BLE001
        evs, franjas = [], []
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
    hoy_d = datetime.now().date()
    lunes = hoy_d - timedelta(days=hoy_d.weekday())
    dom = lunes + timedelta(days=6)
    _DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    _man = hoy_d + timedelta(days=1)
    lineas = [f"HOY ES {_DIAS[hoy_d.weekday()]} {ahora} (hora de Buenos Aires)."]
    # REFUERZO (bug: decia "mañana es lunes" un jueves): el dia de MAÑANA explicito.
    lineas.append(f"MAÑANA es {_DIAS[_man.weekday()]} {_man.strftime('%Y-%m-%d')}. "
                  f"ESTA SEMANA va del {lunes.strftime('%Y-%m-%d')} (lunes) al "
                  f"{dom.strftime('%Y-%m-%d')} (domingo). "
                  f"USA ESTOS DIAS, no los inventes.")
    if franjas:
        fr = "; ".join(f"{f['nombre']} {f['desde']}-{f['hasta']} dias {f['dias']}" for f in franjas[:8])
        lineas.append(f"FRANJAS FIJAS: {fr}.")
    if evs:
        # SOLO vigentes (>= hoy): asi el modelo no "ve" los pasados y no los copia.
        _hoy_s = hoy_d.strftime("%Y-%m-%d")
        proximos = sorted([e for e in evs if not e.get("hecho")
                           and str(e.get("fecha", "")) >= _hoy_s],
                          key=lambda e: (e.get("fecha", ""), e.get("hora", "")))[:25]
        lista = "; ".join(f"{e['fecha']} {e.get('hora','')} {e['titulo']}" for e in proximos)
        lineas.append(f"EVENTOS (desde hoy): {lista}.")
    contexto = "\n".join(lineas)

    # 2) Adjuntos: el texto de los archivos que subio.
    texto_adj = ""
    for a in (adjuntos or [])[:5]:
        nombre = str(a.get("nombre") or "archivo")[:80]
        contenido = str(a.get("texto") or "")[:6000]
        texto_adj += f"\n\n[ARCHIVO ADJUNTO: {nombre}]\n{contenido}"

    # 3) El pedido, con instrucciones de agenda.
    sistema = (
        "Sos Vera, la asistente de la agenda de Leandro (argentino, rioplatense). "
        "El usuario te escribe desde la pestana Chat de la agenda. Le ayudas a "
        "ORGANIZAR actividades de horario variable: SIEMPRE decis un dia y una "
        "hora concretos (ej: 'martes 15:00') y por que ahi (hueco libre, respeta "
        "las franjas fijas). Mira lo que ya tiene agendado para no pisarlo. "
        "Si te adjunta un archivo, lo lees y sacas TODAS las actividades. "
        "IMPORTANTE: por cada actividad que sugieras, agrega una linea EXACTA "
        "asi: AGENDAR: AAAA-MM-DD HH:MM | titulo. Ponelas TODAS, una por linea. "
        "Si el usuario CONFIRMA un plan tuyo anterior (dice 'ponelo', 'dale', "
        "'si', 'agendalo', 'aplicado'), NO expliques: volve a escribir SOLO las "
        "lineas AGENDAR del plan que propusiste, con la fecha y hora exactas. "
        "Ademas escribi un parrafo corto explicando el plan, en rioplatense. "
        "Contestas corto, sin markdown de mas."
    )
    # MEMORIA COMPARTIDA: lo que se charlo en voz/telegram/llamada tambien
    # sirve aca. Antes la agenda solo veia los eventos; si el usuario habia
    # contado algo ("me mude", "estoy con examenes") por voz, la agenda no lo
    # sabia y proponia horarios sin sentido.
    _mem_comp = ""
    try:
        import sys as _sm
        # AQUI = <repo>/agenda -> el tgbot esta al lado.
        _sm.path.insert(0, os.path.join(AQUI, "..", "tgbot"))
        import cerebro as _cer_m
        _ult = _cer_m.leer_diario(12)
        if _ult:
            _lineas = []
            for _t in _ult:
                _c = _t.get("canal", "?")
                if _c == "agenda":
                    continue          # no repetir lo de la propia agenda
                _u = str(_t.get("usuario", ""))[:150]
                _v = str(_t.get("vera", ""))[:150]
                if _u:
                    _lineas.append(f"- [{_c}] vos: {_u}")
                if _v:
                    _lineas.append(f"  vera: {_v}")
            if _lineas:
                _mem_comp = ("\n\nLO QUE HABLARON HACE POCO (otros canales; "
                             "tenelo en cuenta para no contradecirlo):\n"
                             + "\n".join(_lineas[-20:]))
    except Exception as _em:  # noqa: BLE001
        print(f"  [agenda-memoria] {_em!r}")

    # MAPAS: si el pedido es de traslados ("estoy en el aeropuerto", "cuanto
    # tardo hasta X"), se le pasan distancias y tiempos REALES para que la
    # agenda proponga horarios que se puedan cumplir (salir con tiempo).
    _map_ctx = ""
    try:
        import sys as _smp
        _smp.path.insert(0, os.path.join(AQUI, "..", "tgbot"))
        import mapas as _mapm
        _map_ctx = _mapm.pistas(mensaje) or ""
    except Exception as _emm:  # noqa: BLE001
        print(f"  [agenda-mapas] {_emm!r}")

    pedido = (f"{contexto}{_mem_comp}{_map_ctx}{texto_adj}"
              f"\n\nPEDIDO DEL USUARIO: {mensaje}")
    try:
        cuerpo = json.dumps({"texto": pedido, "sistema": sistema,
                             "historial": historial or [], "canal": "agenda"}).encode()
        req = _ur.Request(f"{CEREBRO_URL}/texto", data=cuerpo, method="POST",
                          headers={"Content-Type": "application/json"})
        with _ur.urlopen(req, timeout=90) as r:
            d = json.loads(r.read().decode("utf-8", "replace") or "{}")
        resp = (d.get("respuesta") or "").strip()
    except Exception as exc:  # noqa: BLE001
        return {"error": f"el cerebro no respondio ({exc})"}
    # 4) Saco los eventos sugeridos (lineas "AGENDAR: ...").
    # La FECHA la manda el CODIGO: si el usuario nombro un dia ("el martes",
    # "mañana"), resuelvo la fecha con eso y PISO la que invento el modelo (creaba
    # 17/12 en vez del martes). El modelo solo aporta la HORA y el titulo.
    _fecha_pedida = _resolver_fecha(mensaje)
    sugeridos = []
    limpio = []
    import re as _re_ag
    _DIAS_SEM = ("lunes", "martes", "miercoles", "miércoles", "jueves", "viernes",
                 "sabado", "sábado", "domingo")
    for ln in resp.splitlines():
        _ls = ln.strip()
        _up = _ls.upper()
        # El modelo a veces omite el prefijo "AGENDAR:" y devuelve solo
        # "Lunes 10:00 | Analisis medico" -> antes eso quedaba en la RESPUESTA.
        _es_agendar = _up.startswith("AGENDAR:")
        if not _es_agendar and "|" in _ls:
            _izq = _ls.split("|", 1)[0].strip().lower()
            # Acepta: "lunes 10:00", "domingo 2026-11-22 11:00", "el lunes 23 a las 10",
            # o "lo agendo el domingo 2026-11-22 11:00" (el modelo inventa formatos).
            _es_agendar = bool(
                any(d in _izq for d in _DIAS_SEM)
                or _re_ag.search(r"\d{4}-\d{2}-\d{2}", _izq)
                or _re_ag.search(r"\d{1,2}[/-]\d{1,2}", _izq))
            # Si igual no hay fecha reconocible, no es AGENDAR.
            if _es_agendar and not (_re_ag.search(r"\d", _izq)):
                _es_agendar = False
        if _es_agendar:
            resto = _ls.split(":", 1)[1].strip() if _up.startswith("AGENDAR:") else _ls
            partes = resto.split("|", 1)
            cuando = partes[0].strip()
            titulo = (partes[1].strip() if len(partes) > 1 else resto)
            # FECHA/HORA por regex: ISO (2026-11-22) o d/m; hora HH:MM.
            _iso = _re_ag.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", cuando)
            _hm = _re_ag.search(r"(\d{1,2}):(\d{2})", cuando)
            if _iso:
                fecha = f"{int(_iso.group(1)):04d}-{int(_iso.group(2)):02d}-{int(_iso.group(3)):02d}"
            else:
                fecha = ""
            hora = f"{int(_hm.group(1)):02d}:{_hm.group(2)}" if _hm else ""
            if not fecha:
                fecha = cuando.strip()   # se resuelve abajo con _fecha_pedida
            # El dia que dijo el usuario MANDA sobre el que invento el modelo.
            if _fecha_pedida:
                if fecha != _fecha_pedida:
                    print(f"  [agenda] fecha del modelo {fecha} -> {_fecha_pedida} (manda el pedido)")
                fecha = _fecha_pedida
            else:
                # SIN FECHA EN EL PEDIDO: el modelo INVENTA ("2027-03-03" por un
                # "programa"). Si la fecha que invento esta MUY LEJOS (>60 dias) o
                # en el PASADO, la descarto -> decide el codigo un hueco cercano.
                try:
                    _fm = datetime.strptime(fecha, "%Y-%m-%d").date()
                    _hoy = _hoy_ba()
                    if _fm < _hoy or (_fm - _hoy).days > 60:
                        print(f"  [agenda] fecha inventada {fecha} descartada "
                              f"(sin fecha en el pedido)")
                        fecha = ""
                except Exception:  # noqa: BLE001
                    fecha = ""
                if not fecha:
                    _prop = _proponer_horario_local(mensaje)
                    if _prop:
                        fecha = _prop
            # La HORA que dijo el usuario TAMBIEN manda (bug: pedi 10 y agendo 16).
            _hora_pedida = _resolver_hora(mensaje)
            if _hora_pedida:
                if hora != _hora_pedida:
                    print(f"  [agenda] hora del modelo {hora} -> {_hora_pedida} (manda el pedido)")
                hora = _hora_pedida
            sugeridos.append({"fecha": fecha, "hora": hora, "titulo": titulo})
        else:
            limpio.append(ln)
    # APLICO los eventos sugeridos (no solo sugerir): asi "ponelo" agenda de verdad.
    # GOLDFISH VIGILANTES: antes de guardar, el panel revisa si el horario tiene
    # SENTIDO. Si es ridiculo (madrugada, encima del laburo...), NO se guarda y
    # se avisa: antes la agenda aplicaba cualquier cosa sin mirar.
    creados = []
    rechazados = []
    avisados = []
    if sugeridos:
        try:
            evs = leer()
            for sug in sugeridos:
                f, h, t = sug.get("fecha",""), sug.get("hora",""), sug.get("titulo","")
                if not f or not t:
                    continue
                # No duplico si ya existe ese dia/hora/titulo.
                if any(e.get("fecha")==f and e.get("hora","")==h
                       and e.get("titulo","").lower()==t.lower() for e in evs):
                    continue
                # GUARD: NUNCA guardo una fecha PASADA (era el "tira fechas
                # anteriores"). Si el modelo invento una fecha vieja, la corrijo
                # a hoy/adelante o la descarto con aviso.
                if _fecha_pasada(f):
                    _corr = _siguiente_valida(f)
                    if _corr:
                        print(f"  [agenda] fecha pasada {f} -> {_corr} ({t})")
                        f = _corr
                    else:
                        rechazados.append({"fecha": f, "hora": h, "titulo": t,
                                           "motivo": "la fecha %s ya paso" % f})
                        continue
                # El panel revisa el horario antes de guardarlo. Solo BLOQUEA
                # si es ABSURDO; si es solo un CONFLICTO, guarda y AVISA.
                _avisos = []
                try:
                    import sys as _sa
                    _sa.path.insert(0, "/workspace/tgbot")
                    import agenda_goldfish as _ag
                    _rev = _ag.revisar({"fecha": f, "hora": h, "titulo": t})
                    if _rev.get("ok"):
                        _avisos = list(_rev.get("avisos") or [])
                        _avisos += _ag.conflictos({"fecha": f, "hora": h,
                                                   "titulo": t})
                except Exception:  # noqa: BLE001
                    _rev = {"ok": True, "motivo": "", "criticas": []}
                if not _rev.get("ok"):
                    rechazados.append({"fecha": f, "hora": h, "titulo": t,
                                       "motivo": _rev.get("motivo",""),
                                       "criticas": _rev.get("criticas", [])})
                    print(f"  [agenda] goldfish rechazo {f} {h} {t}: {_rev.get('motivo')}")
                    continue
                if _avisos:
                    avisados.append({"fecha": f, "hora": h, "titulo": t,
                                     "avisos": _avisos})
                ev = normalizar({"fecha": f, "hora": h, "titulo": t, "nota": "por Vera"})
                if ev:
                    evs.append(ev); creados.append(ev)
            if creados:
                escribir(evs)
        except Exception as exc:  # noqa: BLE001
            print(f"  [agenda] no pude aplicar: {exc!r}")
    # AVISOS + RESPUESTA DETERMINISTA.
    # BUG reportado: el texto del modelo decia "martes 11:00 lo agendo" SIN MES
    # (parecia martes PASADO) y ademas agregaba "Ojo: no te agende ... pisa"
    # (contradiccion: lo agendo Y dijo que no). Ahora la FRASE de confirmacion la
    # arma el CODIGO con la fecha REAL (dia de semana + numero + MES).
    _dias_sem = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    _meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
              "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

    def _fecha_dicha(f):
        try:
            d = datetime.strptime(f, "%Y-%m-%d").date()
            hoy = _hoy_ba()
            if d == hoy:
                return "hoy"
            if (d - hoy).days == 1:
                return "mañana"
            if (d - hoy).days <= 7:
                return f"el {_dias_sem[d.weekday()]} {d.day}"
            # Lejos: SIEMPRE con el MES (si no, parece una fecha pasada).
            return f"el {_dias_sem[d.weekday()]} {d.day} de {_meses[d.month-1]}"
        except Exception:  # noqa: BLE001
            return f"el {f}"

    aviso = ""
    if creados:
        # Confirmo con la fecha REAL (codigo, no el modelo).
        c = creados[0]
        _cuando = _fecha_dicha(c.get("fecha", ""))
        _hora = c.get("hora", "")
        aviso = (f"\n\nListo, te lo agende: {c.get('titulo','')} {_cuando}"
                 + (f" a las {_hora}" if _hora else "") + ".")
        # Si hubo CONFLICTO (pero se guardo), lo digo sin contradecirme.
        if avisados:
            aviso += f" (Ojo: {avisados[0]['avisos'][0]}, pero quedo agendado.)"
        # Si ADEMAS hubo algo rechazado, lo digo aparte.
        if rechazados:
            r0 = rechazados[0]
            aviso += (f"\nEso si no lo pude poner: \"{r0['titulo']}\" a las "
                      f"{r0['hora']} ({r0['motivo']}).")
    elif rechazados:
        r0 = rechazados[0]
        aviso = (f"\n\nNo te lo pude agendar: \"{r0['titulo']}\" a las {r0['hora']} "
                 f"({r0['motivo']}). Decime otro horario y lo pongo.")
    elif sugeridos:
        # Habia AGENDAR pero ya existian (dedup): lo digo claro, no "Listo.".
        s0 = sugeridos[0]
        aviso = (f"\n\nOjo: \"{s0['titulo']}\" el {s0['fecha']} a las "
                 f"{s0['hora']} YA lo tenias agendado.")
    # Base: el texto del modelo, pero le saco las lineas AGENDAR y cualquier frase
    # de confirmacion que invente (la puse yo arriba, con la fecha correcta).
    # Saco CUALQUIER linea de AGENDAR/Agendar que haya quedado (se parsea aparte).
    limpio = [ln for ln in limpio
              if not ln.strip().upper().startswith(("AGENDAR:", "AGENDAR "))]
    base = "\n".join(limpio).strip()
    # LIMPIEZA SIEMPRE (el modelo inventa fechas aunque NO agende nada).
    if base:
        import re as _re3
        base = _re3.sub(r"(?i)\b(ya\s+)?(te\s+)?lo\s+agend[eé][^.]*\.?", "", base).strip()
        # Le saco tambien las frases de FECHA que inventa el modelo ("es viernes 12
        # da la noche", "el domingo 2026-11-22 a las 11:00"): la fecha REAL la puse
        # yo en el aviso. Los paneles: "afirmacion unica y coherente, sin mezclar".
        # Le saco TODA frase que nombre un dia de la semana con un numero (el
        # modelo inventa fechas: "Viernes 12 da la madrugada", "lunes 16"). La
        # fecha REAL la pongo yo en el aviso -> la respuesta queda COHERENTE.
        # "Viernes 10 de la mañana" (SIN el "el"): el modelo inventa dia+numero.
        base = _re3.sub(r"(?i)^[^.]*\b(lunes|martes|miercoles|miércoles|jueves|viernes|"
                        r"sabado|sábado|domingo)\s+\d{1,2}\b[^.]*\.?", "", base).strip()
        base = _re3.sub(r"(?i)[^.]*\b(lunes|martes|miercoles|miércoles|jueves|viernes|"
                        r"sabado|sábado|domingo)\s+\d{1,2}[^.]*\.?", "", base).strip()
        # "...Viernes a las 10:00 te sirve..." (dia SIN numero de dia): tambien lo
        # inventa el modelo. La fecha real la pone el aviso de abajo.
        base = _re3.sub(r"(?i)^[^.]*\b(lunes|martes|miercoles|miércoles|jueves|viernes|"
                        r"sabado|sábado|domingo)\s+a\s+las\s+\d[^.]*\.?", "", base).strip()
        base = _re3.sub(r"(?i)[^.]*\b(lunes|martes|miercoles|miércoles|jueves|viernes|"
                        r"sabado|sábado|domingo)\s+\d{4}-\d{2}-\d{2}[^.]*\.?", "", base).strip()
        base = _re3.sub(r"(?i)[^.]*\bno hay (nada|ese turno)[^.]*\.?", "", base).strip()
        base = _re3.sub(r"(?i)[^.]*\bte (lo )?propongo[^.]*\.?", "", base).strip()
        base = _re3.sub(r"(?i)[^.]*\bte lo (agendo|pongo)[^.]*\.?", "", base).strip()
        # Limpio lineas vacias y espacios que quedaron.
        base = "\n".join(l.strip() for l in base.splitlines() if l.strip()).strip()
    if not base:
        # NO volver al `resp` original: ese es el que trae la FECHA INVENTADA.
        # Si no quedo nada util, contesto corto y neutro (el aviso trae la verdad).
        base = "Dale." if creados else "Listo."
    return {"respuesta": (base + aviso).strip(),
            "eventos_sugeridos": sugeridos, "eventos_creados": creados,
            "eventos_rechazados": rechazados, "eventos_avisados": avisados}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _enviar(self, code, cuerpo, tipo="application/json; charset=utf-8"):
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(cuerpo)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._enviar(code, json.dumps(obj, ensure_ascii=False))

    def _autorizado(self):
        if not TOKEN:
            return True
        q = parse_qs(urlparse(self.path).query)
        cand = self.headers.get("X-Agenda-Token") or (q.get("t") or [""])[0]
        return cand == TOKEN

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type,X-Agenda-Token")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PATCH,DELETE,OPTIONS")
        self.end_headers()

    def _cuerpo(self):
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(largo).decode("utf-8", "replace") or "{}")
        except (ValueError, OSError):
            return {}

    def do_GET(self):
        ruta = self.path.split("?")[0]
        if ruta in ("/", "/index.html", "/calendar", "/calendario", "/agenda"):
            try:
                with open(PAGINA, "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, "no encuentro la pagina")
            return
        # MAPA (08/12): el archivo estaba en agenda/mapa.html pero la agenda NO
        # lo servia (404) -> el mapa solo se podia abrir por el server de voz.
        # Ahora la agenda tambien lo entrega, junto con su viejo backup.
        if ruta in ("/mapa.html", "/mapa", "/mapa_viejo.html"):
            _nom = "mapa_viejo.html" if ruta.endswith("mapa_viejo.html") else "mapa.html"
            _ruta_mapa = os.path.join(AQUI, _nom)
            try:
                with open(_ruta_mapa, "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, "no encuentro el mapa")
            return
        if ruta == "/salud":
            self._json({"ok": True, "eventos": len(leer())})
            return
        if ruta == "/api/revisar":
            evs = leer()
            if not evs:
                self._json({"resumen": "La agenda está vacía."})
                return
            hoy = datetime.now().strftime("%Y-%m-%d")
            pendientes = [e for e in evs if not e.get("hecho")]
            hoy_evs = [e for e in evs if e.get("fecha") == hoy]
            resumen = f"Tienes {len(pendientes)} pendientes en total. "
            if hoy_evs:
                resumen += f"Para hoy tienes {len(hoy_evs)} eventos."
            else:
                resumen += "No tienes nada agendado para hoy."
            self._json({"resumen": resumen, "eventos_hoy": hoy_evs})
            return
        if not self._autorizado():
            self._json({"error": "falta token"}, 401)
            return
        if ruta == "/api/lecturas":
            # Los TEXTOS OBLIGATORIOS con sus paginas. Es el primer comando que
            # corre el agente de agenda; antes no existia (404) y el agente
            # armaba el plan de lectura a ciegas.
            self._json(_leer_textos_para_agente())
            return
        if ruta == "/api/eventos":
            evs = sorted(leer(), key=lambda e: (e.get("fecha", ""), e.get("hora", "")))
            self._json(evs)
        elif ruta == "/api/franjas":
            self._json(sorted(leer_franjas(), key=lambda f: (f.get("desde", ""), f.get("nombre", ""))))
        elif ruta == "/api/ics":
            self._enviar(200, a_ics(leer()), "text/calendar; charset=utf-8")
        else:
            self._json({"error": "no existe"}, 404)

    def do_POST(self):
        if not self._autorizado():
            self._json({"error": "falta token"}, 401)
            return
        ruta = self.path.split("?")[0]
        if ruta == "/api/chat":
            datos = self._cuerpo()
            mensaje = (datos.get("mensaje") or "").strip()
            if not mensaje and not datos.get("adjuntos"):
                self._json({"error": "falta el mensaje"}, 400)
                return
            self._json(chatear(mensaje, datos.get("adjuntos"), datos.get("historial")))
            return
        if ruta == "/api/franjas":
            fr = normalizar_franja(self._cuerpo())
            if not fr:
                self._json({"error": "faltan nombre, desde, hasta o dias (1=lun..7=dom)"}, 400)
                return
            frs = leer_franjas()
            frs.append(fr)
            escribir_franjas(frs)
            self._json(fr, 201)
            return
        if ruta == "/api/plan_lectura":
            # PLAN DE LECTURA en UNA llamada (es lo que el prompt del agente
            # manda usar). Reemplaza las lecturas viejas y reparte los textos
            # por paginas. Antes devolvia 404 y el agente borraba uno por uno.
            datos = self._cuerpo()
            if datos.get("accion") == "ver":
                self._json(_plan_lectura(datos))
                return
            _r = _plan_lectura(datos)
            if _r.get("error") and not _r.get("plan"):
                self._json(_r, 400)
                return
            # Borra las lecturas anteriores (las que puso el plan, no todo).
            evs = [e for e in leer()
                   if not str(e.get("nota", "")).startswith("plan_lectura")]
            for sug in _r.get("plan", []):
                ev = normalizar({"fecha": sug["fecha"], "hora": sug["hora"],
                                 "titulo": sug["titulo"],
                                 "hasta": sug.get("hasta"),
                                 "nota": "plan_lectura"})
                if ev:
                    evs.append(ev)
            escribir(evs)
            _r["creados"] = len(_r.get("plan", []))
            self._json(_r)
            return
        if ruta == "/api/textos":
            # CARGAR los textos obligatorios (titulo + paginas).
            datos = self._cuerpo()
            lista = datos.get("textos") if isinstance(datos.get("textos"), list) else []
            limpios = []
            for t in lista:
                tit = str(t.get("corto") or t.get("titulo") or "").strip()
                if not tit:
                    continue
                try:
                    pag = int(t.get("paginas") or 0)
                except (TypeError, ValueError):
                    pag = 0
                limpios.append({"corto": tit[:120], "paginas": pag})
            _escribir_textos(limpios)
            self._json({"ok": True, "textos": len(limpios)})
            return
        if ruta != "/api/eventos":
            self._json({"error": "no existe"}, 404)
            return
        ev = normalizar(self._cuerpo())
        if not ev:
            self._json({"error": "faltan fecha (AAAA-MM-DD) o titulo"}, 400)
            return
        # GUARD (lo pidio el panel): NO se guardan fechas PASADAS ni duplicados.
        if _fecha_pasada(ev.get("fecha")):
            self._json({"error": "esa fecha ya paso (%s). Decime una fecha de hoy "
                        "en adelante." % ev.get("fecha")}, 400)
            return
        evs = leer()
        if _duplicado(ev, evs):
            self._json({"error": "ya tenes ese evento agendado", "duplicado": True}, 409)
            return
        evs.append(ev)
        escribir(evs)
        self._json(ev, 201)

    def do_PATCH(self):
        if not self._autorizado():
            self._json({"error": "falta token"}, 401)
            return
        datos = self._cuerpo()
        eid = datos.get("id")
        evs = leer()
        for i, e in enumerate(evs):
            if e.get("id") == eid:
                for k in ("fecha", "hora", "hasta", "titulo", "nota"):
                    if k in datos:
                        e[k] = (datos[k] or "").strip()
                if "hecho" in datos:
                    e["hecho"] = bool(datos["hecho"])
                evs[i] = e
                escribir(evs)
                self._json(e)
                return
        self._json({"error": "no encontre ese evento"}, 404)

    def do_DELETE(self):
        if not self._autorizado():
            self._json({"error": "falta token"}, 401)
            return
        datos = self._cuerpo()
        eid = datos.get("id")
        if datos.get("tipo") == "franja":
            frs = leer_franjas()
            quedan = [f for f in frs if f.get("id") != eid]
            if len(quedan) == len(frs):
                self._json({"error": "no encontre esa franja"}, 404)
                return
            escribir_franjas(quedan)
            self._json({"ok": True, "borrados": len(frs) - len(quedan)})
            return
        evs = leer()
        quedan = [e for e in evs if e.get("id") != eid]
        if len(quedan) == len(evs):
            self._json({"error": "no encontre ese evento"}, 404)
            return
        escribir(quedan)
        self._json({"ok": True, "borrados": len(evs) - len(quedan)})


if __name__ == "__main__":
    os.makedirs(os.path.dirname(DATOS), exist_ok=True)
    print(f"agenda: http://0.0.0.0:{PUERTO}/  (datos: {DATOS})")
    ThreadingHTTPServer(("0.0.0.0", PUERTO), Handler).serve_forever()
