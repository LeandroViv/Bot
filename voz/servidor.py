"""Servidor de voz de Vera (WORK-2, puerto 12001).

Reconstruido tras la perdida del sandbox. Mantiene los endpoints que usaban la
PWA, el celular (Termux/mpv) y el bot:

  /salud                     estado del stack
  /radio                     stream MP3 continuo (una sola URL para el player)
  /radio?poner=<clave|url>   cambia de emisora sin cortar
  /radio?estado=1            emisora actual
  /radio?silencio=1          vuelve al silencio
  /mudo.mp3                  30 s de silencio real (para parar el celu)
  /decir?texto=              sintetiza y deja el audio listo
  /audio                     ultimo audio (mp3) + {"hablando": bool}
  /texto?texto=              respuesta del cerebro
  /api/chat                  idem, JSON
  /musica                    cola para Termux/mpv (GET = pendiente, ?hecho=)
  /musica2                   cola de radios para MacroDroid
  /reporte /reportes         lo que reporta el celular
  /perillas /ajustes         GUI y estado de la voz
"""
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# realpath: si arranca por el symlink /workspace/voz, abspath dejaba RAIZ
# en /workspace y /mapa (que vive en agenda/) daba 404.
AQUI = os.path.dirname(os.path.realpath(__file__))
RAIZ = os.path.dirname(AQUI)
PUERTO = int(os.environ.get("PUERTO", "12001"))
VERSION = "2026-11-30-reconstruido"
MEMORIA = os.path.join(RAIZ, "tgbot", "memoria")
COLA_MUSICA = os.path.join(MEMORIA, "musica_cola.jsonl")
COLA_RADIOS = os.path.join(MEMORIA, "musica2_cola.jsonl")
REPORTES = os.path.join(MEMORIA, "reportes.jsonl")
PLAYLIST = os.path.join(MEMORIA, "playlist.json")
# Aviso para el CELU: "abri la APK y saluda" (asi no pide micro al navegador).
RING = os.path.join(MEMORIA, "ring.json")
# Listas importadas: cada una en su archivo, aparte de la cola de reproduccion.
PLAYLISTS_DIR = os.path.join(MEMORIA, "playlists")
AHORA = os.path.join(MEMORIA, "ahora.json")
ORDENES = os.path.join(MEMORIA, "ordenes.json")
FAVORITOS = os.path.join(MEMORIA, "favoritos.json")
POIS_CACHE = os.path.join(MEMORIA, "pois_cache.json")
AUDIO = os.path.join(AQUI, "_audio_actual.mp3")

_LOCK = threading.Lock()
_LATIDO_CELU = {"cuando": 0.0}
_AUDIO_ESTADO = {"hablando": False, "desde": 0.0, "hasta": 0.0, "texto": ""}

FRAME = bytes.fromhex("fffb9064") + b"\x00" * 413  # 128k/44.1k, 417 bytes, ~26 ms


def _mirofish_mod():
    """Importa el paquete mirofish (vive en tgbot/)."""
    tgbot = os.path.join(RAIZ, "tgbot")
    if tgbot not in sys.path:
        sys.path.insert(0, tgbot)
    import mirofish  # type: ignore
    return mirofish


def _conducta_mod():
    tgbot = os.path.join(RAIZ, "tgbot")
    if tgbot not in sys.path:
        sys.path.insert(0, tgbot)
    import conducta  # type: ignore
    return conducta


def _politica_mod():
    tgbot = os.path.join(RAIZ, "tgbot")
    if tgbot not in sys.path:
        sys.path.insert(0, tgbot)
    import politica  # type: ignore
    return politica


def _convocar_mod():
    tgbot = os.path.join(RAIZ, "tgbot")
    if tgbot not in sys.path:
        sys.path.insert(0, tgbot)
    import convocar  # type: ignore
    return convocar


_ULTIMA_CONVOCATORIA = {"id": None}


def _asegurar_dir():
    os.makedirs(MEMORIA, exist_ok=True)


def _leer_jsonl(path):
    filas = []
    try:
        with open(path, encoding="utf-8") as fh:
            for linea in fh:
                linea = linea.strip()
                if linea:
                    try:
                        filas.append(json.loads(linea))
                    except ValueError:
                        pass
    except OSError:
        pass
    return filas


def _guardar_jsonl(path, filas):
    _asegurar_dir()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for fila in filas:
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def _sin_acentos(texto):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", texto or "")
                   if unicodedata.category(c) != "Mn").lower()


# ---------------------------------------------------------------- radio
try:
    from voz import radio_live  # type: ignore
except ImportError:
    try:
        import radio_live  # type: ignore
    except ImportError:
        radio_live = None


def _radio_genero(texto):
    """Saca el genero del pedido ('poneme un blues' -> 'blues')."""
    if not radio_live:
        return None
    plano = _sin_acentos(texto).replace("radio", " ").split()
    for clave in radio_live.RADIOS:
        if clave in plano or any(p.startswith(clave) for p in plano):
            return clave
    return None


# ---------------------------------------------------------------- musica
def _musica_encolar(tipo, consulta, extra=None):
    _asegurar_dir()
    with _LOCK:
        filas = _leer_jsonl(COLA_MUSICA)
        pendiente = next((f for f in filas if not f.get("hecho") and f.get("consulta") == consulta), None)
        if pendiente:
            return pendiente
        # "poneme ESTO" = lo ultimo manda: si quedaba algo pendiente (porque el
        # celu no lo pudo marcar), se descarta. Si no, el celu vuelve al viejo.
        if tipo == "tema":
            for f in filas:
                if not f.get("hecho"):
                    f["hecho"] = True
        fila = {"tipo": tipo, "consulta": consulta, "hecho": False,
                "creado": datetime.now().isoformat(timespec="seconds")}
        if extra:
            fila.update(extra)
        filas.append(fila)
        _guardar_jsonl(COLA_MUSICA, filas)
    # La pantalla muestra el tema AL TOQUE (aunque el celu tarde en levantarlo).
    if tipo == "tema" and fila.get("video_id"):
        _ahora_guardar({"video_id": fila["video_id"],
                        "titulo": fila.get("titulo") or consulta,
                        "dur": fila.get("dur") or 0,
                        "estado": "descargando", "reproductor": "mpv"})
    return fila


def _celu_presente():
    """True si el bucle de Termux consulto la cola hace menos de 25 s."""
    return (time.time() - _LATIDO_CELU["cuando"]) < 25


def _musica_pendiente():
    with _LOCK:
        filas = _leer_jsonl(COLA_MUSICA)
    for fila in filas:
        if not fila.get("hecho"):
            return fila
    return None


def _musica_marcar(consulta):
    with _LOCK:
        filas = _leer_jsonl(COLA_MUSICA)
        marcados = 0
        for fila in filas:
            if fila.get("consulta") == consulta and not fila.get("hecho"):
                fila["hecho"] = True
                marcados += 1
        if not marcados:
            # El celu puede mandar el titulo con comillas/acentos distintos
            # (lo lee del JSON con sed). Si no matcheo, el que sono es el
            # primero pendiente: se marca ese y no se repite para siempre.
            for fila in filas:
                if not fila.get("hecho"):
                    fila["hecho"] = True
                    marcados = 1
                    break
        _guardar_jsonl(COLA_MUSICA, filas)
        return marcados


def _pedir_silencio():
    with _LOCK:
        filas = [f for f in _leer_jsonl(COLA_MUSICA) if f.get("hecho")]
        filas.append({"tipo": "parar", "consulta": "__parar__", "hecho": False,
                      "creado": datetime.now().isoformat(timespec="seconds")})
        _guardar_jsonl(COLA_MUSICA, filas)
    if radio_live:
        radio_live.silencio()
    return True


# ---------------------------------------------------------------- TTS
def _sintetizar(texto, voz="es-AR-TomasNeural"):
    """Devuelve (ruta_mp3, duracion_seg). Usa edge-tts si esta; si no, silencio."""
    texto = (texto or "").strip()[:1200]
    if not texto:
        return None, 0.0
    try:
        import asyncio
        import edge_tts

        async def _correr():
            com = edge_tts.Communicate(texto, voz)
            with open(AUDIO, "wb") as fh:
                async for trozo in com.stream():
                    if trozo.get("type") == "audio":
                        fh.write(trozo["data"])

        asyncio.run(_correr())
        if os.path.getsize(AUDIO) > 2000:
            return AUDIO, _duracion_mp3(AUDIO)
    except Exception:  # noqa: BLE001
        pass
    # Sin TTS: silencio del largo estimado (para no romper el flujo).
    seg = max(1.0, min(30.0, len(texto) / 14.0))
    with open(AUDIO, "wb") as fh:
        for _ in range(int(seg / 0.026)):
            fh.write(FRAME)
    return AUDIO, seg


def _duracion_mp3(ruta):
    try:
        tamaño = os.path.getsize(ruta)
        return round(tamaño / 16000.0, 2)  # 128 kbps
    except OSError:
        return 1.0


# ---------------------------------------------------------------- cerebro
def _contexto_agenda():
    """Fecha de hoy + lo anotado, para que el modelo no invente."""
    # La HORA tambien: si no, "que hora es" contestaba "no tengo acceso".
    lineas = ["Hoy es %s y son las %s." % (datetime.now().strftime("%Y-%m-%d (%A)"),
                                           datetime.now().strftime("%H:%M"))]
    try:
        url = "http://127.0.0.1:12000/api/dia"
        with urllib.request.urlopen(url, timeout=4) as resp:
            d = json.load(resp)
        ev = d.get("eventos") or []
        fr = d.get("franjas") or []
        if ev:
            lineas.append("Tareas de hoy: " + "; ".join(
                "%s %s%s" % (e.get("hora") or "", e.get("titulo"),
                             " (hecha)" if e.get("hecho") else "") for e in ev))
        if fr:
            lineas.append("Bloques fijos: " + "; ".join(
                "%s-%s %s" % (f.get("desde"), f.get("hasta"), f.get("titulo")) for f in fr))
        if not ev and not fr:
            lineas.append("No hay nada anotado para hoy.")
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(lineas)


_NO_SE = re.compile(r"no tengo (esa )?informaci|no puedo buscar|no cuento con|"
                    r"no dispongo|no s[eé] |no estoy seguro|no tengo acceso|"
                    r"no tengo datos", re.I)


def _buscar_web(consulta):
    """Busca en internet (ddgs). Devuelve texto o ''."""
    try:
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        import cerebro as _cb  # type: ignore
        return _cb.buscar_web(consulta) or ""
    except Exception:  # noqa: BLE001
        return ""


# Solo estas palabras disparan la busqueda SI O SI (el usuario la pide).
# Todo lo demas lo decide la IA (_necesita_web): antes cualquier pedido con
# "tarjeta", "precio" o una respuesta corta terminaba en una busqueda.
_CLAVES_WEB = ("busca", "buscame", "averigua", "internet", "googlea",
               "consultalo", "fijate en internet", "que dice la web",
               "en la web", "buscá en", "buscame en")

# Respuestas que delatan que la IA no sabe.
_DUDA = re.compile(r"puede variar|consult[aá] con|no estoy seguro|depende del|"
                   r"no tengo informaci|no s[eé]|averigu[aá]|verific[aá]|"
                   r"no tengo datos|no manejo", re.I)


def _necesita_web(texto, salida=""):
    """LA IA DECIDE si hace falta internet (no una lista de palabras)."""
    try:
        import sys as _sys
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in _sys.path:
            _sys.path.insert(0, tgbot)
        import cerebro_llm  # type: ignore
        pedido = (
            "Sos un clasificador. Responde SOLO 'si' o 'no', sin explicar.\n"
            "Pregunta: para contestar este pedido, ¿hace falta BUSCAR EN "
            "INTERNET ahora?\n"
            "Reglas:\n"
            "- 'si': depende de datos del mundo real que cambian (precios, "
            "horarios, trámites, requisitos, visados, noticias, disponibilidad, "
            "direcciones, teléfonos, cómo hacer un trámite) o el dato no se "
            "sabe.\n"
            "- 'no': charla, saludo, opinión, algo personal, cuentas o "
            "matemática, música, la hora o la fecha, o algo que ya se "
            "contestó bien.\n"
            "Ejemplos: 'hola' no. 'poneme un blues' no. 'que hora es' no. "
            "'quien sos' no. 'cuanto sale un vuelo a Madrid' si. "
            "'como pago con tarjeta en Europa' si.\n\n"
            "PEDIDO: " + (texto or "")[:300] + "\n"
        )
        if salida:
            pedido += "RESPUESTA QUE SE IBA A DAR: " + (salida or "")[:200] + "\n"
        r = (cerebro_llm.responder(pedido, orden="nvidia") or "").strip().lower()
        r = r.lstrip('."\' ')
        return r.startswith("si") or r.startswith("sí")
    except Exception:  # noqa: BLE001
        return False


def _piden_buscar(texto):
    plano = _sin_acentos(texto)
    return any(k in plano for k in _CLAVES_WEB)


def _respuesta_floja(salida):
    """True si lo que contesto la IA no alcanza y hay que ir a la web."""
    s = (salida or "").strip()
    if len(s) < 60:
        return True
    return bool(_DUDA.search(s))


