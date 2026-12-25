"""Servidor de la agenda (WORK-1, puerto 12000).

Reconstruido tras la perdida del sandbox. Mantiene el contrato que usaba la UI
y el agente: eventos (tareas con hora) y franjas (bloques recurrentes), lotes
por fecha, comentarios y el .ics.

Datos en JSON al lado del script: eventos.json y franjas.json.
"""
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
EVENTOS = os.path.join(AQUI, "eventos.json")
DIARIO = os.path.join(AQUI, "diario.jsonl")
FRANJAS = os.path.join(AQUI, "franjas.json")
PUERTO = int(os.environ.get("PUERTO", "12000"))
VERSION = "2026-11-30-reconstruido"

_LOCK = threading.Lock()

DIAS = ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _leer(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else default
    except (OSError, ValueError):
        return default


def _guardar(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _id():
    return "%x" % int(time.time() * 1000) + "%03x" % (int(time.time() * 1000) % 1000)


def _fecha(valor):
    """Acepta YYYY-MM-DD y devuelve date (o None)."""
    try:
        return date.fromisoformat((valor or "").strip()[:10])
    except ValueError:
        return None


def _normalizar_evento(ev):
    fecha = _fecha(ev.get("fecha"))
    if not fecha:
        return None
    return {
        "id": str(ev.get("id") or _id()),
        "fecha": fecha.isoformat(),
        "titulo": (ev.get("titulo") or "").strip()[:200],
        "hora": (ev.get("hora") or "").strip()[:5],
        "hora_hasta": (ev.get("hora_hasta") or "").strip()[:5],
        "hecho": bool(ev.get("hecho")),
        "comentario": ev.get("comentario") or "",
    }


def _normalizar_franja(fr):
    desde = (fr.get("desde") or fr.get("hora") or "").strip()[:5]
    hasta = (fr.get("hasta") or fr.get("hora_hasta") or "").strip()[:5]
    dias = fr.get("dias") or []
    if isinstance(dias, str):
        dias = [d for d in re.split(r"[,\s]+", dias) if d != ""]
    limpios = []
    for d in dias:
        try:
            n = int(d)
        except (TypeError, ValueError):
            continue
        if 0 <= n <= 6:
            limpios.append(n)
    return {
        "id": str(fr.get("id") or _id()),
        "titulo": (fr.get("titulo") or "").strip()[:200],
        "dias": sorted(set(limpios)),
        "desde": desde,
        "hasta": hasta,
        "vigencia_desde": (fr.get("vigencia_desde") or "")[:10],
        "vigencia_hasta": (fr.get("vigencia_hasta") or "")[:10],
        "comentario": fr.get("comentario") or "",
    }


def _franja_aplica(fr, dia):
    vd = _fecha(fr.get("vigencia_desde"))
    vh = _fecha(fr.get("vigencia_hasta"))
    if vd and dia < vd:
        return False
    if vh and dia > vh:
        return False
    return dia.weekday() in (fr.get("dias") or [])


def _eventos_del_dia(eventos, franjas, dia):
    deld = [e for e in eventos if e.get("fecha") == dia.isoformat()]
    deld.sort(key=lambda e: (e.get("hora") or "99:99"))
    frs = [f for f in franjas if _franja_aplica(f, dia)]
    frs.sort(key=lambda f: (f.get("desde") or "99:99"))
    return deld, frs


def _diario_leer(limite=20):
    filas = []
    try:
        with open(DIARIO, encoding="utf-8") as fh:
            for linea in fh:
                linea = linea.strip()
                if linea:
                    try:
                        filas.append(json.loads(linea))
                    except ValueError:
                        pass
    except OSError:
        pass
    return filas[-max(1, int(limite)):]


def _diario_anotar(quien, texto, tipo="charla"):
    """El DIARIO compartido: lo que pasa por la voz, el bot y la agenda."""
    texto = (texto or "").strip()
    if not texto:
        return None
    fila = {"cuando": datetime.now().isoformat(timespec="seconds"),
            "quien": quien, "tipo": tipo, "texto": texto[:2000]}
    with _LOCK:
        try:
            os.makedirs(os.path.dirname(DIARIO), exist_ok=True)
            with open(DIARIO, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
        except OSError:
            return None
    return fila


def _tgbot_mod(nombre):
    import importlib
    raiz = os.path.dirname(AQUI)
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    return importlib.import_module("tgbot." + nombre)


def _voz_url():
    url = os.environ.get("MINIAPP_URL")
    if not url:
        try:
            with open(os.path.join(os.path.dirname(AQUI), ".env.voz"), encoding="utf-8") as fh:
                for linea in fh:
                    linea = linea.strip().removeprefix("export ")
                    if linea.startswith("MINIAPP_URL="):
                        url = linea.split("=", 1)[1].strip().strip('"')
                        break
        except OSError:
            pass
    return (url or "http://127.0.0.1:12001").rstrip("/")


def _ics(eventos):
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Vera//Agenda//ES",
              "CALSCALE:GREGORIAN"]
    for ev in eventos:
        fecha = _fecha(ev.get("fecha"))
        if not fecha:
            continue
        hora = ev.get("hora") or ""
        if re.match(r"^\d\d:\d\d$", hora):
            ini = "%sT%s00" % (fecha.strftime("%Y%m%d"), hora.replace(":", ""))
            fin = "%sT%s00" % (fecha.strftime("%Y%m%d"),
                               (ev.get("hora_hasta") or hora).replace(":", ""))
            lineas += ["BEGIN:VEVENT", "UID:%s@vera" % ev.get("id"),
                       "DTSTART:%s" % ini, "DTEND:%s" % fin]
        else:
            lineas += ["BEGIN:VEVENT", "UID:%s@vera" % ev.get("id"),
                       "DTSTART;VALUE=DATE:%s" % fecha.strftime("%Y%m%d")]
        lineas += ["SUMMARY:%s" % (ev.get("titulo") or "Tarea").replace("\n", " "),
                   "END:VEVENT"]
    lineas.append("END:VCALENDAR")
    return "\r\n".join(lineas)


class Handler(BaseHTTPRequestHandler):
    server_version = "VeraAgenda/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def _enviar(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
        if isinstance(cuerpo, (dict, list)):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False)
        data = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _json_cuerpo(self):
        largo = int(self.headers.get("Content-Length") or 0)
        if not largo:
            return {}
        try:
            return json.loads(self.rfile.read(largo).decode("utf-8") or "{}")
        except ValueError:
            return {}

    def _query(self):
        partes = urllib.parse.urlsplit(self.path)
        return partes.path, {k: v[-1] for k, v in
                             urllib.parse.parse_qs(partes.query).items()}

    def _estatico(self, nombre):
        ruta = os.path.join(AQUI, nombre)
        if not os.path.isfile(ruta):
            return False
        tipos = {".html": "text/html; charset=utf-8", ".js": "application/javascript",
                 ".css": "text/css", ".png": "image/png", ".svg": "image/svg+xml",
                 ".json": "application/json", ".webmanifest": "application/manifest+json"}
        with open(ruta, "rb") as fh:
            data = fh.read()
        self._enviar(200, data, tipos.get(os.path.splitext(ruta)[1], "application/octet-stream"))
        return True

    def do_HEAD(self):
        """HEAD: mismo estado que GET, sin cuerpo.

        TRAMPA: sin esto el servidor contestaba 501 y el webview de Telegram
        se quedaba en blanco al abrir la Mini App.
        """
        ruta = urllib.parse.urlsplit(self.path).path
        codigo = 404
        if ruta in ("/", "/index.html", "/calendar", "/mapa", "/perillas"):
            codigo = 200
        elif ruta in ("/salud", "/health"):
            codigo = 200
        self.send_response(codigo)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", "0")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        ruta, q = self._query()
        if ruta in ("/salud", "/health"):
            extra = {}
            try:
                import acervo as _ac
                extra["acervo"] = _ac.estado()
            except Exception:  # noqa: BLE001
                pass
            return self._enviar(200, {"ok": True, "version": VERSION,
                                      "eventos": len(_leer(EVENTOS, [])),
                                      "franjas": len(_leer(FRANJAS, [])), **extra})
        if ruta in ("/", "/calendar", "/calendario", "/index.html"):
            if self._estatico("index.html"):
                return
        if ruta.startswith("/api/"):
            return self._api_get(ruta, q)
        if ruta in ("/agenda.ics", "/calendario.ics"):
            return self._enviar(200, _ics(_leer(EVENTOS, [])), "text/calendar; charset=utf-8")
        if ruta == "/mapa":
            if self._estatico("mapa.html"):
                return
        if self._estatico(ruta.lstrip("/")):
            return
        self._enviar(404, {"error": "no existe", "ruta": ruta})

    def _api_get(self, ruta, q):
        if ruta == "/api/eventos":
            eventos = _leer(EVENTOS, [])
            franjas = _leer(FRANJAS, [])
            desde, hasta = _fecha(q.get("desde")), _fecha(q.get("hasta"))
            if desde and hasta:
                eventos = [e for e in eventos
                           if desde <= (_fecha(e.get("fecha")) or desde) <= hasta]
                # Las franjas NO se filtran por el primer dia del rango: son
                # recurrentes y la UI decide por dia. Filtrarlas aca hacia que
                # un bloque de lunes desapareciera si el mes arrancaba domingo.
            return self._enviar(200, {"eventos": eventos, "franjas": franjas})
        if ruta == "/api/franjas":
            return self._enviar(200, {"franjas": _leer(FRANJAS, [])})
        if ruta == "/api/dia":
            dia = _fecha(q.get("fecha")) or date.today()
            ev, fr = _eventos_del_dia(_leer(EVENTOS, []), _leer(FRANJAS, []), dia)
            return self._enviar(200, {"fecha": dia.isoformat(), "eventos": ev, "franjas": fr})
        if ruta == "/api/mes":
            hoy = date.today()
            try:
                anio = int(q.get("anio") or hoy.year)
                mes = int(q.get("mes") or hoy.month)
            except ValueError:
                anio, mes = hoy.year, hoy.month
            inicio = date(anio, mes, 1)
            fin = date(anio + (mes == 12), (mes % 12) + 1, 1) - timedelta(days=1)
            eventos = [e for e in _leer(EVENTOS, [])
                       if inicio <= (_fecha(e.get("fecha")) or inicio) <= fin]
            return self._enviar(200, {"anio": anio, "mes": mes,
                                      "desde": inicio.isoformat(),
                                      "hasta": fin.isoformat(), "eventos": eventos})
        if ruta == "/api/comentario":
            return self._comentario(q)
        if ruta == "/api/reglas":
            try:
                import reglas as _rg
            except ImportError:
                return self._enviar(500, {"error": "reglas no disponible"})
            texto = q.get("texto") or ""
            return self._enviar(200, {"aplicables": _rg.aplicables(texto),
                                      "bloque": _rg.bloque(texto),
                                      "total": len(_rg.todas())})
        if ruta == "/api/acervo":
            try:
                import acervo as _ac
            except ImportError:
                return self._enviar(500, {"error": "acervo no disponible"})
            return self._enviar(200, {"estado": _ac.estado(), "bloque": _ac.bloque()})
        if ruta == "/api/diario":
            try:
                limite = int(q.get("limite") or 20)
            except ValueError:
                limite = 20
            return self._enviar(200, {"entradas": _diario_leer(limite)})
        if ruta == "/api/conducta":
            try:
                co = _tgbot_mod("conducta")
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "conducta no disponible",
                                          "detalle": repr(exc)[:120]})
            if q.get("md"):
                return self._enviar(200, {"md": co.texto_md()})
            return self._enviar(200, {"estado": co.estado(),
                                      "elementos": co.elementos(),
                                      "reglas": co.reglas()})
        if ruta == "/api/conducta":
            try:
                co = _tgbot_mod("conducta")
                if datos.get("evaluar"):
                    return self._enviar(200, co.evaluar(datos["evaluar"]))
                if datos.get("derivar"):
                    return self._enviar(200, {"nuevas": co.derivar(),
                                              "estado": co.estado()})
                elemento = co.agregar(datos.get("texto") or datos.get("elemento"),
                                      datos.get("categoria") or "proyecto",
                                      datos.get("prioridad") or 3)
                return self._enviar(200, {"elemento": elemento,
                                          "estado": co.estado()})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "conducta fallo",
                                          "detalle": repr(exc)[:150]})
        if ruta == "/api/politica":
            try:
                pol = _tgbot_mod("politica")
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "politica no disponible",
                                          "detalle": repr(exc)[:120]})
            if q.get("relato"):
                return self._enviar(200, {"relato": pol.texto_relato()})
            if q.get("md"):
                return self._enviar(200, {"md": pol.texto_md()})
            if q.get("articulos"):
                return self._enviar(200, pol.constitucion())
            return self._enviar(200, pol.estado())
        if ruta == "/api/convocar":
            try:
                cv = _tgbot_mod("convocar")
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "convocar no disponible",
                                          "detalle": repr(exc)[:120]})
            pedido = (datos.get("pedido") or datos.get("texto") or "").strip()
            if not pedido:
                return self._enviar(400, {"error": "falta el pedido"})
            if datos.get("esperar"):
                return self._enviar(200, {"resultado": cv.convocar(
                    pedido, tipo=datos.get("tipo") or None,
                    profundo=bool(datos.get("profundo")),
                    archivo=datos.get("archivo") or None,
                    aplicar=bool(datos.get("aplicar")))})
            return self._enviar(200, {"id": cv.crear(
                pedido, tipo=datos.get("tipo") or None,
                profundo=bool(datos.get("profundo")),
                archivo=datos.get("archivo") or None,
                aplicar=bool(datos.get("aplicar"))), "estado": "corriendo"})
        if ruta in ("/api/panel", "/api/arbol"):
            pedido = (datos.get("texto") or datos.get("pedido") or "").strip()
            if not pedido:
                return self._enviar(400, {"error": "falta el texto"})
            try:
                if ruta == "/api/panel":
                    sw = _tgbot_mod("swarm")
                    r = sw.swarm(pedido, n_paneles=1, n_equipo=3, timeout=90)
                    salida = sw.render(r, "texto")
                    import acervo as _ac
                    _ac.agregar("panel", salida, "agenda")
                else:
                    ar = _tgbot_mod("arbol_pensamiento")
                    r = ar.pensar(pedido, n_ramas=int(datos.get("ramas") or 3),
                                  n_equipo=int(datos.get("equipo") or 3))
                    salida = ar.render(r)
                    import acervo as _ac
                    _ac.agregar("arbol", salida, "agenda")
                return self._enviar(200, {"texto": salida, "resultado": r})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "equipo fallo",
                                          "detalle": repr(exc)[:150]})
        if ruta == "/api/espontaneo":
            try:
                import sys
                raiz = os.path.dirname(AQUI)
                if raiz not in sys.path:
                    sys.path.insert(0, raiz)
                from tgbot import espontaneo  # type: ignore
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "espontaneo no disponible",
                                          "detalle": repr(exc)[:120]})
            texto = q.get("texto") or ""
            listo = espontaneo.recoger(texto or None, espera=0)
            return self._enviar(200, {"listo": listo,
                                      "en_curso": espontaneo.en_curso(texto or None),
                                      "estado": espontaneo.estado()})
        if ruta == "/api/convocar":
            try:
                cv = _tgbot_mod("convocar")
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "convocar no disponible",
                                          "detalle": repr(exc)[:120]})
            if q.get("id"):
                return self._enviar(200, cv.estado(q["id"]))
            if q.get("ultimo"):
                return self._enviar(200, cv.recoger() or {})
            return self._enviar(200, cv.lista())
        if ruta == "/api/panel":
            try:
                sw = _tgbot_mod("swarm")
                r = sw.swarm(q.get("texto") or q.get("pedido") or "",
                             n_paneles=1, n_equipo=3, timeout=90)
                salida = sw.render(r, "texto")
                import acervo as _ac
                _ac.agregar("panel", salida, "agenda")
                return self._enviar(200, {"texto": salida, "resultado": r})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "panel fallo",
                                          "detalle": repr(exc)[:150]})
        if ruta == "/api/arbol":
            try:
                ar = _tgbot_mod("arbol_pensamiento")
                r = ar.pensar(q.get("texto") or q.get("pedido") or "",
                              n_ramas=int(q.get("ramas") or 3),
                              n_equipo=int(q.get("equipo") or 3))
                salida = ar.render(r)
                import acervo as _ac
                _ac.agregar("arbol", salida, "agenda")
                return self._enviar(200, {"texto": salida, "resultado": r})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "arbol fallo",
                                          "detalle": repr(exc)[:150]})
        if ruta == "/api/mirofish":
            try:
                mf = _tgbot_mod("mirofish")
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "mirofish no disponible",
                                          "detalle": repr(exc)[:120]})
            if q.get("run"):
                return self._enviar(200, mf.estado(q["run"]))
            return self._enviar(200, {"corridas": mf.lista(), "url": _voz_url() + "/mirofish"})
        if ruta == "/api/plan":
            return self._enviar(200, {"plan": [], "nota": "planificador no reconstruido"})
        return self._enviar(404, {"error": "api desconocida", "ruta": ruta})

    def _comentario(self, q):
        tipo = q.get("tipo") or "evento"
        ident = q.get("id") or ""
        archivo = EVENTOS if tipo == "evento" else FRANJAS
        with _LOCK:
            items = _leer(archivo, [])
            item = next((x for x in items if str(x.get("id")) == ident), None)
            if not item:
                return self._enviar(404, {"error": "no encontrado"})
            if item.get("comentario"):
                return self._enviar(200, {"comentario": item["comentario"], "cacheado": True})
            texto = self._generar_comentario(item, tipo)
            item["comentario"] = texto
            _guardar(archivo, items)
        return self._enviar(200, {"comentario": texto, "cacheado": False})

    @staticmethod
    def _generar_comentario(item, tipo):
        titulo = item.get("titulo") or "esto"
        if tipo == "franja":
            dias = ", ".join(DIAS[d] for d in (item.get("dias") or []))
            return ("Bloque fijo de %s a %s (%s). Conviene tratarlo como "
                    "compromiso: si algo lo pisa, mover el resto del dia."
                    % (item.get("desde") or "?", item.get("hasta") or "?", dias or "sin dias"))
        hora = item.get("hora") or "sin hora"
        return ("%s, %s. Pensalo como un paso concreto: empeza por lo mas chico "
                "y anota el resultado." % (titulo, hora))

    def do_POST(self):
        ruta, q = self._query()
        datos = self._json_cuerpo()
        if ruta == "/api/eventos":
            return self._guardar_evento(datos)
        if ruta == "/api/franjas":
            return self._guardar_franja(datos)
        if ruta == "/api/lote":
            return self._lote(datos, franja=False)
        if ruta == "/api/lote_franjas":
            return self._lote(datos, franja=True)
        if ruta == "/api/chat":
            texto = datos.get("texto") or ""
            respuesta = self._charla(texto)
            try:
                import acervo as _ac
                _ac.cosechar(respuesta, "agenda")
            except Exception:  # noqa: BLE001
                pass
            _diario_anotar(datos.get("quien") or "agenda", texto, "pedido")
            _diario_anotar("agenda", respuesta, "respuesta")
            return self._enviar(200, {"texto": respuesta})
        if ruta == "/api/reglas":
            try:
                import reglas as _rg
            except ImportError:
                return self._enviar(500, {"error": "reglas no disponible"})
            pieza = _rg.agregar(datos.get("regla") or datos.get("texto") or "",
                                datos.get("area") or "logica")
            return self._enviar(200, {"ok": bool(pieza), "pieza": pieza})
        if ruta == "/api/acervo":
            try:
                import acervo as _ac
            except ImportError:
                return self._enviar(500, {"error": "acervo no disponible"})
            accion = (datos.get("accion") or "agregar").lower()
            if accion == "complejizar":
                creadas = _ac.complejizar(int(datos.get("veces") or 1))
                return self._enviar(200, {"ok": True, "creadas": creadas})
            if accion == "cosechar":
                nuevas = _ac.cosechar(datos.get("texto") or "",
                                      datos.get("fuente") or "manual",
                                      datos.get("tipo") or "leccion")
                return self._enviar(200, {"ok": True, "nuevas": nuevas})
            if accion == "silogismo":
                texto = _ac.silogismo(datos.get("premisa_1") or "",
                                      datos.get("premisa_2") or "")
                return self._enviar(200, {"ok": bool(texto), "texto": texto})
            pieza = _ac.agregar(datos.get("tipo") or "leccion",
                                datos.get("texto") or "",
                                datos.get("fuente") or "manual",
                                datos.get("nivel") or 1)
            return self._enviar(200, {"ok": bool(pieza), "pieza": pieza})
        if ruta == "/api/diario":
            fila = _diario_anotar(datos.get("quien") or "desconocido",
                                  datos.get("texto") or "",
                                  datos.get("tipo") or "charla")
            return self._enviar(200, {"ok": True, "entrada": fila})
        if ruta == "/api/politica":
            try:
                pol = _tgbot_mod("politica")
                if datos.get("sistema"):
                    return self._enviar(200, pol.cambiar_sistema(
                        datos["sistema"], datos.get("semilla"),
                        decreto=bool(datos.get("decreto"))))
                if datos.get("elecciones"):
                    r = pol.elecciones(datos.get("tema"),
                                       datos.get("cargo") or "parlamento",
                                       datos.get("semilla"),
                                       usar_mirofish=bool(datos.get("mirofish", True)))
                    return self._enviar(200, {"resultado": r,
                                              "texto": pol.render_elecciones(r)})
                if datos.get("ronda"):
                    r = pol.ronda(datos.get("tema") or datos.get("texto"),
                                  debate=bool(datos.get("debate", True)),
                                  semilla=datos.get("semilla"),
                                  tension=datos.get("tension"))
                    return self._enviar(200, {"resultado": r,
                                              "texto": pol.render_ronda(r)})
                pedido = (datos.get("texto") or datos.get("pedido") or "").strip()
                if not pedido:
                    return self._enviar(400, {"error": "falta el proyecto"})
                r = pol.sesionar(pedido, debate=bool(datos.get("debate")),
                                 semilla=datos.get("semilla"))
                return self._enviar(200, {"resultado": r, "texto": pol.render(r)})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "politica fallo",
                                          "detalle": repr(exc)[:150]})
        if ruta == "/api/convocar":
            try:
                cv = _tgbot_mod("convocar")
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "convocar no disponible",
                                          "detalle": repr(exc)[:120]})
            pedido = (datos.get("pedido") or datos.get("texto") or "").strip()
            if not pedido:
                return self._enviar(400, {"error": "falta el pedido"})
            if datos.get("esperar"):
                return self._enviar(200, {"resultado": cv.convocar(
                    pedido, tipo=datos.get("tipo") or None,
                    profundo=bool(datos.get("profundo")),
                    archivo=datos.get("archivo") or None,
                    aplicar=bool(datos.get("aplicar")))})
            return self._enviar(200, {"id": cv.crear(
                pedido, tipo=datos.get("tipo") or None,
                profundo=bool(datos.get("profundo")),
                archivo=datos.get("archivo") or None,
                aplicar=bool(datos.get("aplicar"))), "estado": "corriendo"})
        if ruta in ("/api/panel", "/api/arbol"):
            pedido = (datos.get("texto") or datos.get("pedido") or "").strip()
            if not pedido:
                return self._enviar(400, {"error": "falta el texto"})
            try:
                if ruta == "/api/panel":
                    sw = _tgbot_mod("swarm")
                    r = sw.swarm(pedido, n_paneles=1, n_equipo=3, timeout=90)
                    salida = sw.render(r, "texto")
                    import acervo as _ac
                    _ac.agregar("panel", salida, "agenda")
                else:
                    ar = _tgbot_mod("arbol_pensamiento")
                    r = ar.pensar(pedido, n_ramas=int(datos.get("ramas") or 3),
                                  n_equipo=int(datos.get("equipo") or 3))
                    salida = ar.render(r)
                    import acervo as _ac
                    _ac.agregar("arbol", salida, "agenda")
                return self._enviar(200, {"texto": salida, "resultado": r})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "equipo fallo",
                                          "detalle": repr(exc)[:150]})
        if ruta == "/api/mirofish":
            try:
                mf = _tgbot_mod("mirofish")
                run = mf.crear(datos.get("tema") or datos.get("texto") or "",
                               material=datos.get("material") or "",
                               n=int(datos.get("n") or 6),
                               rondas=int(datos.get("rondas") or 3),
                               plataformas=datos.get("plataformas") or ["twitter", "reddit"],
                               modo=datos.get("modo") or "auto")
                return self._enviar(200, {"ok": True, "run": run,
                                          "url": _voz_url() + "/mirofish"})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "mirofish fallo",
                                          "detalle": repr(exc)[:150]})
        if ruta == "/api/espontaneo":
            try:
                import sys
                raiz = os.path.dirname(AQUI)
                if raiz not in sys.path:
                    sys.path.insert(0, raiz)
                from tgbot import espontaneo  # type: ignore
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "espontaneo no disponible",
                                          "detalle": repr(exc)[:120]})
            texto = datos.get("texto") or ""
            if datos.get("recoger") or not texto:
                listo = espontaneo.recoger(texto or None, espera=0)
                return self._enviar(200, {"listo": listo,
                                          "en_curso": espontaneo.en_curso(texto or None)})
            lanzado = espontaneo.lanzar(texto)
            return self._enviar(200, {"lanzado": lanzado, "estado": espontaneo.estado()})
        return self._enviar(404, {"error": "api desconocida", "ruta": ruta})

    def _guardar_evento(self, datos):
        ev = _normalizar_evento(datos.get("evento") or datos)
        if not ev:
            return self._enviar(400, {"error": "falta fecha"})
        with _LOCK:
            items = _leer(EVENTOS, [])
            idx = next((i for i, x in enumerate(items) if str(x.get("id")) == ev["id"]), None)
            if idx is None:
                items.append(ev)
            else:
                items[idx] = ev
            _guardar(EVENTOS, items)
        return self._enviar(200, {"ok": True, "evento": ev})

    def _guardar_franja(self, datos):
        fr = _normalizar_franja(datos.get("franja") or datos)
        with _LOCK:
            items = _leer(FRANJAS, [])
            idx = next((i for i, x in enumerate(items) if str(x.get("id")) == fr["id"]), None)
            if idx is None:
                items.append(fr)
            else:
                items[idx] = fr
            _guardar(FRANJAS, items)
        return self._enviar(200, {"ok": True, "franja": fr})

    def _aplicar_dias(self, datos):
        """Mueve tareas pendientes de un dia a otro (arrastrar en la UI)."""
        origen = _fecha(datos.get("desde"))
        destino = _fecha(datos.get("hasta") or datos.get("a"))
        if not origen or not destino:
            return self._enviar(400, {"error": "faltan fechas"})
        with _LOCK:
            items = _leer(EVENTOS, [])
            movidos = 0
            for ev in items:
                if ev.get("fecha") == origen.isoformat():
                    ev["fecha"] = destino.isoformat()
                    movidos += 1
            _guardar(EVENTOS, items)
        return self._enviar(200, {"ok": True, "movidos": movidos})

    def _lote(self, datos, franja):
        accion = datos.get("accion") or "crear"
        archivo = FRANJAS if franja else EVENTOS
        with _LOCK:
            items = _leer(archivo, [])
            if accion == "borrar":
                ids = {str(x) for x in (datos.get("ids") or [])}
                antes = len(items)
                items = [x for x in items if str(x.get("id")) not in ids]
                _guardar(archivo, items)
                return self._enviar(200, {"ok": True, "borrados": antes - len(items)})

            fechas = []
            for f in (datos.get("fechas") or []):
                d = _fecha(f)
                if d:
                    fechas.append(d)
            if not fechas:
                desde = _fecha(datos.get("desde"))
                hasta = _fecha(datos.get("hasta"))
                if not desde or not hasta:
                    return self._enviar(400, {"error": "faltan fechas"})
                dias = datos.get("dias")
                dias = {int(d) for d in dias} if dias else set(range(7))
                cada = max(1, int(datos.get("cada_n_dias") or 1))
                dia, i = desde, 0
                while dia <= hasta:
                    if dia.weekday() in dias and i % cada == 0:
                        fechas.append(dia)
                    dia += timedelta(days=1)
                    i += 1

            creados = 0
            for d in fechas:
                if franja:
                    fr = _normalizar_franja(dict(datos, dias=[d.weekday()],
                                                 vigencia_desde=d.isoformat(),
                                                 vigencia_hasta=d.isoformat()))
                    items.append(fr)
                else:
                    ev = _normalizar_evento(dict(datos, fecha=d.isoformat()))
                    if not ev:
                        continue
                    ev["id"] = _id() + "%02d" % creados
                    items.append(ev)
                creados += 1
            _guardar(archivo, items)
        return self._enviar(200, {"ok": True, "creados": creados})

    @staticmethod
    def _contexto_del_dia():
        hoy = date.today()
        ev, fr = _eventos_del_dia(_leer(EVENTOS, []), _leer(FRANJAS, []), hoy)
        lineas = ["Hoy es %s (%s)." % (hoy.isoformat(), DIAS[hoy.weekday()])]
        if ev:
            lineas.append("Tareas de hoy: " + "; ".join(
                "%s %s%s" % (e.get("hora") or "", e.get("titulo"),
                             " (hecha)" if e.get("hecho") else "") for e in ev))
        else:
            lineas.append("Hoy no hay tareas anotadas.")
        if fr:
            lineas.append("Bloques fijos: " + "; ".join(
                "%s-%s %s" % (f.get("desde"), f.get("hasta"), f.get("titulo"))
                for f in fr))
        return "\n".join(lineas)

    @staticmethod
    def _charla(texto):
        """Contesta con el cerebro; si no hay modelo, usa las reglas."""
        t = (texto or "").strip()
        if not t:
            return "Decime que necesitas de la agenda."
        bajo = t.lower()
        # --- equipos especializados (mismos que la voz y el bot) ---
        if any(k in bajo for k in ("mirofish", "enjambre", "simula que opinan",
                                   "simulacion de opinion")):
            try:
                mf = _tgbot_mod("mirofish")
                tema = re.sub(r"\b(mirofish|enjambre|simulacion de opinion|"
                              r"simula que opinan|sobre|acerca de|por favor)\b",
                              " ", t, flags=re.I)
                run = mf.crear(" ".join(tema.split()) or t, n=6, rondas=2)
                return ("Arme la simulacion «%s». Seguila en %s (id %s)."
                        % (t[:80], _voz_url() + "/mirofish", run))
            except Exception as exc:  # noqa: BLE001
                return "MiroFish no pudo arrancar: %r" % (exc,)
        if any(k in bajo for k in ("panel", "goldfish", "que opinen")):
            try:
                sw = _tgbot_mod("swarm")
                r = sw.swarm(t, n_paneles=1, n_equipo=3, timeout=90)
                salida = sw.render(r, "texto")
                import acervo as _ac
                _ac.agregar("panel", salida, "agenda")
                return salida[:1200]
            except Exception as exc:  # noqa: BLE001
                return "El panel no pudo reunirse: %r" % (exc,)
        if any(k in bajo for k in ("arbol", "árbol", "pensalo a fondo",
                                   "explora opciones", "explorá opciones")):
            try:
                ar = _tgbot_mod("arbol_pensamiento")
                r = ar.pensar(t)
                salida = ar.render(r)
                import acervo as _ac
                _ac.agregar("arbol", salida, "agenda")
                return salida[:1200]
            except Exception as exc:  # noqa: BLE001
                return "El arbol no pudo crecer: %r" % (exc,)
        if any(k in bajo for k in ("convoc", "resolveme", "resolvé", "calculá",
                                   "demostrá", "verificá", "aconsejame",
                                   "aconsejá", "me conviene", "que hago",
                                   "revisá el código", "optimizá", "programá",
                                   "hacé una app", "hace una app", "cuantica",
                                   "cuántica", "qubit", "este flujo",
                                   "automejora", "revisen el sistema",
                                   "constitucion", "constitución", "parlamento",
                                   "republica", "república", "monarquia",
                                   "monarquía", "proyecto de ley")):
            try:
                cv = _tgbot_mod("convocar")
                tipo = cv.clasificar(t)
                if tipo in ("matematica", "logica"):
                    r = cv.convocar(t, tipo=tipo)
                    pref = "[verificado] " if r.get("verificado") else ""
                    return (pref + (r.get("respuesta") or ""))[:1200]
                cid = cv.crear(t, tipo=tipo)
                return ("Convoque al equipo (%s). Lo esta pensando; consulta "
                        "GET /api/convocar?id=%s en un rato." % (tipo, cid))
            except Exception as exc:  # noqa: BLE001
                return "No pude convocar: %r" % (exc,)
        try:
            espontaneo = _tgbot_mod("espontaneo")
            espontaneo.lanzar(t)
        except Exception:  # noqa: BLE001
            pass
        try:
            import sys
            raiz = os.path.dirname(AQUI)
            if raiz not in sys.path:
                sys.path.insert(0, raiz)
            from tgbot import cerebro_llm  # type: ignore
            contexto = Handler._contexto_del_dia()
            salida = cerebro_llm.responder(
                t, historial=[{"role": "user", "content": "Contexto de la agenda:\n" + contexto},
                              {"role": "assistant", "content": "Entendido."}])
            if salida:
                return salida
        except Exception:  # noqa: BLE001
            pass
        bajo = t.lower()
        if "que tengo" in bajo or "que hay" in bajo:
            hoy = date.today()
            ev, fr = _eventos_del_dia(_leer(EVENTOS, []), _leer(FRANJAS, []), hoy)
            if not ev and not fr:
                return "Hoy no tenes nada anotado."
            partes = ["%s %s" % (e.get("hora") or "", e.get("titulo")) for e in ev]
            partes += ["%s-%s %s" % (f.get("desde"), f.get("hasta"), f.get("titulo"))
                       for f in fr]
            return "Hoy: " + "; ".join(p.strip() for p in partes)
        return "Entendido."

    def do_DELETE(self):
        ruta, q = self._query()
        ident = q.get("id") or ""
        if ruta in ("/api/eventos", "/api/franjas"):
            archivo = EVENTOS if ruta.endswith("eventos") else FRANJAS
            with _LOCK:
                items = _leer(archivo, [])
                antes = len(items)
                items = [x for x in items if str(x.get("id")) != str(ident)]
                _guardar(archivo, items)
            return self._enviar(200, {"ok": True, "borrados": antes - len(items)})
        self._enviar(404, {"error": "api desconocida", "ruta": ruta})


def main():
    for archivo in (EVENTOS, FRANJAS):
        if not os.path.exists(archivo):
            _guardar(archivo, [])
    servidor = ThreadingHTTPServer(("0.0.0.0", PUERTO), Handler)
    print("agenda en :%d (%s)" % (PUERTO, VERSION), flush=True)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
