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
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PUERTO = int(os.environ.get("PUERTO", "12000"))
AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.environ.get("AGENDA_DATOS", "/workspace/agenda/eventos.json")
DATOS_FRANJAS = os.environ.get("AGENDA_FRANJAS", "/workspace/agenda/franjas.json")
TOKEN = os.environ.get("AGENDA_TOKEN", "").strip()  # vacio = sin auth
PAGINA = os.path.join(AQUI, "index.html")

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