def _cerebro(texto):
    """Intenta el agente real; si no esta, contesta la agenda local."""
    texto = (texto or "").strip()
    if not texto:
        return ""
    try:
        import sys
        if RAIZ not in sys.path:
            sys.path.insert(0, RAIZ)
        from tgbot import cerebro_llm  # type: ignore
        contexto = _contexto_agenda()
        historial = []
        if contexto:
            historial = [{"role": "user", "content": "Contexto (agenda y fecha):\n" + contexto},
                         {"role": "assistant", "content": "Entendido."}]
        salida = cerebro_llm.responder(texto, historial=historial)
        # SI NO SABE (o si piden buscar): se busca en internet y se contesta con eso
        quiere = _piden_buscar(texto)          # lo pidio el usuario: va
        if not quiere and (not salida or _NO_SE.search(salida or "")
                           or _respuesta_floja(salida)):
            quiere = _necesita_web(texto, salida)   # lo decide la IA
        if quiere:
            datos = _buscar_web(texto)
            if datos:
                _acervo_guardar(datos, "web", "definicion")
                _anotar_diario("voz", "web: " + texto[:120], "web")
                con_datos = cerebro_llm.responder(
                    "Tenes estos DATOS DE INTERNET. Contesta la pregunta usandolos "
                    "y aclarando que lo sacaste de la web. Si no alcanzan, decilo.\n\n"
                    "DATOS:\n" + datos[:1500] + "\n\nPREGUNTA: " + texto,
                    historial=None)
                if con_datos and not _NO_SE.search(con_datos):
                    return con_datos
                return "Segun internet: " + datos[:700]
        return salida or ""
    except Exception:  # noqa: BLE001
        pass
    try:
        datos = json.dumps({"texto": texto}).encode()
        req = urllib.request.Request("http://127.0.0.1:12000/api/chat", data=datos,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return (json.load(resp).get("texto") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _es_pedido_silencio(texto):
    plano = _sin_acentos(texto)
    return any(p in plano for p in ("silencio", "parala", "pará la", "cortala",
                                    "apaga la musica", "apagá la música"))


def _es_pedido_musica(texto):
    plano = _sin_acentos(texto)
    return any(p in plano for p in ("poneme", "poné", "poner ", "tocame", "tocá",
                                    "quiero escuchar", "radio", "musica", "música"))


# ---------------------------------------------------------------- HTTP
def _ring_poner(motivo=""):
    """Deja el aviso para el CELU: abrir la APK y saludar (micro nativo)."""
    try:
        os.makedirs(MEMORIA, exist_ok=True)
        with open(RING, "w", encoding="utf-8") as fh:
            json.dump({"cuando": time.time(), "motivo": (motivo or "")[:200]}, fh,
                      ensure_ascii=False)
    except OSError:
        pass


def _ring_sacar(vencido=90):
    """Devuelve el ring pendiente y lo borra (si es reciente)."""
    try:
        with open(RING, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    try:
        os.remove(RING)
    except OSError:
        pass
    if time.time() - float(d.get("cuando") or 0) > vencido:
        return None
    return d


class Handler(BaseHTTPRequestHandler):
    server_version = "VeraVoz/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def _enviar(self, codigo, cuerpo, tipo="application/json; charset=utf-8", extra=None):
        if isinstance(cuerpo, (dict, list)):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":"))
        data = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _estatico(self, nombre):
        ruta = os.path.join(AQUI, nombre)
        if not os.path.isfile(ruta):
            return False
        tipos = {".html": "text/html; charset=utf-8", ".js": "application/javascript",
                 ".css": "text/css", ".json": "application/json",
                 ".svg": "image/svg+xml", ".png": "image/png", ".ogg": "audio/ogg",
                 ".mp3": "audio/mpeg", ".sh": "text/plain; charset=utf-8"}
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
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        partes = urllib.parse.urlsplit(self.path)
        ruta = partes.path
        q = {k: v[-1] for k, v in urllib.parse.parse_qs(partes.query).items()}

        if ruta in ("/salud", "/health"):
            return self._enviar(200, {
                "ok": True, "version": VERSION,
                "radio": radio_live.estado() if radio_live else None,
                "musica_pendiente": _musica_pendiente(),
                "hablando": _AUDIO_ESTADO["hablando"],
                "celular": _celu_presente(),
            })
        if ruta == "/radio":
            if q.get("estado"):
                return self._enviar(200, radio_live.estado() if radio_live else {"url": None})
            if "silencio" in q:
                return self._enviar(200, {"ok": _pedir_silencio()})
            if q.get("poner"):
                clave = q["poner"]
                if radio_live and radio_live.poner(clave):
                    return self._enviar(200, {"ok": True, "estado": radio_live.estado()})
                return self._enviar(400, {"error": "emisora desconocida", "poner": clave})
            return self._stream_radio()
        if ruta == "/mudo.mp3":
            return self._mudo()
        if ruta == "/audio":
            if os.path.exists(AUDIO):
                with open(AUDIO, "rb") as fh:
                    data = fh.read()
                return self._enviar(200, data, "audio/mpeg", {"X-Hablando": str(_AUDIO_ESTADO["hablando"]).lower()})
            return self._enviar(204, b"", "audio/mpeg")
        if ruta == "/audio_estado":
            return self._enviar(200, _AUDIO_ESTADO)
        if ruta == "/decir":
            return self._decir(q.get("texto") or q.get("t") or "")
        if ruta == "/texto":
            return self._texto(q.get("texto") or q.get("t") or "")
        if ruta == "/ring":
            if q.get("ver"):      # consultar SIN consumir (lo usa la PWA al abrir)
                try:
                    with open(RING, encoding="utf-8") as fh:
                        d = json.load(fh)
                    if time.time() - float(d.get("cuando") or 0) > 90:
                        d = None
                except (OSError, ValueError):
                    d = None
                return self._enviar(200, {"ring": d})
            return self._enviar(200, {"ring": _ring_sacar()})
        if ruta == "/llamar":
            motivo = (q.get("motivo") or q.get("texto") or "").strip()
            return self._llamar(motivo)
        if ruta == "/musica":
            _LATIDO_CELU["cuando"] = time.time()   # el celu esta escuchando la cola
            if "hecho" in q:
                return self._enviar(200, {"marcados": _musica_marcar(q["hecho"])})
            return self._enviar(200, {"pendiente": _musica_pendiente()})
        if ruta == "/musica2":
            if "hecho" in q:
                return self._enviar(200, {"ok": True})
            return self._enviar(200, {"pendiente": None, "radios": _radios_para_celu()})
        if ruta == "/reporte":
            return self._reporte(q)
        if ruta == "/reportes":
            return self._enviar(200, {"reportes": _leer_jsonl(REPORTES)[-30:]})
        if ruta == "/perfiles":
            return self._perfiles()
        if ruta == "/perillas":
            if self._estatico("perillas.html"):
                return
        if ruta in ("/ajustes", "/api/ajustes"):
            return self._enviar(200, _ajustes())
        if ruta == "/mapa":
            if self._estatico_mapa():
                return
        if ruta == "/playlist/importar":
            if q.get("estado"):
                return self._enviar(200, dict(_IMPORT))
            url = (q.get("url") or "").strip()
            if not url:
                return self._enviar(400, {"error": "falta url"})
            _importar_async(url)
            return self._enviar(200, {"ok": True, "estado": "importando"})
        if ruta == "/playlists":
            return self._enviar(200, {"playlists": _pl_listar()})
        if ruta == "/playlist/lista":
            d = _pl_leer(q.get("id") or "")
            if not d:
                return self._enviar(404, {"error": "no existe esa lista"})
            return self._enviar(200, {"playlist": d})
        if ruta == "/playlist/siguiente":
            items = self._playlist_leer()
            actual = q.get("actual") or ""
            if not items:
                return self._enviar(200, {"siguiente": None})
            ids = [x.get("video_id") for x in items]
            try:
                i = ids.index(actual)
                nxt = items[(i + 1) % len(items)]
            except ValueError:
                nxt = items[0]
            return self._enviar(200, {"siguiente": nxt})
        if ruta == "/favoritos":
            return self._enviar(200, {"favoritos": _favoritos_leer()})
        if ruta == "/pois":
            return self._enviar(200, _pois(q))
        if ruta == "/linea":
            return self._enviar(200, _trayecto(q))
        if ruta in ("/geo", "/inversa", "/ruta", "/transporte", "/transporte_ruta"):
            return self._mapas(ruta, q)
        if ruta == "/ahora":
            return self._enviar(200, _ahora_leer())
        if ruta == "/playlist/importar":
            if q.get("estado"):
                return self._enviar(200, dict(_IMPORT))
            url = (q.get("url") or "").strip()
            if not url:
                return self._enviar(400, {"error": "falta url"})
            _importar_async(url)
            return self._enviar(200, {"ok": True, "estado": "importando"})
        if ruta == "/playlist/siguiente":
            items = self._playlist_leer()
            actual = q.get("actual") or ""
            if not items:
                return self._enviar(200, {"siguiente": None})
            ids = [x.get("video_id") for x in items]
            try:
                i = ids.index(actual)
                nxt = items[(i + 1) % len(items)]
            except ValueError:
                nxt = items[0]
            return self._enviar(200, {"siguiente": nxt})
        if ruta == "/favoritos":
            return self._enviar(200, {"favoritos": _favoritos(datos)})
        if ruta == "/orden":
            return self._enviar(200, {"ordenes": _ordenes_sacar()})
        if ruta in ("/api/playlist", "/yt"):
            return self._playlist_get(ruta, q)
        if ruta == "/mapa/voz":
            return self._mapa_voz(q)
        if ruta == "/auto":
            return self._auto(q)
        if ruta == "/oido":
            return self._oido(q)
        if ruta == "/acervo":
            return self._acervo(q)
        if ruta == "/politica.md":
            return self._enviar(200, _politica_mod().texto_md(),
                                "text/markdown; charset=utf-8")
        if ruta == "/relato.md":
            return self._enviar(200, _politica_mod().texto_relato(),
                                "text/markdown; charset=utf-8")
        if ruta == "/conducta":
            co = _conducta_mod()
            if q.get("md"):
                return self._enviar(200, {"md": co.texto_md()})
            return self._enviar(200, {"estado": co.estado(),
                                      "elementos": co.elementos(),
                                      "reglas": co.reglas()})
        if ruta == "/conducta":
            co = _conducta_mod()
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
        if ruta == "/politica":
            pol = _politica_mod()
            if q.get("relato"):
                return self._enviar(200, {"relato": pol.texto_relato()})
            if q.get("md"):
                return self._enviar(200, {"md": pol.texto_md()})
            if q.get("articulos"):
                return self._enviar(200, pol.constitucion())
            return self._enviar(200, pol.estado())
        if ruta == "/convocar":
            cv = _convocar_mod()
            if q.get("id"):
                return self._enviar(200, cv.estado(q["id"]))
            if q.get("ultimo"):
                return self._enviar(200, cv.recoger() or {})
            pedido = q.get("pedido") or q.get("texto") or ""
            if not pedido:
                return self._enviar(400, {"error": "falta el pedido"})
            if q.get("esperar") in ("1", "si", "true"):
                return self._enviar(200, {"resultado": cv.convocar(
                    pedido, tipo=q.get("tipo") or None,
                    profundo=q.get("profundo") in ("1", "si", "true"),
                    archivo=q.get("archivo") or None,
                    aplicar=q.get("aplicar") in ("1", "si", "true"))})
            cid = cv.crear(pedido, tipo=q.get("tipo") or None,
                           profundo=q.get("profundo") in ("1", "si", "true"),
                           archivo=q.get("archivo") or None,
                           aplicar=q.get("aplicar") in ("1", "si", "true"))
            return self._enviar(200, {"id": cid, "estado": "corriendo"})
        if ruta == "/convocar/lista":
            return self._enviar(200, _convocar_mod().lista())
        if ruta == "/arbol":
            return self._arbol(q)
        if ruta == "/mirofish/lista":
            return self._enviar(200, _mirofish_mod().lista(int(q.get("limite") or 30)))
        if ruta == "/mirofish/estado":
            return self._enviar(200, _mirofish_mod().estado(q.get("run") or ""))
        if ruta == "/mirofish/grafo":
            return self._enviar(200, _mirofish_mod().grafo(q.get("run") or "",
                                                           q.get("q")))
        if ruta == "/mirofish/feed":
            ronda = q.get("ronda")
            mf = _mirofish_mod()
            run = q.get("run") or ""
            eventos = mf.feed(run, q.get("plataforma") or None,
                              int(ronda) if ronda else None,
                              int(q.get("limite") or 60),
                              int(q.get("desde") or 0), q.get("orden") or None)
            return self._enviar(200, {"eventos": eventos, "total": mf.contar(run)})
        if ruta == "/mirofish/informe":
            return self._enviar(200, _mirofish_mod().informe(q.get("run") or ""))
        if ruta == "/mirofish/detalle":
            return self._enviar(200, _mirofish_mod().detalle(q.get("run") or ""))
        if ruta == "/mirofish/charla":
            return self._enviar(200, {
                "turnos": _mirofish_mod().charla_turnos(q.get("run") or "",
                                                         q.get("agente") or "")})
        if ruta == "/mirofish":
            if q.get("texto") or q.get("t"):
                return self._mirofish(q.get("texto") or q.get("t") or "")
            if self._estatico("mirofish.html"):
                return
        if ruta == "/panel":
            return self._panel(q.get("texto") or q.get("t") or "")
        if ruta == "/universidad":
            if q.get("estado"):
                return self._enviar(200, {"estudios": _ESTUDIOS})
            return self._universidad(q.get("texto") or q.get("t") or "")
        if ruta == "/reproductor":
            if self._estatico("reproductor.html"):
                return
        if ruta == "/musica.html":
            if self._estatico("musica.html"):
                return
        if ruta in ("/", "/index.html"):
            if self._estatico("index.html"):
                return
        if ruta == "/termux_musica2.sh":
            ruta_real = os.path.join(RAIZ, "termux_musica2.sh")
            if os.path.isfile(ruta_real):
                with open(ruta_real, "rb") as fh:
                    return self._enviar(200, fh.read(), "text/plain; charset=utf-8")
        if self._estatico(ruta.lstrip("/")):
            return
        self._enviar(404, {"error": "no existe", "ruta": ruta})

    def do_POST(self):
        partes = urllib.parse.urlsplit(self.path)
        ruta = partes.path
        largo = int(self.headers.get("Content-Length") or 0)
        datos = {}
        if largo:
            try:
                datos = json.loads(self.rfile.read(largo).decode("utf-8") or "{}")
            except ValueError:
                datos = {}
        if ruta == "/favoritos":
            return self._enviar(200, {"favoritos": _favoritos(datos)})
        if ruta == "/playlist/importar":
            url = (datos.get("url") or "").strip()
            if not url:
                return self._enviar(400, {"error": "falta url"})
            _importar_async(url)
            return self._enviar(200, {"ok": True, "estado": "importando"})
        if ruta == "/playlist/lista":
            return self._playlists_post(datos)
        if ruta == "/orden":
            return self._enviar(200, {"ok": _orden_poner(datos)})
        if ruta == "/ahora":
            _ahora_guardar(datos)
            return self._enviar(200, _ahora_leer())
        if ruta == "/api/playlist":
            return self._playlist_post(datos)
        if ruta == "/oido":
            return self._oido_post(datos)
        if ruta == "/politica.md":
            return self._enviar(200, _politica_mod().texto_md(),
                                "text/markdown; charset=utf-8")
        if ruta == "/relato.md":
            return self._enviar(200, _politica_mod().texto_relato(),
                                "text/markdown; charset=utf-8")
        if ruta == "/conducta":
            co = _conducta_mod()
            if q.get("md"):
                return self._enviar(200, {"md": co.texto_md()})
            return self._enviar(200, {"estado": co.estado(),
                                      "elementos": co.elementos(),
                                      "reglas": co.reglas()})
        if ruta == "/conducta":
            co = _conducta_mod()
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
        if ruta == "/politica":
            pol = _politica_mod()
            if q.get("relato"):
                return self._enviar(200, {"relato": pol.texto_relato()})
            if q.get("md"):
                return self._enviar(200, {"md": pol.texto_md()})
            if q.get("articulos"):
                return self._enviar(200, pol.constitucion())
            return self._enviar(200, pol.estado())
        if ruta == "/conducta":
            co = _conducta_mod()
            if q.get("md"):
                return self._enviar(200, {"md": co.texto_md()})
            return self._enviar(200, {"estado": co.estado(),
                                      "elementos": co.elementos(),
                                      "reglas": co.reglas()})
        if ruta == "/conducta":
            co = _conducta_mod()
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
        if ruta == "/politica":
            pol = _politica_mod()
            if datos.get("sistema"):
                return self._enviar(200, pol.cambiar_sistema(
                    datos["sistema"], datos.get("semilla"),
                    decreto=bool(datos.get("decreto"))))
            if datos.get("elecciones"):
                r = pol.elecciones(datos.get("tema"), datos.get("cargo") or "parlamento",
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
        if ruta == "/convocar":
            cv = _convocar_mod()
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
        if ruta == "/arbol":
            return self._arbol(datos)
        if ruta == "/mirofish":
            tema = (datos.get("tema") or datos.get("texto") or "").strip()
            if not tema:
                return self._enviar(400, {"error": "falta el tema"})
            plataformas = [p for p in (datos.get("plataformas") or ["twitter", "reddit"])
                           if p in ("twitter", "reddit")] or ["twitter"]
            try:
                run = _mirofish_mod().crear(
                    tema, material=(datos.get("material") or ""),
                    n=int(datos.get("n") or 6), rondas=int(datos.get("rondas") or 3),
                    plataformas=plataformas, usar_egm=bool(datos.get("egm")),
                    modo=(datos.get("modo") or "auto"),
                    turnos=int(datos.get("turnos") or 0) or None,
                    llm_por_turno=(int(datos.get("llm_por_turno") or 0) or None))
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": repr(exc)[:200]})
            return self._enviar(200, {"ok": True, "run": run, "estado": "corriendo"})
        if ruta == "/mirofish/charla":
            return self._enviar(200, _mirofish_mod().charlar(
                datos.get("run") or "", datos.get("agente") or "",
                datos.get("texto") or ""))
        if ruta == "/mirofish/inyectar":
            return self._enviar(200, _mirofish_mod().inyectar(
                datos.get("run") or "", datos.get("texto") or "",
                datos.get("ronda")))
        if ruta == "/llamar":
            return self._llamar((datos.get("motivo") or datos.get("texto") or "").strip())
        if ruta in ("/api/chat", "/texto"):
            return self._texto(datos.get("texto") or datos.get("t") or "")
        if ruta == "/musica":
            tipo = datos.get("tipo") or "tema"
            consulta = datos.get("consulta") or datos.get("texto") or ""
            if not consulta:
                return self._enviar(400, {"error": "falta consulta"})
            extra = {}
            for k in ("video_id", "titulo", "dur", "reproductor"):
                if datos.get(k):
                    extra[k] = datos[k]
            return self._enviar(200, {"ok": True,
                                      "item": _musica_encolar(tipo, consulta, extra)})
        self._enviar(404, {"error": "no existe", "ruta": ruta})

    # --- helpers de respuesta
    def _stream_radio(self):
        if not radio_live:
            return self._enviar(503, {"error": "radio_live no disponible"})
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            for trozo in radio_live.stream():
                self.wfile.write(b"%x\r\n" % len(trozo) + trozo + b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return
        try:
            self.wfile.write(b"0\r\n\r\n")
        except OSError:
            pass

    def _mudo(self):
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(FRAME) * 1150))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        for _ in range(1150):
            self.wfile.write(FRAME)

    def _decir(self, texto):
        texto = (texto or "").strip()
        if not texto:
            return self._enviar(400, {"error": "falta texto"})
        ruta, seg = _sintetizar(texto)
        ahora = time.time()
        _AUDIO_ESTADO.update({"hablando": True, "desde": ahora,
                              "hasta": ahora + seg + 0.4, "texto": texto})
        threading.Timer(seg + 0.5, lambda: _AUDIO_ESTADO.update({"hablando": False})).start()
        return self._enviar(200, {"ok": True, "seg": seg, "url": "/audio"})

    def _llamar(self, motivo=""):
        """Manda la llamada de Vera (ring + boton Atender)."""
        try:
            import sys as _sys
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in _sys.path:
                _sys.path.insert(0, tgbot)
            import llamar as _ll  # type: ignore
            ok = _ll.llamar(motivo=motivo or None)
            _ring_poner(motivo)   # el celu abre la APK y saluda
            _anotar_diario("voz", "llamada: " + (motivo or "sin motivo"), "llamada")
            return self._enviar(200, {"ok": bool(ok), "motivo": motivo})
        except SystemExit as exc:   # llamar.py hace SystemExit si no hay chat
            return self._enviar(409, {"error": str(exc) or "no tengo tu chat_id",
                                      "como": "mandale /start al bot una vez"})
        except Exception as exc:  # noqa: BLE001
            det = repr(exc)
            if "404" in det:
                # Telegram no deja escribirle a alguien que nunca inicio el bot.
                return self._enviar(409, {
                    "error": "Telegram 404: mandale /start a @lv_vibebot una vez",
                    "detalle": det[:160]})
            return self._enviar(500, {"error": "no pude llamar",
                                      "detalle": det[:200]})

    def _texto(self, texto):
        texto = (texto or "").strip()
        if not texto:
            return self._enviar(400, {"error": "falta texto"})
        # "estoy en Edimburgo" -> se guarda para que Vera pueda llamarte con
        # algo de ese lugar (llamada espontanea).
        lugar = _lugar_dicho(texto)
        if lugar:
            try:
                import sys as _sys
                tgbot = os.path.join(RAIZ, "tgbot")
                if tgbot not in _sys.path:
                    _sys.path.insert(0, tgbot)
                import llamada_espontanea as _le  # type: ignore
                _le.guardar_lugar(lugar)
                saludo = ("Listo, anoté que estás en %s. Si encuentro algo "
                          "interesante de ahí, te llamo." % lugar)
                _anotar_diario("voz", "lugar: " + lugar, "lugar")
                seg = 0.0
                try:
                    _, seg = _sintetizar(saludo)
                except Exception:  # noqa: BLE001
                    pass
                return self._enviar(200, {"texto": saludo, "audio": "/audio",
                                          "seg": seg, "lugar": lugar})
            except Exception:  # noqa: BLE001
                pass
        # "llamame a las 9" / "en 20 minutos" -> queda PROGRAMADA
        prog = _pide_llamada_programada(texto)
        if prog:
            cuando, motivo_prog = prog
            import sys as _sys3
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in _sys3.path:
                _sys3.path.insert(0, tgbot)
            try:
                import programadas as _pr  # type: ignore
                _pr.agregar(cuando, motivo_prog)
                hora = datetime.fromtimestamp(cuando).strftime("%H:%M")
                resp = ("Listo, te llamo a las %s." % hora
                        if cuando - time.time() > 3600
                        else "Listo, te llamo en %d minutos." %
                             max(1, int((cuando - time.time()) // 60)))
            except Exception:  # noqa: BLE001
                resp = "No pude programar la llamada."
            _anotar_diario("voz", "llamada programada: %s" % resp, "llamada")
            seg = 0.0
            try:
                _, seg = _sintetizar(resp)
            except Exception:  # noqa: BLE001
                pass
            return self._enviar(200, {"texto": resp, "audio": "/audio",
                                      "seg": seg, "cuando": cuando})
        # "llamame" / "llamame que tengo algo" -> te llama por Telegram
        motivo = _pide_llamada(texto)
        if motivo is not None:
            import sys as _sys2
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in _sys2.path:
                _sys2.path.insert(0, tgbot)
            try:
                import llamar as _ll  # type: ignore
                ok = _ll.llamar(motivo=motivo or None)
                resp = ("Te estoy llamando." if ok
                        else "No pude llamarte: mandale /start a @lv_vibebot una vez.")
            except SystemExit:
                resp = "No tengo tu chat: mandale /start a @lv_vibebot una vez."
            except urllib.error.HTTPError as exc:
                resp = ("Mandale /start a @lv_vibebot una vez y te llamo."
                        if exc.code == 404 else "No pude llamarte ahora.")
            except Exception:  # noqa: BLE001
                resp = "No pude llamarte ahora."
            _anotar_diario("voz", "llamada pedida: " + (motivo or "sin motivo"), "llamada")
            seg = 0.0
            try:
                _, seg = _sintetizar(resp)
            except Exception:  # noqa: BLE001
                pass
            return self._enviar(200, {"texto": resp, "audio": "/audio", "seg": seg})
        tema = None   # solo se llena si el pedido es de musica
        # INTENCIONES ESPECIALES: universidad de goldfish, paneles, congreso.
        especial = _comando_especial(texto)
        if especial:
            _anotar_diario("voz", texto, "pedido")
            _anotar_diario("voz", especial[:1200], "respuesta")
            seg = 0.0
            try:
                _, seg = _sintetizar(especial)
            except Exception:  # noqa: BLE001
                pass
            return self._enviar(200, {"texto": especial, "audio": "/audio", "seg": seg})

        # MAPA: si pide el mapa o una ruta, se contesta con datos REALES
        # (OSRM/Nominatim) y se devuelve el link para abrirlo.
        mapa_resp = _mapa_si_corresponde(texto)
        if mapa_resp:
            _anotar_diario("voz", texto, "mapa")
            _anotar_diario("voz", mapa_resp.get("texto") or "", "mapa")
            seg = 0.0
            try:
                _, seg = _sintetizar(mapa_resp.get("texto") or "")
            except Exception:  # noqa: BLE001
                pass
            return self._enviar(200, {"texto": mapa_resp.get("texto"),
                                      "audio": "/audio", "seg": seg,
                                      "mapa": mapa_resp.get("mapa") or "/mapa"})
        if _es_pedido_silencio(texto):
            _pedir_silencio()
            respuesta = "Listo, silencio."
        elif _es_pedido_musica(texto):
            genero = _radio_genero(texto)
            if genero and radio_live and radio_live.poner(genero):
                respuesta = "Dale, te pongo %s." % genero
            else:
                consulta = re.sub(r"^(poneme|pone|pon|tocame|toca|quiero escuchar)\s+", "",
                                  texto, flags=re.I).strip()
                # "simpmusic" es una BANDERA (reproducir ya, sin cola), no parte
                # del nombre del tema: si queda, la busqueda se va a cualquier lado.
                simple = bool(re.search(r"\bsimpmusic\b", consulta, re.I))
                consulta = re.sub(r"\bsimpmusic\b", " ", consulta, flags=re.I)
                consulta = re.sub(r"\s+", " ", consulta).strip(" ,.")
                # CATALOGO: YouTube Music (el celu reproduce con SU IP).
                tema = None
                try:
                    import sys
                    tgbot = os.path.join(RAIZ, "tgbot")
                    if tgbot not in sys.path:
                        sys.path.insert(0, tgbot)
                    import ytmusic  # type: ignore
                    tema = ytmusic.mejor(consulta)
                except Exception:  # noqa: BLE001
                    tema = None
                extra = {}
                if simple:
                    # "simpmusic" = abrir en la app SimpMusic del celu.
                    extra["reproductor"] = "simpmusic"
                if tema:
                    extra.update({"video_id": tema.get("id"), "titulo": tema.get("titulo"),
                                  "url": tema.get("url")})
                    for k in ("preview", "cover", "fuente"):
                        if tema.get(k):
                            extra[k] = tema[k]
                _musica_encolar("tema", consulta, extra)
                titulo_tema = (tema or {}).get("titulo") or consulta
                if tema and not _celu_presente():
                    # SIN TERMUX: suena aca mismo, en la app
                    respuesta = "Te lo pongo aca: %s." % titulo_tema
                elif tema and simple:
                    respuesta = ("Modo simple: %s. El celu lo abre al toque."
                                 % titulo_tema)
                elif tema:
                    respuesta = ("Te lo dejo en la cola: %s. Suena en el celu "
                                 "si Termux esta abierto." % titulo_tema)
                else:
                    respuesta = ("Te lo dejo en la cola: si Termux esta abierto, "
                                 "suena en el celu.")
        else:
            respuesta = _cerebro(texto) or "No te entendi, repetilo."
        # GOLDFISH ESPONTANEOS: si el pedido amerita pensar, se convoca un
        # panel con arbol+web en segundo plano. Si ya hay un resultado listo
        # (del turno anterior), se agrega a la respuesta.
        try:
            import sys
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in sys.path:
                sys.path.insert(0, tgbot)
            import espontaneo  # type: ignore
            listo = espontaneo.recoger(texto, espera=0)
            if listo and listo.get("res"):
                extra = espontaneo.render(listo)
                if extra:
                    respuesta = respuesta + "\n\n" + extra[:900]
            espontaneo.lanzar(texto)
        except Exception:  # noqa: BLE001
            pass
        try:
            cv = _convocar_mod()
            listo = cv.recoger()
            if listo and listo.get("id") != _ULTIMA_CONVOCATORIA["id"]:
                _ULTIMA_CONVOCATORIA["id"] = listo.get("id")
                extra = cv.render(listo.get("resultado") or {})
                if extra:
                    respuesta = respuesta + "\n\n" + extra[:900]
        except Exception:  # noqa: BLE001
            pass
        _anotar_diario("voz", texto, "pedido")
        _anotar_diario("voz", respuesta, "respuesta")
        seg = 0.0
        try:
            _, seg = _sintetizar(respuesta)
            ahora = time.time()
            _AUDIO_ESTADO.update({"hablando": True, "desde": ahora,
                                  "hasta": ahora + seg + 0.4, "texto": respuesta})
            threading.Timer(seg + 0.5, lambda: _AUDIO_ESTADO.update({"hablando": False})).start()
        except Exception:  # noqa: BLE001
            pass
        _acervo_guardar(respuesta, "voz")
        salida = {"texto": respuesta, "audio": "/audio", "seg": seg,
                  "celular": _celu_presente()}
        if tema:
            salida["tema"] = {"video_id": tema.get("id"),
                              "titulo": tema.get("titulo") or "",
                              "preview": tema.get("preview") or "",
                              "cover": tema.get("cover") or "",
                              "fuente": tema.get("fuente") or "youtube"}
        return self._enviar(200, salida)

    def _playlist_leer(self):
        try:
            with open(PLAYLIST, encoding="utf-8") as fh:
                d = json.load(fh)
            return d if isinstance(d, list) else []
        except (OSError, ValueError):
            return []

    def _playlist_guardar(self, items):
        os.makedirs(MEMORIA, exist_ok=True)
        with open(PLAYLIST, "w", encoding="utf-8") as fh:
            # 500 y no 100: con 100, agregar una lista grande borraba
            # calladito los primeros temas de la cola.
            json.dump(items[-500:], fh, ensure_ascii=False, indent=1)

    def _playlist_get(self, ruta, q):
        if ruta == "/yt":
            try:
                import sys
                tgbot = os.path.join(RAIZ, "tgbot")
                if tgbot not in sys.path:
                    sys.path.insert(0, tgbot)
                import ytmusic  # type: ignore
                resultados = ytmusic.buscar(q.get("q") or "", 6)
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "busqueda fallo", "detalle": repr(exc)[:120]})
            return self._enviar(200, {"resultados": [
                {"video_id": r["id"], "titulo": r["titulo"], "dur": r.get("dur")}
                for r in resultados if r.get("id") and not r["id"].startswith("UC")]})
        return self._enviar(200, {"items": self._playlist_leer()})

    def _playlist_post(self, datos):
        accion = (datos.get("accion") or "agregar").lower()
        items = self._playlist_leer()
        if accion == "limpiar":
            self._playlist_guardar([])
            return self._enviar(200, {"items": []})
        vid = (datos.get("video_id") or "").strip()
        if not vid:
            return self._enviar(400, {"error": "falta video_id"})
        if accion == "quitar":
            items = [x for x in items if x.get("video_id") != vid]
        elif accion == "mover":
            try:
                desde = int(datos.get("desde"))
                hacia = int(datos.get("hacia"))
            except (TypeError, ValueError):
                return self._enviar(400, {"error": "faltan indices"})
            if 0 <= desde < len(items):
                item = items.pop(desde)
                items.insert(max(0, min(hacia, len(items))), item)
        else:
            if not any(x.get("video_id") == vid for x in items):
                items.append({"video_id": vid,
                              "titulo": datos.get("titulo") or "",
                              "dur": datos.get("dur")})
                _anotar_diario("voz", "playlist + " + (datos.get("titulo") or vid), "musica")
        self._playlist_guardar(items)
        return self._enviar(200, {"items": items})

    def _playlists_post(self, datos):
        """Manda una lista importada a la cola (o la borra)."""
        accion = (datos.get("accion") or "agregar").lower()
        pid = datos.get("id") or ""
        if accion == "borrar":
            return self._enviar(200, {"ok": _pl_borrar(pid),
                                      "playlists": _pl_listar()})
        lista = _pl_leer(pid)
        if not lista:
            return self._enviar(404, {"error": "no existe esa lista"})
        items = self._playlist_leer()
        if accion == "reemplazar":
            items = [dict(x) for x in (lista.get("items") or [])]
        else:
            vistos = {x.get("video_id") for x in items}
            for it in lista.get("items") or []:
                if it.get("video_id") not in vistos:
                    items.append(dict(it))
                    vistos.add(it.get("video_id"))
        self._playlist_guardar(items)
        _anotar_diario("voz", "lista %s -> cola (%s)"
                       % (lista.get("nombre") or pid, accion), "musica")
        return self._enviar(200, {"ok": True, "items": items, "n": len(items)})

    def _mapa_voz(self, q):
        """Interpreta un pedido de mapa en castellano y devuelve la ACCION.

        {"accion": "ruta"|"buscar"|"transporte", "destino": "...", "origen": "...",
         "medio": "walking|driving|cycling", "texto": "<respuesta corta>"}
        """
        texto = (q.get("texto") or q.get("pedido") or "").strip()
        if not texto:
            return self._enviar(400, {"error": "falta texto"})
        accion = _interpretar_mapa(texto)
        if accion.get("accion") == "ruta" and accion.get("destino"):
            try:
                import sys
                tgbot = os.path.join(RAIZ, "tgbot")
                if tgbot not in sys.path:
                    sys.path.insert(0, tgbot)
                import mapas  # type: ignore
                o = mapas.geocodificar(accion["origen"]) if accion.get("origen") else None
                d = mapas.geocodificar(accion["destino"])
                if d:
                    r = mapas.ruta_pasos(o, d, accion.get("medio") or "walking")
                    if r:
                        accion["ruta"] = r
                        accion["texto"] = "Son %s km, unos %d minutos." % (r["km"], r["min"])
            except Exception:  # noqa: BLE001
                pass
        _anotar_diario("voz", "mapa: " + texto, "mapa")
        return self._enviar(200, accion)

    def _auto(self, q):
        """Vibe coding: la propia app se edita (con respaldo y verificacion)."""
        try:
            import sys
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in sys.path:
                sys.path.insert(0, tgbot)
            import vibecoding  # type: ignore
        except Exception as exc:  # noqa: BLE001
            return self._enviar(500, {"error": "vibecoding no disponible",
                                      "detalle": repr(exc)[:120]})
        pedido = q.get("texto") or q.get("pedido") or ""
        archivo = q.get("archivo") or None
        if not pedido:
            return self._enviar(400, {"error": "falta el pedido"})
        if q.get("aplicar") in ("1", "true", "si"):
            return self._enviar(200, vibecoding.auto(pedido, archivo))
        return self._enviar(200, vibecoding.proponer(pedido, archivo))

    def _oido(self, q):
        try:
            import sys
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in sys.path:
                sys.path.insert(0, tgbot)
            import oido  # type: ignore
        except Exception as exc:  # noqa: BLE001
            return self._enviar(500, {"error": "oido no disponible", "detalle": repr(exc)[:120]})
        crudo = q.get("texto") or ""
        corregido, cambios = oido.corregir(crudo)
        if not cambios and q.get("ia"):
            sugerido = oido.sugerir(crudo)
            if sugerido and sugerido.strip() != crudo.strip():
                oido.aprender(crudo, sugerido.strip())
                corregido, cambios = sugerido.strip(), ["ia"]
        return self._enviar(200, {"crudo": crudo, "corregido": corregido,
                                  "cambios": cambios, "estado": oido.estado()})

    def _oido_post(self, datos):
        try:
            import sys
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in sys.path:
                sys.path.insert(0, tgbot)
            import oido  # type: ignore
        except Exception as exc:  # noqa: BLE001
            return self._enviar(500, {"error": "oido no disponible", "detalle": repr(exc)[:120]})
        fila = oido.aprender(datos.get("crudo") or "", datos.get("corregido") or "")
        if fila:
            _anotar_diario("voz", "oido aprende: %r -> %r" % (fila.get("crudo"), fila.get("corregido")), "oido")
        return self._enviar(200, {"ok": bool(fila), "estado": oido.estado()})

    def _acervo(self, q):
        try:
            import sys
            agenda = os.path.join(RAIZ, "agenda")
            if agenda not in sys.path:
                sys.path.insert(0, agenda)
            import acervo  # type: ignore
        except Exception as exc:  # noqa: BLE001
            return self._enviar(500, {"error": "acervo no disponible", "detalle": repr(exc)[:120]})
        if q.get("complejizar"):
            creadas = acervo.complejizar(int(q.get("complejizar") or 1))
            return self._enviar(200, {"creadas": creadas, "estado": acervo.estado()})
        if q.get("texto"):
            pieza = acervo.agregar(q.get("tipo") or "leccion", q["texto"],
                                   q.get("fuente") or "voz", int(q.get("nivel") or 1))
            return self._enviar(200, {"ok": bool(pieza), "pieza": pieza})
        return self._enviar(200, {"estado": acervo.estado(), "bloque": acervo.bloque()})

    def _mirofish(self, texto):
        """Lanza una simulacion de enjambre (MiroFish) y devuelve el id."""
        texto = (texto or "").strip()
        if not texto:
            return self._enviar(400, {"error": "falta texto"})
        try:
            mf = _mirofish_mod()
            run = mf.crear(texto, n=6, rondas=3)
        except Exception as exc:  # noqa: BLE001
            return self._enviar(500, {"error": "mirofish fallo",
                                      "detalle": repr(exc)[:200]})
        _anotar_diario("voz", "mirofish: " + texto, "panel")
        return self._enviar(200, {
            "ok": True, "run": run, "estado": "corriendo",
            "url": "/mirofish",
            "texto": ("Listo: arme la simulacion «%s» en segundo plano (grafo, "
                      "personas y red social). Seguila en /mirofish" % texto[:80])})

    def _arbol(self, q):
        """Arbol de pensamientos: sincronico con esperar=1, si no en segundo plano."""
        texto = (q.get("texto") or q.get("pedido") or "").strip()
        if not texto:
            return self._enviar(400, {"error": "falta el texto"})
        if q.get("esperar") in ("1", "si", "true", True):
            try:
                import sys as _sys
                tgbot = os.path.join(RAIZ, "tgbot")
                if tgbot not in _sys.path:
                    _sys.path.insert(0, tgbot)
                import arbol_pensamiento  # type: ignore
                r = arbol_pensamiento.pensar(texto, n_ramas=int(q.get("ramas") or 3),
                                            n_equipo=int(q.get("equipo") or 3))
                salida = arbol_pensamiento.render(r)
                _acervo_guardar(salida, "arbol")
                return self._enviar(200, {"texto": salida, "resultado": r})
            except Exception as exc:  # noqa: BLE001
                return self._enviar(500, {"error": "arbol fallo",
                                          "detalle": repr(exc)[:200]})
        try:
            import sys as _sys
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in _sys.path:
                _sys.path.insert(0, tgbot)
            import espontaneo  # type: ignore
            lanzado = espontaneo.lanzar(texto)
            return self._enviar(200, {"ok": True, "lanzado": lanzado,
                                      "estado": "en curso",
                                      "texto": "Lo estoy pensando con el arbol."})
        except Exception as exc:  # noqa: BLE001
            return self._enviar(500, {"error": "arbol fallo",
                                      "detalle": repr(exc)[:200]})

    def _panel(self, texto):
        """Paneles de goldfish (con acceso a web) sobre lo que se pida."""
        texto = (texto or "").strip()
        if not texto:
            return self._enviar(400, {"error": "falta texto"})
        try:
            import sys
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in sys.path:
                sys.path.insert(0, tgbot)
            import swarm  # type: ignore
            r = swarm.swarm(texto, n_paneles=2, n_equipo=3, timeout=90)
            salida = swarm.render(r, "texto")
        except Exception as exc:  # noqa: BLE001
            return self._enviar(500, {"error": "panel fallo", "detalle": repr(exc)[:200]})
        _anotar_diario("voz", "panel: " + texto, "panel")
        _anotar_diario("voz", salida[:1200], "panel")
        return self._enviar(200, {"texto": salida, "web": bool(r.get("web"))})

    def _universidad(self, texto):
        """La universidad estudia A FONDO en segundo plano (no resume al toque)."""
        texto = (texto or "").strip()
        estado = _estudiar_async(texto)
        tema = estado.get("tema") or texto
        _anotar_diario("voz", "universidad: " + (tema or "curriculum"), "estudio")
        return self._enviar(200, {
            "ok": True, "estado": estado.get("estado"), "tema": tema,
            "texto": ("Los mande a estudiar «%s» a fondo, con varias busquedas. "
                      "No te resumo ahora: cuando terminen queda en el acervo."
                      % (tema or "el curriculum"))})

    def _estatico_mapa(self):
        ruta = os.path.join(RAIZ, "agenda", "mapa.html")
        if not os.path.isfile(ruta):
            return False
        with open(ruta, "rb") as fh:
            data = fh.read()
        self._enviar(200, data, "text/html; charset=utf-8")
        return True

    def _mapas(self, ruta, q):
        try:
            import sys
            if os.path.join(RAIZ, "tgbot") not in sys.path:
                sys.path.insert(0, os.path.join(RAIZ, "tgbot"))
            import mapas  # type: ignore
        except Exception:  # noqa: BLE001
            return self._enviar(503, {"error": "mapas no disponible"})

        if ruta == "/geo":
            texto = q.get("texto") or q.get("q") or ""
            if q.get("lista"):
                try:
                    _la = float(q.get("lat"))
                    _lo = float(q.get("lon"))
                except (TypeError, ValueError):
                    _la = _lo = None
                return self._enviar(200, {"lugares": _sugerencias(
                    texto, lat=_la, lon=_lo, ciudad=(q.get("ciudad") or "ba").lower())})
            try:
                bl = float(q.get("lat")); bo = float(q.get("lon"))
            except (TypeError, ValueError):
                bl = bo = None
            lugar = None
            ctx = _contexto_ciudad(bl, bo) if bl is not None else ""
            if bl is not None:
                # 1) con la ciudad del mapa, sesgado al centro
                if ctx:
                    cerca = _geo_bias(texto + ", " + ctx, bl, bo, 1)
                    if cerca:
                        lugar = cerca[0]
                if not lugar:
                    cerca = _geo_bias(texto, bl, bo, 1)
                    if cerca:
                        lugar = cerca[0]
            lugar = lugar or mapas.geocodificar(texto)
            if not lugar:
                for ctx in (", Buenos Aires, Argentina", ", Madrid, España",
                            ", Ciudad de Buenos Aires"):
                    lugar = mapas.geocodificar(texto + ctx)
                    if lugar:
                        break
            return self._enviar(200, lugar or {"error": "no encontre el lugar"})
        if ruta == "/inversa":
            try:
                lat, lon = float(q.get("lat")), float(q.get("lon"))
            except (TypeError, ValueError):
                return self._enviar(400, {"error": "faltan lat/lon"})
            return self._enviar(200, mapas.inversa(lat, lon))
        if ruta == "/ruta":
            origen = _punto(mapas, q, "d")
            destino = _punto(mapas, q, "h")
            if not origen or not destino:
                falta = []
                if not origen:
                    falta.append("origen")
                if not destino:
                    falta.append("destino")
                return self._enviar(400, {"error": "no pude ubicar: " + " y ".join(falta)})
            r = mapas.ruta_pasos(origen, destino, q.get("medio") or "driving")
            if not r:
                return self._enviar(502, {"error": "OSRM no devolvio ruta"})
            r["puntos"] = {"d": {"lat": origen["lat"], "lon": origen["lon"]},
                           "h": {"lat": destino["lat"], "lon": destino["lon"]}}
            return self._enviar(200, r)
        if ruta == "/transporte_ruta":
            try:
                dlat = float(q.get("dlat")); dlon = float(q.get("dlon"))
                hlat = float(q.get("hlat")); hlon = float(q.get("hlon"))
            except (TypeError, ValueError):
                return self._enviar(400, {"error": "faltan coordenadas"})
            return self._enviar(200, _transporte_ruta(dlat, dlon, hlat, hlon,
                                                      (q.get("ciudad") or "ba").lower()))
        if ruta == "/transporte":
            try:
                lat, lon = float(q.get("lat")), float(q.get("lon"))
            except (TypeError, ValueError):
                return self._enviar(400, {"error": "faltan lat/lon"})
            ciudad = (q.get("ciudad") or "ba").lower()
            return self._enviar(200, _transporte(lat, lon, ciudad, q.get("linea")))
        self._enviar(404, {"error": "no existe", "ruta": ruta})

    def _reporte(self, q):
        _asegurar_dir()
        fila = {"que": q.get("que") or "", "ok": q.get("ok") or "",
                "detalle": q.get("detalle") or "",
                "cuando": datetime.now().isoformat(timespec="seconds")}
        with _LOCK:
            filas = _leer_jsonl(REPORTES)
            filas.append(fila)
            _guardar_jsonl(REPORTES, filas[-200:])
        return self._enviar(200, {"ok": True})

    def _perfiles(self):
        try:
            with open(os.path.join(AQUI, "perfiles_voz.json"), encoding="utf-8") as fh:
                return self._enviar(200, json.load(fh))
        except (OSError, ValueError):
            return self._enviar(200, {})


def _limpiar_latex(t):
    """La universidad devuelve $\\text{CO}_2$: para hablar, se limpia."""
    for feo in ("\\text{", "\\mathrm{", "\\(", "\\)", "$", "\\"):
        t = t.replace(feo, "")
    t = t.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", t).strip()


def _comando_especial(texto):
    """Manda el pedido a universidad / paneles / congreso si corresponde."""
    bajo = _sin_acentos(texto)
    tgbot = os.path.join(RAIZ, "tgbot")
    if tgbot not in sys.path:
        sys.path.insert(0, tgbot)

    # --- UNIVERSIDAD DE LOS GOLDFISH ---
    if any(k in bajo for k in ("universidad", "que estudien", "a estudiar",
                               "mandalos a estudiar", "mandalos a la universidad",
                               "goldfish a la universidad")):
        tema = texto
        ruidos = ("que se pongan a estudiar", "se pongan a estudiar",
                  "pongan a estudiar", "que estudien", "a estudiar", "estudiar",
                  "en internet", "por internet", "en la web", "busquen",
                  "investiguen", "mandá", "manda", "mandalos", "mandalos",
                  "a los goldfish", "los goldfish", "goldfish",
                  "a la universidad", "universidad", "por favor", "che")
        for ruido in ruidos:
            tema = re.sub(ruido, " ", tema, flags=re.I)
        tema = re.sub(r"\s+", " ", tema).strip(" ,.")
        # ESTUDIO A FONDO EN SEGUNDO PLANO: no se resume en el momento.
        estado = _estudiar_async(tema)
        return ("Listo: mande a la universidad a estudiar «%s» a fondo, con "
                "varias busquedas. Cuando terminen queda guardado en el acervo."
                % (estado.get("tema") or tema or "el tema"))

    # --- MIROFISH (simulacion de enjambre) ---
    if any(k in bajo for k in ("mirofish", "enjambre", "simulacion de opinion",
                               "simula la reaccion", "simula que opinan")):
        tema = re.sub(r"\b(mirofish|enjambre|simulacion de opinion|simula la reaccion|"
                      r"simula que opinan|sobre|acerca de|por favor|che|haceme|"
                      r"hacé|un|una)\b", " ", texto, flags=re.I)
        tema = " ".join(tema.split()).strip(" ,.")
        try:
            run = _mirofish_mod().crear(tema or texto, n=6, rondas=3)
            _acervo_guardar("mirofish: " + (tema or texto), "mirofish", "definicion")
            return ("Listo: mande a simular «%s» (grafo, personas y red social). "
                    "Tarda un par de minutos; el informe queda en /mirofish"
                    % (tema or texto)[:90])
        except Exception as exc:  # noqa: BLE001
            return "MiroFish no pudo simular: %r" % (exc,)

    # --- PANELES DE GOLDFISH ---
    if any(k in bajo for k in ("goldfish", "panel de", "que opinen", "convocá un panel",
                               "convoca un panel", "armá un panel")):
        try:
            import swarm  # type: ignore
            r = swarm.swarm(texto, n_paneles=1, n_equipo=3, timeout=90)
            salida = swarm.render(r, "texto")
            _acervo_guardar(salida, "panel")
            return salida[:1200]
        except Exception as exc:  # noqa: BLE001
            return "No pude armar el panel: %r" % (exc,)

    # --- ARBOL DE PENSAMIENTOS (explicito) ---
    if any(k in bajo for k in ("arbol de", "árbol de", "tree of", "pensalo a fondo",
                               "pensar a fondo", "explorá opciones")):
        try:
            import espontaneo  # type: ignore
            espontaneo.lanzar(texto)
        except Exception:  # noqa: BLE001
            pass
        try:
            cv = _convocar_mod()
            listo = cv.recoger()
            if listo and listo.get("id") != _ULTIMA_CONVOCATORIA["id"]:
                _ULTIMA_CONVOCATORIA["id"] = listo.get("id")
                extra = cv.render(listo.get("resultado") or {})
                if extra:
                    respuesta = respuesta + "\n\n" + extra[:900]
        except Exception:  # noqa: BLE001
            pass
        return ("Lo estoy pensando con un arbol de ideas (ramas, evaluacion y "
                "expansion). Te lo digo en el proximo turno.")

    # --- CONVOCAR (matematica, logica, codigo, consejo, opinion) ---
    if any(k in bajo for k in ("convoc", "resolveme", "resolvé", "resolver",
                               "calculá", "calcula ", "demostrá", "demuestra",
                               "verificá", "comproba", "aconsejame", "aconsejá",
                               "que hago", "me conviene", "revisá el codigo",
                               "revisá el código", "optimizá", "optimiza ",
                               "programá", "programa ", "hacé una app",
                               "hace una app", "creá una app", "cuantica",
                               "cuántica", "cuantum", "qubit", "este flujo",
                               "el flujo", "automejora", "revisen el sistema",
                               "mejorar el sistema", "constitucion",
                               "constitución", "parlamento", "republica",
                               "república", "monarquia", "monarquía",
                               "proyecto de ley", "votar una ley")):
        try:
            cv = _convocar_mod()
            tipo = cv.clasificar(texto)
            if tipo in ("matematica", "logica"):
                r = cv.convocar(texto, tipo=tipo)
                _acervo_guardar(r.get("respuesta") or "", "convocar")
                pref = "[verificado] " if r.get("verificado") else ""
                return (pref + (r.get("respuesta") or ""))[:1200]
            cid = cv.crear(texto, tipo=tipo)
            return ("Convoque al equipo (%s) para «%s». Lo esta pensando: en un "
                    "rato te lo digo (id %s)." % (tipo, texto[:60], cid))
        except Exception as exc:  # noqa: BLE001
            return "No pude convocar: %r" % (exc,)

    # --- CONGRESO ---
    if "congreso" in bajo:
        try:
            import congreso  # type: ignore
            salida = congreso.render(texto) if hasattr(congreso, "render") else ""
            if salida:
                return str(salida)[:1200]
        except Exception:  # noqa: BLE001
            pass
    return ""


def _mapa_si_corresponde(texto):
    """Contesta pedidos de mapa/ruta con datos reales y el link para abrirlo."""
    bajo = _sin_acentos(texto)
    pide_mapa = any(k in bajo for k in ("mostrame el mapa", "mostra el mapa",
                                        "abri el mapa", "abrí el mapa",
                                        "ver el mapa", "el mapa"))
    parece_ruta = any(k in bajo for k in ("como llego", "como voy", "cuanto tardo",
                                          "cuanto se tarda", "llevame",
                                          "donde queda", "donde esta",
                                          "distancia", "que colectivo", "que me tomo"))
    if not pide_mapa and not parece_ruta:
        return None
    try:
        import sys
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        import mapas  # type: ignore
    except Exception:  # noqa: BLE001
        return {"texto": "No pude cargar el mapa ahora.", "mapa": "/mapa"}
    if pide_mapa and not parece_ruta:
        return {"texto": "Acá tenés el mapa. Tocá el botón para abrirlo.",
                "mapa": "/mapa"}
    accion = _interpretar_mapa(texto)
    if accion.get("accion") == "transporte":
        return {"texto": "Mirá los próximos pases en el mapa, en la pestaña Transporte.",
                "mapa": "/mapa"}
    destino = accion.get("destino") or ""
    origen = accion.get("origen")
    d = mapas.geocodificar(destino) if destino else None
    if not d:
        return {"texto": "No encontré ese lugar. Fijate el nombre en el mapa.",
                "mapa": "/mapa"}
    if origen:
        o = mapas.geocodificar(origen)
        r = mapas.ruta_pasos(o, d, accion.get("medio") or "walking")
        if r:
            return {"texto": "Son %s km, unos %d minutos. Te lo abro en el mapa."
                             % (r["km"], r["min"]), "mapa": "/mapa"}
    return {"texto": "Te lo marco en el mapa: %s." % (d.get("nombre") or destino),
            "mapa": "/mapa"}


def _ahora_leer():
    try:
        with open(AHORA, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _ahora_guardar(datos):
    """Estado de lo que suena en el celular (lo manda Termux/mpv).

    Se FUSIONA con lo anterior: el bucle manda solo pos/dur/estado cada 3 s y
    no debe borrar el titulo ni el video_id que reporto el arranque.
    """
    fila = dict(_ahora_leer())
    for k in ("reproductor", "video_id", "titulo", "estado"):
        if datos.get(k):
            fila[k] = datos[k]
    if datos.get("dur"):
        fila["dur"] = datos["dur"]
    if datos.get("pos") is not None:
        fila["pos"] = datos["pos"]
    if datos.get("inicio"):
        fila["inicio"] = datos["inicio"]
    if datos.get("ts"):
        fila["ts"] = datos["ts"]
    fila.setdefault("reproductor", "mpv")
    fila.setdefault("estado", "sonando")
    os.makedirs(MEMORIA, exist_ok=True)
    with open(AHORA, "w", encoding="utf-8") as fh:
        json.dump(fila, fh, ensure_ascii=False)
    return fila


def _ordenes_leer():
    try:
        with open(ORDENES, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _orden_poner(datos):
    """El reproductor web deja ordenes que el celu ejecuta (pause/seek/volumen)."""
    accion = (datos.get("accion") or "").strip()
    if accion not in ("pause", "seek", "volumen", "stop", "next", "prev"):
        return False
    orden = {"accion": accion, "valor": datos.get("valor"),
             "cuando": time.time()}
    lista = _ordenes_leer()[-50:]
    lista.append(orden)
    os.makedirs(MEMORIA, exist_ok=True)
    with open(ORDENES, "w", encoding="utf-8") as fh:
        json.dump(lista, fh, ensure_ascii=False)
    return True


def _ordenes_sacar():
    lista = _ordenes_leer()
    if lista:
        with open(ORDENES, "w", encoding="utf-8") as fh:
            json.dump([], fh)
    return lista


_ESTUDIOS = {}


def _estudiar_async(tema):
    """Manda a la universidad a estudiar A FONDO, sin hacer esperar al usuario.

    Devuelve enseguida: el estudio sigue en un hilo, guarda los apuntes y los
    hechos en el ACERVO. Asi no tira un resumen pobre "en el momento".
    """
    tema = (tema or "").strip()
    # INTERPRETAR, no copiar: si viene una frase hablada ("que estudien...,
    # gracias") se extrae el tema antes de buscar.
    if tema:
        try:
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in sys.path:
                sys.path.insert(0, tgbot)
            import universidad as _uni  # type: ignore
            limpio = _uni.tema_de_pedido(tema)
            if limpio and limpio != tema:
                print("  [universidad] tema: %r -> %r" % (tema[:60], limpio[:60]),
                      flush=True)
                tema = limpio
        except Exception:  # noqa: BLE001
            pass
    clave = tema or "curriculum"
    _ESTUDIOS[clave] = {"estado": "estudiando", "cuando": time.time(),
                        "hechos": 0, "tema": tema}

    def _correr():
        try:
            tgbot = os.path.join(RAIZ, "tgbot")
            if tgbot not in sys.path:
                sys.path.insert(0, tgbot)
            import universidad  # type: ignore
            r = universidad.estudiar(tema or None, profundo=True)
            hechos = (r or {}).get("hechos") or []
            for h in hechos:
                _acervo_guardar(str(h), "universidad", "definicion")
            _ESTUDIOS[clave] = {"estado": "listo", "cuando": time.time(),
                                "hechos": len(hechos),
                                "departamento": (r or {}).get("departamento")}
            _anotar_diario("voz", "universidad: %s (%d hechos)"
                           % (clave, len(hechos)), "estudio")
        except Exception as exc:  # noqa: BLE001
            _ESTUDIOS[clave] = {"estado": "error", "detalle": repr(exc)[:200],
                                "cuando": time.time()}
    threading.Thread(target=_correr, daemon=True).start()
    return _ESTUDIOS[clave]


def _acervo_guardar(texto, fuente="voz", tipo=None):
    """Todo lo que se aprende va al ACERVO (automatico)."""
    if not texto:
        return 0
    try:
        agenda = os.path.join(RAIZ, "agenda")
        if agenda not in sys.path:
            sys.path.insert(0, agenda)
        import acervo  # type: ignore
    except Exception:  # noqa: BLE001
        return 0
    n = 0
    if tipo:
        if acervo.agregar(tipo, texto, fuente):
            n += 1
    for pieza in acervo.cosechar(texto, fuente) or []:
        n += 1
    return n


def _anotar_diario(quien, texto, tipo="charla"):
    try:
        import sys
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        import diario  # type: ignore
        diario.anotar(quien, texto, tipo)
    except Exception:  # noqa: BLE001
        pass


def _interpretar_mapa(texto):
    """Reglas simples (sin LLM): ruta, buscar o transporte."""
    bajo = _sin_acentos(texto)
    medio = "walking"
    if any(p in bajo for p in ("auto", "manejar", "coche", "en auto")):
        medio = "driving"
    elif any(p in bajo for p in ("bici", "bicicleta")):
        medio = "cycling"
    if any(p in bajo for p in ("colectivo", "subte", "micro", "bus", "metro",
                               "transporte", "que me tomo")):
        return {"accion": "transporte", "texto": "Busco los próximos pases cerca.",
                "medio": medio}
    # "cuanto tardo DE Atocha A Sol caminando" / "como voy de X a Y"
    m = re.search(r"(?:de|desde)\s+(.+?)\s+(?:a|hasta|al)\s+(.+)$", bajo)
    if m:
        destino = m.group(2).strip(" .")
        origen = m.group(1).strip(" .")
        for ruido in (" caminando", " en auto", " en bici", " en bicicleta",
                      " a pie", " en colectivo", " en subte", " en metro"):
            destino = destino.replace(ruido, "").strip()
        return {"accion": "ruta", "destino": destino, "origen": origen,
                "medio": medio, "texto": "Calculando la ruta a %s." % destino}
    m = re.search(r"(?:como (?:llego|voy)|llevame|ir|ruta|cuanto tardo|"
                  r"cuanto se tarda)\s+(?:a|al|hasta|para)\s+(.+)$", bajo)
    if m:
        destino = m.group(1).strip(" .")
        origen = None
        m2 = re.search(r"\s+desde\s+(.+)$", destino)
        if m2:
            origen = m2.group(1).strip(" .")
            destino = destino[:m2.start()].strip(" .")
        return {"accion": "ruta", "destino": destino, "origen": origen,
                "medio": medio, "texto": "Calculando la ruta a %s." % destino}
    m = re.search(r"(?:donde (?:esta|queda)|ubicame|mostrame)\s+(.+)$", bajo)
    if m:
        return {"accion": "buscar", "destino": m.group(1).strip(" ."),
                "medio": medio, "texto": "Te lo marco en el mapa."}
    return {"accion": "buscar", "destino": texto, "medio": medio,
            "texto": "Busco eso en el mapa."}


def _contexto_ciudad(lat, lon):
    """Si el mapa esta en CABA o Madrid, agrega esa ciudad al pedido."""
    try:
        lat = float(lat); lon = float(lon)
    except (TypeError, ValueError):
        return ""
    if -34.75 < lat < -34.45 and -58.60 < lon < -58.25:
        return "Ciudad de Buenos Aires, Argentina"
    if 40.25 < lat < 40.65 and -3.95 < lon < -3.45:
        return "Madrid, España"
    return ""


def _geo_bias(texto, lat=None, lon=None, limite=5):
    """Geocodifica sesgando cerca del centro del mapa (evita 'Congreso' en Santa Fe)."""
    if not texto:
        return []
    import urllib.parse as _up
    q = {"format": "jsonv2", "limit": str(limite), "q": texto}
    if lat is not None and lon is not None:
        d = 0.7
        q["viewbox"] = "%f,%f,%f,%f" % (lon - d, lat + d, lon + d, lat - d)
        q["bounded"] = "0"
    url = "https://nominatim.openstreetmap.org/search?" + _up.urlencode(q)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Vera/1.0 (mapa)"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            datos = json.load(resp)
    except Exception:  # noqa: BLE001
        return []
    return [{"nombre": x.get("display_name") or "", "lat": float(x["lat"]),
             "lon": float(x["lon"])} for x in datos if x.get("lat")]


_IMPORT = {"estado": "idle", "mensaje": "", "importados": 0}


def _pl_slug(nombre):
    base = re.sub(r"[^a-z0-9]+", "-", _sin_acentos(nombre or "").lower()).strip("-")
    return (base or "lista")[:40]


def _pl_listar():
    """Las listas importadas (sin los temas, solo el resumen)."""
    out = []
    try:
        nombres = sorted(os.listdir(PLAYLISTS_DIR))
    except OSError:
        return []
    for nombre in nombres:
        if not nombre.endswith(".json"):
            continue
        try:
            with open(os.path.join(PLAYLISTS_DIR, nombre), encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        out.append({"id": d.get("id") or nombre[:-5],
                    "nombre": d.get("nombre") or nombre[:-5],
                    "n": len(d.get("items") or []),
                    "creado": d.get("creado") or ""})
    out.sort(key=lambda x: x.get("creado") or "", reverse=True)
    return out


def _pl_leer(pid):
    pid = re.sub(r"[^a-z0-9-]", "", (pid or "").lower())
    if not pid:
        return None
    try:
        with open(os.path.join(PLAYLISTS_DIR, pid + ".json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _pl_guardar(nombre, url, items):
    """Guarda la lista importada APARTE de la cola."""
    os.makedirs(PLAYLISTS_DIR, exist_ok=True)
    slug, base, n = _pl_slug(nombre), _pl_slug(nombre), 2
    while os.path.exists(os.path.join(PLAYLISTS_DIR, slug + ".json")):
        slug = "%s-%d" % (base, n)
        n += 1
    datos = {"id": slug, "nombre": nombre or slug, "url": url,
             "creado": time.strftime("%Y-%m-%d %H:%M"), "items": items}
    with open(os.path.join(PLAYLISTS_DIR, slug + ".json"), "w",
              encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    return {"id": slug, "nombre": datos["nombre"], "n": len(items)}


def _pl_borrar(pid):
    pid = re.sub(r"[^a-z0-9-]", "", (pid or "").lower())
    if not pid:
        return False
    try:
        os.remove(os.path.join(PLAYLISTS_DIR, pid + ".json"))
        return True
    except OSError:
        return False


def _importar_async(url):
    """Importa en SEGUNDO PLANO (yt-dlp puede tardar) y deja el estado."""
    def _correr():
        _IMPORT.update({"estado": "importando", "mensaje": ""})
        r = _importar_playlist(url)
        if r.get("error"):
            _IMPORT.update({"estado": "error", "mensaje": r.get("error", "")})
        else:
            _IMPORT.update({"estado": "listo", "importados": r.get("importados", 0),
                            "lista": r.get("lista"),
                            "mensaje": "importados %d" % r.get("importados", 0)})
    threading.Thread(target=_correr, daemon=True).start()


def _importar_playlist(url):
    """Importa una playlist de YouTube Music (o YouTube) a la cola web."""
    import subprocess
    if not re.match(r"^https?://(music\.)?youtube\.com/", url):
        return {"error": "pegá un link de YouTube Music"}
    try:
        salida = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--flat-playlist", "--no-warnings",
             "--ignore-errors",
             "--print", "%(id)s\t%(title)s\t%(duration)s\t%(playlist_title)s",
             url],
            capture_output=True, text=True, timeout=180)
    except Exception as exc:  # noqa: BLE001
        return {"error": "no pude leer la playlist", "detalle": repr(exc)[:120]}
    items = []
    for linea in (salida.stdout or "").splitlines():
        partes = linea.split("\t")
        if len(partes) < 2 or not partes[0] or partes[0] == "NA":
            continue
        vid = partes[0].strip()
        if vid.startswith("UC") or vid.startswith("PL"):
            continue
        try:
            dur = int(float(partes[2])) if len(partes) > 2 and partes[2] not in ("NA", "") else None
        except ValueError:
            dur = None
        items.append({"video_id": vid, "titulo": partes[1].strip()[:120], "dur": dur})
    if not items:
        detalle = (salida.stderr or "")[-200:]
        return {"error": "la playlist vino vacia", "detalle": detalle}
    # Va a una LISTA APARTE: la cola de reproduccion NO se toca.
    titulo = ""
    for linea in (salida.stdout or "").splitlines():
        partes = linea.split("\t")
        if len(partes) > 3 and partes[3].strip():
            titulo = partes[3].strip()[:60]
            break
    lista = _pl_guardar(titulo or ("Playlist " + time.strftime("%d/%m %H:%M")),
                        url, items)
    return {"ok": True, "importados": len(items), "total": len(items),
            "lista": lista}


_LINEAS_PARADA = {}


def _lineas_por_parada(gtfs):
    """parada -> lineas que pasan (una vez por proceso)."""
    clave = getattr(gtfs, "__name__", "gtfs")
    if clave in _LINEAS_PARADA:
        return _LINEAS_PARADA[clave]
    ind = gtfs._indice()
    d = {}
    for fuente in (ind.get("horarios") or {}, ind.get("frecuencias") or {}):
        for k in fuente:
            lin, sid = k.split("|", 1)
            d.setdefault(sid, set()).add(lin)
    d = {k: sorted(v) for k, v in d.items()}
    _LINEAS_PARADA[clave] = d
    return d


def _hay_transporte(lat, lon):
    """True si hay alguna parada de GTFS a menos de 1,5 km.

    Sirve para ordenar los resultados del buscador: "Barajas" existe en
    Madrid, en Mexico y en Colombia; el de Madrid es el que tiene paradas y
    el que le interesa a alguien que arma una ruta.
    """
    ciudad = _ciudad_de(lat, lon)
    try:
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        if ciudad == "madrid":
            import gtfs_madrid as gtfs  # type: ignore
        elif ciudad == "ba":
            import gtfs_ba as gtfs  # type: ignore
        else:
            return False
        return bool(gtfs._cerca(lat, lon, 1500, 1))
    except Exception:  # noqa: BLE001
        return False


def _sugerencias(texto, limite=6, lat=None, lon=None, ciudad="ba"):
    """Autocompletado: paradas de transporte + lugares (Nominatim).

    Las paradas van primero: si escribis "congreso" te ofrece la estacion con
    sus lineas, que es lo que sirve para armar una ruta.
    """
    texto = (texto or "").strip()
    if len(texto) < 3:
        return []
    plano = _sin_acentos(texto).lower()
    out, vistos = [], set()

    # 1) PARADAS del GTFS (subte, metro, trenes y colectivos)
    try:
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        if (ciudad or "ba").startswith("mad"):
            import gtfs_madrid as gtfs  # type: ignore
        else:
            import gtfs_ba as gtfs  # type: ignore
        ind = gtfs._indice()
        lineas = _lineas_por_parada(gtfs)
        RAPIDO = ("subte", "metro", "crtm", "tren")
        cand = []
        for sid, (la, lo, nom) in ind["paradas"].items():
            n = _sin_acentos(nom).lower()
            if plano not in n:
                continue
            ls = lineas.get(sid) or []
            # exacta y con linea rapida primero
            orden = (0 if n == plano else 1 if n.startswith(plano) else 2,
                     0 if sid.split(":", 1)[0] in RAPIDO else 1,
                     0 if ls else 1,
                     len(n))
            cand.append((orden, sid, la, lo, nom, ls))
        cand.sort()
        nombres = set()
        for _o, sid, la, lo, nom, ls in cand:
            clave = (round(la, 4), round(lo, 4))
            if clave in vistos or _sin_acentos(nom).lower() in nombres:
                continue
            vistos.add(clave)
            nombres.add(_sin_acentos(nom).lower())
            etiqueta = nom + ((" · " + ", ".join(ls[:4])) if ls else "")
            out.append({"nombre": etiqueta, "lat": la, "lon": lo, "parada": True})
            if len(out) >= limite:
                break
    except Exception:  # noqa: BLE001
        pass

    # 2) LUGARES (Nominatim), sesgados al centro del mapa si lo hay
    pais = {"ba": "argentina", "madrid": "espana"}.get(ciudad, "")
    import urllib.parse as _up
    url = ("https://nominatim.openstreetmap.org/search?format=jsonv2&limit=%d&q=%s"
           % (limite, _up.quote(texto)))
    if lat is not None and lon is not None:
        try:
            d = 0.35
            url += ("&viewbox=%.5f,%.5f,%.5f,%.5f"
                    % (lon - d, lat + d, lon + d, lat - d))
        except Exception:  # noqa: BLE001
            pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Vera/1.0 (mapa)"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            datos = json.load(resp)
    except Exception:  # noqa: BLE001
        datos = []
    for d in datos:
        if not d.get("lat"):
            continue
        clave = (round(float(d["lat"]), 4), round(float(d["lon"]), 4))
        if clave in vistos:
            continue
        vistos.add(clave)
        nombre = d.get("display_name") or ""
        la, lo = float(d["lat"]), float(d["lon"])
        out.append({"nombre": nombre, "lat": la, "lon": lo,
                    "transporte": _hay_transporte(la, lo),
                    "_pais_ok": bool(pais and pais in _sin_acentos(nombre).lower())})

    lugares = [x for x in out if not x.get("parada")]
    paradas = [x for x in out if x.get("parada")]
    # Orden: primero los del pais de la ciudad activa y, dentro de eso, el
    # nombre mas corto (es el lugar "de verdad": "Barajas, Madrid..." antes que
    # "Barajas, El Poblado, AMCO, Pereira, Risaralda, Colombia").
    lugares.sort(key=lambda x: (0 if x.get("transporte") else 1,
                                0 if x.get("_pais_ok") else 1,
                                len(x["nombre"])))
    return (paradas + lugares)[:limite + 4]


_POI_TAGS = {
    "restaurant": 'amenity=restaurant', "bar": 'amenity=bar',
    "cafe": 'amenity=cafe', "super": 'shop=supermarket',
    "farmacia": 'amenity=pharmacy', "hospital": 'amenity=hospital',
    "banco": 'amenity=bank', "cajero": 'amenity=atm',
    "nafta": 'amenity=fuel', "hotel": 'tourism=hotel',
}


def _pois_cache_leer():
    try:
        with open(POIS_CACHE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _pois_cache_guardar(d):
    os.makedirs(MEMORIA, exist_ok=True)
    with open(POIS_CACHE, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False)


def _pois(q):
    """Puntos de interes cerca (Overpass API, gratis)."""
    try:
        lat = float(q.get("lat")); lon = float(q.get("lon"))
    except (TypeError, ValueError):
        return {"error": "faltan lat/lon"}
    tipo = (q.get("tipo") or "restaurant").lower()
    # cache por zona (~1 km) y tipo: la segunda vez es instantaneo
    clave = "%s|%.2f|%.2f" % (tipo, lat, lon)
    cache = _pois_cache_leer()
    guardado = cache.get(clave)
    if guardado and (time.time() - guardado.get("cuando", 0)) < 86400:
        return {"tipo": tipo, "pois": guardado.get("pois") or [], "cache": True}
    tag = _POI_TAGS.get(tipo, tipo)
    if "=" not in tag:
        tag = "amenity=" + tag
    consulta = ("[out:json][timeout:20];node[%s](around:1200,%f,%f);out body 25;"
                % (tag.replace("=", '="') + '"', lat, lon))
    # Overpass se satura: se prueban varios espejos.
    datos = None
    error = ""
    for espejo in ("https://overpass-api.de/api/interpreter",
                   "https://overpass.kumi.systems/api/interpreter",
                   "https://overpass.private.coffee/api/interpreter"):
        try:
            req = urllib.request.Request(
                espejo, data=("data=" + urllib.parse.quote(consulta)).encode(),
                headers={"User-Agent": "Vera/1.0 (mapa)"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                datos = json.load(resp)
            break
        except Exception as exc:  # noqa: BLE001
            error = repr(exc)[:100]
            continue
    if datos is None:
        if guardado:
            return {"tipo": tipo, "pois": guardado.get("pois") or [], "cache": True,
                    "aviso": "Overpass no respondio: uso lo guardado"}
        return {"error": "Overpass no respondio", "detalle": error, "pois": []}
    import math
    salida = []
    for el in datos.get("elements", []):
        la, lo = el.get("lat"), el.get("lon")
        if la is None:
            continue
        dy = (la - lat) * 111320.0
        dx = (lo - lon) * 111320.0 * math.cos(lat * 0.0174533)
        salida.append({"nombre": (el.get("tags") or {}).get("name") or tipo,
                       "lat": la, "lon": lo, "dist": int(math.hypot(dx, dy))})
    salida.sort(key=lambda x: x["dist"])
    salida = salida[:20]
    cache[clave] = {"cuando": time.time(), "pois": salida}
    try:
        _pois_cache_guardar(cache)
    except OSError:
        pass
    return {"tipo": tipo, "pois": salida}


def _favoritos_leer():
    try:
        with open(FAVORITOS, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _favoritos(datos):
    accion = (datos.get("accion") or "agregar").lower()
    lista = _favoritos_leer()
    if accion == "quitar":
        nombre = datos.get("nombre") or ""
        lista = [f for f in lista if f.get("nombre") != nombre]
    elif accion == "agregar":
        nombre = (datos.get("nombre") or "").strip()
        if nombre:
            lista = [f for f in lista if f.get("nombre") != nombre]
            lista.append({"nombre": nombre, "lat": datos.get("lat"),
                          "lon": datos.get("lon")})
    os.makedirs(MEMORIA, exist_ok=True)
    with open(FAVORITOS, "w", encoding="utf-8") as fh:
        json.dump(lista[-50:], fh, ensure_ascii=False)
    return lista


def _punto(mapas, q, prefijo):
    """Acepta {prefijo}lat/{prefijo}lon o {prefijo}texto (nombre del lugar)."""
    try:
        return {"lat": float(q[prefijo + "lat"]), "lon": float(q[prefijo + "lon"]),
                "nombre": q.get(prefijo + "texto") or ""}
    except (KeyError, TypeError, ValueError):
        pass
    texto = (q.get(prefijo + "texto") or q.get(prefijo) or "").strip()
    if not texto:
        return None
    return mapas.geocodificar(texto)


def _transporte(lat, lon, ciudad, linea=None):
    """Proximos pases de GTFS (BA o Madrid) cerca de un punto."""
    ciudad = _ciudad_que_corresponde(ciudad, lat, lon)
    try:
        import sys
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        if ciudad.startswith("mad"):
            import gtfs_madrid as gtfs  # type: ignore
        else:
            import gtfs_ba as gtfs  # type: ignore
    except Exception as exc:  # noqa: BLE001
        return {"error": "gtfs no disponible", "detalle": repr(exc)[:120]}
    if not gtfs.hay_datos():
        return {"error": "falta el indice GTFS", "ciudad": ciudad,
                "como": "python3 -c 'import gtfs_%s as g; g.descargar(); g.construir_indice()'"
                        % ("madrid" if ciudad.startswith("mad") else "ba")}
    pases = gtfs.horarios_en_parada(lat, lon, linea, radio_m=600, limite=8)
    return {"ciudad": ciudad, "pases": pases,
            "texto": gtfs.decir_horarios(lat, lon, linea, radio_m=600, limite=4)}


def dd_final(metros):
    return int(metros)


def _trayecto(q):
    """Devuelve el dibujo (lista de [lat,lon]) del tramo de una linea."""
    try:
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        import gtfs_ba as _ba  # type: ignore
        import gtfs_madrid as _mad  # type: ignore
    except Exception as exc:  # noqa: BLE001
        return {"error": "gtfs no disponible", "detalle": repr(exc)[:100]}
    a = q.get("a") or ""
    b = q.get("b") or ""
    linea = q.get("linea") or ""
    if not linea:
        return {"error": "falta la linea"}

    # La CIUDAD sale de las paradas: "metro:par_4_159" es Madrid, "subte:1076S"
    # es Buenos Aires. Antes se creia al selector y dibujaba la linea 8 de
    # Buenos Aires cuando la opcion era el metro 8 de Madrid.
    pref = (a or b).split(":", 1)[0]
    if pref in ("metro", "emt", "bus", "crtm"):
        ciudad = "madrid"
    elif pref in ("subte", "col", "tren"):
        ciudad = "ba"
    else:
        ciudad = _ciudad_que_corresponde((q.get("ciudad") or "ba").lower(),
                                         q.get("lat"), q.get("lon"))
    gtfs = _mad if ciudad == "madrid" else _ba
    ind = gtfs._indice()
    # Primero el trayecto de ESE feed: la linea "8" del metro no es la 8 del
    # bus (el indice guarda una sola por nombre y ganaba la mas larga, que era
    # un recorrido de colectivo -> el mapa dibujaba un circuito raro).
    ids = ((ind.get("trayectos_feed") or {}).get("%s@%s" % (linea, pref)) or
           (ind.get("trayectos") or {}).get(linea) or [])
    if not ids:
        # puede ser una linea del otro GTFS (o el nombre coincide por casualidad)
        otro = _ba if gtfs is _mad else _mad
        ind_o = otro._indice()
        ids_o = (ind_o.get("trayectos") or {}).get(linea) or []
        if ids_o:
            ind, ids = ind_o, ids_o
    if not ids:
        return {"error": "sin trayecto para la linea", "linea": linea,
                "ciudad": ciudad}
    i = ids.index(a) if a in ids else 0
    if b in ids:
        j = ids.index(b)
    else:
        # "b" puede ser la parada de OTRA linea (el transbordo): se corta en la
        # parada de esta linea mas cercana. Antes caia al trayecto completo y
        # el dibujo hacia un circuito raro (ida y vuelta).
        la_b, lo_b, _nb = ind["paradas"].get(b, (None, None, "")) or (None, None, "")
        j = len(ids) - 1
        if la_b is not None:
            mejor = None
            for k, sid in enumerate(ids):
                la, lo, _n = ind["paradas"].get(sid, (None, None, ""))
                if la is None:
                    continue
                d = (la - la_b) ** 2 + (lo - lo_b) ** 2
                if mejor is None or d < mejor:
                    mejor, j = d, k
    if i > j:
        i, j = j, i
    puntos = []
    for sid in ids[i:j + 1]:
        la, lo, _ = ind["paradas"].get(sid, (None, None, ""))
        if la is not None:
            puntos.append([la, lo])
    return {"linea": linea, "puntos": puntos, "paradas": j - i + 1}


_GRAFO_LINEAS = {}


def _grafo(gtfs, clave):
    """Grafo de LINEAS: cuales se tocan (paradas a <=350 m) y por que parada.

    Se arma una vez por proceso: sin esto, para ir de Barajas al Prado hacian
    falta DOS transbordos (L8 -> L10 -> L1) y la busqueda vieja solo probaba
    uno, asi que no devolvia nada.
    """
    if clave in _GRAFO_LINEAS:
        return _GRAFO_LINEAS[clave]
    ind = gtfs._indice()
    lineas_de, stops_de = {}, {}
    for fuente in (ind["horarios"], ind.get("frecuencias") or {}):
        for k in fuente:
            lin, sid = k.split("|", 1)
            # OJO: la linea "8" del metro NO es el colectivo "8". Se identifica
            # con el feed: "8@metro" vs "8@emt".
            lid = lin + "@" + sid.split(":", 1)[0]
            lineas_de.setdefault(sid, set()).add(lid)
            stops_de.setdefault(lid, []).append(sid)
    import math as _m
    CEL = 0.004
    celdas = {}
    for sid, (la, lo, _n) in ind["paradas"].items():
        if sid not in lineas_de:
            continue
        celdas.setdefault((int(la / CEL), int(lo / CEL)), []).append((sid, la, lo))
    vecinos = {}
    # Misma parada = transbordo (3688 paradas tienen varias lineas; si no se
    # conectan, se pierden casi todos los transbordos de colectivos).
    for sid, ls in lineas_de.items():
        orden = sorted(ls)
        for i in range(len(orden)):
            for j in range(i + 1, len(orden)):
                a, b = orden[i], orden[j]
                vecinos.setdefault(a, {}).setdefault(b, (0.0, sid, sid))
                vecinos.setdefault(b, {}).setdefault(a, (0.0, sid, sid))
    for (cx, cy), lista in celdas.items():
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                otras = celdas.get((cx + dx, cy + dy)) or ()
                for sid_a, la_a, lo_a in lista:
                    for sid_b, la_b, lo_b in otras:
                        if sid_a >= sid_b:
                            continue
                        d = _m.hypot((la_b - la_a) * 111320.0,
                                     (lo_b - lo_a) * 111320.0 * _m.cos(la_a * 0.0174533))
                        if d > 350:
                            continue
                        for l1 in lineas_de[sid_a]:
                            for l2 in lineas_de[sid_b]:
                                if l1 == l2:
                                    continue
                                par = vecinos.setdefault(l1, {})
                                if l2 not in par or d < par[l2][0]:
                                    par[l2] = (d, sid_a, sid_b)
                                par2 = vecinos.setdefault(l2, {})
                                if l1 not in par2 or d < par2[l1][0]:
                                    par2[l1] = (d, sid_b, sid_a)
    _GRAFO_LINEAS[clave] = (stops_de, vecinos)
    return stops_de, vecinos


_RAPIDAS = ("metro", "crtm", "tren", "subte")


def _camino_lineas(vecinos, desde, hasta, max_saltos=3):
    """Camino de lineas para COMBINAR (siempre 2 o mas tramos).

    No devuelve el caso "una sola linea": eso ya sale como opcion directa.
    Se exploran primero las lineas rapidas (metro/tren), que es lo que la
    gente usa para un viaje largo como Barajas -> Prado.
    """
    desde, hasta = set(desde), set(hasta)
    if not desde or not hasta:
        return None
    from collections import deque

    def _orden(l):
        return (0 if l.split("@")[-1] in _RAPIDAS else 1, l)

    cola = deque((l, [l]) for l in sorted(desde, key=_orden))
    vistos = set(desde)
    while cola:
        lin, camino = cola.popleft()
        if len(camino) >= max_saltos:
            continue
        for vecino in sorted(vecinos.get(lin, ()), key=_orden):
            if vecino in vistos:
                continue
            nuevo = camino + [vecino]
            if vecino in hasta:
                return nuevo
            vistos.add(vecino)
            cola.append((vecino, nuevo))
    return None


def _ciudad_de(lat, lon):
    """Madrid o Buenos Aires segun donde cae el punto.

    El selector de ciudad del mapa se queda en "Buenos Aires" y entonces una
    busqueda en Madrid contestaba "no hay paradas cerca". Manda el punto.
    """
    try:
        la = float(lat)
    except (TypeError, ValueError):
        return ""
    if la > 35.0:
        return "madrid"
    if la < -20.0:
        return "ba"
    return ""


def _ciudad_que_corresponde(ciudad, lat, lon):
    auto = _ciudad_de(lat, lon)
    actual = "madrid" if (ciudad or "").startswith("mad") else "ba"
    if auto and auto != actual:
        print("  [transporte] ciudad %r no coincide con el punto: uso %s"
              % (ciudad, auto))
        return auto
    return actual


_LUGAR_RE = re.compile(r"\b(?:estoy en|estoy por|ande por|anduve por)\s+"
                       r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ .'\-]{2,40})",
                       re.I)


_LLAMAME_RE = re.compile(r"\b(llamame|llamáme|llamame por (telefono|teléfono)|"
                         r"haceme una llamada|hacéme una llamada|me llamas|"
                         r"me llamás)\b", re.I)


_HORA_RE = re.compile(r"\ba las?\s+(\d{1,2})(?:[:.](\d{2}))?", re.I)
_MIN_RE = re.compile(r"\ben\s+(\d{1,3})\s*(min|minutos?|horas?|hs?)\b", re.I)


def _cuando_dicho(texto):
    """'a las 9', 'a las 9:30', 'en 20 minutos', 'mañana a las 9' -> epoch."""
    t = texto or ""
    m = _MIN_RE.search(t)
    if m:
        n = int(m.group(1))
        unidad = m.group(2).lower()
        return time.time() + (n * 60 if unidad.startswith("min") else n * 3600)
    m = _HORA_RE.search(t)
    if m:
        h, mm = int(m.group(1)), int(m.group(2) or 0)
        if 0 <= h < 24 and 0 <= mm < 60:
            objetivo = datetime.now().replace(hour=h, minute=mm, second=0,
                                              microsecond=0)
            if objetivo <= datetime.now() or re.search(r"\bmanana\b",
                                                       _sin_acentos(t), re.I):
                objetivo = objetivo + timedelta(days=1)
            return objetivo.timestamp()
    return None


def _pide_llamada_programada(texto):
    """'llamame a las 9' -> (epoch, motivo). None si no es una programada."""
    t = (texto or "").strip()
    if not _LLAMAME_RE.search(t):
        return None
    cuando = _cuando_dicho(t)
    if not cuando:
        return None
    motivo = _LLAMAME_RE.sub(" ", t)
    motivo = _HORA_RE.sub(" ", motivo)
    motivo = _MIN_RE.sub(" ", motivo)
    motivo = re.sub(r"\b(manana|hoy|a las|a la|hs|horas?|minutos?|min)\b", " ",
                    _sin_acentos(motivo), flags=re.I)
    return cuando, " ".join(motivo.split()).strip(" ,.;!¿?")[:200]


def _pide_llamada(texto):
    """'llamame' -> el motivo (lo que sobra de la frase) o ''."""
    t = (texto or "").strip()
    if not _LLAMAME_RE.search(t):
        return None
    motivo = _LLAMAME_RE.sub(" ", t).strip(" ,.;!¿?")
    motivo = re.sub(r"^(che|por favor|dale)\s+", "", motivo, flags=re.I)
    motivo = re.sub(r"^(por (telefono|teléfono)|ahora)\s*", "", motivo, flags=re.I)
    return motivo.strip(" ,.;!¿?")[:200]


def _lugar_dicho(texto):
    """'estoy en Edimburgo' -> 'Edimburgo'. '' si no lo dice."""
    m = _LUGAR_RE.search(texto or "")
    if not m:
        return ""
    lugar = " ".join(m.group(1).split()).strip(" .,;!")
    ruido = ("ahora", "aca", "acá", "casa", "el trabajo", "la oficina")
    if not lugar or lugar.lower() in ruido:
        return ""
    return lugar[:40]


def _prox(horas, frecs, seg):
    """Proxima salida: horarios fijos o ventanas de frecuencia (metro/subte)."""
    try:
        import gtfs_frec  # type: ignore
        return gtfs_frec.proximo(horas, frecs, seg)
    except Exception:  # noqa: BLE001
        return next((h for h in horas or [] if h >= seg), None)


def _transporte_ruta(lat1, lon1, lat2, lon2, ciudad):
    """Transporte PUBLICO de A a B: lineas directas que tocan ambas zonas."""
    ciudad = _ciudad_que_corresponde(ciudad, lat1, lon1)
    try:
        tgbot = os.path.join(RAIZ, "tgbot")
        if tgbot not in sys.path:
            sys.path.insert(0, tgbot)
        if ciudad.startswith("mad"):
            import gtfs_madrid as gtfs  # type: ignore
        else:
            import gtfs_ba as gtfs  # type: ignore
    except Exception as exc:  # noqa: BLE001
        return {"error": "gtfs no disponible", "detalle": repr(exc)[:120]}
    if not gtfs.hay_datos():
        return {"error": "falta el indice GTFS"}
    ind = gtfs._indice()
    print("  [transporte] %s de (%.4f,%.4f) a (%.4f,%.4f)"
          % (ciudad, lat1, lon1, lat2, lon2), flush=True)
    # Radio progresivo: 1,3 km es poco si el punto cae en una zona nueva.
    origen = destino = []
    for radio in (1300, 3000, 6000, 12000):
        origen = gtfs._cerca(lat1, lon1, radio, 30)
        destino = gtfs._cerca(lat2, lon2, radio, 30)
        if origen and destino:
            break
        print("  [transporte] radio %d m: origen %d / destino %d"
              % (radio, len(origen), len(destino)), flush=True)
    if not origen or not destino:
        falta = "origen" if not origen else "destino"
        return {"error": ("no hay paradas cerca del %s (GTFS %s). Punto: %.4f,%.4f"
                          % (falta, ciudad,
                             lat1 if falta == "origen" else lat2,
                             lon1 if falta == "origen" else lon2))}
    frecs = ind.get("frecuencias") or {}
    lineas_de = {}
    for fuente in (ind["horarios"], frecs):
        for k in fuente:
            lin, sid = k.split("|", 1)
            lineas_de.setdefault(sid, set()).add(lin)
    ahora = time.localtime()
    seg = ahora.tm_hour * 3600 + ahora.tm_min * 60 + ahora.tm_sec
    import math
    opciones = []
    vistos = set()
    for do, sid_o, nom_o in origen:
        for dd, sid_d, nom_d in destino:
            comunes = lineas_de.get(sid_o, set()) & lineas_de.get(sid_d, set())
            for lin in comunes:
                clave = (lin, sid_o, sid_d)
                if clave in vistos:
                    continue
                vistos.add(clave)
                horas = ind["horarios"].get("%s|%s" % (lin, sid_o)) or []
                prox = _prox(horas, frecs.get("%s|%s" % (lin, sid_o)), seg)
                if prox is None:
                    continue
                la_o, lo_o, _ = ind["paradas"].get(sid_o, (0, 0, ""))
                la_d, lo_d, _ = ind["paradas"].get(sid_d, (0, 0, ""))
                dy = (la_d - la_o) * 111320.0
                dx = (lo_d - lo_o) * 111320.0 * math.cos(la_o * 0.0174533)
                metros = math.hypot(dx, dy)
                min_viaje = max(3, int(metros / 4.2 / 60))   # ~15 km/h
                llegada = prox + min_viaje * 60
                opciones.append({
                    "linea": lin, "tipo": sid_o.split(":", 1)[0],
                    "tramos": [{"linea": lin, "desde": sid_o, "hasta": sid_d}],
                    "desde": nom_o, "hasta": nom_d,
                    "sid_desde": sid_o, "sid_hasta": sid_d,
                    "caminata_origen_m": int(do), "caminata_destino_m": int(dd),
                    "sale": "%02d:%02d" % (prox // 3600 % 24, (prox % 3600) // 60),
                    "llega": "%02d:%02d" % (llegada // 3600 % 24, (llegada % 3600) // 60),
                    "minutos": min_viaje, "en_min": int((prox - seg) // 60),
                    "km": round(metros / 1000.0, 1)})
    opciones.sort(key=lambda x: (x["en_min"], x["minutos"]))
    # POCAS DIRECTAS: combinaciones con el grafo de lineas (hasta 3 tramos).
    # Barajas -> Museo del Prado necesita DOS transbordos (L8 -> L10 -> L1) y
    # la busqueda vieja solo probaba uno: por eso no devolvia nada.
    # OJO: contar LINEAS distintas, no opciones: una misma linea aparece
    # varias veces (distintas paradas) y el "if len(opciones) < 6" nunca
    # dejaba entrar a las combinaciones.
    if len({o["linea"] for o in opciones}) < 4:
        import math as _m
        stops_de, vecinos = _grafo(gtfs, getattr(gtfs, "__name__", "gtfs"))
        lid_de = {}
        for _d, sid, _n in list(origen) + list(destino):
            lid_de[sid] = {l + "@" + sid.split(":", 1)[0]
                           for l in lineas_de.get(sid, ())}
        lineas_o = [l for _d, sid, _n in origen for l in lid_de.get(sid, ())]
        lineas_d = [l for _d, sid, _n in destino for l in lid_de.get(sid, ())]
        camino = _camino_lineas(vecinos, lineas_o, lineas_d, max_saltos=3)
        if camino and len(camino) >= 2:
            subida = next(((d, sid, nom) for d, sid, nom in origen
                           if camino[0] in lid_de.get(sid, ())), None)
            bajada = next(((d, sid, nom) for d, sid, nom in destino
                           if camino[-1] in lid_de.get(sid, ())), None)
            if subida and bajada:
                tramos, actual, ok = [], subida[1], True
                for i in range(len(camino) - 1):
                    v = (vecinos.get(camino[i]) or {}).get(camino[i + 1])
                    if not v:
                        ok = False
                        break
                    tramos.append((camino[i], actual, v[1]))
                    actual = v[2]
                if ok:
                    tramos.append((camino[-1], actual, bajada[1]))
                    # el id interno es "8@metro"; la clave del indice usa "8"
                    _lin0 = camino[0].split("@", 1)[0]
                    _k0 = "%s|%s" % (_lin0, subida[1])
                    prox = _prox(ind["horarios"].get(_k0), frecs.get(_k0), seg)
                    if prox is not None:
                        total_km, total_min = 0.0, 0
                        for lin, sid_a, sid_b in tramos:
                            la_a, lo_a, _n = ind["paradas"].get(sid_a, (lat1, lon1, ""))
                            la_b, lo_b, _n2 = ind["paradas"].get(sid_b, (lat2, lon2, ""))
                            km = _m.hypot((la_b - la_a) * 111320.0,
                                          (lo_b - lo_a) * 111320.0 * _m.cos(la_a * 0.0174533)) / 1000.0
                            total_km += km
                            # 4,2 m/s (~15 km/h) como el resto del calculo
                            total_min += max(3, int(km * 1000 / 4.2 / 60))
                        total_min += 8 * (len(tramos) - 1)
                        sid_t = tramos[0][2]
                        nom_t = ind["paradas"].get(sid_t, (None, None, ""))[2]
                        opciones.append({
                            "linea": " → ".join(l.split("@", 1)[0] for l in camino),
                            "tipo": subida[1].split(":", 1)[0],
                            "desde": subida[2], "hasta": bajada[2],
                            "sid_desde": subida[1], "sid_hasta": bajada[1],
                            "sid_transbordo": tramos[0][2],
                            # sin el sufijo del feed: el mapa pide "8", no "8@metro"
                            "lineas": [l.split("@", 1)[0] for l in camino],
                            "tramos": [{"linea": l.split("@", 1)[0],
                                        "desde": a_, "hasta": b_}
                                       for l, a_, b_ in tramos],
                            "transbordo": nom_t,
                            "caminata_origen_m": int(subida[0]),
                            "caminata_destino_m": int(bajada[0]),
                            "sale": "%02d:%02d" % (prox // 3600 % 24, (prox % 3600) // 60),
                            "llega": "%02d:%02d" % ((prox + total_min * 60) // 3600 % 24,
                                                    ((prox + total_min * 60) % 3600) // 60),
                            "minutos": total_min, "en_min": int((prox - seg) // 60),
                            "km": round(total_km, 1), "combinacion": True,
                            "saltos": len(camino) - 1})
    # Una opcion por linea (la mas rapida): si no, el 56 ocupa 3 lugares.
    vistos, limpias = set(), []
    for o in sorted(opciones, key=lambda x: (x["en_min"] + x["minutos"],
                                             x["minutos"], x["en_min"])):
        clave = (o["linea"], bool(o.get("combinacion")))
        if clave in vistos:
            continue
        vistos.add(clave)
        limpias.append(o)
    opciones = limpias
    return {"ciudad": ciudad, "opciones": opciones[:12]}


def _radios_para_celu():
    if not radio_live:
        return []
    return [{"clave": k, "titulo": radio_live._TITULOS.get(k, k), "url": v}
            for k, v in radio_live.RADIOS.items()]


def _ajustes():
    for nombre in ("ajustes.py",):
        try:
            import sys
            if AQUI not in sys.path:
                sys.path.insert(0, AQUI)
            modulo = __import__(nombre[:-3])
            if hasattr(modulo, "estado"):
                return modulo.estado()
        except Exception:  # noqa: BLE001
            pass
    return {"version": VERSION, "nota": "ajustes no reconstruido"}


def main():
    _asegurar_dir()
    if radio_live:
        threading.Thread(target=radio_live.precalentar, daemon=True).start()
    servidor = ThreadingHTTPServer(("0.0.0.0", PUERTO), Handler)
    print("voz en :%d (%s)" % (PUERTO, VERSION), flush=True)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
