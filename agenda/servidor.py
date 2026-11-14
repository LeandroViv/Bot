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
    nombre = (f.get("nombre") or "").strip()
    desde = (f.get("desde") or "").strip()
    hasta = (f.get("hasta") or "").strip()
    dias = f.get("dias") or []
    if not nombre or not desde or not hasta:
        return None
    try:
        for h in (desde, hasta):
            datetime.strptime(h, "%H:%M")
    except ValueError:
        return None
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


def chatear(mensaje, adjuntos=None, historial=None):
    """Le pregunta a Vera (el cerebro del server de voz) con la agenda de contexto.

    `adjuntos` es una lista de {"nombre":..., "texto":...} (el contenido de los
    archivos que adjunto el usuario, ya leidos como texto en el navegador).
    Devuelve {"respuesta":..., "eventos_sugeridos":[...]}.
    """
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
    lineas = [f"HOY ES {ahora} (hora de Buenos Aires)."]
    lineas.append(f"ESTA SEMANA va del {lunes.strftime('%Y-%m-%d')} (lunes) al "
                  f"{dom.strftime('%Y-%m-%d')} (domingo). Cuando diga 'esta semana', "
                  f"usa esas fechas. Manana es {(hoy_d + timedelta(days=1)).strftime('%Y-%m-%d')}.")
    if franjas:
        fr = "; ".join(f"{f['nombre']} {f['desde']}-{f['hasta']} dias {f['dias']}" for f in franjas[:8])
        lineas.append(f"FRANJAS FIJAS: {fr}.")
    if evs:
        proximos = [e for e in evs if not e.get("hecho")][:25]
        lista = "; ".join(f"{e['fecha']} {e.get('hora','')} {e['titulo']}" for e in proximos)
        lineas.append(f"EVENTOS: {lista}.")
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
    pedido = f"{contexto}{texto_adj}\n\nPEDIDO DEL USUARIO: {mensaje}"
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
    sugeridos = []
    limpio = []
    for ln in resp.splitlines():
        if ln.strip().upper().startswith("AGENDAR:"):
            resto = ln.split(":", 1)[1].strip()
            partes = resto.split("|", 1)
            cuando = partes[0].strip()
            titulo = (partes[1].strip() if len(partes) > 1 else resto)
            fecha, _, hora = cuando.partition(" ")
            sugeridos.append({"fecha": fecha.strip(), "hora": hora.strip(),
                              "titulo": titulo})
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
    # Avisos: (a) lo que el panel RECHAZO (absurdo), (b) conflictos razonables.
    aviso = ""
    if rechazados:
        r0 = rechazados[0]
        aviso = (f"\n\nOjo: no te agende \"{r0['titulo']}\" a las {r0['hora']}: "
                 f"{r0['motivo']}. Decime otro horario y lo pongo.")
    elif avisados:
        a0 = avisados[0]
        aviso = (f"\n\n(Aviso: \"{a0['titulo']}\" a las {a0['hora']} "
                 f"{'; '.join(a0['avisos'])}. Lo agende igual.)")
    base = "\n".join(limpio).strip() or resp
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
        if ruta != "/api/eventos":
            self._json({"error": "no existe"}, 404)
            return
        ev = normalizar(self._cuerpo())
        if not ev:
            self._json({"error": "faltan fecha (AAAA-MM-DD) o titulo"}, 400)
            return
        evs = leer()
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
