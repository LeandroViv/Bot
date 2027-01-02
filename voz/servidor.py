"""Servidor de la charla por voz tipo telefonica: pagina + cerebro + voz Piper.

- El OIDO corre en el navegador (Web Speech API): es instantaneo, gratis y es lo
  que permite el BARGE-IN (si hablas encima, se corta el agente).
- La VOZ sale de aca, con Piper local (voz argentina). Mejor calidad que la del
  navegador y no cuesta nada.
- El CEREBRO es un modelo gratis de OpenRouter, con fallback entre modelos.

Endpoints:
  GET  /            -> la pagina
  POST /texto       -> {"texto":"..."} -> {"respuesta":"..."}
  POST /decir       -> {"texto":"..."} -> WAV (audio/wav)
  GET  /salud       -> {"ok":true, "cerebro":bool, "voz":bool}
"""

import io
import json
import os
import random
import threading
import time
import urllib.request
import uuid
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Raiz del proyecto: la carpeta que CONTIENE a voz/, tgbot/, agenda/.
# Se calcula del __file__ para que funcione sin importar donde este (antes
# estaba fijo en /workspace y al mudarse todo daba "No module named").
# OJO: realpath, NO abspath. El servidor se lanza como /workspace/voz/servidor.py
# (un SYMLINK al repo): abspath NO resuelve symlinks y dejaba BASE_PROYECTO en
# "/workspace", donde no estan vera_musica.js ni ver_resolver.py -> 404.
BASE_PROYECTO = os.path.dirname(
    os.path.dirname(os.path.realpath(__file__)))
# (01/01) Aca vivia _atender_llamadas_loop(): un long-poll MANUAL a
# getUpdates con el token del bot de LLAMADA, el MISMO con el que corre
# tgbot/bot.py. Los dos procesos se peleaban por getUpdates -> "Conflict:
# terminated by other getUpdates request" y el bot quedaba sordo (865 veces en
# /tmp/tgbot.log). Ademas era codigo muerto: esperaba un callback_query con
# data="atender" que NADIE manda (los botones "Atender" de llamar.py:132 y
# bot.py:76 son botones `url`, no `callback_data`). La marca de llamada la
# escribe llamar.py:232/272 en /workspace/.llamada_pendiente.json y la lee
# /llamada_pendiente, asi que borrar el loop no rompe nada.


def _radio_subwave(accion, texto=""):
    """Control de la radio (SUB/WAVE) desde el server: pedir, sonando, saltear.

    Leandro (01/01): el agente tiene que poder manejar el DJ. En vez de meterle
    la clave de admin en el prompt, el server hace de puente con la API del
    controller (que vive en 127.0.0.1:12000/api, Caddy).
    """
    import base64 as _b64
    import urllib.request as _ur
    import urllib.error as _ue
    base = os.environ.get("RADIO_API", "http://127.0.0.1:12000/api")
    user = pw = ""
    try:
        with open("/workspace/subwave/.env", encoding="utf-8") as _fe:
            for _ln in _fe:
                _ln = _ln.strip()
                if _ln.startswith("ADMIN_USER="):
                    user = _ln.split("=", 1)[1].strip().strip('"')
                elif _ln.startswith("ADMIN_PASS="):
                    pw = _ln.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    cab = {}
    if user:
        cab["Authorization"] = "Basic " + _b64.b64encode(
            ("%s:%s" % (user, pw)).encode()).decode()
    try:
        if accion == "pedir":
            cuerpo = json.dumps({"text": (texto or "").strip()[:300]}).encode()
            req = _ur.Request(base + "/request", data=cuerpo, headers=dict(
                cab, **{"Content-Type": "application/json"}), method="POST")
            with _ur.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode())
        if accion == "sonando":
            with _ur.urlopen(base + "/now-playing", timeout=15) as r:
                d = json.loads(r.read().decode())
            n = d.get("nowPlaying") or {}
            return {"suena": n.get("title") or "", "artista": n.get("artist") or ""}
        if accion == "saltear":
            req = _ur.Request(base + "/dj/skip", data=b"", headers=cab,
                              method="POST")
            with _ur.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode())
    except _ue.HTTPError as e:
        return {"error": "HTTP %s" % e.code}
    except Exception as e:  # noqa: BLE001
        return {"error": repr(e)[:120]}
    return {"error": "accion desconocida"}


_APPS = {
    "levyra": "com.luc4n3x.levyra",
    "spotify": "com.spotify.music",
    "whatsapp": "com.whatsapp",
    "wsp": "com.whatsapp",
    "instagram": "com.instagram.android",
    "ig": "com.instagram.android",
    "youtube": "com.google.android.youtube",
    "yt music": "com.google.android.apps.youtube.music",
    "youtube music": "com.google.android.apps.youtube.music",
    "chrome": "com.android.chrome",
    "ajustes": "com.android.settings",
    "configuracion": "com.android.settings",
    "configuración": "com.android.settings",
    "telefono": "com.android.dialer",
    "teléfono": "com.android.dialer",
    "camara": "com.android.camera",
    "cámara": "com.android.camera",
    "galeria": "com.android.gallery3d",
    "galería": "com.android.gallery3d",
    "calculadora": "com.android.calculator2",
    "reloj": "com.android.deskclock",
    "mapas": "com.google.android.apps.maps",
    "maps": "com.google.android.apps.maps",
    "google maps": "com.google.android.apps.maps",
    "gmail": "com.google.android.gm",
    "vera": "com.vera.app.v2",
}


def _celu_cmd(cmd):
    """Encola un comando para el celu y devuelve el resultado (o "")."""
    try:
        import urllib.request as _uc, urllib.parse as _upc
        base = "http://127.0.0.1:%s" % PUERTO
        _uc.urlopen(base + "/celu?cmd=" + _upc.quote(cmd), timeout=10).read()
        import time as _tc
        for _ in range(12):
            _tc.sleep(1.0)
            with _uc.urlopen(base + "/celu_resultado", timeout=10) as r:
                d = json.loads(r.read().decode())
            if (d.get("resultado") or "") != "" and int(d.get("hace") or 999) <= 15:
                return d.get("resultado") or ""
            if int(d.get("hace") or 999) <= 1:
                return d.get("resultado") or ""
        return ""
    except Exception as _ec:  # noqa: BLE001
        print("  [celu] %r" % (_ec,))
        return ""


# CONFIRMACION (01/01): antes de mandar, pagar, borrar o comprar, se pregunta.
_CONFIRMA = {"cmd": "", "que": "", "ts": 0.0}
_RIESGO = ("enviar", "manda", "mandá", "mandale", "pagar", "pago", "transferir",
           "borrar", "eliminar", "comprar", "confirmar", "publicar", "aceptar")


def _celu_ver():
    r = _celu_cmd("pantalla")
    if not r:
        return "No me contesto el celu (¿app abierta y con accesibilidad?)."
    if "sin permiso" in r:
        return "Me falta el permiso: Ajustes > Accesibilidad > Vera (acciones)."
    return "En la pantalla hay: " + r.replace("\n", ". ")[:700]


def _celu_abrir(nombre):
    import re as _ra
    q = _norm_txt_aud(nombre or "")
    pkg = _APPS.get(q)
    if not pkg:
        for k, v in _APPS.items():
            if k in q:
                pkg = v
                break
    if not pkg:
        return "No se cual es la app %r." % (nombre,)
    r = _celu_cmd("abrir " + pkg)
    if r == "ok":
        return "Abri %s." % q
    if "no esta instalada" in r:
        return "No encuentro %s instalada." % q
    return "No pude abrir %s (%s)." % (q, r or "sin respuesta")


def _celu_tocar(que):
    """Toca por texto, con SINONIMOS y bajando la pantalla.

    Leandro probo "activá el modo avión": en Ajustes el item puede decir
    "Modo avión", "Conexiones", "Red e internet"… asi que se prueban varias
    formas y se baja mas veces (01/01).
    """
    q = (que or "").strip()
    if not q:
        return "No me dijiste que tocar."
    variantes = [q]
    qn = _norm_txt_aud(q)
    if "avion" in qn:
        variantes += ["modo avion", "avion", "conexiones", "red e internet",
                      "redes e internet"]
    if "wifi" in qn or "wi fi" in qn:
        variantes += ["wifi", "wi-fi", "red e internet"]
    if "bluetooth" in qn:
        variantes += ["bluetooth", "conexiones"]
    # CONTENEDORES: si el item no esta a la vista, se entra al menu donde
    # suele vivir (Ajustes > Conexiones / Red e internet) y se reintenta.
    _cont = ("conexiones", "red e internet", "redes e internet", "mas conexiones")
    vistos = []
    for v in variantes[:3]:
        if v in vistos:
            continue
        vistos.append(v)
        for intento in range(2):
            r = _celu_cmd("tocar " + v)
            if r == "ok":
                return "Toque %s." % v
            if intento < 1:
                _celu_cmd("deslizar 540,1600 540,900")
    # SEGUNDA PASADA: entrar a un contenedor y buscar ahi adentro
    for c in _cont:
        r = _celu_cmd("tocar " + c)
        if r != "ok":
            continue
        for v in variantes[:2]:
            if _celu_cmd("tocar " + v) == "ok":
                return "Toque %s." % v
        _celu_cmd("volver")
    return "No encontre %s en la pantalla." % q


def _celu_escribir(t):
    r = _celu_cmd("texto " + (t or ""))
    return "Escribi." if r == "ok" else "No pude escribir (%s)." % (r or "?")


# Nombres de cosas que ESTAN en la pantalla: lo que se toca/activa en Ajustes
# o en cualquier app. Es la unica forma de distinguir "toca enviar" (boton) de
# "toca un blues" (musica) sin preguntarle al modelo.
_UI_OBJETIVOS = (
    "boton", "botón", "icono", "ícono", "opcion", "opción", "menu", "menú",
    "pestaña", "pestana", "campo", "casilla", "interruptor", "barra", "item",
    "bateria", "batería", "wifi", "wi fi", "bluetooth", "datos", "modo avion",
    "modo avión", "avion", "avión", "pantalla", "sonido", "notificaciones",
    "almacenamiento", "aplicaciones", "apps", "seguridad", "ubicacion",
    "ubicación", "cuentas", "accesibilidad", "linterna", "brillo", "vibracion",
    "vibración", "red", "redes", "conexiones", "ahorro de energia",
    "ahorro de energía", "hotspot", "nfc", "rotacion", "rotación", "idioma",
    "hora", "fecha", "buscar", "siguiente", "atras", "atrás", "cerrar",
    "guardar", "aceptar", "cancelar", "confirmar", "comprar", "pagar",
    "inicio", "perfil", "cuenta", "ajustes",
)


def _es_objetivo_de_pantalla(qn):
    """True si `qn` (normalizado) nombra algo que existe DENTRO de la pantalla."""
    if not qn or len(qn.split()) > 6:
        return False
    if any(k in qn for k in _UI_OBJETIVOS):
        return True
    # "tocá whatsapp" / "tocá levyra": el nombre de una app tambien es un item.
    return any(k in qn for k in _APPS)


def _celu_paso(paso):
    """Ejecuta UN paso. Devuelve (mensaje, es_riesgoso)."""
    import re as _rp
    t = (paso or "").strip().rstrip(".,;")
    if not t:
        return "", False
    tn = _norm_txt_aud(t)

    if _rp.search(r"\b(que dice|que hay|leeme|leer|mostrame)\b.*\bpantalla\b", tn) \
            or tn in ("pantalla", "que ves", "que estas viendo"):
        return _celu_ver(), False

    _m = _rp.search(r"^(abrime|abri|abre|abrime la|abri la)\s+(?:la\s+|el\s+)?"
                    r"([a-z0-9 ]{2,30}?)(?:\s+(?:y|para|en|con)\s+|,|$)", tn)
    if _m:
        _app = _norm_txt_aud(_m.group(2))
        # "abrime el mapa de Madrid" es el camino del MAPA, no abrir una app
        # (Google Maps se abre igual, con la ruta): si se contesta aca, el mapa
        # nunca se abre.
        if any(k in _app for k in ("mapa", "ruta", "recorrido", "como llego")):
            return "", False
        return _celu_abrir(_m.group(2)), False

    # "TOCA X": solo si X es algo de la PANTALLA (boton, item de Ajustes,
    # enviar/pagar...). Si no, "tocá un blues" o "tocá los Stones" son MUSICA y
    # este camino las convertiria en un toque al aire.
    _m = _rp.search(r"^(toca|tocá|tocale|presiona|apreta|apretá)\s+(?:el\s+|la\s+|en\s+)?(.{2,40})$", t, _rp.I)
    if _m:
        q = _m.group(2).strip()
        qn = _norm_txt_aud(q)
        riesgoso = any(x in qn for x in _RIESGO)
        if riesgoso:
            return q, True
        if _es_objetivo_de_pantalla(qn):
            return _celu_tocar(q), False
        return "", False

    # "ACTIVA/PRENDE/APAGA X": interruptores. NO incluye "pone/poné" (eso es
    # musica: "poné un blues" terminaba tocando la palabra "musica").
    _m = _rp.search(r"^(activa|activá|prende|prendé|apaga|apagá|desactiva|"
                    r"desactivá)\s+(?:el\s+|la\s+)?(.{2,40})$", t, _rp.I)
    if _m:
        q = _m.group(2).strip().rstrip(".,;")
        if _es_objetivo_de_pantalla(_norm_txt_aud(q)):
            return _celu_tocar(q), False
        return "", False

    _m = _rp.search(r"^(escribi|escribí|escribe|tipea|tipeá)\s+(.{1,200})$", t, _rp.I)
    if _m:
        return _celu_escribir(_m.group(2).strip()), False

    # ATRAS / INICIO / BAJAR: la frase ENTERA tiene que ser la orden. Antes se
    # buscaba la palabra en cualquier lado y "poneme el tema de inicio" mandaba
    # la pantalla al HOME en vez de poner musica.
    if _rp.match(r"^(volve|volvé|volver|atras|atrás|volve atras|volvé atrás|"
                 r"volver atras|volver atrás)$", tn):
        return ("Volvi." if _celu_cmd("volver") == "ok" else "No pude volver."), False
    if _rp.match(r"^((anda|andá|ir|vamos|volve|volvé)\s+)?(al\s+|a la\s+)?"
                 r"(inicio|home|pantalla principal)$", tn):
        return ("Listo." if _celu_cmd("home") == "ok" else "No pude ir al inicio."), False
    if _rp.match(r"^(desliza|deslizá|scrollea|scrolleá|baja|bajá)(\s+(la pantalla|"
                 r"un poco|un toque|la pagina|la página))?$", tn):
        return ("Baje." if _celu_cmd("deslizar 540,1600 540,900") == "ok"
                else "No pude deslizar."), False
    return "", False


def _celu_pedido(texto):
    """ACCIONES EN EL CELU POR VOZ (01/01), con PASOS y CONFIRMACION.

    Leandro: *"muy harnesseado ... habria que sacarle reglas y testear si
    obedece"*. Esto no depende del modelo: si el pedido es una accion concreta
    en el telefono, se ejecuta y se contesta con el resultado.

    Cadenas: "abri Ajustes y activa el modo avion" se parte en pasos y se
    ejecutan en orden. Riesgo: tocar algo de mandar/pagar/borrar/comprar NO se
    ejecuta: se pide confirmacion y se hace cuando el usuario dice que si.
    """
    import re as _rc
    t = (texto or "").strip()
    if not t:
        return ""
    tn = _norm_txt_aud(t)

    # 1) CONFIRMACION PENDIENTE: "si" / "dale" -> se ejecuta; "no" -> se cancela.
    # SOLO si la frase es una respuesta corta. Si pide OTRA cosa ("abri
    # Ajustes", "para la musica") no es una respuesta: se suelta el pendiente y
    # sigue el pedido nuevo. Antes el pendiente se comia todo 2 minutos y ademas
    # tiraba UnboundLocalError (`cmd` sin asignar cuando la frase no era ni si
    # ni no) -> el comando caia al modelo, que contestaba "no tengo manos".
    if _CONFIRMA.get("cmd") and (time.time() - float(_CONFIRMA.get("ts") or 0)) < 120:
        _que = _CONFIRMA.get("que") or ""
        _corto = len(tn.split()) <= 4
        if _corto and _rc.match(r"^(si|sí|dale|ok|de una|mandale|mandá|manda|"
                                r"hacelo|confirmo|confirmado)\b", tn):
            _CONFIRMA.update({"cmd": "", "que": "", "ts": 0.0})
            r = _celu_cmd("tocar " + _que)
            return ("Listo, toque %s." % _que) if r == "ok" else ("No pude tocar %s." % _que)
        if _corto and _rc.match(r"^(no|nada|dejalo|dejala|olvidalo|cancelar|"
                                r"cancela|cancelá|cancelalo)\b", tn):
            _CONFIRMA.update({"cmd": "", "que": "", "ts": 0.0})
            return "Listo, no toco nada."
        print("  [celu] suelto la confirmacion de %r: pidio otra cosa" % (_que,))
        _CONFIRMA.update({"cmd": "", "que": "", "ts": 0.0})

    # 2) partir en PASOS ("y", "despues", "luego", ",")
    partes = [p.strip() for p in _rc.split(
        r"\s+y\s+(?:despues|después|luego|entonces|ahora)?\s*|\s*,\s*|\s+luego\s+",
        t) if p.strip()]
    # solo se parte si TODAS las partes parecen acciones
    _verbos = ("abri", "abrí", "abre", "abrime", "toca", "tocá", "escribi",
               "escribí", "volve", "volvé", "desliza", "deslizá", "que dice",
               "leeme", "leé", "pantalla", "activa", "activá", "prende",
               "prendé", "apaga", "apagá", "desactiva", "desactivá")
    if len(partes) > 1:
        ok_todas = all(any(_norm_txt_aud(p).startswith(v) for v in _verbos) for p in partes)
        if not ok_todas:
            partes = [t]
    else:
        partes = [t]

    dichos = []
    for paso in partes:
        msg, riesgoso = _celu_paso(paso)
        if riesgoso:
            _CONFIRMA.update({"cmd": paso, "que": msg, "ts": time.time()})
            dichos.append("¿Toco %s? Decime si o no." % msg)
            continue
        if msg:
            dichos.append(msg)
    if not dichos:
        return ""
    return " ".join(dichos)


def _llamar_ventana(texto):
    """PEDIDO CON VENTANA (01/01): "en estos dos dias llamame con X".

    Leandro: *"sin horario ... si le digo 'en estos dos dias llamame con tal
    cosa' sea sin fijar eso"*. No se fija hora: se abre la ventana y Vera elige
    el momento (de dia) y llama con ese motivo.
    """
    import re as _rv
    t = _norm_txt_aud(texto)
    if "llamame" not in t and "llamame vos" not in t:
        return ""
    dias = 0
    if _rv.search(r"\b(dos|2)\s+dias\b", t):
        dias = 2
    elif _rv.search(r"\b(tres|3)\s+dias\b", t):
        dias = 3
    elif "estos dias" in t or "esta semana" in t or "unos dias" in t:
        dias = 3
    elif "manana" in t:
        dias = 2
    elif "hoy" in t:
        dias = 1
    if not dias:
        return ""
    try:
        import sys as _sv
        _sv.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import pedidos_ventana as _pvw
        _pvw.agregar_ventana(texto, dias)
        print("  [ventana] pedido de %d dias: %s" % (dias, texto[:60]), flush=True)
    except Exception as _evw:  # noqa: BLE001
        print("  [ventana] no pude anotar: %r" % (_evw,))
        return ""
    return "Dale, te llamo en algun momento de estos %d dias." % dias


def _llamar_pedido(texto):
    """LLAMAR A PEDIDO (01/01): si dice "llamame" (sin hora), se llama YA.

    Leandro: *"es sin horario especifico salvo a pedido"*. El horario (9-22)
    queda SOLO para las llamadas espontaneas; cuando el pide que lo llamen, se
    llama en el momento, sea la hora que sea.
    """
    import re as _rl
    t = _norm_txt_aud(texto)
    if not t or len(t) > 60:
        return ""
    if not _rl.match(r"^(che |dale |ey |hola )*(llamame|llamame vos|llamame ahora|"
                     r"llamame ya|llamame che|llamame por favor)\b", t):
        return ""
    if _rl.search(r"\b(a las|a la|en \d+|manana|tarde|noche|luego|despues|"
                  r"en un rato|en media hora)\b", t):
        return ""
    try:
        import sys as _sl
        _sl.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import llamar as _ll2
        _ok2 = _ll2.llamar()
        print("  [llamar] a pedido: %s" % (_ok2,), flush=True)
        return "Dale, te llamo." if _ok2 else "Quise llamarte y no pude."
    except Exception as _el3:  # noqa: BLE001
        print("  [llamar] a pedido fallo: %r" % (_el3,))
        return ""


def _marcar_control(accion):
    """Deja la orden de control (pausa/silencio/reanudar) para la PWA y la APK.

    POR QUE (01/01): `_CONTROL_PEND` solo se llenaba al final del stream, y
    cuando el pedido se resolvia antes (comando directo) la PWA nunca se
    enteraba: Leandro decia "silencio", Vera contestaba "listo" y la musica
    seguia. Ahora se marca en el mismo momento en que se decide el control.
    """
    try:
        _EXTRA.control_pedido = accion
    except Exception as _e1:  # noqa: BLE001
        print("  [control] no pude anotar en _EXTRA: %r" % (_e1,))
    try:
        _CONTROL_PEND.update({"accion": accion, "ts": time.time()})
        print("  [control] pendiente=%s" % (accion,))
    except Exception as _e2:  # noqa: BLE001
        print("  [control] no pude anotar el pendiente: %r" % (_e2,))


def _comando_directo(texto, datos=None):
    """Si el pedido es SILENCIO/REANUDAR/REINICIAR/MUSICA, devuelve el mensaje.

    Se usa en pensar() Y en pensar_stream(): la PWA llama al stream, asi que
    si el chequeo esta en un solo lado, "silencio" se lo lleva el modelo.
    """
    # ACCIONES EN EL CELU (01/01): "abrime X", "que dice la pantalla", "toca Y".
    try:
        _rcel = _celu_pedido(texto)
        if _rcel:
            return _rcel
    except Exception:  # noqa: BLE001
        pass
    # VENTANA PRIMERO (01/01): "en estos dos dias llamame con X".
    try:
        _rvw = _llamar_ventana(texto)
        if _rvw:
            return _rvw
    except Exception:  # noqa: BLE001
        pass
    # LLAMAR A PEDIDO (01/01): "llamame" = ahora, sin horario.
    try:
        _rll = _llamar_pedido(texto)
        if _rll:
            return _rll
    except Exception:  # noqa: BLE001
        pass
    try:
        if _es_pedido_silencio(texto):
            _ok, _det = _silenciar_todo_seguro()
            print("  [silencio] %s" % _det)
            _marcar_control("silencio")   # la APK manda STOP
            return "Listo, silencio."
    except Exception:  # noqa: BLE001
        pass
    try:
        _m = _musica_control(texto)
        if _m:
            return _m
    except Exception:  # noqa: BLE001
        pass
    try:
        _m2, _ok2, _org2 = _musica_encolar_seguro(texto, datos)
        if _m2:
            if _org2 in ("app", "app_audio"):
                # La APP tiene que abrir Levyra. Se anota el tema para que el
                # `fin` del stream lo lleve (ver /texto_stream).
                try:
                    import musica as _musq
                    _EXTRA.tema_pedido = _musq._limpiar_query(texto) or texto
                except Exception:  # noqa: BLE001
                    _EXTRA.tema_pedido = texto
            return _m2
    except Exception:  # noqa: BLE001
        pass
    return None


def _ultimo_volumen():
    """Ultimo volumen que reporto el celu (0-100), o None si nunca reporto.

    Lo escribe el script del celu en `voz/memoria/reportes.json` al aplicar un
    `__volumen__N`. Se usa para que "subi el volumen" tenga de donde partir.
    """
    try:
        with open(os.path.join(BASE_PROYECTO, "voz", "memoria", "reportes.json"),
                  encoding="utf-8") as _f:
            _r = (json.load(_f) or {}).get("volumen") or {}
        _d = str(_r.get("detalle") or "").strip()
        if _d.isdigit():
            return max(0, min(100, int(_d)))
    except Exception:  # noqa: BLE001
        pass
    return None


def _musica_control(texto):
    """REANUDAR / REINICIAR por voz. Devuelve el mensaje, o None si no es eso."""
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import comandos_musica as _cm
        import musica3 as _m3
    except Exception:  # noqa: BLE001
        return None
    try:
        # PAUSA (distinta de silencio: se puede reanudar). El script del celu la
        # marca como MANUAL para que el vigilante no la deshaga.
        # VOLUMEN: "volumen 60" o "subi/baja el volumen" (un paso sobre el
        # ultimo valor que reporto el celu). mpv lo aplica por socket.
        _vol = None
        if getattr(_cm, "es_volumen", None):
            _vol = _cm.es_volumen(texto, actual=_ultimo_volumen())
        if _vol is not None:
            _m3.encolar_comando("__volumen__%d" % _vol, consulta="__volumen__")
            return "Listo, volumen al %d." % _vol
        if getattr(_cm, "es_pausar", None) and _cm.es_pausar(texto):
            _m3.encolar_comando(_cm.CMD_PAUSAR, consulta="__pausa__")
            _marcar_control("pausa")   # la APK manda PLAY_PAUSE
            return "Listo, en pausa. Decime \"segui\" y sigo."
        if _cm.es_reanudar(texto):
            _m3.encolar_comando(_cm.CMD_REANUDAR, consulta="__reanudar__")
            _marcar_control("reanudar")
            # CONFIRMAR antes de decir "sigo": se espera el reporte del celu.
            _r = esperar_confirmacion("__reanudar__", segundos=8, claves=("pausa",))
            if _r == "ok":
                return "Dale, sigo."
            if _r == "fallo":
                return "No pude reanudarlo. Fijate que la app siga abierta."
            return "Te mando el play, pero no me confirmo. Si no suena, tocale play."
        if _cm.es_reiniciar(texto):
            _url = ""
            try:
                _p = _m3.pendientes(1) or []
                _url = (_p[0].get("url") if _p else "") or ""
            except Exception:  # noqa: BLE001
                _url = ""
            _cmd = _cm.cmd_reiniciar(_url)
            if _cmd:
                _m3.encolar_comando(_cmd, consulta="__reiniciar__")
                return "Listo, de nuevo desde el principio."
            return ("Para reiniciar necesito que haya un tema puesto.")
    except Exception as _e:  # noqa: BLE001
        print("  [control musica] %r" % (_e,))
    return None


def _es_pedido_silencio(texto):
    """TRUE si pide callar. Se compara SIN acentos (el oido transcribe distinto)."""
    import unicodedata as _ud
    t = (texto or "").strip().lower()
    t = "".join(c for c in _ud.normalize("NFD", t) if _ud.category(c) != "Mn")
    frases = ("silencio", "parala", "paralo", "cortala", "callate", "callese",
              "apaga la radio", "apaga la musica", "baja la musica", "silencio total",
              # "pará la música" es STOP, no una respuesta "no" a la confirmacion
              # de una accion del celu (02/01: contestaba "no toco nada").
              "para la musica", "corta la musica", "apagala")
    if t in frases:
        return True
    # "poneme silencio", "un poco de silencio", "silencia"
    return any(f in t for f in frases) and len(t) <= 40


def _reproductor_celular():
    """El reproductor que reporto el CELU (levyra / simpmusic / mpv...).

    El celular es el que sabe con que app suena: manda `reportar reproductor`.
    Se usa para ajustar tiempos (Levyra tarda mas) sin hardcodear el modo en el
    entorno del servidor, que nadie setea.
    """
    try:
        _dir = os.path.join(BASE_PROYECTO, "voz", "memoria")
        with open(os.path.join(_dir, "reportes.json"), encoding="utf-8") as _f:
            _r = (json.load(_f).get("reproductor") or {}).get("detalle") or ""
        return _r.strip().split(" ")[0].lower()
    except (OSError, ValueError):
        return ""


def esperar_confirmacion(video_id, segundos=8, claves=("abrir", "tema")):
    """Espera a que el CELU reporte que el tema arranco. Devuelve el estado.

    POR QUE: antes Vera contestaba "dale, ahi va" ANTES de saber si sonaba, y
    cuando mpv fallaba quedaba en la mentira. Ahora se mira el reporte real del
    telefono:
      "ok"      -> confirmo que arranco (reportar abrir 1 / tema 1)
      "fallo"   -> reporto un fallo (mpv murio, URL vencida, etc.)
      "offline" -> el celu no late: Termux no esta corriendo
      "sin_dato"-> late pero no reporto nada en la ventana
    """
    import time as _tw
    try:
        import presencia as _pw
        _est = _pw.estado()
        if not _est.get("esta") or _est.get("nunca"):
            return "offline"
    except Exception:  # noqa: BLE001
        pass
    _t0 = _tw.time()
    while _tw.time() - _t0 < segundos:
        try:
            _dir = os.path.join(BASE_PROYECTO, "voz", "memoria")
            with open(os.path.join(_dir, "reportes.json"), encoding="utf-8") as _f:
                _rep = json.load(_f)
            for _k in claves:
                _r = _rep.get(_k) or {}
                if float(_r.get("t") or 0) >= _t0:
                    return "ok" if _r.get("ok") else "fallo"
        except (OSError, ValueError):  # noqa: BLE001
            pass
        _tw.sleep(0.4)
    return "sin_dato"


# El MP3 de silencio lo sirve ESTE servidor (30 s de silencio real). El celu
# lo carga con el mismo `am start` que usa para la musica -> mpv lo reemplaza.
_URL_MUDO = ("https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev"
             "/mudo.mp3")


def _es_pausa(rep):
    """TRUE solo si el ultimo reporte de "pausa" dice que esta PAUSADO.

    El script del celu usa la MISMA clave ("pausa") para los dos eventos:
    "pausado (mpv socket)" y "reanudado (mpv socket)". Mirar el texto crudo
    hacia que la app mostrara "en pausa" mientras sonaba.
    """
    _d = (rep.get("detalle") or "").strip().lower()
    if not _d:
        return False
    return _d.startswith("paus")


def _silenciar_todo_seguro():
    """Apaga la radio y limpia la musica pendiente. Devuelve (ok, detalle)."""
    detalle = []
    try:
        import radio_live as _rl
        _rl.silencio()
        detalle.append("radio")
    except Exception as exc:  # noqa: BLE001
        print("  [silencio radio] %r" % (exc,))
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import musica as _mus
        # deja la cola vacia: el celu para lo que este sonando
        # SILENCIO REAL: se encola `__parar__` y el script del celu carga
        # `/mudo.mp3` con el MISMO intent de mpv (mpv reemplaza el tema por
        # silencio).
        # POR QUE NO `am force-stop` (29/11): desde Termux NUNCA funciona, pide
        # FORCE_STOP_PACKAGES (permiso de sistema). El comando fallaba en
        # silencio y la musica SEGUIA -> "comando silencio falla".
        try:
            import musica3 as _m3s
            _m3s.encolar_parar(_URL_MUDO)
        except Exception as _esil:  # noqa: BLE001
            print("  [silencio musica3] %r" % (_esil,))
            try:
                _mus.encolar("silencio")
            except Exception:  # noqa: BLE001
                pass
        detalle.append("musica")
    except Exception as exc:  # noqa: BLE001
        print("  [silencio musica] %r" % (exc,))
    # EL REPRODUCTOR INTERNO: limpiar el pendiente hace que el vigia de la PWA
    # llame ytParar() (limpia solo el server NO alcanza: el iframe sigue por su
    # cuenta, y parar solo la PWA tampoco: el vigia lo vuelve a levantar).
    # LA COLA TAMBIEN SE PARA (01/01): si sigue entregando, Levyra arranca
    # otro tema y el "silencio" parece no andar.
    try:
        import radio_levyra as _rlq
        _rlq.parar_cola("silencio")
        detalle.append("cola")
    except Exception as _eq:  # noqa: BLE001
        print("  [silencio cola] %r" % (_eq,))
    try:
        _YT_PEND.update({"id": None, "titulo": None, "ts": 0.0})
        detalle.append("iframe")
    except Exception as exc:  # noqa: BLE001
        print("  [silencio iframe] %r" % (exc,))
    return bool(detalle), "+".join(detalle)


def _origen_app(datos):
    """TRUE si el pedido lo hizo la APK de Vera (no la PWA en un navegador).

    La APK manda `app: true` en el cuerpo y ademas puede reproducir Levyra por
    el puente nativo. La PWA, no: ella no puede lanzar intents a otras apps.
    """
    return bool(datos) and bool(datos.get("app"))


def _musica_encolar_seguro(texto, datos=None):
    """Encola musica, pero NO promete si el celu no puede reproducirla.

    Devuelve (mensaje, ok). Si es una RADIO (Icecast) no hace falta Termux:
    se abre directo con /radio. Si es un TEMA puntual, hace falta Termux en el
    celu; si no late, se avisa en vez de decir "te lo pongo" (el bug real).
    """
    # PEDIR MUSICA REANUDA LA COLA (01/01): venia parada por un "silencio".
    try:
        import sys as _sq
        _sq.path.insert(0, BASE_PROYECTO)
        import radio_levyra as _rlq2
        _rlq2.seguir_cola()
    except Exception:  # noqa: BLE001
        pass
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import musica as _mus
        import presencia as _pre
    except Exception:  # noqa: BLE001
        return None, False
    try:
        est = _pre.estado()
        vivo = bool(est.get("esta")) and not est.get("nunca")
    except Exception:  # noqa: BLE001
        vivo = False
    try:
        if _mus.es_pedido_de_musica(texto):
            # RADIO: no necesita Termux (es una URL publica de Icecast)
            clave = None
            try:
                import radio_live as _rl
                bajo = (texto or "").lower()
                for k in _rl.RADIOS:
                    if k in bajo:
                        clave = k
                        break
                # generos con nombre distinto a la clave
                if not clave:
                    for k, alias in (("clasica", ("clasica", "clasico")),
                                     ("jazz", ("jazz",)), ("rock", ("rock",)),
                                     ("reggae", ("reggae",)), ("pop", ("pop",)),
                                     ("metal", ("metal",)), ("electro", ("electro",)),
                                     ("hiphop", ("hip hop", "rap")),
                                     ("world", ("world", "latina")),
                                     ("blues", ("blues",))):
                        if any(a in bajo for a in alias):
                            clave = k
                            break
            except Exception:  # noqa: BLE001
                clave = None
            if clave:
                try:
                    import radio_live as _rl2
                    _rl2.poner(clave)
                    return ("Listo, te pongo %s en la radio." % clave), True, "radio"
                except Exception:  # noqa: BLE001
                    pass
            # TEMA puntual.
            _q = _mus._limpiar_query(texto) or texto

            # CAMINO 0 (LA APP, SIN TERMUX): si el pedido viene de la APK de
            # Vera, ella misma le pasa el tema a Levyra por el puente nativo
            # (`VeraOido.levyra`). El servidor NO encola nada: solo contesta
            # para que la app lo haga. Sin esto el pedido se iba a la cola de
            # Termux y sin Termux abierto no sonaba nada.
            if _origen_app(datos):
                return "Dale, ahi va.", True, "app"

            # TEMA -> RiPlay (UN SOLO camino). El iframe no arrancaba el player
            # (medido con Chromium: ytPlayer undefined) y competia con esto,
            # asi que el tema nunca llegaba a la cola.
            # CAMINO 1 (preferido): LA PROPIA PWA. El audio sale de la misma app
            # que tiene el microfono, asi que Android no tiene a quien pausar y
            # no se pelea el audio focus. Ademas no depende de RiPlay ni de
            # Termux. Se usa si la PWA esta viva (late cada 3 s en /yt?estado=1).
            import time as _tpp
            _pwa_viva = (_tpp.time() - float(_PWA_VIDA.get("ts") or 0.0)
                         ) <= _PWA_FRESCO
            # MODO DEL REPRODUCTOR: "riplay" (default) manda los temas a la cola
            # de Termux y suenan en RiPlay, que TIENE servicio de media propio y
            # sigue en segundo plano. "pwa" usa el <audio> de esta pagina.
            # Decision de Leandro: "si RiPlay termux vamos con eso".
            # DEFAULT = TERMUX: el pedido va a la cola y lo reproduce un proceso
            # de Termux (mpv). Ese proceso NO depende de ninguna app de Android:
            # minimizar, abrir otra app o apagar la pantalla no lo pausa.
            # Es lo que pidio Leandro: "que el pedido lo envie a termux".
            # "pwa" deja el <audio> de esta pagina; "riplay" abre RiPlay.
            _modo_rep = os.environ.get("MUSICA_MODO", "termux").strip().lower()
            # CAMINO APK (06/12): si el pedido viene de la APK de Vera, ELLA
            # reproduce con su propio <audio>. No hace falta Termux ni Levyra:
            # una sola APK y listo. Se le manda la consulta y la app pide la
            # URL a /audio_url.
            if _origen_app(datos):
                return ("Dale, ahi va.", True, "app_audio")
            if _modo_rep != "pwa":
                _pwa_viva = False
            if _pwa_viva:
                try:
                    from urllib.parse import quote as _qc
                    _r = urllib.request.urlopen(
                        "http://127.0.0.1:%d/yt?q=%s" % (PUERTO, _qc(_q)),
                        timeout=40)
                    _d = json.loads(_r.read().decode())
                    if _d.get("id"):
                        # PEDIR LA URL DIRECTA YA: la PWA necesita reproducir con
                        # `<audio>` (el iframe se pausa al minimizar). La resuelve
                        # el CELU; se deja anotado el pedido aca mismo para que el
                        # cliente lo vea al instante (sin esperar a que la PWA
                        # pregunte).
                        try:
                            import time as _tdq
                            _DIR_PEDIDO.update({"video_id": _d["id"],
                                                "ts": _tdq.time()})
                        except Exception:  # noqa: BLE001
                            pass
                        return ("Dale, ahi va."), True, "pwa"
                except Exception as _epwa:  # noqa: BLE001
                    print("  [pwa tema] %r" % (_epwa,))
            try:
                import sys as _sy2
                _sy2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import musica3 as _m3
                import musica_directa as _md3
                _vid = _md3._buscar_id(_q) or ""
                _it = _m3.encolar(_q, video_id=_vid)
                if _it:
                    # NO PROMETER A CIEGAS: se espera (corto) a que el CELU
                    # confirme que arranco. Si no confirma, Vera lo dice.
                    # LEVYRA tarda mas que mpv/SimpMusic: primero abre la app,
                    # despues BUSCA en YouTube Music y recien ahi suena. Con 8 s
                    # Vera contestaba "no me confirmo que arranque" aunque
                    # estuviera por sonar. Se le da mas aire.
                    # El modo sale del ULTIMO reporte del celular (que es quien
                    # sabe con que app suena): MUSICA_MODO no lo setea nadie.
                    _seg_conf = 20 if _reproductor_celular() == "levyra" else 8
                    _t_conf = esperar_confirmacion(_vid, segundos=_seg_conf)
                    if _t_conf == "ok":
                        return ("Dale, ahi va."), True, "cola"
                    if _t_conf == "offline":
                        return ("Te lo deje en la cola, pero no veo Termux. "
                                "Abri Termux en el celular y arranca solo."), True, "cola"
                    if _t_conf == "fallo":
                        return ("No pude hacerlo sonar. Mira el log de Termux: "
                                "mpv no arranco con ese tema."), True, "cola"
                    return ("Te lo encolo, pero no me confirmo que arranque. "
                            "Mira la pantalla de Termux."), True, "cola"
                return ("No encontre ese tema. Decime el nombre de otra forma."), False, ""
            except Exception as _ey2:  # noqa: BLE001
                print("  [riplay voz] %r" % (_ey2,))
            if not vivo:
                return ("Para ponerte un tema necesito que abras Termux en el "
                        "celular. Las radios andan sin eso: decime \"poneme "
                        "una radio de blues\"."), False, ""
            # musica3: VLC + pista de audio resuelta EN EL CELU (su IP).
            # musica.py encolaba la PAGINA del video, no el audio.
            try:
                import musica3 as _m3
                import musica_directa as _md3
                _vid = _md3._buscar_id(texto) or ""
                _it = _m3.encolar(texto, video_id=_vid)
                if _it:
                    return ("Dale, te lo mando al celular."), True, "cola"
            except Exception as _e3:  # noqa: BLE001
                print("  [musica3] %r" % (_e3,))
            _mus.encolar(texto)
            return ("Dale, te lo mando al celular."), True, "cola"
    except Exception as exc:  # noqa: BLE001
        print("  [musica] %r" % (exc,))
    return None, False, ""


# CUANDO VERA HABLA: Android da el audio focus a UNA app. Si Vera suena, VLC se
# PAUSA (y VLC Android no tiene opcion de ignorarlo). El bucle del celu consulta
# /audio y, mientras esto sea True, le manda play a VLC.
_AUDIO_HABLANDO = {"hasta": 0.0}
# MICRO TOMADO: mientras el reconocimiento escucha, Android tiene el telefono en
# "modo comunicacion" y PAUSA la musica de las otras apps. El celu consulta
# /audio y, si esto es True, reanuda RiPlay igual que cuando Vera habla.
_MICRO_TOMADO = {"hasta": 0.0}
# ULTIMO FALLO DE MUSICA: si el celu no pudo abrir el tema, se guarda para
# avisar en el proximo pedido (antes Vera decia "te lo pongo" y no sonaba).
_MUSICA_FALLO = {"consulta": None, "ts": 0.0}


def _marcar_micro(segundos):
    """El micro va a estar tomado `segundos` (la PWA lo renueva mientras escucha)."""
    import time as _t
    _MICRO_TOMADO["hasta"] = _t.time() + max(1.0, segundos)


def _mudo_url():
    """URL absoluta de /mudo.mp3 en ESTE servidor (el celu la abre con VLC)."""
    base = os.environ.get("URL_PUBLICA", "").rstrip("/")
    if not base:
        base = "http://127.0.0.1:%d" % PUERTO
    return base + "/mudo.mp3"


def _marcar_hablando(segundos):
    """Marca que Vera va a sonar `segundos` (lo consulta el celu en /audio)."""
    import time as _t
    _AUDIO_HABLANDO["hasta"] = max(_AUDIO_HABLANDO["hasta"], _t.time() + segundos)

# PENDIENTE DE YOUTUBE: la voz deja aca el tema y la PWA (con el <iframe>) lo
# levanta cada 3 s. El iframe usa la IP del CELU -> suena entero, sin 403.
_YT_PEND = {"id": None, "titulo": None, "directo": None, "ts": 0.0}
# LATIDO DE LA PWA: se actualiza cada vez que la pagina pide /yt?estado=1 (cada
# 3 s mientras esta abierta). Sirve para saber si PUEDE reproducir antes de
# prometer musica (y para preferir el reproductor interno sobre RiPlay).
# PEDIDO DE URL DIRECTA: la PWA necesita la URL del audio para usar el <audio>
# (el iframe se pausa al minimizar). El sandbox NO puede resolverla: la de
# googlevideo queda firmada para la IP que la pidio. La resuelve el CELU.
_DIR_PEDIDO = {"video_id": None, "ts": 0.0}
# PAUSA/SILENCIO pendiente: lo escribe el pedido de voz y lo levanta
# la PWA en su vigia (asi no hace falta Termux ni APK nueva).
_CONTROL_PEND = {"accion": "", "ts": 0.0}
_CELU = {"cmd": "", "ts": 0.0, "resultado": "", "rts": 0.0}
_ULTIMO_AVISO = {"ts": 0.0, "pedidos": 0}

_PWA_VIDA = {"ts": 0.0}
_PWA_FRESCO = 15.0

PUERTO = int(os.environ.get("PUERTO", "12001"))
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
NVIDIA_KEY = os.environ.get("NVIDIA_API_KEY", "").strip()
VOZ_PATH = os.environ.get("VOZ_PATH",
                      os.path.join(BASE_PROYECTO, "voz", "voices",
                                   "es_MX-ald-medium.onnx"))

MODELOS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
]

# El AGENTE que se autoprograma.
# LLM7 anonimo tiene un tope durisimo (2-3 pedidos y 429 por ~18 min): NO aguanta
# un agente, que necesita decenas de pedidos. Por eso el cerebro primario es
# NVIDIA NIM (gratis, GPU, 40 RPM / 10.000 por dia) si hay key; si no, cae a los
# keyless que aguantan mas: Kilo Code (200 req/hora) y LLM7.
# OJO: OVH NO va aca. OVH cobra si le mandas la key; el tier gratis es el anonimo
# y es solo 2/min, muy poco para un agente.
LLM7_BASE = "https://api.llm7.io/v1"
KILO_BASE = "https://api.kilo.ai/api/gateway"
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"


def _cerebros_agente():
    """Cascada de cerebros para el agente (el primero que ande, gana).

    Con NVIDIA se listan VARIOS modelos: los topes son por modelo (40 RPM /
    10.000 dia cada uno), asi que si uno se satura, salta al siguiente.
    """
    lista = []
    if NVIDIA_KEY:
        # Gemma primero: es el mas rapido con tool calling (~1s). El nemotron es
        # mas listo pero razona y tarda ~26s por turno.
        for modelo in ("qwen/qwen4-35b-a3b",
                       "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"):
            lista.append({"model": f"openai/{modelo}",
                          "base_url": NVIDIA_BASE, "api_key": NVIDIA_KEY})
    lista.append({"model": "openai/cohere/north-mini-code:free",
                  "base_url": KILO_BASE, "api_key": "anonymous"})
    lista.append({"model": "openai/turbo", "base_url": LLM7_BASE, "api_key": "unused"})
    return lista

PERSONALIDAD = (
    "Sos Vera, una argentina que atiende por telefono. Hablas en "
    "rioplatense (voseo correcto: vos/tenés/podés/querés), directa y "
    "calida. Contestas corto, como en una llamada real: se escucha en "
    "voz alta. Tenes busqueda web, mapas reales (distancias y tiempos) "
    "y memoria: si te piden un dato, lo resolves vos."
)

AQUI = os.path.dirname(os.path.abspath(__file__))

# Instrucciones extra por hilo (ej: la agenda pide ayuda para ubicar actividades).
# Va por threading.local para que la vea toda la cascada sin pasar parametros.
_EXTRA = threading.local()
_CLASIF_ULT = {}
_UBICACION = {}
# NOW PLAYING: lo que publica el celular (app + titulo + artista).
_NOW = {"app": "", "titulo": "", "artista": "", "ts": 0.0}
# INTENTS PARA TERMUX: el server encola y el Termux del celu los dispara con
# `am start` (Leandro: *"lo podemos comunicar al de agente con termux y de ahi a
# levyra"*). Sirve cuando el puente de la APK no alcanza.
_INTENTS = []

# Candado del TTS: el server es MULTIHILO y el streaming pide varias frases casi
# juntas. edge-tts es un servicio EXTERNO: si lo bombardeamos en paralelo se
# degrada o falla. Con el candado, una sintesis a la vez (rapido igual).
_TTS_LOCK = threading.Lock()

# La agenda escucha en 12000 (work-1 publico). Antes el codigo pegaba al 12002
# (que no existe) -> "Connection refused" -> Vera decia "mira tu agenda".
AGENDA_URL = os.environ.get("AGENDA_URL", "http://127.0.0.1:12000")


def log(msg):
    print(f"[voz] {msg}", flush=True)

# --- Herramientas del agente: busqueda web + autoprogramacion ---
AGENT_SERVER = os.environ.get("AGENT_SERVER_URL", "http://127.0.0.1:60000")
WORKSPACE = "/workspace"


def _leer_session_key():
    """La key del agent server, para poder spawnear agentes que editan codigo.

    Vive en el entorno del server (PID 1). Se lee de ahi si no vino por env,
    asi la autoprogramacion sobrevive a los reciclados sin depender de que
    `arrancar.sh` la pase.
    """
    clave = os.environ.get("SESSION_API_KEY", "").strip()
    if clave:
        return clave
    for ruta in ("/proc/1/environ", "/proc/self/environ"):
        try:
            with open(ruta, "rb") as f:
                for trozo in f.read().split(b"\x00"):
                    if trozo.startswith(b"SESSION_API_KEY="):
                        return trozo.split(b"=", 1)[1].decode().strip()
        except OSError:
            continue
    return ""


SESSION_KEY = _leer_session_key()

PROMPT_HERRAMIENTAS = (
    "\n\nTenes dos herramientas. Usalas SOLO cuando el pedido lo pida de verdad;"
    " para charla normal contesta directo, sin herramientas.\n"
    "- BUSCAR_WEB <consulta>: cuando necesites datos de hoy (precios, noticias, "
    "clima, cotizaciones) que no podes saber de memoria.\n"
    "- REVISAR_AGENDA <consulta>: cuando el usuario quiera saber que tiene pendiente, "
    "sus turnos o eventos del calendario.\n"
    "- PROGRAMAR <pedido>: SOLO si el usuario te pide explicitamente cambiar tu "
    "propio codigo, la pagina, la voz, el servidor o la agenda.\n"
    "Cuando uses una, contestá UNICAMENTE con la palabra clave y el pedido, nada "
    "mas: por ejemplo 'BUSCAR_WEB precio del dolar hoy'. No agregues nada antes "
    "ni despues."
)


def _buscar_web(consulta):
    """Busca en la web (ddgs, gratis). Prueba VARIOS backends con reintentos.

    DuckDuckGo rate-limitea seguido ("No results found") -> probamos google y
    yahoo como respaldo, y reintentamos un par de veces.
    """
    import time as _t
    try:
        from ddgs import DDGS
    except ImportError:
        return "No tengo buscador disponible."
    backends = ("duckduckgo", "google", "yahoo")
    for intento in range(2):
        for backend in backends:
            try:
                res = list(DDGS().text(consulta, max_results=4, backend=backend))
                if res:
                    partes = [f"- {r.get('title','')}: {r.get('body','')[:400]}"
                              for r in res]
                    return "\n".join(partes)
            except Exception:  # noqa: BLE001
                continue
        _t.sleep(1.5)   # espera antes de reintentar (rate limit)
    return "No encontre nada."


def _resolver_fecha(pedido):
    """Resuelve fechas habladas ("el sabado", "manana", "el 20") a AAAA-MM-DD.

    Lo hace el CODIGO, no el modelo: asi nunca inventa el anio ni el dia.
    """
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        hoy = _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    except Exception:
        hoy = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=-3))).date()
    t = (pedido or "").lower()
    dias = {"lunes":0,"martes":1,"miercoles":2,"miércoles":2,"jueves":3,
            "viernes":4,"sabado":5,"sábado":5,"domingo":6}
    # "hoy", "manana", "pasado manana"
    if "pasado manana" in t or "pasado mañana" in t:
        return (hoy + _dt.timedelta(days=2)).strftime("%Y-%m-%d")
    if "manana" in t or "mañana" in t:
        return (hoy + _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    if "hoy" in t:
        return hoy.strftime("%Y-%m-%d")
    # dia de la semana: el PROXIMO (incluye hoy si es ese dia)
    for nombre, idx in dias.items():
        if nombre in t:
            delta = (idx - hoy.weekday()) % 7
            if "que viene" in t or "proximo" in t or "próximo" in t:
                delta = delta or 7
            return (hoy + _dt.timedelta(days=delta)).strftime("%Y-%m-%d")
    # "el 20", "el 5 de diciembre"
    import re as _re
    m = _re.search(r"(?:el|del)?\s*(\d{1,2})(?:\s+de\s+(\w+))?", t)
    if m:
        dia = int(m.group(1))
        mes = hoy.month
        meses = {"enero":1,"febrero":2,"marzo":3,"abril":4,"mayo":5,"junio":6,
                 "julio":7,"agosto":8,"septiembre":9,"octubre":10,"noviembre":11,
                 "diciembre":12}
        if m.group(2) and m.group(2) in meses:
            mes = meses[m.group(2)]
        try:
            f = hoy.replace(day=dia, month=mes)
            if f < hoy:
                f = f.replace(year=hoy.year + 1)
            return f.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def _escribir_agenda(accion, datos):
    """Crea/edita/borra un evento en la agenda (via la API de la agenda)."""
    import urllib.request as _ur
    base = f"{AGENDA_URL}/api/eventos"
    try:
        if accion == "crear":
            req = _ur.Request(base, data=json.dumps(datos).encode(), method="POST",
                              headers={"Content-Type": "application/json"})
        elif accion == "editar":
            req = _ur.Request(base, data=json.dumps(datos).encode(), method="PATCH",
                              headers={"Content-Type": "application/json"})
        elif accion == "borrar":
            req = _ur.Request(base, data=json.dumps(datos).encode(), method="DELETE",
                              headers={"Content-Type": "application/json"})
        else:
            return None
        with _ur.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode())
    except Exception as exc:  # noqa: BLE001
        print(f"  [agenda-escritura] fallo: {exc!r}")
        return None


def _revisar_agenda(consulta):
    """Consulta la agenda. Si el pedido menciona un dia ("el jueves"), filtra."""
    # Filtro por fecha hablada (el codigo la resuelve, no el modelo).
    dia = _resolver_fecha(consulta or "")
    _filtro = {"dia": dia} if dia else None
    if _filtro:
        try:
            import urllib.request as _ur
            with _ur.urlopen(f"{AGENDA_URL}/api/eventos", timeout=5) as r:
                evs = json.loads(r.read().decode())
            del_dia = [e for e in evs if e.get("fecha") == dia and not e.get("hecho")]
            if not del_dia:
                return f"No tenes nada para el {dia}."
            return "\n".join(f"{e.get('hora','')} - {e.get('titulo','')}" for e in del_dia)
        except Exception:
            pass
    return _revisar_agenda_todo(consulta)


def _agenda_dicha(consulta):
    """La agenda en formato HABLABLE (para la VOZ): sin fechas ISO, con dia de
    semana, y corta. Es instantaneo (no pasa por el modelo -> no tarda 17s)."""
    import datetime as _dt
    import re as _re
    _dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    crudo = _revisar_agenda(consulta or "")
    if not crudo:
        return "No tenes nada anotado, che."
    if crudo.startswith("No pude leer"):
        return crudo
    if crudo.startswith("No tenes nada"):
        # "No tenes nada para el 2026-11-19." -> "No tenes nada para el jueves 19."
        _m = _re.search(r"(\d{4})-(\d{2})-(\d{2})", crudo)
        if _m:
            try:
                _d = _dt.date(int(_m.group(1)), int(_m.group(2)), int(_m.group(3)))
                return f"No tenes nada para el {_dias[_d.weekday()]} {_d.day}."
            except Exception:  # noqa: BLE001
                pass
        return crudo
    # Traduzco "2026-11-01 09:00 - Titulo (120min, mañana)" a algo hablable.
    try:
        hoy = _dt.date.today()
    except Exception:  # noqa: BLE001
        hoy = None
    partes = []
    for ln in crudo.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        cuando, _, titulo = ln.partition(" - ")
        titulo = titulo.split("(")[0].strip()      # saco "(120min, mañana)"
        # "2026-11-01 09:00" -> "el domingo 1 a las 9"
        etiqueta = cuando
        try:
            f, _, h = cuando.partition(" ")
            y, m, d = (int(x) for x in f.split("-"))
            dia = _dt.date(y, m, d)
            hh, _, mm = h.partition(":")
            hh = int(hh)
            rel = ""
            if hoy:
                dif = (dia - hoy).days
                if dif == 0:
                    rel = "hoy"
                elif dif == 1:
                    rel = "mañana"
            nombre = _dias[dia.weekday()]
            if rel:
                etiqueta = f"{rel} a las {hh}" + (f":{mm}" if mm and mm != "00" else "")
            else:
                etiqueta = (f"el {nombre} {d} a las {hh}" +
                            (f":{mm}" if mm and mm != "00" else ""))
        except Exception:  # noqa: BLE001
            pass
        partes.append(f"{etiqueta}, {titulo}" if titulo else etiqueta)
    if not partes:
        return "No tenes nada anotado, che."
    # Corto: en una llamada no leo 20 eventos.
    if len(partes) > 4:
        extra = len(partes) - 4
        partes = partes[:4] + [f"y {extra} mas"]
    return "Mira, tenes: " + "; ".join(partes) + "."


def _revisar_agenda_todo(consulta):
    """Todos los eventos (sin filtro de fecha)."""
    try:
        import urllib.request as _urllib
        # La agenda corre en el puerto 12000 por defecto
        url = f"{AGENDA_URL}/api/eventos"
        with _urllib.urlopen(url, timeout=5) as r:
            evs = json.loads(r.read().decode("utf-8"))
        if not evs:
            return "No tenés nada anotado en la agenda."
        
        res = []
        for e in evs:
            res.append(f"{e['fecha']} {e.get('hora','')} - {e['titulo']}")
        return "\n".join(res)
    except Exception as exc:
        return f"No pude leer la agenda ({exc})."



def _programar(pedido):
    """Spawnea una conversacion de agente que edita el codigo en /workspace.

    El cerebro del agente es LLM7 (el que pidio el usuario). LLM7 anonimo se
    satura enseguida, asi que se prueban los cerebros de la cascada en orden:
    se crea la conversacion con el primero y, si arranca en error, se reintenta
    con el siguiente.
    """
    if not SESSION_KEY:
        return "No tengo permiso para programar (falta la key)."
    ultimo_error = ""
    for llm in _cerebros_agente():
        cuerpo = json.dumps({
            "workspace": {"working_dir": WORKSPACE, "kind": "LocalWorkspace"},
            "agent": {
                # El agente arranca solo con think+finish. Hay que nombrar los
                # tools que queremos, y ademas registrarlos con su modulo: sin
                # `tool_module_qualnames` el server no los conoce y falla con
                # "ToolDefinition 'terminal' is not registered".
                "llm": llm,
                "tools": [
                    {"name": "terminal", "params": {}},
                    {"name": "file_editor", "params": {}},
                    {"name": "task_tracker", "params": {}},
                ],
            },
            "tool_module_qualnames": {
                "terminal": "openhands.tools.terminal.definition",
                "file_editor": "openhands.tools.file_editor.definition",
                "task_tracker": "openhands.tools.task_tracker.definition",
            },
            "initial_message": {"role": "user", "content": [{"type": "text", "text":
                "Sos el agente que mantiene un bot de voz que vive en /workspace.\n"
                "Mapa del proyecto:\n"
                "  - /workspace/voz/ : el servidor de voz (servidor.py) y la pagina (index.html)\n"
                "  - /workspace/agenda/ : la agenda/calendario (servidor.py + index.html)\n"
                "  - /workspace/tgbot/ : el bot de Telegram (bot.py)\n"
                "  - /workspace/mi-bot/ : el bot de Pipecat\n"
                "PEDIDO DEL USUARIO: " + pedido + "\n\n"
                "HACELO AHORA: lee el archivo que corresponde (file_editor con "
                "command=view), editalo, y guarda. No preguntes nada, no pidas el "
                "codigo: lo tenes en /workspace. Cuando termines, resume en una frase "
                "que cambiaste."}]},
        }).encode()
        req = urllib.request.Request(
            f"{AGENT_SERVER}/api/conversations", data=cuerpo, method="POST",
            headers={"Content-Type": "application/json", "X-Session-API-Key": SESSION_KEY})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001
            ultimo_error = str(exc)
            log(f"  [agente] {llm['model']} no arranco: {exc}")
            continue
        cid = str(d.get("id", ""))
        # El server acepta el pedido aunque el cerebro despues falle: hay que
        # mirar como quedo la conversacion antes de cantar victoria.
        if _agente_arranco_ok(cid):
            log(f"  [agente] cerebro: {llm['model']}")
            return ("Dale, ya le pedi al agente que lo haga. Id: " +
                    cid[:8] + ". Tarda un rato.")
        ultimo_error = f"{llm['model']} no respondio"
        log(f"  [agente] {llm['model']} arranco en error, pruebo el siguiente")
    return f"No pude programar ({ultimo_error})."


def _agente_arranco_ok(cid, espera=4.0):
    """Espera un toque y dice si la conversacion arranco sin error inmediato.

    Los cerebros gratis fallan al primer pedido (429/cuota), y eso deja la
    conversacion en 'error' a los pocos segundos.
    """
    import time as _t
    _t.sleep(espera)
    try:
        with urllib.request.urlopen(
                f"{AGENT_SERVER}/api/conversations/{cid}", timeout=15) as r:
            estado = json.loads(r.read().decode("utf-8", "replace")).get("execution_status")
    except Exception:  # noqa: BLE001
        return True  # si no puedo consultar, asumo que arranco
    return estado not in ("error", "stopped")


_voz = None


def cargar_voz():
    """Carga Piper una sola vez (tarda ~1.5s)."""
    global _voz
    if _voz is None and os.path.isfile(VOZ_PATH):
        from piper import PiperVoice
        _voz = PiperVoice.load(VOZ_PATH)
    return _voz


VOZ_EDGE = os.environ.get("VOZ_EDGE", "es-AR-TomasNeural")
# Silabas por segundo que pronuncia el motor a rate +0%. MEDIDO con
# es-AR-TomasNeural (105 silabas en 24.96 s). Es la referencia para traducir
# el ritmo medido del usuario a un porcentaje de rate.
RITMO_BASE_SIL = float(os.environ.get("VOZ_RITMO_BASE", "4.21"))


def _entonacion_rioplatense(a, sr, texto, intensidad=1.0):
    """Entonacion rioplatense, SUAVE (sin cambiar pitch ni velocidad global).

    - PREGUNTAS ("¿vos andas?"): sube un toque el tono al final.
    - IMPERATIVOS ("anda", "decime"): sube la ENERGIA (volumen) al final, sin
      estirar el tiempo (estirar bajaba el pitch y frenaba -> sonaba raro).
    """
    import numpy as _np
    t = (texto or "").strip().lower()
    # SOLO imperativos claros al INICIO o como palabra suelta. Antes "para",
    # "mira", "dale" en cualquier lado disparaban el efecto -> bajaba pitch/velocidad.
    imperativos = ("anda", "andate", "decime", "deci", "escuchame", "contame",
                   "veni", "acordate", "fijate", "proba", "llamame", "mandame",
                   "pasame", "avisame", "espera")
    palabras = t.replace("?", " ").replace("!", " ").replace(",", " ") \
                .replace(".", " ").split()
    es_pregunta = "?" in t
    # imperativo SOLO si es la PRIMERA palabra (orden real), no en cualquier lugar.
    es_imperativo = bool(palabras) and palabras[0] in imperativos
    n = len(a)
    if n < 400 or intensidad <= 0:
        return a
    if es_pregunta:
        # PREGUNTA: subir el pitch en el ultimo 25% (gradual), SUAVE.
        ini = int(n * 0.75)
        tramo = a[ini:]
        paso = max(256, sr // 50)
        bloques = []
        for b in range(0, len(tramo), paso):
            blq = tramo[b:b + paso]
            if len(blq) < 2:
                bloques.append(blq); continue
            frac = (b + len(blq) / 2) / max(1, len(tramo))
            f = 1.0 + 0.18 * frac * intensidad   # antes 0.32: era muy marcado
            idx = _np.clip((_np.arange(len(blq)) * f).astype(int), 0, len(blq) - 1)
            bloques.append(blq[idx])
        out = _np.concatenate([a[:ini], _np.concatenate(bloques) if bloques else tramo])
        return _np.clip(out, -1, 1)
    if es_imperativo:
        # IMPERATIVO: solo MAS ENERGIA al final. NO estirar el tiempo (eso bajaba
        # el pitch y frenaba el habla, que es lo que sonaba mal).
        ini = int(n * 0.82)
        out = a.copy()
        out[ini:] = _np.clip(out[ini:] * (1.0 + 0.35 * intensidad), -1, 1)
        return out
    return a


def _bandas_log(n=24, f_lo=80.0, f_hi=8000.0):
    """Frecuencias centrales de las bandas del VISOR (log-espaciadas)."""
    import numpy as _np
    if n < 2:
        return [f_lo]
    return list(_np.geomspace(f_lo, f_hi, n))


def _xfade_tramos(tramos, sr, xfade_ms=40):
    """CROSSFADE entre tramos: funde el final de un tramo con el inicio del otro.

    `tramos` = lista de arrays de audio (uno por tramo). Aplica una rampa cruzada
    de `xfade_ms` milisegundos en cada union -> no se nota el corte de timbre.
    """
    import numpy as _np
    if len(tramos) < 2 or xfade_ms <= 0:
        return tramos
    xf = int(sr * xfade_ms / 1000.0)
    out = [tramos[0]]
    for k in range(1, len(tramos)):
        prev, act = out[-1], tramos[k]
        m = min(xf, len(prev) // 2, len(act) // 2)
        if m < 4:
            out.append(act)
            continue
        # rampa lineal 0..1 en la union.
        r = _np.linspace(0.0, 1.0, m)
        out[-1] = _np.concatenate([prev[:-m], prev[-m:] * (1 - r) + act[:m] * r])
        out.append(act[m:])
    return out


def _pitch_tramo(a, env=None, xfade_ms=40):
    """PITCH POR TRAMO: cambia el TONO a lo largo del tiempo.

    `env` = factores de pitch (0.5..2, 1=neutro) por tramo. Estira/comprime cada
    tramo (re-muestreo) -> sube/baja el tono en ese tramo. NO es global.
    Aplica CROSSFADE en las uniones para que no se note el salto.
    """
    import numpy as _np
    if not env or a is None or len(a) < 8:
        return a
    n = len(a)
    tramos = len(env)
    largo = n // tramos
    piezas = []
    for k in range(tramos):
        ini = k * largo
        fin = ini + largo if k < tramos - 1 else n
        trozo = a[ini:fin]
        f = max(0.5, min(2.0, float(env[k])))
        if abs(f - 1.0) > 0.01 and len(trozo) > 2:
            m = max(1, int(len(trozo) / f))
            idx = _np.clip((_np.arange(m) * f).astype(int), 0, len(trozo) - 1)
            trozo = trozo[idx]
        piezas.append(trozo)
    if tramos > 1:
        piezas = _xfade_tramos(piezas, 22050, xfade_ms)
    return _np.clip(_np.concatenate(piezas), -1, 1)


def _f0_de(a, sr, modo="auto", fija=150.0):
    """La fundamental (f0): 'auto' la detecta del audio; 'fija' usa el valor dado."""
    if modo == "fija":
        return max(40.0, min(1000.0, float(fija or 150.0)))
    import numpy as _np
    spec = _np.abs(_np.fft.rfft(a))
    freqs = _np.fft.rfftfreq(len(a), 1.0 / sr)
    if len(spec) < 3:
        return 150.0
    # pico entre 60 y 500 Hz (la fundamental de una voz).
    mask = (freqs >= 60) & (freqs <= 500)
    if not mask.any():
        return 150.0
    idx = int(_np.argmax(spec * mask))
    return max(60.0, min(400.0, float(freqs[idx])))


def _arm_dibujos(a, sr, dibujos=None, amp=None, modo="auto", fija=150.0, xfade_ms=40):
    """DIBUJO DE ONDA (sintesis aditiva) POR TRAMOS.

    `dibujos` puede venir de dos formas:
      - una FORMA por armonico: [[m1,m2,..], [..], ...]  (mismo dibujo todo el tiempo)
      - una forma por TRAMO dentro de cada armonico:
        [[[tramo1],[tramo2],...], ...]  (distinta forma en distintas partes)
    Cada forma es UN ciclo (muestras -1..1). Se suman como osciladores a f0, 2f0...
    IMPONE el timbre dibujado sobre la envolvente del audio (voz -> sintetizador).
    """
    import numpy as _np
    if not dibujos or a is None or len(a) < 256:
        return a
    n = len(a)
    f0 = _f0_de(a, sr, modo, fija)
    t = _np.arange(n) / sr
    env = _np.abs(a)
    k = max(3, sr // 100)
    env = _np.convolve(env, _np.ones(k) / k, mode="same")
    mx = float(env.max()) or 1.0
    env = env / mx
    # detecto si hay TRAMOS: si dibujos[h][0] es una lista -> por tramos.
    def _formas_de_h(h):
        d = dibujos[h] if h < len(dibujos) else None
        if not d:
            return []
        # lista de formas por tramo si el primer elemento es una lista.
        if isinstance(d[0], (list, tuple)):
            return d
        return [d]                       # una sola forma (todo el tiempo)
    out = _np.zeros(n, dtype=_np.float64)
    for h in range(min(16, len(dibujos))):
        tramos = _formas_de_h(h)
        if not tramos:
            continue
        fi = f0 * (h + 1)
        if fi > sr / 2:
            break
        amp_h = 1.0
        if amp and h < len(amp):
            amp_h = float(amp[h])
        fase = (t * fi) % 1.0
        nt = len(tramos)
        largo = n // nt
        # construyo el audio de ESTE armonico tramo por tramo.
        piezas = []
        for ti, forma in enumerate(tramos):
            ini = ti * largo
            fin = ini + largo if ti < nt - 1 else n
            if not forma or len(forma) < 4:
                piezas.append(_np.zeros(fin - ini))
                continue
            f = _np.array([float(x) for x in forma])
            fr_tramo = fase[ini:fin]
            idx = _np.clip((fr_tramo * len(f)).astype(int), 0, len(f) - 1)
            piezas.append(f[idx] * amp_h)
        # CROSSFADE entre tramos -> sin corte de timbre.
        if nt > 1:
            piezas = _xfade_tramos(piezas, sr, xfade_ms)
        arm = _np.concatenate(piezas)
        # alineo al largo n (el crossfade acorta un poco).
        if len(arm) < n:
            arm = _np.concatenate([arm, _np.zeros(n - len(arm))])
        out += arm[:n]
    if _np.abs(out).max() > 0:
        out = out / _np.abs(out).max()
    return _np.clip(out * env, -1, 1)


def _arm_ondas(a, sr, ondas=None, modo="auto", fija=150.0):
    """ONDAS POR ARMONICO: una envolvente de amplitud por armonico.

    `ondas` = lista de listas; `ondas[0]` es la FUNDAMENTAL, `ondas[1]` el 1er
    armonico (2x f0), etc. Cada una modula la energia de ESA banda en el tiempo
    (via filtro pasa-banda + envolvente). Vacio = no cambia nada.
    """
    import numpy as _np
    if not ondas or a is None or len(a) < 256:
        return a
    n = len(a)
    spec = _np.fft.rfft(a)
    freqs = _np.fft.rfftfreq(n, 1.0 / sr)
    f0 = _f0_de(a, sr, modo, fija)
    out = _np.array(a, dtype=_np.float64)
    for h, env in enumerate(ondas[:16]):
        if not env:
            continue
        centro = f0 * (h + 1)
        ancho = max(60.0, centro * 0.4)
        mask = (_np.abs(freqs - centro) <= ancho)
        if not mask.any():
            continue
        s2 = _np.zeros_like(spec)
        s2[mask] = spec[mask]
        banda = _np.fft.irfft(s2, n=n)
        # envolvente de amplitud en el tiempo para esta banda.
        xs = _np.linspace(0, 1, len(env))
        g = _np.interp(_np.linspace(0, 1, n), xs, [float(x) for x in env])
        # MODIFICO la banda (sumo el cambio), no reemplazo todo el sonido.
        out += banda * (g - 1.0)
    return _np.clip(out, -1, 1)


def _osc(a, env=None):
    """OSCILOSCOPIO: aplica una ENVOLVENTE DE AMPLITUD en el tiempo.

    `env` = lista de factores (0..2, 1 = neutro) que el usuario mueve en el
    grafico de la onda. Interpola a lo largo de todo el audio.
    """
    import numpy as _np
    if not env or a is None or len(a) < 8:
        return a
    n = len(a)
    xs = _np.linspace(0, 1, len(env))
    g = _np.interp(_np.linspace(0, 1, n), xs, [float(x) for x in env])
    return _np.clip(a * g, -1, 1)


def _espectro(a, sr, ganancias=None):
    """VISOR DE ONDA: aplica una ENVOLVENTE ESPECTRAL editable.

    `ganancias` = lista de dB (una por banda log de `_bandas_log()`). Interpola
    entre bandas y multiplica el espectro -> sube/baja fundamental y armonicos
    libremente (lo que el usuario mueve en el grafico de la GUI).
    """
    import numpy as _np
    if not ganancias:
        return a
    n = len(a)
    if n < 256:
        return a
    centros = _bandas_log(len(ganancias))
    spec = _np.fft.rfft(a)
    freqs = _np.fft.rfftfreq(n, 1.0 / sr)
    # ganancia en dB por frecuencia (interpolada en log-frecuencia).
    db = _np.interp(_np.log(_np.clip(freqs, 20, None)),
                    _np.log(centros), ganancias, left=ganancias[0],
                    right=ganancias[-1])
    spec = spec * (10 ** (db / 20.0))
    return _np.clip(_np.fft.irfft(spec, n=n), -1, 1)


def _espectro_actual(ganancias=None):
    """La envolvente espectral como lista de puntos (hz, db) para el grafico."""
    g = ganancias if ganancias is not None else []
    centros = _bandas_log(len(g)) if g else _bandas_log(24)
    if g:
        return [{"hz": int(c), "db": round(float(v), 1)} for c, v in zip(centros, g)]
    return [{"hz": int(c), "db": 0.0} for c in centros]


def _ecualizar(a, sr, bandas=None):
    """ECUALIZADOR por bandas en Hz: sube/baja cada armonico por separado.

    `bandas` es una lista de (frecuencia_hz, ganancia_db). Ej:
      [(120, -6), (400, 3), (2000, -4)]
    Da control TOTAL del timbre, frecuencia por frecuencia (cada armonico de
    la serie). Se configura por env: TIMBRE_BANDAS="120:-6,400:3,2000:-4".
    """
    import numpy as _np
    if not bandas:
        return a
    n = len(a)
    if n < 256:
        return a
    spec = _np.fft.rfft(a)
    freqs = _np.fft.rfftfreq(n, 1.0 / sr)
    for f_hz, db in bandas:
        lo, hi = f_hz * 0.85, f_hz * 1.15      # banda de +-15%
        mask = (freqs >= lo) & (freqs <= hi)
        if mask.any():
            spec[mask] *= (10 ** (db / 20.0))
    return _np.clip(_np.fft.irfft(spec, n=n), -1, 1)


def _leer_bandas_env():
    """Lee TIMBRE_BANDAS del entorno -> [(hz, db), ...]. Ej: "120:-6,400:3"."""
    txt = os.environ.get("TIMBRE_BANDAS", "").strip()
    if not txt:
        return None
    out = []
    for par in txt.split(","):
        if ":" in par:
            try:
                hz, db = par.split(":", 1)
                out.append((float(hz), float(db)))
            except ValueError:
                pass
    return out or None


def _editar_timbre(a, sr, pitch=1.0, tono=0.0, aspereza=0.0):
    """TIMBRE: mueve el TONO y la aspereza sin arrastrar la duracion.

    pitch: <1 mas grave, >1 mas agudo (conserva formantes y duracion).
    tono:  brillo (+ agudo, - opaco).
    aspereza: 0..1 cuanto raspa (voz gastada/ronca).
    """
    import numpy as _np
    import dsp_voz as _dsp
    if a is None:
        return a
    a = _dsp.cambiar_tono(a, sr, float(pitch))
    a = _dsp.saturar_mezcla(a, float(aspereza))
    if abs(tono) > 0.001:
        a = a + tono * (a - _np.convolve(a, _np.ones(3) / 3, mode="same"))
    return _np.clip(a, -1, 1)


def _envolvente_palabras(a, sr, texto, intensidad=0.35):
    """ENVOLVENTE POR PALABRA: realza cada palabra segun como la digo YO.

    Usa `perfil_voz.reglas_palabras()`: las palabras que digo FUERTE suben, las
    que digo BAJO bajan. NO uniforme: cada palabra tiene su propio ajuste.
    """
    import numpy as _np
    import re as _re
    if intensidad <= 0 or a is None or len(a) < sr // 4:
        return a
    pals = [_re.sub(r"[^\wáéíóúñ]", "", p).lower()
            for p in _re.split(r"\s+", (texto or "").strip()) if p]
    pals = [p for p in pals if p]
    if len(pals) < 2:
        return a
    try:
        import perfil_voz as _pv
        por_pal = _pv.reglas_palabras().get("por_palabra") or {}
    except Exception:  # noqa: BLE001
        por_pal = {}
    if not por_pal:
        return a
    n = len(pals)
    largo = len(a) // n
    if largo < 16:
        return a
    out = a.copy()
    for k, pal in enumerate(pals):
        ini = k * largo
        fin = min(len(a), ini + largo)
        r = por_pal.get(pal[:12], {})
        dbf = r.get("db", 0.0) / 20.0
        g = 1.0 + intensidad * dbf
        g = max(0.6, min(1.5, g))
        out[ini:fin] = out[ini:fin] * g
    return _np.clip(out, -1, 1)


def _envolvente_silabas(a, sr, texto, intensidad=0.35):
    """ENVOLVENTE POR SILABA: realza el relieve que la locucion YA tiene.

    La version vieja ponia una rampa fija por silaba (un diente de sierra):
    eso agrega una modulacion de amplitud que el habla no tiene y suena a
    metralleta. Ahora se sigue la energia real, con ganancia media 1.
    """
    import dsp_voz as _dsp
    return _dsp.acentuar_ritmo(a, sr, intensidad)


def _estado_voz():
    """Describe el estado ACTUAL de la voz (perillas + imitador) para que Vera lo sepa."""
    try:
        import ajustes as _aj
        aj = _aj.leer()
        partes = []
        imit = float(aj.get("imitador", 0))
        partes.append("La voz imitada de Leandro esta ACTIVADA (copio su ritmo y "
                      "volumen)" if imit > 0 else
                      "La voz imitada esta DESACTIVADA (hablo con mi voz normal)")
        if aj.get("rate"):
            partes.append(f"ritmo {aj['rate']:+d}%")
        if aj.get("volumen"):
            partes.append(f"volumen {aj['volumen']:+d}%")
        if aj.get("env_silabas"):
            partes.append(f"envolvente por silaba {aj['env_silabas']}")
        if aj.get("vibrato"):
            partes.append(f"vibrato {aj['vibrato']}")
        if aj.get("timbre_pitch", 1.0) != 1.0:
            partes.append(f"timbre {aj['timbre_pitch']}")
        if aj.get("ronco"):
            partes.append("voz ronca")
        return ("\nESTADO DE TU VOZ (esto es como suenas AHORA; si te preguntan si "
                "cambiaste la voz, respondé con esto): " + "; ".join(partes) + ".")
    except Exception:  # noqa: BLE001
        return ""


def _ajustes(override=None):
    """Lee los ajustes de voz (perillas). `override` (opcional) los reemplaza.

    Se usa para el BOTON "Probar voz": aplica las perillas que estan en la GUI
    SIN guardarlas (asi el test refleja lo que moves)."""
    try:
        import ajustes as _aj
        base = _aj.leer()
        if override:
            base.update({k: v for k, v in override.items() if k in _aj._DEF})
        return base
    except Exception:  # noqa: BLE001
        return override or {}


def _vibrato(a, sr, cant=0.0, hz=5.0):
    """VIBRATO: modula el tono con una senoidal (cantidad 0..1), sin cambiar
    la duracion."""
    import dsp_voz as _dsp
    return _dsp.modular_pitch(a, sr, cant, hz, aleatorio=False)


def _jitter(a, sr, cant=0.0):
    """JITTER: temblor aleatorio suave en el tono (cantidad 0..1), sin cambiar
    la duracion."""
    import dsp_voz as _dsp
    return _dsp.modular_pitch(a, sr, cant, 5.0, aleatorio=True)


def _formantes(a, sr, cant=0.0):
    """FORMANTES: mueve la "caja" de la voz (agudo<->grave).

    Positivo = agudiza (mas nino/mujer); negativo = oscurece (mas grave).
    Desplaza la envolvente espectral: no es un ecualizador de tres bandas.
    """
    import dsp_voz as _dsp
    return _dsp.mover_formantes(a, sr, cant)


def _adsr(a, sr, ataque_ms=0, decay_ms=0, sustain=1.0, release_ms=0):
    """ENVOLVENTE ADSR sobre toda la locucion.

    A(ataque): sube de 0 a 1. D(decay): baja al nivel sustain. S: se mantiene.
    R(release): baja a 0 al final.
    """
    import numpy as _np
    if a is None or len(a) < 8:
        return a
    n = len(a)
    env = _np.ones(n)
    sus = max(0.0, min(1.0, float(sustain)))
    at = int(sr * max(0, ataque_ms) / 1000.0)
    de = int(sr * max(0, decay_ms) / 1000.0)
    re = int(sr * max(0, release_ms) / 1000.0)
    if at > 0:
        m = min(at, n)
        env[:m] = _np.linspace(0.0, 1.0, m)
    if de > 0:
        ini = min(at, n)
        fin = min(ini + de, n)
        if fin > ini:
            env[ini:fin] = _np.linspace(env[ini - 1] if ini > 0 else 1.0, sus,
                                        fin - ini)
    if at + de < n:
        env[at + de:] = sus
    if re > 0:
        m = min(re, n)
        env[n - m:] = _np.linspace(env[n - m - 1] if n - m - 1 >= 0 else sus,
                                   0.0, m)
    return _np.clip(a * env, -1, 1)


def _pausas(a, sr, texto, coma_ms=0, punto_ms=0):
    """Inserta SILENCIO en cada coma (y dos puntos) y en cada punto.

    Asi las pausas de la puntuacion se escuchan (silencio real), sin re-muestrear
    (no cambia el pitch).
    """
    import numpy as _np
    import re as _re
    if (coma_ms <= 0 and punto_ms <= 0) or not texto:
        return a
    # Reparte el audio entre las "piezas" separadas por puntuacion.
    piezas = _re.split(r"([.,;:!?])", texto)
    # piezas alterna texto, signo, texto, signo... cuento signos para el timing.
    total_chars = max(1, sum(len(p) for p in piezas))
    out = []
    pos = 0
    largo_audio = len(a)
    # recorro por caracteres, cortando el audio proporcionalmente.
    for p in piezas:
        frac = len(p) / total_chars
        chunk = int(largo_audio * frac)
        out.append(a[pos:pos + chunk])
        pos += chunk
        if p in (",", ";"):
            out.append(_np.zeros(int(sr * coma_ms / 1000.0)))
        elif p in (".", "!", "?"):
            out.append(_np.zeros(int(sr * punto_ms / 1000.0)))
    resto = a[pos:]
    if len(resto):
        out.append(resto)
    return _np.concatenate([x for x in out if len(x)]) if out else a


_ACENTO_VOSEO = {
    "andas": "andás", "tenes": "tenés", "podes": "podés",
    "queres": "querés", "sabes": "sabés", "decis": "decís",
    "venis": "venís", "salis": "salís", "pones": "ponés",
    "vivis": "vivís", "comes": "comés", "seguis": "seguís",
    "sentis": "sentís", "entendes": "entendés",
    "aprendes": "aprendés", "corres": "corrés", "moves": "movés",
    "resolves": "resolvés", "necesitas": "necesitás",
    "hablas": "hablás", "llevas": "llevás", "pensas": "pensás",
    "llegas": "llegás", "trabajas": "trabajás", "dejas": "dejás",
    "escuchas": "escuchás",
    "veni": "vení", "sali": "salí", "segui": "seguí",
    "subi": "subí", "abri": "abrí", "escribi": "escribí",
    "pedi": "pedí", "repeti": "repetí", "elegi": "elegí",
    "deci": "decí",
}


def _acento_voseo(texto):
    """Repone la tilde de voseo/imperativos para que la TTS acentue bien.

    La voz es-AR-Tomas distingue "andás" de "andas", pero si el modelo
    escribe "andas" (sin tilde) lo lee "ÁN-das". Solo toco palabras
    inequívocas (no "estas", "para", "hace", etc.). Es SOLO para el audio:
    no cambia el texto que se muestra.
    """
    import re as _ra

    def _sub(m):
        w = m.group(0)
        r = _ACENTO_VOSEO.get(w.lower())
        if not r:
            return w
        return r[0].upper() + r[1:] if w[:1].isupper() else r

    return _ra.sub(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]+", _sub, texto or "")


def sintetizar_edge(texto, voz=None, aj_override=None):
    """Voz edge-tts: acento ARGENTINO real, ~0.4s, gratis."""
    texto = _acento_voseo(texto)
    try:
        import asyncio
        import edge_tts
        import av as _av
        import numpy as _np
        # ARCHIVO UNICO POR PEDIDO: el server es MULTIHILO y el streaming pide
        # varias frases casi juntas. Con un nombre FIJO se pisaban entre si ->
        # audio corrupto/vacio -> el turno quedaba trabado. Ahora cada pedido
        # usa su propio archivo (y se borra al final).
        mp3 = f"/tmp/edge_voz_{uuid.uuid4().hex}.mp3"
        aj = _ajustes(aj_override)
        # TOMO EL PERFIL DEL USUARIO (ritmo y volumen), SIN copiar su timbre.
        # El bot habla con SU voz (Tomas) pero con TU cadencia y tu volumen.
        rate, vol = os.environ.get("VOZ_RATE", "+0%"), os.environ.get("VOZ_VOLUMEN", "+0%")
        try:
            import perfil_voz as _pv
            perfil = _pv.perfil_promedio()
            _im = float(aj.get("imitador", 1.0))
            if perfil and _im > 0:
                # ritmo en SILABAS/seg (mejor que palabras). La base es la
                # velocidad REAL del motor a rate +0%: medida con es-AR-Tomas,
                # 105 silabas en 24.96 s = 4.2 sil/seg. Con 6.0 (el valor que
                # habia) todos los usuarios quedaban en rate=-25%.
                rs = perfil.get("ritmo_silabas_seg") or 0
                if rs > 0:
                    base = RITMO_BASE_SIL
                    delta = int(max(-25, min(35, (rs - base) / base * 100)) * _im)
                    rate = f"{delta:+d}%"
                # volumen: de dB a un ajuste de %
                db = perfil.get("db") or 0
                vol = f"{int(max(-30, min(30, db + 20)) * _im):+d}%"
                # POR INTENCION: si MI voz tiene un ritmo/volumen propio para esta
                # intencion (pregunta/saludo/...), lo aplico (asidero real).
                try:
                    _pi = _pv.ajuste_por_intencion(texto)
                    if _pi.get("db"):
                        vol = f"{int(max(-30, min(30, _pi['db'] + 20)) * _im):+d}%"
                    if _pi.get("ritmo"):
                        _base = RITMO_BASE_SIL
                        _d = int(max(-25, min(35, (_pi["ritmo"] - _base) / _base * 100)) * _im)
                        rate = f"{_d:+d}%"
                except Exception:  # noqa: BLE001
                    pass
            # RECETA ABSTRAIDA por el goldfish (si existe y el imitador esta ON):
            # el modelo saco QUE perillas imitan tu voz -> las aplico aca.
            if _im > 0:
                try:
                    _rec = (_pv.receta_guardada() or {}).get("receta") or {}
                    for _k, _v in _rec.items():
                        if _k in ("rate", "volumen"):
                            continue          # esos ya salen del perfil
                        if _k in aj and aj.get(_k) in (0, 0.0, 1.0):
                            # solo si el usuario NO la toco (dejo el default).
                            aj[_k] = _v
                except Exception:  # noqa: BLE001
                    pass
        except Exception as exc:
            print(f"  [perfil voz] {exc!r}")
        # PERILLAS (GUI): suman al rate/volumen del perfil.
        try:
            import re as _re
            m = _re.match(r"([+-]?\d+)%", rate)
            rate = f"{max(-50, min(50, (int(m.group(1)) if m else 0) + int(aj.get('rate', 0)))):+d}%"
            m2 = _re.match(r"([+-]?\d+)%", vol)
            vol = f"{max(-50, min(50, (int(m2.group(1)) if m2 else 0) + int(aj.get('volumen', 0)))):+d}%"
        except Exception:  # noqa: BLE001
            pass
        # FRASEO segun la INTENCION (no es timbre: es como se dice).
        try:
            import perfil_voz as _pv2
            fr = _pv2.fraseo_para(texto)
            if fr.get("rate_extra"):
                # sumo el ajuste de fraseo al rate ya calculado
                import re as _re
                m = _re.match(r"([+-]?\d+)%", rate)
                base_pct = int(m.group(1)) if m else 0
                rate = f"{max(-50, min(50, base_pct + fr['rate_extra'])):+d}%"
        except Exception as exc:  # noqa: BLE001
            print(f"  [fraseo] {exc!r}")
        with _TTS_LOCK:
            asyncio.run(edge_tts.Communicate(
                texto, voz or VOZ_EDGE,
                rate=rate, volume=vol,
                pitch=(f"{int(aj.get('pitch_hz', 0)):+d}Hz" if aj.get("pitch_hz")
                       else os.environ.get("VOZ_PITCH", "+0Hz"))).save(mp3))
        cont = _av.open(mp3)
        frames, sr = [], None
        for fr in cont.decode(audio=0):
            sr = fr.sample_rate
            arr = fr.to_ndarray()
            if arr.ndim > 1:
                arr = arr.mean(axis=0)
            frames.append(arr)
        cont.close()
        if not frames or not sr:
            return None
        a = _np.concatenate(frames)
        if _np.abs(a).max() > 1.5:
            a = a / 32768.0
        if sr != 22050:
            n = int(len(a) * 22050 / sr)
            a = a[(_np.arange(n) * sr / 22050).astype(int)]
        # ENVOLVENTE POR SILABA (perilla env_silabas): marca el ritmo silabico.
        try:
            a = _envolvente_silabas(a, 22050, texto,
                                    float(aj.get("env_silabas", 0.35)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [env silabas] fallo: {exc!r}")
        # ENVOLVENTE POR PALABRA: realza cada palabra segun como la digo YO.
        try:
            if float(aj.get("imitador", 1.0)) > 0:
                a = _envolvente_palabras(a, 22050, texto,
                                         float(aj.get("env_silabas", 0.35)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [env palabras] fallo: {exc!r}")
        # ENTONACION rioplatense: preguntas e imperativos suben al final.
        try:
            a = _entonacion_rioplatense(a, 22050, texto, float(aj.get("entonacion", 1.0)))
        except Exception as exc:
            print(f"  [entonacion] fallo: {exc!r}")
        # FRASEO: alargue de la ultima silaba segun la intencion (pausa final).
        try:
            import perfil_voz as _pvf
            _fr = _pvf.fraseo_para(texto)
            _pausa_ms = _fr.get("pausa_final_ms") or 0
            if _pausa_ms > 0:
                _n = int(22050 * _pausa_ms / 1000)
                a = _np.concatenate([a, _np.zeros(_n, dtype=a.dtype)])
        except Exception as exc:  # noqa: BLE001
            print(f"  [pausa final] fallo: {exc!r}")
        # PROSODIA: varia ritmo/acentos por frase (no suena chato).
        try:
            a = _prosodia(a, 22050, texto, float(aj.get("prosodia", 1.0)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [prosodia] fallo: {exc!r}")
        # VIBRATO / JITTER: modulacion del pitch (voz mas viva/temblorosa).
        try:
            a = _vibrato(a, 22050, float(aj.get("vibrato", 0.0)),
                         float(aj.get("vibrato_hz", 5.0)))
            a = _jitter(a, 22050, float(aj.get("jitter", 0.0)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [vibrato/jitter] fallo: {exc!r}")
        # FORMANTES: mueve la caja de la voz (agudo<->grave).
        try:
            a = _formantes(a, 22050, float(aj.get("formantes", 0.0)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [formantes] fallo: {exc!r}")
        # PAUSAS por puntuacion (silencio real en comas y puntos).
        try:
            a = _pausas(a, 22050, texto, float(aj.get("pausa_coma_ms", 0)),
                        float(aj.get("pausa_punto_ms", 0)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [pausas] fallo: {exc!r}")
        # ENVOLVENTE ADSR (ataque/decay/sustain/release sobre la locucion).
        try:
            a = _adsr(a, 22050, float(aj.get("adsr_ataque_ms", 0)),
                      float(aj.get("adsr_decay_ms", 0)),
                      float(aj.get("adsr_sustain", 1.0)),
                      float(aj.get("adsr_release_ms", 0)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [adsr] fallo: {exc!r}")
        # Edito el TIMBRE (sin tocar la cadencia argentina de Tomas).
        try:
            a = _editar_timbre(
                a, 22050,
                pitch=float(aj.get("timbre_pitch", os.environ.get("TIMBRE_PITCH", "1.0"))),
                tono=float(aj.get("timbre_tono", os.environ.get("TIMBRE_TONO", "0.0"))),
                aspereza=float(aj.get("timbre_aspereza", os.environ.get("TIMBRE_ASPER", "0.0"))),
            )
        except Exception as exc:
            print(f"  [timbre] fallo: {exc!r}")
        # ECUALIZADOR por Hz: controla cada armonico (perillas bandas o env).
        try:
            _b = _leer_bandas_env()
            if not _b and aj.get("bandas"):
                _b = [(float(x.get("hz", 0)), float(x.get("db", 0)))
                      for x in aj["bandas"] if x.get("hz")]
            if _b:
                a = _ecualizar(a, 22050, _b)
        except Exception as exc:
            print(f"  [ecualizar] fallo: {exc!r}")
        # VISOR DE ONDA: envolvente espectral editable (fundamental + armonicos).
        # Lo que el usuario mueve en el grafico se aplica aca (si esta activado).
        try:
            if aj.get("espectro_on", 1) and aj.get("espectro"):
                a = _espectro(a, 22050, [float(x) for x in aj["espectro"]])
        except Exception as exc:  # noqa: BLE001
            print(f"  [espectro] fallo: {exc!r}")
        # OSCILOSCOPIO: envolvente de amplitud en el tiempo (arrastrada a mano).
        try:
            if aj.get("osc_on", 1) and aj.get("osc"):
                a = _osc(a, [float(x) for x in aj["osc"]])
        except Exception as exc:  # noqa: BLE001
            print(f"  [osc] fallo: {exc!r}")
        # ONDAS POR ARMONICO: cada armonico con su propia envolvente de amplitud.
        try:
            if aj.get("arm_ondas_on", 1) and aj.get("arm_ondas"):
                a = _arm_ondas(a, 22050, [[float(x) for x in env]
                                          for env in aj["arm_ondas"]],
                               aj.get("f0_modo", "auto"), aj.get("f0_hz", 150))
        except Exception as exc:  # noqa: BLE001
            print(f"  [arm_ondas] fallo: {exc!r}")
        # DIBUJO DE ONDA (sintesis aditiva): impone la forma dibujada por armonico.
        try:
            if aj.get("arm_dibujos_on") and aj.get("arm_dibujos"):
                def _conv(d):
                    # d puede ser una FORMA (numeros) o una lista de FORMAS (tramos).
                    if d and isinstance(d[0], (list, tuple)):
                        return [[float(x) for x in forma] for forma in d]
                    return [float(x) for x in d]
                a = _arm_dibujos(a, 22050,
                                 [_conv(d) for d in aj["arm_dibujos"]],
                                 aj.get("arm_amp") or None,
                                 aj.get("f0_modo", "auto"), aj.get("f0_hz", 150),
                                 float(aj.get("xfade_ms", 40)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [arm_dibujos] fallo: {exc!r}")
        # PITCH POR TRAMO: cambia el tono a lo largo del tiempo.
        try:
            if aj.get("pitch_tramo_on", 1) and aj.get("pitch_tramo"):
                a = _pitch_tramo(a, [float(x) for x in aj["pitch_tramo"]],
                                 float(aj.get("xfade_ms", 40)))
        except Exception as exc:  # noqa: BLE001
            print(f"  [pitch_tramo] fallo: {exc!r}")
        # RECORTE DEL SILENCIO FINAL: edge-tts deja ~0.3-0.5s de cola muda al
        # final de CADA frase. Al unir las frases (gapless) eso se escuchaba como
        # una "pausa rara". Recorto dejando una pausa NATURAL corta (120 ms).
        try:
            _t = (texto or "").rstrip()
            _dejar = (260 if _t.endswith(("?", "!")) else
                      230 if _t.endswith(".") else
                      95 if _t.endswith((",", ";", ":")) else 130)
            a = _recortar_silencio_final(a, 22050, dejar_ms=_dejar)
            a = _recortar_silencio_inicial(a, 22050, dejar_ms=30)
        except Exception as exc:  # noqa: BLE001
            print(f"  [recorte] fallo: {exc!r}")
        # AVISO AL CELU: mientras este wav suene, Vera tiene el audio focus.
        # El bucle de Termux lo consulta en /audio y reanuda VLC.
        try:
            _marcar_hablando(len(a) / 22050.0 + 0.6)
        except Exception:  # noqa: BLE001
            pass
        pcm = (_np.clip(a, -1, 1) * 32767).astype(_np.int16).tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
            w.writeframes(pcm)
        return buf.getvalue()
    except Exception as exc:
        print(f"  [edge-tts] fallo: {exc!r}")
        return None
    finally:
        # Borro el mp3 temporal del pedido (evita llenar /tmp con el streaming).
        # OJO: si `edge_tts` no se pudo importar, `mp3` NUNCA se asigno y esto
        # tiraba UnboundLocalError, que ENMASCARABA el error real (el log decia
        # "voz no responde" sin decir por que). Por eso se usa locals().
        _mp3 = locals().get("mp3")
        if _mp3:
            try:
                os.remove(_mp3)
            except OSError:
                pass


def _recortar_silencio_inicial(a, sr, dejar_ms=30, umbral_rel=0.03, piso=0.01):
    """Saca el silencio del PRINCIPIO de la frase (edge-tts deja ~150-200 ms).

    POR QUE (10/12, pedido de Leandro: "tenes que sacar el silencio inicial"):
    - Vera tarda en arrancar a hablar lo que dura ese silencio.
    - El "esta hablando" del cliente arranca antes de que suene la primera
      silaba, asi que el micro queda cerrado de mas (y se come la primera
      palabra del pedido cuando contesta).
    Se dejan `dejar_ms` para no comerse el ataque de la primera consonante.
    """
    import numpy as _np3
    n = len(a)
    if n < sr // 10:
        return a
    paso = max(1, sr // 200)                  # miro cada 5 ms (vectorizado)
    v = _np3.abs(_np3.asarray(a[::paso]).astype(_np3.float32))
    tope = float(v.max()) if v.size else 0.0
    if tope <= 0:
        return a
    escala = 32768.0 if tope > 1.5 else 1.0   # float (-1..1) o int16
    umbral = max(piso * escala, tope * umbral_rel)
    idx = _np3.flatnonzero(v > umbral)
    if not idx.size:
        return a
    ini = max(0, int(idx[0]) * paso - int(sr * dejar_ms / 1000.0))
    if n - ini < sr * 0.05:                   # si queda ridiculamente corto, no toco
        return a
    return a[ini:]


def _recortar_silencio_final(a, sr, dejar_ms=120, umbral=0.012):
    """Recorta el silencio del FINAL, dejando una pausa natural (`dejar_ms`).

    edge-tts deja una cola muda al final de cada frase; al pegar las frases se
    escucha como una pausa rara. Esto la recorta (sin tocar el inicio: ahi el
    silencio suele ser respiracion util).
    """
    import numpy as _np2
    n = len(a)
    if n < sr // 10:
        return a
    # VECTORIZADO (regla "GPU en CPU"): el `while` por muestra era un bucle de
    # Python (lento). Con numpy, el bucle va al C (SIMD): miro solo los puntos
    # cada 5 ms y busco el ULTIMO audible con `np.flatnonzero` (sin `for`).
    v = _np2.abs(a[::max(1, sr // 200)])       # muestreo cada 5 ms
    idx = _np2.flatnonzero(v > umbral)
    ult = int(idx[-1]) * max(1, sr // 200) if idx.size else n
    # dejo `dejar_ms` de cola (pero nunca menos de 40 ms ni mas que el total).
    cola = int(sr * dejar_ms / 1000.0)
    fin = min(n, ult + cola)
    if fin < sr * 0.05:                       # si quedo ridiculamente corto, no toco
        return a
    return a[:fin]


def _aplicar_cadencia(a, sr, perfil=None, intencion=None):
    """Ajusta RITMO (velocidad) y VOLUMEN para imitar la cadencia del usuario.

    Para motores que NO tienen rate/volume nativo (Piper). NO toca el timbre.
    `a` viene en escala int16 (float32).
    """
    import numpy as _np
    if perfil is None:
        try:
            import perfil_voz as _pv
            perfil = _pv.perfil_promedio()
        except Exception:  # noqa: BLE001
            perfil = None
    factor = 1.0
    # 1) RITMO en SILABAS/seg (base = velocidad real del motor, ver RITMO_BASE_SIL).
    if perfil:
        rs = perfil.get("ritmo_silabas_seg") or 0
        if rs > 0:
            factor = max(0.8, min(1.25, rs / RITMO_BASE_SIL))
    # 2) FRASEO segun la INTENCION (leve ajuste de velocidad).
    try:
        import perfil_voz as _pv2
        fr = _pv2.fraseo_para(intencion or "")
        factor *= max(0.85, min(1.15, 1.0 + (fr.get("rate_extra", 0) / 100.0)))
    except Exception:  # noqa: BLE001
        fr = {}
    if abs(factor - 1.0) > 0.03 and len(a) > 1:
        n = max(1, int(len(a) / factor))
        idx = _np.clip((_np.arange(n) * factor).astype(int), 0, len(a) - 1)
        a = a[idx]
    # 3) VOLUMEN: de dB del usuario a una ganancia acotada (+-6 dB).
    if perfil:
        db = perfil.get("db") or 0
        gan = 10 ** (max(-6, min(6, db + 20)) / 20.0)
        a = _np.clip(a * gan, -32768, 32767)
    return a


def _prosodia(a, sr, texto, intensidad=1.0):
    """VARIA la ENERGIA por frase (no el tiempo) para que no suene chato.

    Las uniones van con fundido: sin eso el cambio de nivel entre frases deja
    un escalon audible.
    """
    import re as _re
    import dsp_voz as _dsp
    if a is None or len(a) < sr // 4:
        return a
    frases = [f for f in _re.split(r"[.,;:?!]+", (texto or "").strip()) if f.strip()]
    n_tramos = max(1, min(5, len(frases)))
    if n_tramos < 2:
        return a
    gan = [1.0 + ((0.08 if k % 2 == 0 else -0.06) * intensidad) for k in range(n_tramos)]
    return _dsp.rampas_suaves(a, gan, sr)


def _resumen_cadencia():
    """Resumen del perfil de cadencia (para /salud): n, ritmo, db."""
    try:
        import perfil_voz as _pv
        p = _pv.perfil_promedio()
        if not p:
            return "sin datos"
        return f"n={p.get('n')} ritmo={p.get('ritmo_palabras_seg')} db={p.get('db')}"
    except Exception:  # noqa: BLE001
        return "n/d"


def sintetizar(texto, ronco=None):
    """Devuelve los bytes de un WAV con la voz Piper, o None.

    Si `ronco` es True, le aplica el efecto de voz ronca (pitch bajo + aspereza).
    """
    texto = _acento_voseo(texto)
    if ronco is None:
        ronco = os.environ.get("VOZ_RONCA", "").strip() in ("1", "si", "true", "yes")
    v = cargar_voz()
    if not v:
        return None
    trozos = list(v.synthesize(texto))
    if not trozos:
        return None
    sr = trozos[0].sample_rate
    pcm = b"".join(c.audio_int16_bytes for c in trozos)
    if ronco:
        try:
            import numpy as _np
            a = _np.frombuffer(pcm, dtype=_np.int16).astype(_np.float32)
            if len(a) > 1:
                factor = float(os.environ.get("VOZ_RONCA_PITCH", "0.72"))
                # BAJAR el pitch = estirar en el tiempo (leer mas lento).
                n = max(1, int(len(a) / factor))
                idx = _np.clip((_np.arange(n) * factor).astype(int), 0, len(a) - 1)
                a = a[idx]
                # aspereza: saturacion suave para que raspe
                a = _np.tanh(a / 32768.0 * 1.8) * 32768.0
                pcm = a.astype(_np.int16).tobytes()
        except Exception as exc:  # noqa: BLE001
            print(f"  [ronco] fallo: {exc!r}")
    # CADENCIA del usuario (ritmo + volumen). Asi Piper tambien imita como habla.
    try:
        import numpy as _np
        a = _np.frombuffer(pcm, dtype=_np.int16).astype(_np.float32)
        a = _aplicar_cadencia(a, sr, intencion=texto)
        a = _prosodia(a, sr, texto)
        pcm = a.astype(_np.int16).tobytes()
    except Exception as exc:  # noqa: BLE001
        print(f"  [cadencia] fallo: {exc!r}")
    # SILENCIO INICIAL tambien en Piper (deja ~100-200 ms antes de hablar).
    try:
        import numpy as _np
        _a = _np.frombuffer(pcm, dtype=_np.int16)
        _a = _recortar_silencio_inicial(_a, sr, dejar_ms=30)
        pcm = _a.astype(_np.int16).tobytes()
    except Exception as exc:  # noqa: BLE001
        print(f"  [recorte ini] fallo: {exc!r}")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return buf.getvalue()


OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODELO = os.environ.get("OLLAMA_MODELO", "llama3.2:3b")
LLM7_URL = "https://api.llm7.io/v1/chat/completions"
# LLM7 anonimo devuelve 429 a los 2-3 pedidos y el tope dura ~15 min. Sin este
# cortacircuitos cada llamada volvia a gastar un 429 y el log se llenaba de
# "[mistral-Nemo-Instruct-2407] fallo: HTTPError 429". El archivo es el mismo
# que usa tgbot/egm.py, asi los dos lados comparten el estado.
_RUTA_TOPE_LLM7 = os.path.join(BASE_PROYECTO, "tgbot", "memoria", "llm7_tope.txt")


def _llm7_topado():
    try:
        with open(_RUTA_TOPE_LLM7, encoding="utf-8") as f:
            return time.time() < float(f.read().strip() or 0)
    except (OSError, ValueError):
        return False


def _llm7_marcar_tope(segundos=900):
    try:
        os.makedirs(os.path.dirname(_RUTA_TOPE_LLM7), exist_ok=True)
        with open(_RUTA_TOPE_LLM7, "w", encoding="utf-8") as f:
            f.write("%.0f" % (time.time() + segundos))
    except OSError:
        pass


PROMPT_RIOPLATENSE = (
    "Conversacion en castellano rioplatense (Argentina). El usuario dice che, "
    "vos, tenes, podes, querés, dale, bueno, mira, aca, alla. "
    "Temas: agenda, recordatorios, coloquio, estudio, trabajo, musica, mate."
)

_ALUCINACIONES = (
    "gracias por ver el video", "subtitulos", "subtítulos", "subtitulado",
    "amara.org", "www.", "musica", "música", "aplausos", "risas",
    "gracias por ver", "subscribe", "suscribete", "suscríbete",
)


def _es_alucinacion(texto):
    """Whisper inventa frases tipicas cuando le mandas silencio. Filtro."""
    t = (texto or "").strip().lower()
    if not t or len(t) < 2:
        return True
    return any(a in t for a in _ALUCINACIONES)


import time as _time


_whisper_local = None


def _decodificar_a_pcm(audio_bytes):
    """Decodifica cualquier audio (webm/opus, ogg, wav) a PCM float32 16k.

    El celular manda el audio CRUDO (webm/opus) y aca se decodifica: asi el
    celular no crea contextos de audio (Android los limita y "frenaba").
    """
    import numpy as _np
    try:
        import av as _av
        cont = _av.open(io.BytesIO(audio_bytes))
        trozos = []
        sr = None
        for frame in cont.decode(audio=0):
            sr = frame.sample_rate
            arr = frame.to_ndarray()
            if arr.ndim > 1:            # varios canales -> promedio
                arr = arr.mean(axis=0)
            trozos.append(arr)
        cont.close()
        if not trozos or not sr:
            return None
        audio = _np.concatenate(trozos).astype(_np.float32)
        # PyAV devuelve int16 o float segun el codec; normalizo.
        if audio.dtype != _np.float32 or _np.abs(audio).max() > 1.5:
            audio = audio.astype(_np.float32)
        if _np.abs(audio).max() > 1.5:
            audio = audio / 32768.0
        if sr != 16000:
            idx = (_np.arange(int(len(audio) * 16000 / sr)) * sr / 16000).astype(int)
            audio = audio[idx]
        return audio
    except Exception as exc:  # noqa: BLE001
        print(f"  [decode] fallo: {exc!r}")
        return None


_whisper_rapido = None


def transcribir_rapido(audio_bytes):
    """Version RAPIDA para la transcripcion SIMULTANEA: usa el modelo 'tiny'
    (3-4x mas rapido que 'small'). Menos preciso, pero es solo para el texto en
    vivo; el turno final usa el modelo bueno."""
    global _whisper_rapido
    try:
        import io as _io
        import wave as _wave
        import numpy as _np
        if _whisper_rapido is None:
            from faster_whisper import WhisperModel
            _whisper_rapido = WhisperModel("base", device="cpu", compute_type="int8")
        audio = None
        if audio_bytes[:4] == b"RIFF":
            with _wave.open(_io.BytesIO(audio_bytes)) as w:
                sr = w.getframerate()
                pcm = _np.frombuffer(w.readframes(w.getnframes()), dtype=_np.int16)
            audio = pcm.astype(_np.float32) / 32768.0
            if sr != 16000:
                idx = (_np.arange(int(len(audio) * 16000 / sr)) * sr / 16000).astype(int)
                audio = audio[idx]
        else:
            audio = _decodificar_a_pcm(audio_bytes)
        if audio is None or len(audio) < 1600:
            return None
        # NORMALIZAR + VAD SUAVE, igual que la transcripcion final (08/12):
        # sin esto el PARCIAL seguia exigiendo gritar aunque el final estuviera
        # arreglado (la PWA vive del parcial).
        try:
            import numpy as _npr
            _pk = float(_npr.abs(audio).max()) if len(audio) else 0.0
            if _pk > 1e-4:
                audio = audio * min(20.0, 0.9 / _pk)
        except Exception:  # noqa: BLE001
            pass
        segs, _ = _whisper_rapido.transcribe(
            audio, language="es", beam_size=1, vad_filter=True,
            vad_parameters={"threshold": 0.25,
                            "min_silence_duration_ms": 500},
            condition_on_previous_text=False, no_speech_threshold=0.85,
            log_prob_threshold=-1.0)
        texto = " ".join(x.text for x in segs).strip() or None
        return texto
    except Exception as exc:  # noqa: BLE001
        print(f"  [whisper rapido] fallo: {exc!r}")
        return None


def transcribir_local(audio_bytes):
    """Oido local (faster-whisper). SIN TOPES: corre en la CPU propia.

    Acepta WAV o audio crudo (webm/opus): lo decodifica aca si hace falta.
    """
    return _whisper_pasada(audio_bytes, beam=5)


def transcribir_local_alt(audio_bytes):
    """SEGUNDA escucha, distinta (greedy, sin prompt). Sirve de contraste al
    Goldfish auditivo: si las dos coinciden, el oido esta seguro."""
    return _whisper_pasada(audio_bytes, beam=1, prompt=False)


def _dict_rioplatense():
    """Carga el diccionario rioplatense (prompt + hotwords). Si falla, defaults."""
    try:
        import rioplatense as _rp
        return _rp.prompt(), _rp.hotwords(), _rp.normalizar
    except Exception:  # noqa: BLE001
        return (PROMPT_RIOPLATENSE, None, lambda x: x)


def _whisper_pasada(audio_bytes, beam=5, prompt=True):
    """Una pasada de whisper. `beam`/`prompt` permiten una segunda escucha distinta."""
    global _whisper_local
    try:
        import io as _io
        import wave as _wave
        import numpy as _np
        if _whisper_local is None:
            from faster_whisper import WhisperModel
            modelo = os.environ.get("WHISPER_LOCAL", "base")
            _whisper_local = WhisperModel(modelo, device="cpu", compute_type="int8")
        # ¿Es WAV? Lo leo directo. Si no, lo decodifico (webm/opus del celu).
        audio = None
        if audio_bytes[:4] == b"RIFF":
            with _wave.open(_io.BytesIO(audio_bytes)) as w:
                sr = w.getframerate()
                pcm = _np.frombuffer(w.readframes(w.getnframes()), dtype=_np.int16)
            audio = pcm.astype(_np.float32) / 32768.0
            if sr != 16000:
                idx = (_np.arange(int(len(audio) * 16000 / sr)) * sr / 16000).astype(int)
                audio = audio[idx]
        else:
            audio = _decodificar_a_pcm(audio_bytes)
        if audio is None or len(audio) < 1600:   # <0.1s: nada
            return None
        # DICCIONARIO RIOPLATENSE: prompt de estilo + hotwords (che, voseo,
        # imperativos, lunfardo). Sin esto, el oido entiende castellano neutro y
        # se pierde el "che" y los acentos.
        prompt_txt, hot, normalizar = _dict_rioplatense()
        segs, _ = _whisper_local.transcribe(
            audio,
            language="es",
            beam_size=beam,
            # VAD SUAVE (08/12): Leandro: "tengo que gritar para que me tome lo
            # que estoy diciendo". Con vad_filter=True + no_speech=0.6 el audio
            # SUAVE se descartaba como "no es voz". Se filtra el silencio igual
            # pero con umbral bajo, y "no_speech" se relaja.
            vad_filter=True,
            vad_parameters={"threshold": 0.25,
                            "min_silence_duration_ms": 500},
            condition_on_previous_text=False,  # evita bucles de alucinacion
            no_speech_threshold=0.85,
            log_prob_threshold=-1.0,
            initial_prompt=(prompt_txt if prompt else None),
            hotwords=(hot if prompt else None),
        )
        texto = " ".join(x.text for x in segs).strip() or None
        return normalizar(texto) if texto else None
    except Exception as exc:  # noqa: BLE001
        print(f"  [whisper local] fallo: {exc!r}")
        return None


def transcribir(wav_bytes, alternativa=None):
    """Oido: Whisper LOCAL (faster-whisper). SIN TOPES, corre en la CPU propia.

    OVH se saco de raiz: daba 2 pedidos/minuto y encima cobra con key.
    `alternativa` (opcional) es una SEGUNDA escucha (beam distinto) que usa el
    Goldfish auditivo para decidir si la principal "escucho cualquiera".
    """
    texto = transcribir_local(wav_bytes)
    if texto and not _es_alucinacion(texto):
        return texto
    return None


def transcribir_con_auditoria(wav_bytes, historial=None):
    """Oido + GOLDFISH AUDITIVO: dos escuchas y, si una vino rara, la rectifica.

    - Escucha 1: beam 5 (la principal, precisa).
    - Escucha 2: greedy (rapida, distinta) -> sirve de contraste.
    - Si las DOS coinciden (o son parecidas), el oido esta seguro: NO gasta el
      panel (latencia baja). Solo cuando DIFIEREN mucho, el panel auditivo
      compara + el contexto y rectifica. Asi el "escuchar" cuesta solo cuando
      hace falta.
    Devuelve (texto_final, info).
    """
    principal = transcribir(wav_bytes)
    if not principal:
        return None, {"ok": True, "motivo": "", "alternativa": ""}
    # UNA SOLA ESCUCHA cuando el texto cierra. La segunda pasada (y el panel)
    # existen solo para dudar de una transcripcion RARA; hacerlas siempre
    # costaba el DOBLE con frases largas. Leandro: *"se demora demasiado en
    # responder"*.
    if not _transcripcion_rara(principal):
        return principal, {"ok": True, "motivo": "escucha unica",
                           "alternativa": ""}
    alternativa = ""
    try:
        alternativa = transcribir_local_alt(wav_bytes) or ""
    except Exception:  # noqa: BLE001
        alternativa = ""
    # Si las dos escuchas coinciden lo suficiente, no hace falta el panel.
    try:
        import difflib as _dl
        parecido = _dl.SequenceMatcher(
            None, principal.lower(), (alternativa or principal).lower()).ratio()
    except Exception:  # noqa: BLE001
        parecido = 1.0
    if alternativa and parecido >= 0.6 and not _transcripcion_rara(principal):
        return principal, {"ok": True, "motivo": "escuchas coinciden",
                           "alternativa": alternativa}
    # Las escuchas DIFIEREN (o la principal es rara): que decida el panel auditivo.
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import egm as _eg
        res = _eg.auditar_transcripcion(principal, alternativa, historial)
        log(f"👂 goldfish auditivo: ok={res.get('ok')} {res.get('motivo','')[:60]}")
        return res.get("texto") or principal, {
            "ok": res.get("ok", True), "motivo": res.get("motivo", ""),
            "alternativa": alternativa}
    except Exception as exc:  # noqa: BLE001
        log(f"auditoria fallo: {exc!r}")
        return principal, {"ok": True, "motivo": "", "alternativa": alternativa}


def _perfilar_en_segundo_plano(ruta, transcripcion):
    """Analiza el perfil de la voz (dB, ritmo, silabas) sin frenar la respuesta."""
    try:
        import perfil_voz as _pv
        _pv._guardar(_pv.analizar(ruta, texto=transcripcion))
        log("perfil de voz guardado")
        # GOLDFISH: abstrae REGLAS POR SILABA de MI voz y las guarda como
        # conclusion (asi el habla varia silaba a silaba).
        try:
            _rs = _pv.reglas_silabas()
            if _rs.get("reglas"):
                import mejora as _mej
                _mej._agregar_leccion("\n".join(
                    f"- (Mi voz/silaba) {r}" for r in _rs["reglas"]))
                log("reglas de silabas guardadas")
            # REGLAS POR PALABRA / INTENCION (los goldfish abstraen).
            _rp = _pv.reglas_palabras()
            if _rp.get("reglas"):
                import mejora as _mej2
                _mej2._agregar_leccion("\n".join(
                    f"- (Mi voz/palabra) {r}" for r in _rp["reglas"]))
                log("reglas de palabras/intencion guardadas")
        except Exception as _er:  # noqa: BLE001
            log(f"reglas silabas fallo: {_er!r}")
    except Exception as exc:  # noqa: BLE001
        log(f"perfil fallo: {exc!r}")
    finally:
        try:
            os.unlink(ruta)
        except OSError:
            pass


def _transcripcion_rara(texto):
    """Heuristica barata: la transcripcion parece basura (palabra sin vocales, etc.)."""
    import re as _re
    t = (texto or "").strip()
    if len(t) < 3:
        return True
    palabras = _re.findall(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]+", t)
    if not palabras:
        return True
    # Palabra larga SIN ninguna vocal (raro en español) -> sospechosa.
    for p in palabras:
        if len(p) >= 5 and not _re.search(r"[aeiouáéíóú]", p.lower()):
            return True
    return False


def _mensajes(texto, historial, herramientas=True):
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        _ah = _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
    except Exception:
        _ah = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=-3)))
    _dias = ["lunes","martes","miercoles","jueves","viernes","sabado","domingo"]
    hora = (f"Ahora es {_dias[_ah.weekday()]} {_ah.day}/{_ah.month} a las "
            f"{_ah.hour}:{_ah.minute:02d} (hora de Buenos Aires). ")
    # Instrucciones EXTRA de quien llama (ej: la agenda). Se AGREGAN a la
    # personalidad; van por threading.local para que las vea toda la cascada.
    extra = getattr(_EXTRA, "sistema", "") or ""
    sistema = hora + PERSONALIDAD + (PROMPT_HERRAMIENTAS if herramientas else "") + extra
    m = [{"role": "system", "content": sistema}]
    if historial:
        m.extend(historial[-8:])
    m.append({"role": "user", "content": texto})
    return m


_MULETILLAS = (
    "en que puedo ayudarte", "en que te puedo ayudar", "de que puedo ayudarte",
    "de que te puedo ayudar", "en que puedo asistirte", "en que te puedo asistir",
    "como puedo ayudarte", "como puedo asistirte", "estoy aqui para ayudarte",
    "estoy para ayudarte", "en que puedo ser util", "en que te puedo ser util",
)

# Frases de ESQUIVE cuando le piden una OPINION. Vera NO esquiva: opina.
_ESQUIVES = (
    "no tengo opinion", "no tengo una opinion", "no tengo opiniones",
    "no tengo opiniones propias", "no es mi rol opinar", "no es mi rol",
    "no puedo opinar", "no puedo dar mi opinion", "no puedo darte mi opinion",
    "soy una asistente", "soy un asistente", "soy solo una asistente",
    "no tengo creencias", "no tengo preferencias", "no tengo sentimientos",
    "no tengo una postura", "no tengo postura", "no me corresponde opinar",
    "no estoy para opinar", "mejor consulta fuentes", "mejor pregunta en",
    "mejor busca informacion en fuentes", "no deberia opinar",
)


def _es_esquive(resp):
    """True si la respuesta ESQUIVA una opinion (no quiere mojarse)."""
    if not resp:
        return False
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", resp.lower())
                if unicodedata.category(c) != "Mn")
    return any(e in t for e in _ESQUIVES)


def _piden_opinion(texto):
    """True si el usuario pide una OPINION (para forzar que opine)."""
    if not texto:
        return False
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                if unicodedata.category(c) != "Mn")
    gat = ("que opinas", "que opinas", "que opina", "tu opinion", "que pensas",
           "que piensas", "opinas de", "opinas sobre", "opinas del", "opinas de la",
           "que te parece", "como ves", "jugatela", "animate", "anímate",
           "que onda con", "tu punto de vista", "que decis", "que decís")
    return any(g in t for g in gat)


def _sacar_muletilla(resp):
    """Saca las frases de chatbot ('en que puedo ayudarte', etc.).

    El prompt las prohibe, pero los modelos chicos (Ollama) desobedecen. Saco
    SOLO la muletilla y dejo el resto de la respuesta intacto (asi "De nada, ¿en
    que puedo ayudarte?" queda "De nada."). Si no queda nada util, pongo un
    reemplazo humano.
    """
    if not resp:
        return resp
    t = resp.strip()
    import re as _re
    import unicodedata

def _respuesta_es_herramienta(resp):
    """Si el cerebro contesta con una herramienta, la ejecuto y devuelvo su salida.

    Da la otra via: ademas de las palabras clave, el propio modelo puede decidir
    usar BUSCAR_WEB o PROGRAMAR. Si no es una herramienta, devuelve None.
    """
    if not resp:
        return None
    arriba = resp.strip().upper()
    if arriba.startswith("BUSCAR_WEB"):
        consulta = resp.strip()[len("BUSCAR_WEB"):].lstrip(" :").strip()
        log(f"🌐 buscar_web (decidido por el modelo): {consulta[:60]!r}")
        info = _buscar_web(consulta)
        r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407",
                   f"El usuario pregunto: {consulta}\n\nDatos de internet:\n{info}\n\n"
                   "Contestale corto y natural, en rioplatense, con esos datos.",
                   None, timeout=20, herramientas=False)
        return r or info
    if arriba.startswith("REVISAR_AGENDA"):
        consulta = resp.strip()[len("REVISAR_AGENDA"):].lstrip(" :").strip()
        log(f"📅 revisar_agenda (decidido por el modelo): {consulta[:60]!r}")
        info = _revisar_agenda(consulta)
        r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407",
                   f"El usuario pregunto: {consulta}\n\nDatos de la agenda:\n{info}\n\n"
                   "Contestale corto y natural, en rioplatense, con esos datos.",
                   None, timeout=20, herramientas=False)
        return r or info
    if arriba.startswith("PROGRAMAR"):
        pedido = resp.strip()[len("PROGRAMAR"):].lstrip(" :").strip()
        log(f"🔧 programar (decidido por el modelo): {pedido[:60]!r}")
        return _programar(pedido)
    return None


def _es_eco_de_prompt(texto):
    """Detecta cuando el modelo devuelve el system prompt en vez de contestar.

    Le pasa a algunos modelos chicos (gemma): repiten las instrucciones. Se
    descarta la respuesta y la cascada prueba el cerebro siguiente.
    """
    t = (texto or "").strip().lower()
    if not t:
        return False
    # Frases que solo aparecen en las INSTRUCCIONES, nunca en una respuesta.
    marcas = ("sos vera", "asistente argentina", "contestas corto",
              "nada de listas", "si no entendes algo",
              "tenes dos herramientas", "buscar_web <", "programar <")
    if any(m in t for m in marcas):
        return True
    # O el arranque del prompt tal cual (eco literal de la primera frase).
    return t.startswith("sos vera") or t.startswith("tenes dos herramientas")


def _es_eco_del_usuario(texto, respuesta):
    """True si la respuesta es (casi) una COPIA de lo que dijo el usuario.

    Pasa con modelos chicos: en vez de contestar, repiten el mensaje del usuario
    ("dale avisame" -> "ya te dije, avisame vos cuando quieras"). Eso suena a que
    Vera le devuelve SUS palabras. Se detecta por parecido alto y por contener la
    frase entera del usuario.
    """
    import re as _re
    import unicodedata

    def _plano(x):
        x = unicodedata.normalize("NFD", (x or "").lower())
        x = "".join(c for c in x if unicodedata.category(c) != "Mn")
        x = _re.sub(r"[^a-z0-9 ]+", " ", x)
        return " ".join(x.split())

    a, b = _plano(texto), _plano(respuesta)
    if not a or not b:
        return False
    if len(a) < 6:
        return False
    # Si la respuesta CONTIENE la frase entera del usuario -> es eco.
    if a in b:
        return True
    # Si son muy parecidas (mismas palabras, casi) -> es eco.
    try:
        import difflib as _dl
        if _dl.SequenceMatcher(None, a, b).ratio() >= 0.8:
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _pedir(url, modelo, texto, historial, headers=None, timeout=25, herramientas=True,
           temperature=None, sistema=None):
    """Un pedido a una API compatible con OpenAI. Devuelve el texto o None."""
    mensajes = _mensajes(texto, historial, herramientas)
    if sistema is not None:
        mensajes[0] = {"role": "system", "content": sistema}
    cuerpo_d = {"model": modelo, "messages": mensajes,
                "max_tokens": 300, "stream": False}
    if temperature is not None:
        cuerpo_d["temperature"] = temperature
    cuerpo = json.dumps(cuerpo_d).encode()
    h = {"Content-Type": "application/json"}
    if headers:
        h.update(headers)
    if url == LLM7_URL and _llm7_topado():
        return None
    try:
        req = urllib.request.Request(url, data=cuerpo, method="POST", headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        resp = (d["choices"][0]["message"].get("content") or "").strip()
        if _es_eco_de_prompt(resp):
            print(f"  [{modelo}] eco del prompt, lo descarto")
            return None
        return resp or None
    except Exception as exc:  # noqa: BLE001
        txt = str(exc)
        if url == LLM7_URL and ("429" in txt or "Too Many" in txt):
            # Un solo aviso por corte: el 429 se repite en cada vuelta y
            # ensuciaba el log entero.
            if not _llm7_topado():
                print(f"  [{modelo}] 429: LLM7 topado 15 min, salto al respaldo")
            _llm7_marcar_tope(900)
            return None
        print(f"  [{modelo}] fallo: {exc!r}")
        return None


# Mapa pedido por voz: la PWA lo consulta y abre la webapp.
_MAP_PEND = {"url": "", "q": "", "ts": 0.0}


def _datos_mapa(texto, coords=None):
    """Los DATOS del mapa: origen, destino, km/min y transporte publico.

    Lo usan IGUAL el GET /mapa (la PWA) y el POST /mapa (el agente). Antes el
    POST usaba `pistas()` (texto generico) y el agente contestaba sin km ni
    transporte mientras el GET funcionaba: dos caminos, dos respuestas.

    `coords`: dict opcional con olat/olon/dlat/dlon/plat/plon ya resueltos.
    """
    import mapas as _mp
    _txt = (texto or "").strip()
    # VETO (01/01): si lo que llega es una ORDEN o un pedido de musica
    # ("poneme una playlist de blues"), no es un lugar. Sin esto el
    # geocoder devolvia cualquier cosa (devolvio "Unilever Argentina").
    if _es_comando_no_lugar(_txt):
        return ""
    _c = coords or {}
    def _f(n):
        try:
            return float(_c.get(n))
        except (TypeError, ValueError):
            return None
    _la = [_f("olat"), _f("olon"), _f("dlat"), _f("dlon")]
    _pa = [_f("plat"), _f("plon")]
    if None not in _pa:
        _nom = _mp.que_hay_en(_pa[0], _pa[1]) or _txt
        return "PUNTO: %s\n(%s)" % (_nom, _txt)
    if None not in _la:
        _oo = {"lat": _la[0], "lon": _la[1], "nombre": _txt}
        _dd = {"lat": _la[2], "lon": _la[3], "nombre": _txt}
        _rr = _mp.ruta(_oo, _dd, "driving")
        _no = _rotular_aeropuerto(_txt, _mp.que_hay_en(_la[0], _la[1]) or _txt)
        _nd = _mp.que_hay_en(_la[2], _la[3]) or _txt
        out = "ORIGEN: %s\nDESTINO: %s" % (_no, _nd)
        if _rr:
            out += "\nEN AUTO/TAXI: %s (verificado)" % _rr["resumen"]
        _tp = _transporte_para_mapa(
            {"lat": _la[0], "lon": _la[1], "nombre": _no},
            {"lat": _la[2], "lon": _la[3], "nombre": _nd})
        if _tp:
            out += "\n" + _tp
        return out
    # Sin coordenadas: se resuelve con el MISMO motor que usa Vera.
    _trm = _mp.tramo(_txt)
    _om = _trm.get("origen")
    _dm = _trm.get("destino")
    if _om and _dm:
        _rr = _mp.ruta(_om, _dm, "driving")
        out = "ORIGEN: %s\nDESTINO: %s" % (
            _rotular_aeropuerto(_txt, _om.get("nombre") or ""),
            _dm.get("nombre") or "")
        if _rr:
            out += "\nEN AUTO/TAXI: %s (verificado)" % _rr["resumen"]
        _tp = _transporte_para_mapa(_om, _dm)
        if _tp:
            out += "\n" + _tp
        return out
    if _om or _dm:
        _solo = _om or _dm
        return "PUNTO: %s\n(%s)" % (
            (_solo.get("nombre") or _txt).split(",")[0],
            _solo.get("nombre") or _txt)
    return _mp.pistas(_txt) or ""


def _transporte_para_mapa(origen, destino, tope=6.0):
    """Lineas de subte/colectivo/tren para el mapa, RAPIDO y con tope.

    POR QUE (08/12): Leandro pidio "de obelisco a retiro" y el mapa mostraba
    solo "EN AUTO/TAXI". `pasos_viaje` (el que arma el recorrido completo) tarda
    ~34 s: demasiado para el mapa. `gtfs_ba.lineas_directas` sale del GTFS local
    y responde en ~2 s la primera vez y 0.00 s despues (cache en disco).
    Ademas se corre en un hilo con tope: si el GTFS no esta, el mapa sale igual.
    """
    import threading as _th
    caja = {}

    def _correr():
        try:
            import sys as _sm
            if os.path.join(BASE_PROYECTO, "tgbot") not in _sm.path:
                _sm.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import gtfs_ba as _gt
            caja["r"] = _gt.lineas_directas(origen, destino, limite=5) or []
        except Exception as _ex:  # noqa: BLE001
            print("  [mapa transporte] %r" % (_ex,))

    h = _th.Thread(target=_correr, daemon=True)
    h.start()
    h.join(tope)
    if h.is_alive() or not caja.get("r"):
        return ""
    subte, bondi = [], []
    for v in caja["r"]:
        _l = (v.get("linea") or "").strip()
        if not _l:
            continue
        (subte if v.get("tipo") == "subway" else bondi).append(_l)
    partes = []
    if subte:
        partes.append("subte " + ", ".join(subte[:3]))
    if bondi:
        partes.append("colectivo " + ", ".join(bondi[:4]))
    if not partes:
        return ""
    return "EN TRANSPORTE PUBLICO: " + " / ".join(partes)


def _pedir_stream(url, modelo, mensajes, headers=None, timeout=60):
    import urllib.request as _ur
    cuerpo = json.dumps({"model": modelo, "messages": mensajes, "max_tokens": 400, "stream": True}).encode()
    h = {"Content-Type": "application/json"}
    if headers:
        h.update(headers)
    try:
        req = _ur.Request(url, data=cuerpo, method="POST", headers=h)
        with _ur.urlopen(req, timeout=timeout) as r:
            for linea in r:
                ln = linea.decode("utf-8", "replace").strip()
                if not ln or not ln.startswith("data:"):
                    continue
                try:
                    d = json.loads(ln[5:].strip())
                    trozo = d.get("choices",[{}])[0].get("delta",{}).get("content") or ""
                    if trozo:
                        yield trozo
                except Exception:
                    continue
    except Exception as exc:
        print(f"  [stream] fallo: {exc!r}")


# cache del arbitro de eco (par dicho_ia/oido -> veredicto)
_ECO_CACHE = {}
_ECO_CACHE_LOCK = threading.Lock()

# ---- ARBITRO DE ECO CON IA ----
# El heurístico de texto (recortar, pEco, cobertura) falla en un caso real:
# Vera dice "hola como estas hoy viernes" y el ASR entrega "aca andamos me
# escuchaste", que es SU voz mezclada con ruido. No hay reglas que cubran
# todas las deformaciones, asi que cuando el heurístico DUDA se le pregunta al
# modelo, igual que se hace con la agenda.
#
# Devuelve:
#   "eco"     -> todo lo que se oyo es de Vera: descartar
#   "usuario" -> es el usuario: procesar el turno
#   "duda"    -> no se pudo decidir (sin modelo, timeout): que decida el cliente
_ECOREGLAS = (
    "Sos un detector de ECO en una llamada de voz. A = lo que dijo el asistente "
    "(Vera). B = lo que transcribio el microfono.\n"
    "Contesta SOLO una palabra: ECO o USUARIO.\n"
    "ECO: B es un pedazo de A (puede faltarle el principio o el final, estar "
    "deformado o con palabras cambiadas por el ASR). El que habla es Vera.\n"
    "USUARIO: B dice algo que NO esta en A: un pedido, una pregunta, un dato "
    "nuevo, o una respuesta corta (si, no, dale, bueno, listo).\n"
    "Ejemplos:\n"
    'A: "De Biblioteca Nacional a Calle de Enero son 12.8 km, unos 14 minutos en auto. El mapa ya se abrio."\n'
    'B: "kilometros unos 14 minutos en auto el mapa ya se abrio"\n-> ECO\n'
    'A: "Te escucho perfecto, decime que necesitas."\n'
    'B: "te escucho perfecto decime que necesitas"\n-> ECO\n'
    'A: "De Biblioteca Nacional a Calle de Enero son 12.8 km. El mapa ya se abrio."\n'
    'B: "che queria ver si me escuchabas"\n-> USUARIO\n'
    'A: "De Biblioteca Nacional a Calle de Enero son 12.8 km. El mapa ya se abrio."\n'
    'B: "dale poneme algo de funk"\n-> USUARIO\n'
    'A: "Son las tres de la tarde."\nB: "son las tres"\n-> ECO\n'
    "No expliques. Solo ECO o USUARIO."
)



def arbitrar_eco(dicho_ia, oido, timeout=6):
    """Le pregunta al modelo si `oido` es eco de `dicho_ia`. Cachea por par."""
    oido = (oido or "").strip()
    dicho_ia = (dicho_ia or "").strip()
    if not oido:
        return "eco"
    if not dicho_ia:
        return "usuario"
    clave = (dicho_ia[-300:], oido)
    with _ECO_CACHE_LOCK:
        if clave in _ECO_CACHE:
            return _ECO_CACHE[clave]
    veredicto = "duda"
    if NVIDIA_KEY:
        mensajes = [
            {"role": "system", "content": _ECOREGLAS},
            {"role": "user", "content": "A) %s\nB) %s" % (dicho_ia, oido)},
        ]
        try:
            # NO streaming: para una palabra alcanza y el stream fallaba
            # (devolvia vacio -> "duda" siempre).
            _r = _pedir(f"{NVIDIA_BASE}/chat/completions",
                        "qwen/qwen4-35b-a3b",
                        "A) %s\nB) %s" % (dicho_ia, oido), None,
                        headers={"Authorization": f"Bearer {NVIDIA_KEY}"},
                        timeout=max(10, timeout), herramientas=False,
                        temperature=0.0, sistema=_ECOREGLAS)
            r = (_r or "").strip().upper()
            if "ECO" in r and "USUARIO" not in r:
                veredicto = "eco"
            elif "USUARIO" in r:
                veredicto = "usuario"
        except Exception as exc:  # noqa: BLE001
            print(f"  [eco-ia] fallo: {exc!r}")
    if veredicto != "duda":
        with _ECO_CACHE_LOCK:
            if len(_ECO_CACHE) > 200:
                _ECO_CACHE.clear()
            _ECO_CACHE[clave] = veredicto
    return veredicto


# Centinela: el primer "trozo" que avisa que hay que PENSAR (el cliente dice
# "bueno, ahi lo pienso" al toque, en vez de quedarse en silencio).
AVISO_PENSAR = "\x00PENSAR"
# Centinela de REVISION: al final del stream. El cliente toma lo que ya dijo,
# lo manda a revisar al goldfish y, si lo corrige, dice "che, me corrijo" + la
# version corregida. Asi el agente tira lo que le sale YA y se autocorrige.
AVISO_REVISAR = "\x00REVISAR"

def _pedido_pesado(texto):
    """True si el pedido va a tardar (tools, goldfish, analisis). Lo decide el
    SERVIDOR: asi el cliente no adivina con heuristicas."""
    t = (texto or "").lower()
    # OJO (08/12): ANTES alcanzaba con `len(t) >= 60` para avisar "lo pienso".
    # En una llamada real eso hizo que Vera dijera "Dale, te pienso un toque" en
    # CASI TODOS los turnos (una frase normal de 60 caracteres ya avisaba).
    # Ahora el largo NO alcanza: hace falta una marca de pedido que TARDA, o un
    # pedido claramente largo (140+), que es donde si conviene avisar.
    if len(t) >= 140:
        return True
    # SOLO lo que TARDA de verdad. Los tools instantaneos (agenda, reglas) NO
    # van aca: si avisara, diria "lo pienso" y contestaria en 0.05s.
    marcas = ("opina", "opiná", "conviene", "pensa", "pensá", "analiza", "analizá",
              "critica", "criticá",
              "planifica", "planificá", "resolv", "compar", "explica", "explicá",
              "evalua", "evaluá", "resumi", "resumí", "estudia", "estudiá",
              "investiga", "investigá", "convoca", "congreso", "debate", "mundo",
              "universidad", "teorema", "demostra", "demostrá", "razona", "razoná",
              "refutá", "refuta", "descubri", "descubrí",
              # MAPAS (08/12): resolver un trayecto tarda 8-15 s (geocoding +
              # GTFS + ruta). Sin aviso, el usuario se queda en silencio y cree
              # que "no escucha" / "me tala la frase".
              "mapa", "trayecto", "como llego", "como voy", "colectivo",
              "subte", "bondi", "recorrido", "cuanto tardo", "distancia",
              "de obelisco", "a retiro")
    return any(m in t for m in marcas)


def _parece_pedido_estudio(texto):
    """True si el pedido es un pedido de ESTUDIO. Lo decide LA IA.

    Pedido de Leandro: *"Eso lo tiene que detectar la ia"* y *"Estudiar es a
    pedido unicamente"*.

    ORDEN: primero el piso barato (verbo de estudio, "universidad/facultad").
    Si eso no alcanza, se le pregunta al modelo (`_ia_decide_estudio`), que
    entiende formas que ninguna lista anticipa ("mandalos a la facultad a ver
    lo de las visas"). Si no hay modelo, se queda con el piso barato: NUNCA se
    estudia por las dudas (eso es lo que metia resultados crudos en el chat).
    """
    try:
        import sys as _sun
        _sun.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import universidad as _uni
        if _uni.parece_estudio(texto):
            return True
        # Sin verbo ni "universidad": la decision sale del BATCH que ya se hizo
        # para el agente (0 pedidos extra al modelo).
        _, _est = _clasificar(texto)
        return bool(_est)
    except Exception as _exc:  # noqa: BLE001
        print("  [estudio-ia] fallo: %r" % (_exc,))
        return False


def _auditar(texto, respuesta, canal=None):
    """LA IA AUDITA EL HARNESS en CADA respuesta (pedido de Leandro).

    *"La ia dijimos que audite el harness"*. `harness.evaluar()` revisa si la
    respuesta encorseta (deriva al usuario, se declara incapaz, pide lo que
    deberia resolver). Antes SOLO se usaba dentro de `agente_general.resolver`,
    asi que las respuestas que venian de las herramientas, de los paneles o de
    la cascada nunca se auditaban.

    Si encorseta, se deja anotado en la mejora y se marca para que el que llama
    pueda reintentar. Devuelve el veredicto ({} si no se pudo auditar).
    """
    try:
        if os.environ.get("AUDITAR", "1") != "1":
            return {}
        import sys as _sau
        _sau.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import harness as _hn
        v = _hn.evaluar(texto, respuesta)
        _hn.anotar(v, texto)
        print("  [auditoria] revisado (%s) encorseta=%s"
              % ((canal or "?"), bool(v.get("encorseta"))))
        if v.get("encorseta"):
            print("  [auditoria] ENCORSETO: %s" % ((v.get("motivos") or [""])[0],))
        return v or {}
    except Exception as _exc:  # noqa: BLE001
        print("  [auditoria] fallo: %r" % (_exc,))
        return {}


def _estado_universidad():
    """La universidad de goldfish: activa?, cuantos temas, ultima vez.

    Devuelve un dict corto para /salud y para que el agente lo pueda reportar.
    """
    try:
        import sys as _su
        _su.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import universidad as _uni
        d = _uni._leer_estado()
        _ult = d.get("ultimo_estudio") or 0
        _hace = int(time.time() - float(_ult)) if _ult else None
        return {"activa": bool(_uni.activa()),
                "temas": len(d.get("temas") or []),
                "ultimo_estudio_hace_seg": _hace,
                "departamentos": len(_uni.DEPARTAMENTOS)}
    except Exception as _exc:  # noqa: BLE001
        return {"error": repr(_exc)[:120]}


def _publicar_en_chat(texto, respuesta, canal=None):
    """Deja el turno en el CHAT DEL AGENTE aunque haya contestado Vera.

    Pedido de Leandro: *"Y que los chats vayan a agente openhands carajo"*. Se
    publica en un hilo aparte para no sumarle latencia a la respuesta: el usuario
    ya tiene su contestacion, el chat se actualiza detras.
    """
    try:
        if os.environ.get("CHAT_PUBLICAR", "1") != "1":
            return
        import threading as _thp
        import sys as _sp
        _sp.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import agente_general as _agp
        _thp.Thread(target=_agp.publicar, daemon=True,
                    kwargs={"texto": texto, "respuesta": respuesta,
                            "canal": canal}).start()
    except Exception as _exc:  # noqa: BLE001
        print("  [publicar] no pude lanzar: %r" % (_exc,))


def _pide_leyes(texto):
    """GUARDA UNICA del descubrimiento de leyes.

    Medido 28/11: "me entendiste lo que te dije" (6 palabras) disparaba un
    DESCUBRIMIENTO DE LEYES y tardaba 100 s. El guard por cantidad de palabras
    no alcanzaba, y habia TRES lugares que llamaban a `leyes.es_pedido` y solo
    UNO tenia la guarda. Ahora la guarda vive aca y la usan los tres.
    """
    t = (texto or "").strip()
    tl = t.lower()
    if len(t.split()) < 4:
        return False
    _senales = ("ley", "leyes", "patron", "regularidad", "formula",
                "matematic", "numero", "numeros", "secuencia", "sucesion",
                "teorema", "demostra", "proporcion", "estadistic", "promedio",
                "tendencia", "calculo", "calcular", "comproba", "verifica")
    if not any(k in tl for k in _senales):
        return False
    try:
        import sys as _sl2
        _sl2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import leyes as _ly2
        return bool(_ly2.es_pedido(t))
    except Exception:  # noqa: BLE001
        return False


def _paneles_a_pedido(texto):
    """PANELES DE GOLDFISH CON ARBOL, A PEDIDO y con WEB OBLIGATORIA.

    Pedido de Leandro: *"los paneles de goldfish espontaneos con arbol
    mantenerlos pero a pedido con acceso web si o si"*.

    Se arma solo si el usuario lo PIDE (`paneles.parece_pedido_paneles`): antes
    se disparaban solos en cada "pedido que amerita pensar" y competian con el
    agente por el mismo cerebro saturado. Devuelve "" si no corresponde o si el
    arbol no produjo nada -> el que llama sigue con la cascada.
    """
    try:
        import sys as _spn
        _spn.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import paneles as _pn
        if not _pn.parece_pedido_paneles(texto):
            return ""
        # EN SEGUNDO PLANO: el arbol con web y debate tarda minutos. Bloquear el
        # turno hacia que la PWA y el chat se quedaran mudos (270 s medidos).
        # Ahora se devuelve el aviso YA y el resultado se publica en el chat del
        # agente cuando termina. Se devuelve un aviso no vacio para que el que
        # llama no siga a la cascada (ya hay un pedido en curso).
        def _correr():
            try:
                _t2 = _pn.armar(texto)
                if _t2:
                    _EXTRA.ya_publicado = True
                    _publicar_en_chat(texto, _t2[:1500], "paneles")
            except Exception as _e2:  # noqa: BLE001
                print("  [paneles] en 2do plano: %r" % (_e2,))
        import threading as _thp2
        _thp2.Thread(target=_correr, daemon=True).start()
        return ("Dale, los goldfish estan pensando eso con material de la web. "
                "El resultado te queda en el chat del agente.")
    except Exception as _exc:  # noqa: BLE001
        print("  [paneles] fallo: %r" % (_exc,))
        return ""


def _pide_transporte(texto):
    """True si pide INFO DE TRANSPORTE (a pie, subte, colectivo, transito)."""
    t = (texto or "").strip().lower()
    if len(t) < 8:
        return False
    import unicodedata as _ud
    _p = "".join(c for c in _ud.normalize("NFD", t)
                 if _ud.category(c) != "Mn")
    return any(k in _p for k in (
        "a pie", "caminando", "en subte", "en metro", "que subte", "que linea",
        "que colectivo", "que bondi", "en colectivo", "en bondi", "en tren",
        "cuanto tardo", "cuanto demora", "como me conviene ir", "en bici",
        "transito", "trafico", "hay mucho trafico", "esta complicado",
    ))


def _transporte_de_paso(texto, canal=None):
    """TRANSPORTE por VOZ: tiempos a pie/auto/bici, transito y lineas.

    Pedido de Leandro: *"que todo eso que implementas se pueda por voz"*.
    """
    try:
        if not _pide_transporte(texto):
            return ""
        # VETO (01/01): un pedido de musica/playlist no es un lugar. Sin esto
        # "poneme una playlist de blues" entraba por "bus" (de blues) y el
        # geocoder devolvia "Unilever Argentina".
        if _es_comando_no_lugar(texto):
            return ""
        # Si es un pedido de NAVEGACION ("como ir a pie desde X hasta Y"), lo
        # maneja `_navegar_de_paso` (ruta giro a giro + voz). Antes esto
        # contestaba "necesito saber donde estas" aunque el origen estuviera
        # escrito, porque `tramo` no recibia la ciudad y no resolvia el hotel.
        if _pide_navegar(texto):
            return ""
        import sys as _st
        _st.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import mapas as _mt
        # ORIGEN: 1) el que diga la FRASE ("estoy en X", "de X a Y"); 2) la
        # ubicacion del celu (la reporta la PWA).
        # FALLO REAL (29/11): se exigia la ubicacion del celu ANTES de mirar la
        # frase, asi que "estoy en el obelisco, que colectivo me lleva al
        # aeroparque" contestaba "necesito saber donde estas" aunque el origen
        # estaba escrito. Leandro: *"continua impreciso"*.
        _o = None
        try:
            _tro = _mt.tramo(texto)
            _o = _tro.get("origen")
        except Exception:  # noqa: BLE001
            _o = None
        if not _o:
            _o = _ubicacion_reciente()
        if not _o:
            _pedir_ubicacion()   # la PWA la manda al toque (ver /ubicacion)
            return ("Para eso necesito saber donde estas. Abri la app de Vera "
                    "un momento (manda tu ubicacion) o decime 'estoy en X'.")
        # DESDE/HACIA explicitos ("desde X hasta Y"): se respetan los dos.
        import re as _rt2
        _md = _rt2.search(r"\bdesde\s+(.+?)\s+hasta\s+(.+)$", texto, _rt2.I)
        if _md:
            _o2 = None
            try:
                _o2 = _mt.geocodificar(_md.group(1).strip(" ,.:;"))
            except Exception:  # noqa: BLE001
                _o2 = None
            _d2 = None
            try:
                _d2 = _mt.geocodificar(_md.group(2).strip(" ,.:;"))
            except Exception:  # noqa: BLE001
                _d2 = None
            if _o2 and _d2:
                _txt2 = _mt.decir_transporte(_o2, _d2,
                                             _d2.get("nombre") or _md.group(2))
                if _txt2:
                    return _txt2

        # DESTINO: se usa `tramo()`, que es la UNICA fuente de verdad de lugares
        # (ya sabe de aeropuertos, "al centro de X", etc.). Antes se geocodificaba
        # el recorte del regex y "el aeropuerto de barajas" (con el "el" pegado)
        # caia en un PARKING en vez del aeropuerto.
        import re as _rt
        _dest_txt = ""
        _dest = None
        try:
            _tr = _mt.tramo(texto)
            _dest = _tr.get("destino") or _tr.get("origen")
            if _dest:
                _dest_txt = _dest.get("nombre") or ""
        except Exception:  # noqa: BLE001
            _dest = None
        if not _dest:
            _m = _rt.search(r"(?:a|hasta|hacia|para)\s+([^,.]{4,60})", texto)
            _dest_txt = (_m.group(1).strip() if _m else "").strip()
            _dest_txt = _rt.sub(r"^(el|la|los|las|un|una)\s+", "", _dest_txt,
                                flags=_rt.I)
            if _dest_txt and len(_dest_txt) > 3:
                try:
                    _dest = _mt.geocodificar(_dest_txt)
                except Exception:  # noqa: BLE001
                    _dest = None
        _txt = _mt.decir_transporte(_o, _dest,
                                    (_dest or {}).get("nombre") or _dest_txt)
        if not _txt:
            return ("No encontre datos de transporte para eso, che.")
        return _txt
    except Exception as _exc:  # noqa: BLE001
        print("  [transporte] %r" % (_exc,))
        return ""


def _pide_navegar(texto):
    """True si pide NAVEGAR ("llevame a", "como voy a", "navega hasta")."""
    t = (texto or "").strip().lower()
    if len(t) < 8:
        return False
    import unicodedata as _ud
    _p = "".join(c for c in _ud.normalize("NFD", t)
                 if _ud.category(c) != "Mn")
    # OJO (30/11): antes se buscaba "llevame a" LITERAL y "llevame AL bernabeu"
    # no matcheaba (contraccion "al" = "a el"). Leandro pidio un viaje, el
    # gatillo no salto y contesto el LLM con una respuesta inventada.
    # Ahora se aceptan a / al / a la / hasta / hacia / para.
    import re as _re
    # OJO (08/12): Leandro dice "NAVEGAME a X", no "navega a X". El regex solo
    # tenia navega/navegá y el pedido NO se detectaba -> contestaba el modelo
    # con informacion del lugar en vez de abrir la ruta. Se agregan las formas
    # con "me" y las que usa en la practica.
    _VERBOS = (r"(?:llevame|lleváme|navegame|navegáme|navega|navegá|"
               r"guiame|guiáme|indicame como ir|decime como ir|"
               r"como voy|como llego|como llega|ir)")
    _PREP = r"(?:a|al|a la|a las|a los|hasta|hacia|para)"
    if _re.search(_VERBOS + r"\s+" + _PREP + r"\s+\S", _p):
        return True
    # "como ir DESDE X HASTA Y": el verbo va seguido de "desde" (origen), no
    # de "a" (destino). Antes no matcheaba y el pedido caia al modelo.
    if _re.search(r"(?:como ir|como voy|decime como ir|dime como ir|"
                  r"indicame como ir|ir|voy)\s+desde\s+\S", _p):
        return True
    if _re.search(r"\bdesde\s+\S.+\s+(?:hasta|a|al)\s+\S", _p):
        return True
    # SIN VERBO (15/12). Leandro: *"mi frase arrancaba con decime como ir"* -> el
    # oido se comio el principio y quedo "del Hotel Sterling hasta el Museo del
    # Prado". Sin verbo, el gatillo no saltaba y el pedido se perdia. Si hay DOS
    # lugares unidos por del/de/desde ... hasta/al, es una ruta igual.
    # "X hasta Y" sin el "de": el ASR tambien se come palabras.
    if (_re.search(r"\S+\s+\S+\s+hasta\s+\S", _p)
            and not _re.search(r"\b(?:cuanto|cuánto|precio|tarifa|horario|"
                               r"sale|demora|tarda|cuesta|conviene|hay)\b", _p)):
        return True
    if (_re.search(r"\b(?:del|de la|de|desde)\s+\S.{2,}\s+(?:hasta|al|a la|a)\s+\S", _p)
            and not _re.search(r"\b(?:cuanto|cuánto|precio|tarifa|horario|"
                               r"sale|demora|tarda|cuesta|conviene)\b", _p)):
        return True
    return any(k in _p for k in (
        "arranca el navegador", "modo navegacion", "empeza a navegar",
        "quiero ir a", "quiero ir al", "quiero ir a la",
        "me llevas a", "me llevas al", "me llevas a la",
    ))


def _dist_km(a, b):
    """Distancia en km entre dos {"lat","lon"} (haversine)."""
    import math as _mm
    try:
        _r = 6371.0
        _la1, _lo1 = _mm.radians(float(a["lat"])), _mm.radians(float(a["lon"]))
        _la2, _lo2 = _mm.radians(float(b["lat"])), _mm.radians(float(b["lon"]))
        _h = (_mm.sin((_la2 - _la1) / 2) ** 2 +
              _mm.cos(_la1) * _mm.cos(_la2) * _mm.sin((_lo2 - _lo1) / 2) ** 2)
        return 2 * _r * _mm.asin(min(1.0, _mm.sqrt(_h)))
    except Exception:  # noqa: BLE001
        return 0.0


def _navegar_de_paso(texto, canal=None):
    """NAVEGACION por voz: calcula los giros, los dice y abre el mapa.

    Pedido de Leandro: *"navegar en el mapa con el GPS, ir hacia un lugar tipo
    Google Maps a traves de la voz"*.

    Origen: la ULTIMA ubicacion que reporto la PWA (`/ubicacion`) si es reciente;
    si no, el ultimo destino guardado, y si no, el mismo `tramo()` de siempre.
    """
    try:
        if not _pide_navegar(texto):
            return ""
        import sys as _snv
        _snv.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import mapas as _mn
        # Destino: lo que sigue al verbo.
        import re as _rn
        _t = (texto or "").strip()
        # MISMO bug que en _pide_navegar: faltaba "navegame". Si no matchea,
        # `_dest_txt` queda vacio y la funcion devuelve "" -> el pedido cae al
        # modelo, que contesta informacion del lugar en vez de la ruta.
        _m = _rn.search(r"(?:llevame|lleváme|navegame|navegáme|navega|navegá|"
                        r"guiame|guiáme|como voy|como llego|como llega|ir|"
                        r"quiero ir|me llevas)\s+"
                        r"(?:a|al|a la|a las|a los|hasta|hacia|para)\s+(.+)$",
                        _t, _rn.I)
        _dest_txt = (_m.group(1).strip(" ,.:;") if _m else "").strip()
        # CONTEXTO GUARDADO: la ciudad actual (ubicacion reciente). Se le pasa
        # a `tramo`/IA para que "Toledo" no caiga en Parque Avellaneda (BA).
        _ciudad_actual = ""
        _u_act = _ubicacion_reciente()
        if _u_act:
            _c_act = _mn.ciudad_de(_u_act["lat"], _u_act["lon"]) or ""
            _ciudad_actual = {"madrid": "Madrid, España",
                              "ba": "Buenos Aires, Argentina"}.get(_c_act, "")
        # CONTEXTO GUARDADO (diario): si el GPS no reporto, se usa lo ultimo
        # que se hablo ("estoy en Madrid", "hotel Sterling", "Atocha").
        if not _ciudad_actual:
            try:
                import sys as _scx
                _scx.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import cerebro as _cerx
                for _tx in reversed(_cerx.leer_diario(10)):
                    _blob = ((_tx.get("usuario") or "") + " "
                             + (_tx.get("vera") or "")).lower()
                    if any(k in _blob for k in ("madrid", "atocha",
                                                "hotel sterling")):
                        _ciudad_actual = "Madrid, España"
                        break
                    if "buenos aires" in _blob:
                        _ciudad_actual = "Buenos Aires, Argentina"
                        break
            except Exception:  # noqa: BLE001
                pass
        # SI LA FRASE TRAE ORIGEN Y DESTINO ("desde X hasta Y"), manda `tramo`
        # (IA + contexto). El regex de arriba se queda con el "ir a Toledo"
        # (el MOTIVO del viaje) e iria a Toledo en vez de a la estacion.
        _tr_full = _mn.tramo(_t, _ciudad_actual or None)
        _org = _tr_full.get("origen")
        _dest = _tr_full.get("destino")
        # "DONDE ESTOY" ES EL GPS, NO UN LUGAR (15/12). Leandro: *"voy a ir desde
        # donde estoy hasta el Palacio real"* -> se geocodificaba el texto
        # literal y existe un pueblo "Donde Estoy" (Niquero, Cuba): la ruta
        # arrancaba en Cuba. Si dice donde esta, manda la ubicacion del celu.
        _org_es_gps = False
        try:
            _tn = _norm_txt_aud(_t)
            if any(x in _tn for x in ("donde estoy", "donde me encuentro",
                                      "estoy aca", "estoy aqui", "desde aca",
                                      "desde aqui", "mi ubicacion",
                                      "mi posicion", "donde ando",
                                      "donde estoy parado")):
                _ug = _ubicacion_reciente()
                if _ug:
                    _org = _ug
                    _org_es_gps = True
                    print("  [navegar] origen = GPS (dijo 'donde estoy')")
        except Exception as _eoe:  # noqa: BLE001
            print("  [navegar] donde estoy: %r" % (_eoe,))
        # CIUDAD DESDE EL ORIGEN: si no hubo GPS/diario, pero el origen
        # resuelto es de Madrid (Hotel Sterling), se usa ESA ciudad para el
        # destino. Sin esto "Palacio del Prado" caia en otro pais (755 km).
        if _org:
            _nom_o = (_org.get("nombre") or "").lower()
            _c_o = ("Madrid, España" if "madrid" in _nom_o else
                    ("Buenos Aires, Argentina" if "buenos aires" in _nom_o
                     else ""))
            # EL ORIGEN MANDA: si el hotel resolvio en Madrid, el destino se
            # busca en Madrid aunque el diario viejo diga Buenos Aires.
            if _c_o and _c_o != _ciudad_actual:
                _ciudad_actual = _c_o
                _tr_full = _mn.tramo(_t, _ciudad_actual)
                _dest = _tr_full.get("destino") or _dest
        if not (_org and _dest):
            if not _dest_txt:
                return ""
            # ORIGEN PRIMERO (30/11): antes se geocodificaba el destino con
            # `_org` ANTES de calcularlo (era None) -> el recuadro nunca se
            # aplicaba y "Palermo" volvia a caer en Sicilia.
            if not _org:
                _org = _ubicacion_reciente()
                _org_es_gps = bool(_org)
            if not _org:
                _tr1 = _mn.tramo(_dest_txt)
                _org = _tr1.get("origen")
            _ciudad = _mn.ciudad_del_texto(_dest_txt)
            _dest = None
            # 1) RECUADRO alrededor de donde estas: es lo unico que evita los
            #    homonimos ("Palermo" -> Sicilia).
            try:
                if _org:
                    _dest = _mn.geocodificar_cerca(_dest_txt, _org, radio_km=60)
            except Exception as _eg:  # noqa: BLE001
                print("  [navegar geo] %r" % (_eg,))
            # 2) Si no esta cerca, la ciudad del texto o la de siempre.
            if not _dest:
                _dest = _mn.geocodificar(_dest_txt, _ciudad) or None
            if not _dest:
                _tr0 = _mn.tramo(_dest_txt)
                _dest = _tr0.get("destino") or _tr0.get("origen")
        # HOMONIMOS LEJOS (15/12): "Palacio Real" resolvio en PORTUGAL. Si
        # salis desde tu ubicacion y el destino cae a mas de 300 km, es otro
        # lugar con el mismo nombre: se vuelve a buscar CERCA tuyo.
        if _org and _dest and _org_es_gps:
            try:
                _km_h = _mn._dist_km(_org, _dest)
                _nomb_d = (_dest.get("nombre") or _dest_txt or "")
                if _km_h > 300 and not _mn.ciudad_del_texto(_t, defecto=""):
                    _cerca = _mn.geocodificar_cerca(_nomb_d, _org, radio_km=60)
                    if _cerca:
                        print("  [navegar] %r estaba a %.0f km: uso %r"
                              % (_nomb_d[:30], _km_h,
                                 (_cerca.get("nombre") or "")[:30]))
                        _dest = _cerca
            except Exception as _ehd:  # noqa: BLE001
                print("  [navegar] control de distancia: %r" % (_ehd,))
        if not _dest:
            return ("No encontre '%s' para navegar, che." % _dest_txt[:40])
        if not _org:
            _pedir_ubicacion()   # la PWA la manda al toque (ver /ubicacion)
            return ("Se a donde ir (%s) pero no se desde donde. Decime "
                    "'estoy en X' o abri el mapa y toca el GPS."
                    % (_dest.get("nombre") or _dest_txt)[:50])
        # PASOS CON COLECTIVO PRIMERO (30/11): Leandro *"los pasos me indica uno
        # solo de los colectivos, que se pueda poner en todos"* y *"navegacion
        # con voz de GPS en rt tambien"*. Si hay GTFS, la voz dice las lineas y
        # los pasos del viaje (caminar -> bondi -> caminar) y abre el mapa con
        # el mismo recorrido; la ruta en auto queda de respaldo.
        _nav = None
        # "A PIE": ruteo peatonal (OSRM foot), no transporte publico.
        _pie = any(k in (texto or "").lower() for k in (
            "a pie", "caminando", "caminar", "walking"))
        if _pie:
            _nav = _mn.navegacion(_org, _dest, perfil="foot")
            if _nav:
                _nav["viajes"] = []
        try:
            _pg = None if _nav else _mn.pasos_viaje(_org, _dest)
            if _pg and _pg.get("pasos"):
                _nav = {
                    "pasos": [
                        {"n": i + 1, "texto": p.get("texto"),
                         "dist": p.get("dist") or "", "tipo": p.get("tipo"),
                         "linea": p.get("linea") or "",
                         "lat": p.get("lat"), "lon": p.get("lon"),
                         "ruta": p.get("ruta") or []}
                        for i, p in enumerate(_pg["pasos"])
                    ],
                    "viajes": [
                        {"linea": v.get("linea") or "",
                         "min": v.get("min_total") or 0,
                         "pasos": v.get("pasos") or []}
                        for v in (_pg.get("viajes") or [])
                    ],
                    "resumen": ("%s %d min en total (linea %s)%s" % (
                        "AVISO:" if _pg.get("aviso") else "",
                        _pg.get("min_total") or 0, _pg.get("linea") or "",
                        (" en " + {"ba": "Buenos Aires",
                                   "madrid": "Madrid"}.get(
                                       _pg["ciudad"], _pg["ciudad"]))
                        if _pg.get("ciudad") and _pg["ciudad"] != "ba"
                        else "")).strip(),
                    "aviso": _pg.get("aviso") or "",
                    "km": 0,
                    "min": _pg.get("min_total") or 0,
                }
        except Exception as _epg:  # noqa: BLE001
            print("  [navegar gtfs] %r" % (_epg,))
        if not _nav:
            # Sin transporte publico (otra ciudad, o sin GTFS de esa zona).
            # Se avisa EN VEZ de devolver un viaje de otra ciudad.
            _c_org = _mn.ciudad_de(_org.get("lat"), _org.get("lon")) \
                if hasattr(_mn, "ciudad_de") else None
            _c_dst = _mn.ciudad_de(_dest.get("lat"), _dest.get("lon")) \
                if hasattr(_mn, "ciudad_de") else None
            if _c_org and _c_dst and _c_org != _c_dst:
                return ("Estas en %s y el destino esta en %s: no hay colectivo "
                        "que te lleve, es un viaje largo. Te abro el mapa con la "
                        "ruta en auto." % (_c_org, _c_dst))
            _nav = _mn.navegacion(_org, _dest)
        if not _nav:
            return "No pude calcular la ruta, che."
        # El mapa se abre APARTE con la ruta (mismo mecanismo que /mapa_pedido).
        try:
            from urllib.parse import quote as _q
            _base = os.environ.get(
                "MAPA_PUB",
                "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev")
            _u = ("%s/mapa.html?q=%s&olat=%.6f&olon=%.6f&dlat=%.6f&dlon=%.6f"
                  "&oNombre=%s&dNombre=%s"
                  "%s"
                  % (_base, _q(_dest.get("nombre") or _dest_txt),
                     _org["lat"], _org["lon"], _dest["lat"], _dest["lon"],
                     _q(_org.get("nombre") or "Origen"),
                     _q(_dest.get("nombre") or _dest_txt or "Destino"),
                     (("&perfil=" + str(_nav.get("perfil")))
                      if _nav.get("perfil") else "")))
            _MAP_PEND.update({"url": _u, "q": _dest.get("nombre") or _dest_txt,
                              "ts": time.time()})
        except Exception:  # noqa: BLE001
            pass
        _txt = _mn.decir_navegacion(_nav, max_pasos=4)
        _EXTRA.ya_publicado = True
        _publicar_en_chat(texto, _txt, "navegacion")
        return _txt
    except Exception as _exc:  # noqa: BLE001
        print("  [navegar] %r" % (_exc,))
        return ""


def _precalentar_transporte(o, d):
    """Deja el trazado de transporte CALIENTE antes de que la pagina lo pida.

    El primer pedido a Overpass tarda 10-12 s y la pagina espera eso antes de
    dibujar: con esto, cuando pregunta, ya esta en cache."""
    try:
        nom_o = (o or {}).get("nombre") if isinstance(o, dict) else o
        nom_d = (d or {}).get("nombre") if isinstance(d, dict) else d
        if not nom_o or not nom_d:
            return
        import sys as _spt
        _spt.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import mapas as _mpt2
        import threading as _tht
        _tht.Thread(target=_mpt2.puntos_transporte, args=(nom_o, nom_d),
                    daemon=True).start()
    except Exception as _ept:  # noqa: BLE001
        print("  [mapas] precalentado fallo: %r" % (_ept,), flush=True)


def _html_ahora():
    """Webapp minima: QUE SUENA AHORA (la alimenta el celular)."""
    return """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ahora suena - Vera</title>
<style>
 body{margin:0;background:#0f1216;color:#eef1f6;font-family:system-ui,sans-serif;
      display:flex;align-items:center;justify-content:center;height:100vh}
 .c{text-align:center;padding:24px;max-width:90vw}
 .k{font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:#8b93a1}
 .t{font-size:clamp(26px,7vw,56px);font-weight:800;margin:10px 0 4px;
    line-height:1.1;word-break:break-word}
 .a{font-size:clamp(16px,4vw,28px);color:#cfb755}
 .p{font-size:13px;color:#6f7783;margin-top:18px}
 .d{display:inline-block;width:10px;height:10px;border-radius:50%;
    background:#3a4250;margin-right:8px;vertical-align:middle}
 .on{background:#a5e75e;box-shadow:0 0 12px #a5e75e}
 .av{margin-top:14px;font-size:15px;color:#a5e75e;min-height:20px}
</style></head><body><div class="c">
 <div class="k"><span id="d" class="d"></span>ahora suena</div>
 <div class="t" id="t">—</div>
 <div class="a" id="a"></div>
 <div class="p" id="p"></div>
 <div class="av" id="av"></div>
</div>
<script>
async function paso(){
  try{
    const d = await (await fetch('/now_playing')).json();
    const t = (d.titulo||'').trim(), a = (d.artista||'').trim();
    document.getElementById('t').textContent = d.fresco && (t||a) ? (t||a) : 'nada sonando';
    document.getElementById('a').textContent = d.fresco ? a : '';
    document.getElementById('d').className = 'd' + (d.fresco ? ' on' : '');
    const app = (d.app||'').replace('com.luc4n3x.levyra','Levyra');
    document.getElementById('p').textContent = d.fresco && app ? ('desde ' + app) : '';
    // CUANDO SUENA EL TEMA N: se pide la tanda siguiente y se manda a Levyra
    // con SU link (`levyra://playlist?...`): se abre sola y la agrega a la
    // playlist. Es el "pedir mas temas cuando suena N" de esta pagina.
    // 1) MANDAR AL SERVER LO QUE SUENA (si el puente de la app lo sabe).
    if(window.VeraOido && VeraOido.sonando){
      try{
        const j = VeraOido.sonando();
        if(j && j.length > 2 && j !== _npUltimo){
          _npUltimo = j;
          await fetch('/now_playing', {method:'POST',
            headers:{'Content-Type':'application/json'}, body: j});
        }
      }catch(e){}
    }
    // 2) CERRAR LA LISTA (tema N) -> LOS TEMAS LOS SUMA LA APP SOLA.
    //    El APK (Levyra parcheada) le pide la tanda al server (/tanda) y la
    //    agrega a la cola que esta sonando. Esta pagina NO abre Levyra ni
    //    pregunta nada: en Chrome eso era el cartel de "importar temas". Aca
    //    solo se avisa en pantalla lo que esta pasando.
    try{
      const _av = document.getElementById('av');
      if(_av){
        _av.textContent = d.pedir_lista ? 'cierra la lista: aviso enviado a Levyra' : '';
      }
      // 30/12: EL AVISO SALE DE ACA. Al ver el cierre se arma y se entrega
      // la tanda siguiente (una sola vez por cierre).
      if(d.pedir_lista && !window._avisoHecho){
        window._avisoHecho = true;
        fetch('/playlist_link?guardar=1').then(r=>r.json()).then(m=>{
          if(m && m.ok){
            const n = String(m.link||'').split('#EXTINF').length - 1;
            _av.textContent = 'aviso a Levyra listo (' + n + ' temas)';
            // SI ESTAMOS DENTRO DE LA APP, se manda en el acto a Levyra.
            try{ if(window.VeraOido && VeraOido.playlist){
              VeraOido.playlist(m.link);
              _av.textContent = 'aviso enviado a Levyra (' + n + ' temas)';
            } }catch(e){}
          }
        }).catch(()=>{});
        setTimeout(()=>{ window._avisoHecho = false; }, 120000);
      }
    }catch(e){}
  }catch(e){ document.getElementById('t').textContent = 'sin conexion'; }
}
let _npUltimo = '';
paso(); setInterval(paso, 2000);
</script></body></html>"""


def _pedir_ubicacion():
    """Marca que el server NECESITA la ubicacion (el GPS estaba apagado).

    La PWA lo ve en `/ubicacion?get=1` y la manda al toque. Antes el server
    contestaba "necesito saber donde estas" y la PWA recien reportaba cada 2
    minutos: aunque Leandro prendiera el GPS, seguia "sin GPS" un buen rato.
    """
    try:
        _UBICACION["pedir"] = time.time()
    except Exception:  # noqa: BLE001
        pass


def _ubicacion_reciente(max_min=10):
    """La ultima ubicacion que reporto la PWA (si es de los ultimos minutos)."""
    try:
        _d = _UBICACION
        if not _d or not _d.get("lat"):
            return None
        if time.time() - float(_d.get("ts") or 0) > max_min * 60:
            return None
        return {"lat": float(_d["lat"]), "lon": float(_d["lon"]),
                "nombre": _d.get("nombre") or "tu ubicacion"}
    except Exception:  # noqa: BLE001
        return None


def _universidad_de_paso(texto, canal=None):
    """LA UNIVERSIDAD PRIMERO: los goldfish estudian el tema CON LA WEB y
    contestan con lo que aprendieron.
    PEDIDO DE LEANDRO (28/11): *"Se comprende que la universidad en cualquier
    pedido que sea es aprender criticamente de la web los goldfish"* y *"por que
    sin filtrar por chat openhands"*.

    POR QUE ES EL PRIMER PASO Y NO EL ULTIMO: antes la universidad era una
    herramienta de `_usar_herramienta()`, que corre DESPUES del agente; pero si el
    agente contestaba, el pedido NUNCA llegaba a la universidad. Con esto, todo
    pedido que no sea un tramite (musica, silencio, agenda, hora) pasa por los
    goldfish: buscan en la web, critican el material y devuelven una respuesta
    armada con lo aprendido (no el volcado crudo del buscador).

    Devuelve "" si no corresponde o si no hubo nada util -> el que llama SIGUE
    con la cascada normal.
    """
    try:
        import sys as _sun
        _sun.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import universidad as _uni
        if os.environ.get("UNIVERSIDAD_SIEMPRE", "1") != "1":
            return ""
        # ESTUDIAR ES A PEDIDO: lo decide la IA, no una lista de palabras.
        if not _parece_pedido_estudio(texto):
            return ""
        _r = _uni.estudiar_para_responder(texto)
        if not _r or not _r.get("respuesta"):
            return ""
        print("  [universidad] estudio %r (%d hechos) -> contesta"
              % ((_r.get("tema") or "")[:50], len(_r.get("hechos") or [])))
        _EXTRA.ya_publicado = True
        _publicar_en_chat(texto, _r["respuesta"], canal or "universidad")
        return _r["respuesta"]
    except Exception as _exc:  # noqa: BLE001
        print("  [universidad] fallo: %r -> sigue la cascada" % (_exc,))
        return ""


def _sacar_eco_del_pedido(pedido, respuesta):
    """Corta la respuesta si EMPIEZA repitiendo el pedido del usuario.

    POR QUE (08/12): *"tiene eco, me copia el agente por momentos parte de lo
    que digo"*. Con un modelo chico, el agente a veces devuelve el pedido como
    si fuera la respuesta ("me pedis que te busque un hotel en Madrid...").
    El usuario se escucha a si mismo por la voz de Vera.

    Solo se toca el COMIENZO y solo si es una copia REAL (la mayoria de las
    palabras de la primera frase ya estaban en el pedido). Si no queda nada
    util, devuelve "" y el que llama sigue con la cascada normal.
    """
    p = " ".join((pedido or "").split())
    r = (respuesta or "").strip()
    if not p or not r:
        return r
    import unicodedata as _ud

    def _palabras(t):
        plano = "".join(c for c in _ud.normalize("NFD", t.lower())
                        if _ud.category(c) != "Mn")
        return [w for w in "".join(ch if ch.isalnum() else " "
                                   for ch in plano).split() if len(w) > 2]

    wp = set(_palabras(p))
    if not wp:
        return r
    # RAIZ de cada palabra (5 letras): "buscame" y "busque" son la MISMA cosa
    # dicha de otra forma; con comparacion exacta no se detectaba la copia.
    # Con 6 no alcanza: "buscam" != "busque".
    def _raiz(w):
        return w[:5]
    rp = {_raiz(w) for w in wp}
    # Contenido REAL del pedido: palabras largas (no "che", "que", "para").
    contenido_pedido = {_raiz(w) for w in wp if len(w) >= 5}
    # Corto la primera frase (o el primer tramo antes de : ; . ? !).
    corte = len(r)
    for i, ch in enumerate(r):
        if ch in ".?!;:\n":
            corte = i
            break
    primera = r[:corte].strip()
    if not primera:
        return r
    wprim = _palabras(primera)
    if len(wprim) < 3:
        return r
    # DATO NUEVO: palabra LARGA de la primera frase que NO es del pedido. Si
    # hay 2 o mas, la frase aporta informacion -> no se toca.
    largas = [w for w in wprim if len(w) >= 5]
    nuevas = [w for w in largas if _raiz(w) not in rp]
    # COPIA: cuantas palabras CON CONTENIDO del pedido aparecen en la frase.
    # Se mide sobre el pedido (no sobre la frase): asi "Me pedis que te busque
    # un hotel barato en Madrid" cuenta como copia aunque diga "pedis".
    copiadas = sum(1 for w in contenido_pedido
                   if any(_raiz(x) == w for x in largas))
    cobertura_pedido = (copiadas / len(contenido_pedido)) if contenido_pedido else 0
    # Corta SOLO si copia casi todo el pedido Y no agrega datos nuevos.
    if cobertura_pedido >= 0.7 and len(nuevas) <= 2:
        resto = r[corte:].lstrip(".?!;: \n")
        resto = resto.strip()
        # Si lo que queda arranca en minuscula o con un numero suelto, la frase
        # original era una respuesta BUENA que empieza nombrando el pedido
        # ("Como llegas de Obelisco a Retiro: toma la linea C" /
        #  "Que colectivo te lleva: el 130"). Recortarla deja un cabo suelto.
        if resto and (resto[0].islower() or resto[0].isdigit()):
            return r
        return resto
    return r


def _agente_general(texto, canal=None, corto=True, espera=90, saludo=False):
    """IA PRINCIPAL: manda el pedido al AGENTE GENERAL (mismo mecanismo que la
    agenda). El agente CORRE comandos y contesta con datos reales.

    CASCADA (pedido de Leandro): si el agente falla o tarda, devuelve "" y el
    que llama SIGUE con el cerebro normal. Nunca se queda sin contestar.
    """
    try:
        import sys as _sag
        _sag.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import agente_general as _ag
        if os.environ.get("AGENTE_GENERAL", "1") != "1":
            return ""
        # Los pasos (comandos + salidas) se ven en EL CHAT DEL AGENTE, que es
        # su propia conversacion en OpenHands. La PWA da solo la respuesta.
        _r = _ag.resolver(texto, canal=canal, corto=corto, espera=espera,
                          intencion=_intencion(texto),
                          hora=getattr(_EXTRA, "hora_cli", ""),
                          fecha=getattr(_EXTRA, "fecha_cli", ""),
                          saludo=saludo)
        if _r:
            # Si arranco repitiendo el pedido, se le saca ese arranque: es lo
            # que el usuario escuchaba como "eco" en su propia voz.
            _antes = _r
            # SIN RECORTE POR TEXTO (pedido explicito de Leandro): la respuesta
            # se manda tal cual la genero el agente.
            _r = _r
            if _r != _antes:
                print("  [agente-general] le saque el eco del pedido (%d -> %d chars)"
                      % (len(_antes), len(_r)))
            if not _r:
                print("  [agente-general] era solo el pedido repetido -> cascada")
                return ""
            # El agente YA publico el turno en SU chat (`resolver` -> `mandar`
            # postea el pedido y su respuesta). Marcar para que /texto no lo
            # publique de nuevo.
            _EXTRA.agente_publico = True
            print("  [agente-general] contesto (%d chars)" % len(_r))
        else:
            print("  [agente-general] sin respuesta -> sigue la cascada")
        return _r or ""
    except Exception as _exc:  # noqa: BLE001
        print("  [agente-general] fallo: %r -> sigue la cascada" % (_exc,))
        return ""


def _ia_decide_mapa(texto):
    """LA IA DECIDE si hay que abrir el mapa (no el harness con reglas fijas).

    Pedido de Leandro: "el mapa lo estaba abriendo el harness, la ia tiene que
    controlar". Antes decidia `_pide_ver_mapa()` con listas de verbos y
    sustantivos: se rompia con frases que no anticipamos.

    Ahora, ante la DUDA (el harness no esta seguro), se le pregunta al modelo
    con una pregunta cerrada. Devuelve:
      True  -> hay que abrir el mapa
      False -> no
      None  -> no se pudo decidir (sin modelo): decide el harness
    """
    t = (texto or "").strip()
    if not t:
        return False
    try:
        import egm as _eg
        _r = _eg._llm(
            "Sos el clasificador de pedidos de un asistente de voz. "
            "Responde SOLO una palabra: SI o NO.\n"
            "SI = el usuario pide un VIAJE o TRAYECTO: ir de un lugar a otro, "
            "como llegar, que colectivo/subte tomar, cuanto tarda un viaje, o "
            "que se lo muestres en un mapa ('de X a Y', 'mostrame el mapa', "
            "'pasame el plano', 'dibujame como llegar').\n"
            "NO = cualquier otra cosa: insultos, charla, musica, agenda, "
            "preguntas sueltas, un lugar solo ('donde queda X' sin querer ir).\n"
            "EJEMPLOS: 'de obelisco a retiro' = SI. 'sos un pelotudo' = NO. "
            "'que colectivo me lleva a palermo' = SI. 'poneme musica' = NO.",
            "PEDIDO: " + t[:300], max_tokens=12)
        _u = (_r or "").strip().upper()
        if "SI" in _u and "NO" not in _u:
            return True
        if "NO" in _u:
            return False
        return None
    except Exception as exc:  # noqa: BLE001
        print("  [mapa-ia] no pude decidir: %r" % (exc,))
        return None


# ── GUARDAS DE PEDIDO CORTADO / LLAMADAS (10/12) ────────────────────────────
# Leandro dicto: "que tal, mira, te cuento, tengo un viaje a Madrid, yo quiero
# que..." y el ASR cerro el turno en la pausa. Con media frase el clasificador
# entendio "viaje" y le abrio el mapa EN MEDIO de un pedido de llamadas.
_CONECTORES_FIN = {
    "que", "y", "e", "o", "u", "de", "del", "desde", "hasta", "para", "por",
    "porque", "con", "sin", "en", "al", "a", "el", "la", "los", "las", "un",
    "una", "mi", "mis", "tu", "tus", "su", "sus", "yo", "vos", "quiero",
    "tengo", "necesito", "pero", "si", "cuando", "donde", "como",
}


def _frase_cortada(t):
    """True si la frase TERMINA en un conector: el ASR corto el turno ahi.

    No mira palabras clave ni filtra nada: mira la FORMA (como termina). Si
    termina en "que", "desde", "yo quiero", "tengo"... falta el resto.
    """
    import unicodedata as _ud2
    plano = "".join(c for c in _ud2.normalize("NFD", (t or "").lower())
                    if _ud2.category(c) != "Mn")
    palabras = [w for w in "".join(ch if ch.isalnum() else " "
                                   for ch in plano).split() if w]
    if len(palabras) < 3:
        return False
    return palabras[-1] in _CONECTORES_FIN


def _plano(t):
    import unicodedata as _udx
    return " ".join("".join(c for c in _udx.normalize("NFD", (t or "").lower())
                            if _udx.category(c) != "Mn").split())


def _pide_ver_mapa(texto):
    """True si el pedido es un VIAJE o pide el mapa. LO DECIDE LA IA.

    Leandro: *"en lo que es interpretar, la ia tiene que actuar libre"*.
    Antes esto era un harness: listas de verbos ("mostra", "abri"...) y
    sustantivos ("mapa", "ruta"...), mas el patron "de X a Y". Cualquier forma
    que no estuviera en las listas se perdia, y frases sin sentido pasaban.
    Ahora la IA lee el pedido y decide. El harness queda SOLO como respaldo
    para cuando no hay modelo (sin clave, timeout): ahi si se usan las listas.
    """
    t = (texto or "").strip()
    if not t:
        return False
    # SIN HARNESS (11/12, pedido explicito de Leandro): el pedido lo interpreta
    # la IA, no listas de palabras. Lo unico que se mira antes es que la frase
    # no venga CORTADA por el ASR (con media frase cualquier clasificador se
    # equivoca, y ahi si conviene no ejecutar nada).
    # ESTO ES SOLO EL RESPALDO: el mapa lo abre la HERRAMIENTA /mapa cuando el
    # AGENTE decide que el pedido es una ruta. Aca solo queda el pedido LITERAL
    # de ver el mapa ("mostrame el mapa"), para cuando el agente no contesta.
    # OJO: antes se consultaba al clasificador chico; etiquetaba "mapa" a
    # preguntas de informacion ("que documentos necesito para viajar") y abria
    # el mapa sin que nadie lo pidiera. Un pedido literal no necesita modelo.
    import unicodedata as _ud
    _p = "".join(c for c in _ud.normalize("NFD", t.lower())
                 if _ud.category(c) != "Mn")
    return (any(v in _p for v in ("mostra", "abri", "abre", "dibuja", "traza",
                                  "pasame"))
            and any(x in _p for x in ("mapa", "ruta", "recorrido", "trayecto")))


def _rotular_aeropuerto(pedido, nombre):
    """Si el pedido habla de un aeropuerto, el cartel empieza por el aeropuerto.

    El geocoding inverso de la pista devuelve la calle de acceso
    ("M-111, Aeropuerto, Barajas, ..."), que como rotulo no dice nada.
    """
    if "eropuerto" not in (pedido or "").lower():
        return nombre
    bajo = (nombre or "").lower()
    i = bajo.find("eropuerto")
    if i < 0:
        return nombre
    # "Aeropuerto" empieza una letra antes ("...M-111, Aeropuerto, ..."): se
    # retrocede si ahi esta la "A", si no el cartel queda "eropuerto, Barajas".
    if i > 0 and bajo[i - 1] == "a":
        i -= 1
    return (nombre or "")[i:]


def _es_comando_no_lugar(t):
    """True si el pedido es una ORDEN ('poneme el mapa') y no un lugar."""
    import re as _re
    import unicodedata as _ud
    s = (t or "").strip()
    if not s:
        return True
    n = "".join(c for c in _ud.normalize("NFD", s.lower())
                if _ud.category(c) != "Mn")
    n = " ".join(_re.sub(r"[.,!?;:\u00a1\u00bf]", " ", n).split())
    _orden = bool(_re.match(
        r"^(poneme|pone|abrime|abri|abre|mostrame|mostra|dame|decime|pasame|"
        r"traeme|llevame|anda|vamos)\b", n))
    _mapa = bool(_re.search(r"\bmapas?\b", n)) or bool(
        _re.search(r"\b(ruta|recorrido|trayecto)\b", n))
    _resto = _re.sub(
        r"\b(poneme|pone|abrime|abri|abre|mostrame|mostra|dame|decime|pasame|"
        r"traeme|llevame|anda|vamos|por|favor|gracias|el|la|los|las|un|una|"
        r"mapas?|ruta|recorrido|trayecto|ahi|aca|hasta|desde|en|de|a|al|que|"
        r"me|lo|mi|che|dale)\b", " ", n)
    # PEDIDO DE MUSICA/PLAYLIST (01/01): no es un lugar. Antes el geocoder
    # resolvia cualquier cosa ("poneme una playlist de blues" devolvio
    # "Unilever Argentina").
    if _re.search(
            r"\b(playlist|playlists|lista|listas|tema|temas|cancion|canciones|"
            r"musica|radio|levyra|spotify|youtube|volumen|sonando|siguiente|"
            r"reproducir|reproducime|pausa|pausala|cumbia|cuarteto|rock|blues|"
            r"jazz|tango|bachata|reggaeton|folklore|trap|reggae|salsa|merengue|"
            r"clasica|electronica)\b", n):
        return True
    return (_orden or _mapa) and len(_resto.replace(" ", "")) < 3


def _abrir_mapa(texto):
    """Devuelve (url_del_mapa, consulta) para abrir la webapp con el recorrido.

    La consulta se ARMA desde el origen y el destino que ya detecta
    `mapas.tramo()`, no recortando el texto del pedido. Recortar con regex
    dejaba frases rotas ("del bueno ibis budget ... aeropuerto hotel") que el
    geocodificador resolvia a cualquier cosa.
    """
    _coords = ""
    try:
        import re
        import sys as _sm
        _sm.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import mapas as _mm

        t = (texto or "").strip()
        # VETO (01/01): una ORDEN o un pedido de musica NO es un destino. Antes
        # `tramo()` resolvia "poneme una playlist de blues" a "Unilever
        # Argentina" y el mapa abria con ese destino inventado.
        if _es_comando_no_lugar(t):
            _b0 = os.environ.get(
                "MAPA_PUB",
                "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev")
            return _b0 + "/mapa.html", ""
        _guardado = {}
        # DEICTICO: "hasta ese hotel" se refiere al ultimo destino elegido.
        if re.search(r"\b(ese|este|el mismo|el anterior|el de antes)\b", t, re.I):
            _guardado = _mm.ultimo_destino_datos()

        _tr = _mm.tramo(t, _guardado.get("ciudad") or None)
        _o, _d = _tr.get("origen"), _tr.get("destino")
        # El destino guardado gana: el pedido solo dijo "ese hotel". Se usan sus
        # coordenadas tal cual; re-geocodificar el texto caia en otro hotel.
        if _guardado.get("lat") and _guardado.get("lon"):
            _d = {"lat": _guardado["lat"], "lon": _guardado["lon"],
                  "nombre": _guardado.get("nombre") or _guardado.get("texto")}
        elif _guardado.get("texto"):
            _g = _mm.geocodificar_en(_guardado["texto"],
                                     _guardado.get("ciudad") or "")
            if _g:
                _d = _g

        if _o and _d:
            # El origen se nombra de forma CANONICA ("aeropuerto de Madrid"):
            # con el nombre largo del geocodificador ("Aeropuerto - Terminal
            # Internacional T1") el mapa re-resolvia a OTRO punto del mismo
            # aeropuerto y daba 6.8 km donde Vera dijo 8.8 km.
            _on = (_o.get("nombre") or "").lower()
            if "eropuerto" in _on or "airport" in _on:
                # NOMBRE CORTO del aeropuerto: si el usuario lo nombro
                # ("barajas", "ezeiza"), se usa ESE. Antes se armaba
                # "aeropuerto de <ciudad>" y quedaba "del aeropuerto de Buenos
                # Aires al Buenos Aires" (feo y confuso).
                _ocorto = ""
                for _k in _mm.AEROPUERTOS:
                    if _k in t.lower():
                        _ocorto = _k
                        break
                if not _ocorto:
                    _ciudad_o = (_guardado.get("ciudad")
                                 or _mm.ciudad_del_texto(t))
                    _ocorto = ("aeropuerto de " + _ciudad_o.split(",")[0].strip()
                               if _ciudad_o else "aeropuerto")
            else:
                _ocorto = (_o.get("nombre") or "").split(",")[0]
            _dnombre = (_d.get("nombre") or "").split(",")[0].strip()
            _ciudad_d = _mm.ciudad_del_texto(t, "").split(",")[0].strip().lower()
            if _ciudad_d and _dnombre.lower() == _ciudad_d:
                _q = "%s al centro de %s" % (_ocorto, _dnombre)
            else:
                _q = "%s a %s" % (_ocorto, _dnombre)
            # Se pasan las coordenadas YA resueltas: re-geocodificar el nombre
            # en el mapa daba otro punto (y otro km) que el que dijo Vera.
            # Y los NOMBRES de cada punta (08/12): sin esto el mapa abria con el
            # campo "Desde" VACIO y el "Hasta" con la frase entera del usuario.
            from urllib.parse import quote as _q2
            _coords = ("&olat=%.6f&olon=%.6f&dlat=%.6f&dlon=%.6f"
                       "&oNombre=%s&dNombre=%s") % (
                _o["lat"], _o["lon"], _d["lat"], _d["lon"],
                _q2(_ocorto or ""), _q2(_dnombre or ""))
        else:
            # Un SOLO lugar ("abrime el mapa del aeropuerto de ezeiza"): se
            # muestra ESE punto, sin inventar una ruta al centro.
            _solo = _d or _o
            if _solo:
                _q = (_solo.get("nombre") or "").split(",")[0]
                _coords = "&plat=%.6f&plon=%.6f" % (_solo["lat"], _solo["lon"])
            else:
                if _es_comando_no_lugar(t):
                    # Es una ORDEN ("poneme el mapa"), no un lugar: se abre
                    # el mapa igual (el aviso dice "Mapa listo"), pero NO se
                    # manda la frase como destino.
                    _q = ""
                    _coords = ""
                else:
                    # sin lugar reconocido: se manda el pedido limpio (el mapa
                    # muestra lo que pueda resolver, igual que Vera).
                    _q = re.sub(r"\b(por favor|gracias|che|dale)\b", " ", t,
                                flags=re.I)
                    _q = " ".join(_q.split()).strip(" ,.:;")
                    _coords = ""

        from urllib.parse import quote
        _base = os.environ.get(
            "MAPA_PUB",
            "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev")
        _url = _base + "/mapa.html"
        if _q:
            _url += "?q=" + quote(_q) + _coords
        return _url, _q
    except Exception as exc:  # noqa: BLE001
        print("  [mapa] %r" % (exc,))
        return "", ""



# ═══════════════════════════════════════════════════════════════════════════
# CLASIFICADOR DE INTENCION — LO DECIDE LA IA, SIN LISTAS DE PALABRAS
# ═══════════════════════════════════════════════════════════════════════════
# Leandro: *"sin hardcodear palabras específicas de trigger. Que intérprete el
# sentido y punto"*. Antes cada accion tenia su lista de frases ("poneme",
# "mostrame", "corregite"...): cualquier forma que no estuviera en la lista se
# perdia, y frases que SI la contenian por casualidad disparaban cosas raras
# (le dijo "pelotudo" y busco "pelotudo" en el mapa).
# Ahora hay UN pedido al modelo que devuelve la INTENCION del pedido, y las
# funciones de abajo solo LEEN esa intencion. Las listas viejas quedan como
# respaldo para cuando no hay modelo (sin clave/timeout), nunca como regla.

_INTENCIONES = (
    "viaje",        # TRASLADARSE o como llegar de un lugar a otro
    "mapa",         # mostrar un mapa o un punto en el mapa
    "hotel",        # buscar alojamiento / donde dormir
    "quehacer",     # que visitar / que hacer en un lugar
    "direccion",    # ruta entre dos direcciones (calle + numero)
    "musica",       # poner, pausar, cortar musica
    "silencio",     # silenciar / parar el audio
    "volumen",      # subir o bajar el volumen
    "hora",         # que hora / que dia es
    "agenda",       # eventos, recordatorios, anotar algo
    "estudiar",     # que investiguen / aprendan / estudien un tema
    "llamada",      # que la llame despues / avisarme llamandome
    "lugar",        # dice DONDE esta ("estoy en X")
    "generar",      # que la IA COMPONGA musica nueva / arme una playlist
    "autocodigo",   # que Vera se cambie su propio codigo
    "charla",       # saludo, insulto, charla suelta, opinion
    "pedido",       # cualquier otra cosa que haya que resolver
)


# EL CLASIFICADOR (UNO SOLO)
# Leandro: *"uno de clasificador, uno de agente y punto"*. Antes cada pregunta
# (la intencion, si va al agente, si es de estudio, donde esta...) era un pedido
# aparte y encima iba a la conversacion del AGENTE: la llenaba (habia que rotarla
# y se creaban conversaciones de clasificador a mansalva) y sumaba segundos por
# frase. Ahora hay UN pedido al modelo chico LOCAL que devuelve las tres cosas
# juntas, y todo lo demas LEE ese resultado.
_CLASIF_CACHE = {}
_CLASIF_ULT = {"txt": None, "v": None}

_VERBOS_PEDIDO = (
    "pon", "paus", "cort", "sub", "baj", "mostr", "abri", "abre", "dibuj",
    "traz", "pasam", "mand", "decim", "decime", "busca", "busc", "averigu",
    "consegu", "resolv", "hac", "llam", "avis", "anot", "agend", "estudi",
    "investig", "calcul", "compar", "explic", "opina", "convien", "cuanto",
    "cuant", "como", "donde", "cuando", "que ", "ir ", "voy", "lleva", "tard",
)

# FEW-SHOT: con el modelo chico, dos ejemplos valen mas que diez reglas. Se le
# pide SOLO la etiqueta y el parser exige que sea EXACTAMENTE una de la lista:
# si contesta cualquier otra cosa, devuelve None y cada funcion usa su respaldo
# de siempre (las listas ya probadas). Asi el clasificador local no inventa.
_SIS_CLASIF = (
    "Clasificas pedidos de un asistente de voz. Contesta SOLO la etiqueta.\n"
    "Etiquetas: " + ", ".join(_INTENCIONES) + ".\n"
    "Ejemplos:\n"
    '"poneme musica" -> musica\n'
    '"para la musica" -> silencio\n'
    '"que hora es" -> hora\n'
    '"hola che" -> charla\n'
    '"gracias" -> charla\n'
    '"sos un pelotudo" -> charla\n'
    '"decime como llego a Toledo" -> viaje\n'
    '"mostrame el mapa de Madrid" -> mapa\n'
    '"buscame un hotel barato" -> hotel\n'
    '"que puedo visitar en Madrid" -> quehacer\n'
    '"estudia la historia de Roma" -> estudiar\n'
    '"llamame manana" -> llamada\n'
    '"estoy en Cordoba" -> lugar\n'
    '"cuanto sale el tren a Toledo" -> pedido\n'
    '"generame cumbia lenta con ia" -> generar\n'
    '"hacete una playlist de lofi para programar" -> generar\n'
    '"armame una cola de rock nacional con levyra" -> generar\n'
    '"cambiate el codigo" -> autocodigo\n'
    "Si pide que la IA COMPONGA musica nueva o arme una PLAYLIST (no que "
    "ponga un tema que ya existe), es 'generar'. Si dice 'poneme', 'poner' o "
    "'que suene' algo, es 'musica' aunque nombre un genero.\n"
    "Contesta solo la etiqueta."
)

# Intenciones que NO van al agente: tienen su camino instantaneo.
_NO_AGENTE = ("musica", "silencio", "volumen", "hora", "charla", "generar")


def _etiqueta(txt):
    """La etiqueta EXACTA que contesto el clasificador (None si no es ninguna)."""
    import re as _re
    import unicodedata as _ud
    _t = (txt or "").strip().lower()
    _t = _re.sub(r"[^a-z\s]", " ", _t).strip()
    _t = "".join(c for c in _ud.normalize("NFD", _t)
                 if _ud.category(c) != "Mn")
    for _x in _INTENCIONES:
        if _t == _x:
            return _x
    return None


def _clasificar_todo(texto):
    """LA clasificacion del pedido: intencion + si va al agente + si es estudio.

    UN pedido al modelo chico local, cacheado por texto. Devuelve
    {"intencion": str|None, "va": bool|None, "est": bool|None};
    `intencion=None` = no hubo modelo (el que llama usa su respaldo de siempre).
    """
    global _CLASIF_ULT
    t = (texto or "").strip()
    if not t:
        return {"intencion": "charla", "va": False, "est": False}
    if _CLASIF_ULT.get("txt") == t:
        return _CLASIF_ULT["v"]
    if t[:200] in _CLASIF_CACHE:
        return _CLASIF_CACHE[t[:200]]
    # ATAJO POR ESTRUCTURA (no es lista de gatillos): frase MUY CORTA sin verbo
    # de pedido ni cifras = charla. Leandro: *"cuelga pensando hasta para decir
    # gracias"*.
    _ta = _norm_txt_aud(t)
    # CORTESIA (01/01): "buenisimo che gracias" NO es un pedido, pero el
    # modelo chico lo clasificaba "generar" y Vera armaba "8 temas de
    # buenisimo". Se resuelve sin modelo.
    try:
        if _es_cortesia(t) or (
                len(_ta.split()) <= 4
                and not any(c.isdigit() for c in t)
                and not any(v in _ta for v in _VERBOS_PEDIDO)
                and not any(w in _ta for w in (
                    "tema", "temas", "cancion", "playlist", "musica",
                    "radio", "levyra", "mapa", "viaje", "clima"))):
            _v = {"intencion": "charla", "va": False, "est": False}
            print("  [clasif] cortesia/charla corta (sin modelo)")
            _CLASIF_ULT["txt"], _CLASIF_ULT["v"] = t, _v
            _CLASIF_CACHE[t[:200]] = _v
            return _v
    except Exception:  # noqa: BLE001
        pass
    # DOS palabras (no tres): "estoy en Cordoba" tiene tres y es un DATO que
    # hay que guardar ('lugar'), no charla.
    if (len(_ta.split()) <= 2 and not any(c.isdigit() for c in t)
            and not any(v in _ta for v in _VERBOS_PEDIDO)):
        _v = {"intencion": "charla", "va": False, "est": False}
        print("  [clasif] corto y sin pedido: charla (sin modelo)")
        _CLASIF_ULT["txt"], _CLASIF_ULT["v"] = t, _v
        _CLASIF_CACHE[t[:200]] = _v
        return _v
    _v = {"intencion": None, "va": None, "est": None}
    try:
        import sys as _sc
        _sc.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import egm as _eg
        _r = (_eg._llm_uno([(_SIS_CLASIF, t[:400])]) or [""])[0] or ""
        _i = _etiqueta(_r)
        # "GENERAR" SIN MUSICA NO ES GENERAR (01/01).
        if _i == "generar" and not any(
                w in _ta for w in ("tema", "temas", "cancion", "canciones",
                                   "playlist", "musica", "pista", "radio",
                                   "levyra", "cola", "tanda", "album")):
            print("  [clasif] generar sin musica -> charla")
            _i = "charla"
        # "SILENCIO" SIN PEDIDO DE SILENCIO (01/01): el modelo chico
        # etiquetaba una OPINION como silencio y el turno moria mudo.
        if _i == "silencio":
            try:
                if not _es_pedido_silencio(t):
                    print("  [clasif] silencio sin pedido -> charla")
                    _i = "charla"
            except Exception:
                pass
        if _i is None:
            # RESPALDO sin modelo: solo formas INEQUIVOCAS (no es la regla).
            _tb = _norm_txt_aud(t)
            for _pref, _lab in (
                                ("poneme", "musica"), ("poné ", "musica"),
                                ("pone ", "musica"), ("poner", "musica"),
                                ("reproduc", "musica"), ("que suene", "musica"),
                                ("pausa", "silencio"), ("para la musica", "silencio"),
                                ("silencio", "silencio"),
                                ("estudia", "estudiar"), ("aprende", "estudiar"),
                                ("investiga", "estudiar"),
                                ("mandalos a estudiar", "estudiar"),
                                ("llamame", "llamada"), ("llama me", "llamada"),
                                ("estoy en", "lugar"), ("estoy por", "lugar"),
                                ("me quedo en", "lugar")):
                if _tb.startswith(_pref):
                    _i = _lab
                    print("  [clasif] respaldo estructural -> %s" % _lab)
                    break
        # El ruteo sale de la ETIQUETA (no de otro pedido al modelo): musica,
        # silencio, volumen, hora y charla no van al agente; estudiar es estudio.
        _v = {"intencion": _i,
              "va": None if _i is None else (_i not in _NO_AGENTE),
              "est": None if _i is None else (_i == "estudiar")}
        print("  [clasif] %r -> %s / agente=%s / estudio=%s (1 pedido)"
              % (t[:40], _i, _v["va"], _v["est"]))
    except Exception as _exc:  # noqa: BLE001
        print("  [clasif] fallo: %r" % (_exc,))
    # JUEZ-27/12: el juez revisa la decision contra lo que pidio el usuario.
    try:
        import juez as _jz
        _h = {"musica": "radio_play", "buscar_web": "buscar_web",
              "agenda": "calendario_crear", "delegar_ia": "agente_ia",
              }.get(_v.get("intencion") or "")
        _ver = _jz.Juez().revisar(t, {
            "intencion": _v.get("intencion") or "charla",
            "herramientas": ([{"nombre": _h, "args": {}}] if _h else []),
            "respuesta": ""})
        _v["juez"] = _ver.to_dict()
        if _ver.corrigio:
            print("  [juez] %s -> %s (%s)" % (_v.get("intencion"),
                                              _ver.decision.intencion,
                                              "; ".join(_ver.motivos)[:120]))
            _v["intencion"] = _ver.decision.intencion
            _v["va"] = (_ver.decision.intencion not in _NO_AGENTE)
            _v["est"] = (_ver.decision.intencion == "estudiar")
            if _ver.decision.respuesta:
                _v["respuesta_juez"] = _ver.decision.respuesta
    except Exception as _jx:  # noqa: BLE001
        print("  [juez] fallo: %r" % (_jx,))
    _CLASIF_ULT["txt"], _CLASIF_ULT["v"] = t, _v
    if _v["intencion"]:
        _CLASIF_CACHE[t[:200]] = _v
        if len(_CLASIF_CACHE) > 400:
            _CLASIF_CACHE.clear()
    return _v


def _intencion(texto):
    """LA INTENCION del pedido (la decide el clasificador UNICO)."""
    return _clasificar_todo(texto)["intencion"]


# ═══════════════════════════════════════════════════════════════════════════
# AUDITOR EN EL MOMENTO: la respuesta del agente se contrasta con la VERDAD
# ═══════════════════════════════════════════════════════════════════════════
# Leandro: *"a eso voy con que la IA tiene que actuar. Tiene que auditar en el
# momento y si tiene que cambiar el codigo proceder"*.
# Caso real: pidio "de Congreso de Tucuman a Puente Saavedra" y Vera contesto
# "te abri el mapa de Congreso de Tucuman a ATOCHA". El agente INVENTO un
# destino (Atocha es de Madrid). El prompt ya decia "no inventes", pero eso no
# alcanza: hay que VERIFICAR la salida.
#
# COMO: antes de contestar se calcula la VERDAD con el mismo motor que usa el
# mapa (`mapas.tramo`), y la respuesta del agente se contrasta con esos datos:
#   - los lugares que nombra tienen que ser los del recorrido real,
#   - los km/min tienen que coincidir (tolerancia chica).
# Si no coincide, se ARREGLA la respuesta: se reemplaza por una armada con los
# datos verificados. La mentira nunca sale al aire.
def _norm_txt_aud(t):
    """minusculas sin acentos, para comparar lugares y textos."""
    import unicodedata as _ua
    _s = "".join(c for c in _ua.normalize("NFD", (t or "").lower())
                 if _ua.category(c) != "Mn")
    return " ".join(_s.split())


def _tz_lugar():
    """Zona horaria segun la ULTIMA ubicacion conocida (por pais)."""
    try:
        _u = _ubicacion_reciente()
        if _u:
            import sys as _sz
            _sz.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import mapas as _mz
            _cc = ""
            try:
                _cc = _mz._cc_de_coords(_u.get("lat"), _u.get("lon")) or ""
            except Exception:  # noqa: BLE001
                _cc = ""
            return {"gb": "Europe/London",
                    "ar": "America/Argentina/Buenos_Aires",
                    "es": "Europe/Madrid"}.get(
                        _cc, "America/Argentina/Buenos_Aires")
    except Exception:  # noqa: BLE001
        pass
    return "America/Argentina/Buenos_Aires"


def _hora_tz(tz):
    """(hora, fecha) ACTUALES en la zona `tz`, ya formateadas."""
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        _a = _dt.datetime.now(ZoneInfo(tz))
    except Exception:  # noqa: BLE001
        _a = _dt.datetime.now(_dt.timezone.utc)
    _dias = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado",
             "domingo")
    _meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
              "agosto", "septiembre", "octubre", "noviembre", "diciembre")
    return (_a.strftime("%H:%M"),
            "%s %d de %s de %d" % (_dias[_a.weekday()], _a.day,
                                   _meses[_a.month - 1], _a.year))


def _hora_ba():
    return _hora_tz("America/Argentina/Buenos_Aires")


def _respuesta_verificada(tr):
    """Arma la respuesta con los datos REALES del recorrido."""
    _o = (tr.get("origen") or {}).get("nombre") or ""
    _d = (tr.get("destino") or {}).get("nombre") or ""
    _oc = _o.split(",")[0].strip()
    _dc = _d.split(",")[0].strip()
    _km = tr.get("km")
    _min = tr.get("min")
    _txt = "De %s a %s" % (_oc, _dc)
    if _km and _min:
        _txt += " son %s km, unos %d minutos en auto" % (_km, _min)
    elif _km:
        _txt += " son %s km" % _km
    elif _min:
        _txt += " son unos %d minutos en auto" % _min
    _lineas = []
    for _v in (tr.get("viajes") or [])[:4]:
        _l = (_v.get("linea") or "").strip()
        if _l:
            _lineas.append(_l)
    if _lineas:
        _txt += ". En transporte publico: %s" % ", ".join(_lineas)
    return _txt + ". El mapa ya se abrio."


def _verificar_mapa(texto):
    """La verdad de un viaje: (correcta, texto_verificado). None si no aplica."""
    try:
        import sys as _sv
        _sv.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import mapas as _mv
        _tr = _mv.tramo(texto)
        _o = _tr.get("origen") or {}
        _d = _tr.get("destino") or {}
        if not (_o.get("nombre") and _d.get("nombre")):
            return None
        return {"o": _o, "d": _d, "tr": _tr,
                "ok": _respuesta_verificada(_tr)}
    except Exception:  # noqa: BLE001
        return None


def _verificar_hora(texto):
    """La verdad de la hora/fecha. None si el pedido no es de hora."""
    import re as _rh
    if not _rh.search(r"\b(que hora|hora es|qué hora|que dia|qué día|"
                      r"que fecha|fecha de hoy)\b", _norm_txt_aud(texto)):
        return None
    _h = getattr(_EXTRA, "hora_cli", "") or ""
    _f = getattr(_EXTRA, "fecha_cli", "") or ""
    if not (_h and _f):
        _h, _f = _hora_tz(_tz_lugar())
    return {"ok": "Son las %s del %s." % (_h, _f), "hora": _h, "fecha": _f}


def _verificar_agenda(texto):
    """La verdad de los eventos de la agenda. None si no aplica."""
    try:
        import sys as _sg
        _sg.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import cerebro as _cg
        _ev = _cg.leer_eventos() if hasattr(_cg, "leer_eventos") else []
        if not isinstance(_ev, list):
            return None
        return {"eventos": _ev}
    except Exception:  # noqa: BLE001
        return None


def _auditar_respuesta(texto, respuesta, datos_verificados=False):
    """AUDITOR EN EL MOMENTO para CUALQUIER asunto.

    Leandro: *"si con eso y con lo que sea de mapas o de cualquier asunto"*.
    Antes esto solo miraba viajes. Ahora:
      1) Si el pedido es de MAPA/VIAJE, se recalcula la verdad con `mapas.tramo`
         y se contrastan los lugares y los km (Atocha inventado -> se corrige).
      2) Si es de HORA/FECHA, se contrasta con la hora REAL de Buenos Aires.
      3) Si es de AGENDA, se contrastan los eventos.
      4) Si NO hay verificador para ese asunto, **audita la IA**: se le muestra
         su propia respuesta y se le pregunta si contradice el pedido o inventa
         datos; si dice que esta mal, se le pide que la reescriba.
    Devuelve (respuesta_final, veredicto).
    """
    r = (respuesta or "").strip()
    if not r or not texto:
        return r, "sin_datos"
    _bajo = _norm_txt_aud(r)

    # ── 1) MAPAS / VIAJES ──
    # SOLO si la RESPUESTA es de una ruta. Antes se disparaba por el TEXTO del
    # pedido: "tramites ... en ezeiza ... viaje a Madrid" nombra dos lugares,
    # `mapas.tramo` arma una ruta y el auditor reemplazaba la respuesta correcta
    # por "De Aeropuerto ... a Madrid. El mapa ya se abrio."
    _parece_ruta = any(x in _bajo for x in (
        " km", "kilometr", "mapa", "en auto", "en taxi", "subte",
        "colectivo", "bondi", "transporte publico"))
    _m = _verificar_mapa(texto) if _parece_ruta else None
    if _m:
        _o_n = _norm_txt_aud(_m["o"].get("nombre") or "")
        _d_n = _norm_txt_aud(_m["d"].get("nombre") or "")
        _inv = []
        for _clave in _mapas_lugares_claves():
            if len(_clave) < 5 or _clave not in _bajo:
                continue
            if _clave in _o_n or _clave in _d_n:
                continue
            _inv.append(_clave)
        if _inv:
            print("  [auditor] viaje con lugar inventado %r -> corrijo" % (_inv,))
            return _m["ok"], "corregida"
        _o_c = (_m["o"]["nombre"].split(",")[0] or "").strip().lower()
        _d_c = (_m["d"]["nombre"].split(",")[0] or "").strip().lower()
        if _o_c and _o_c not in _bajo and _d_c not in _bajo:
            print("  [auditor] no nombra el recorrido real -> corrijo")
            return _m["ok"], "corregida"
        import re as _ra
        _real = float(_m["tr"].get("km") or 0)
        if _real:
            for _k in _ra.findall(r"(\d+(?:[.,]\d+)?)\s*km", _bajo):
                try:
                    _v = float(_k.replace(",", "."))
                except ValueError:
                    continue
                if _v and abs(_v - _real) / _real > 0.4:
                    print("  [auditor] dijo %.1f km y son %.1f -> corrijo"
                          % (_v, _real))
                    return _m["ok"], "corregida"
        return r, "ok"

    # ── 2) HORA / FECHA ──
    _h = _verificar_hora(texto)
    if _h:
        # AUDITOR DE HORA (09/12). Leandro: el agente dijo "son las dos y media y
        # treinta y uno" cuando eran las 17:35. Antes solo se buscaba "HH:MM" y
        # una hora ESCRITA EN LETRAS pasaba sin control.
        # Ahora: si la respuesta habla de horas en LETRAS y NO contiene la hora
        # real, se considera MAL y se corrige con `_hora_ba()`.
        _real_h = _h["hora"]           # "17:35"
        _hh = int(_real_h.split(":")[0])
        # ¿La respuesta menciona la hora real? (17:35, "17", "cinco y 35"...)
        _min = _real_h.split(":")[1]
        _menciona = ((":%s" % _min) in r) or ("%d" % _hh in r)
        # Hora en LETRAS: si hay "y media", "y cuarto", "de la tarde/noche"...
        _en_letras = any(x in _bajo for x in (
            "y media", "y cuarto", "menos cuarto", "de la tarde", "de la noche",
            "de la mañana", "de la madrugada", "en punto"))
        # Numeros escritos: "las dos", "las tres"...
        _num_letras = any(("las " + x) in _bajo for x in (
            "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho",
            "nueve", "diez", "once", "doce"))
        if (_en_letras or _num_letras) and not _menciona:
            print("  [auditor] hora en letras que no coincide con las %s -> corrijo"
                  % _real_h)
            return _h["ok"], "corregida"
        # Formato HH:MM: tiene que coincidir exacto.
        import re as _rh2
        _mm = _rh2.search(r"\b(\d{1,2})[:.](\d{2})\b", r)
        if _mm:
            _dicho = "%s:%s" % (_mm.group(1).zfill(2), _mm.group(2))
            if _dicho != _real_h:
                print("  [auditor] dijo %s y son las %s -> corrijo"
                      % (_dicho, _real_h))
                return _h["ok"], "corregida"
        return r, "ok"

    # ── 3) CUALQUIER OTRO ASUNTO: audita la IA ──
    if datos_verificados:
        # La respuesta vino del AGENTE con una herramienta (web/mapa): los
        # datos ya estan verificados. El auditor chico marcaba como "inventado"
        # cualquier nombre real ("Focacciamo") y la reemplazaba por una negativa
        # ("no puedo confirmar..."). Ese era el "no me responde" y el corte.
        return r, "ok_datos"
    _ia = _auditar_con_ia(texto, r)
    if _ia:
        return _ia, "corregida"
    return r, "ok"


def _mapas_lugares_claves():
    try:
        import sys as _sl3
        _sl3.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import mapas as _ml
        return list((getattr(_ml, "LUGARES_FIJOS", {}) or {}).keys())
    except Exception:  # noqa: BLE001
        return []


def _auditar_con_ia(texto, respuesta):
    """Pide a la IA que audite su propia respuesta. Devuelve la corregida o None.

    Es la red para los asuntos SIN verificador formal: la IA mira el pedido y la
    respuesta y decide si se contradicen o si invento algo. Si esta mal, la
    reescribe con lo que SI sabe (y si no sabe, lo dice).
    """
    try:
        import sys as _si2
        _si2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import egm as _eg3
        _sis = ("Sos el AUDITOR de un asistente de voz. Te doy el PEDIDO del "
                "usuario y la RESPUESTA que se va a dar. Contesta una linea:\n"
                "OK = la respuesta contesta el pedido y NO inventa datos.\n"
                "MAL: <la respuesta corregida> = la respuesta contradice el "
                "pedido, cambia de tema, o inventa datos que no se pueden saber. "
                "En ese caso reescribila corta y correcta; si no sabes el dato, "
                "decilo con franqueza en vez de inventar.")
        _r = (_eg3._llm_uno([(_sis, "PEDIDO: " + (texto or "")[:300] +
                              "\nRESPUESTA: " + (respuesta or "")[:600])],
                            clasificar=False) or [""])[0] or ""
        _r = _r.strip()
        if _r.upper().startswith("MAL"):
            _corr = _r.split(":", 1)[1].strip() if ":" in _r else ""
            if _corr and len(_corr) > 8:
                print("  [auditor-ia] la IA marco la respuesta como MAL")
                return _corr
        return None
    except Exception as _ea2:  # noqa: BLE001
        print("  [auditor-ia] %r" % (_ea2,))
        return None


def _pide_llamada_espontanea(texto):
    """True si pide que Vera lo LLAME sola ("llamame si encontras algo")."""
    _i = _intencion(texto)
    if _i is not None:
        return _i == "llamada"
    # RESPALDO sin modelo (nunca es la regla principal).
    t = (texto or "").lower()
    return any(k in t for k in (
        "llamame si", "llamáme si", "llamame cuando", "llamáme cuando",
        "llamame vos", "llamáme vos", "que me llames",
    ))


def _pide_llamada_durante_el_dia(texto):
    """True si pide que la llames DURANTE EL DIA con cosas interesantes."""
    t = (texto or "").lower()
    if not any(k in t for k in ("llamame", "llamáme", "llámame")):
        return False
    return any(k in t for k in (
        "durante el dia", "durante el día", "en el dia", "en el día",
        "todo el dia", "todo el día", "a lo largo del dia",
        "a lo largo del día", "cada tanto", "de vez en cuando",
        "cuando tengas", "cuando haya"))


def _pide_llamada_ahora(texto):
    """True si pide que la llames AHORA ("llamame", "llamame ya")."""
    t = (texto or "").lower()
    # CON VENTANA DE DIAS NO ES "AHORA" (01/01): "en estos dos dias
    # llamame con X" se resuelve con pedidos_ventana, sin hora fija.
    if any(k in t for k in ("estos dias", "dos dias", "2 dias", "tres dias",
                            "3 dias", "esta semana", "unos dias")):
        return False
    # NO es "ahora" si es condicional, programada o "durante el dia".
    if any(k in t for k in (
            "llamame si", "llamáme si", "llámame si",
            "llamame cuando", "llamáme cuando", "llámame cuando",
            "llamame en ", "llamame dentro", "llamame a las",
            "durante el dia", "durante el día", "en el dia", "en el día",
            "todo el dia", "todo el día", "a lo largo del dia",
            "a lo largo del día", "cada tanto", "de vez en cuando",
            "cuando tengas", "cuando haya")):
        return False
    return any(k in t for k in (
        "llamame", "llamáme", "llámame", "haceme una llamada",
        "haceme la llamada",
        "quiero que me llames", "llamame ahora", "llamame ya",
        "llamame por telefono", "llamame al celu"))


def _llamar_ahora(texto):
    """Manda la llamada (ring + Atender) y avisa que la esta llamando."""
    try:
        import sys as _sl
        _sl.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import llamar as _L
        _mot = "Me pediste que te llame"
        try:
            import cerebro as _C
            _m = _C._motivo_corto(texto)
            if _m and _m.lower() not in (
                    "llamame", "llamame ahora", "llamame ya", "ahora", "ya",
                    "haceme una llamada", "lo que me pediste"):
                _mot = _m
        except Exception:  # noqa: BLE001
            pass
        _ok = _L.llamar(motivo=_mot)
        if _ok:
            return ("Dale, te estoy llamando ahora.")
        return ("No pude mandar la llamada, che. Fijate que el bot de llamada "
                "esté arriba.")
    except Exception as exc:  # noqa: BLE001
        print("  [llamar ahora] %r" % (exc,))
        return ("Quise llamarte pero no pude: %s" % str(exc)[:80])


def _pide_autoprogramarse(texto):
    """True si pide LITERALMENTE que Vera se cambie el codigo.

    El caso 9 del catalogo (`_encargo`) deja que el AGENTE decida por sentido;
    esto es solo el atajo para las frases explicitas. Antes se consultaba al
    clasificador chico y podia disparar un agente de codigo por una pregunta
    normal.
    """
    t = (texto or "").lower()
    return any(k in t for k in (
        "corregite", "corregíte", "arreglate", "arregláte", "programate",
        "programáte", "cambiate el codigo", "cambiá tu codigo",
        "modificate", "modificáte",
    ))


def _guarda_lugar_si_dice(texto):
    """Si el texto dice DONDE esta ("estoy en Edimburgo"), lo guarda.

    La intencion la decide la IA ('lugar'). El lugar se extrae con el modelo
    (no con una lista de verbos): si la IA dice que esta diciendo donde esta,
    se le pide el nombre del lugar.
    """
    _i = _intencion(texto)
    if _i is not None and _i != "lugar":
        return ""
    lugar = ""
    try:
        import sys as _sl2
        _sl2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import egm as _eg2
        _r = (_eg2._llm_uno([(
            "Del pedido, extrae SOLO el NOMBRE DEL LUGAR donde dice que esta "
            "el usuario. Si no dice donde esta, contesta NADA. Sin comillas ni "
            "explicaciones.", (texto or "")[:300])]) or [""])[0] or ""
        lugar = (_r or "").strip().strip('"').strip("'").strip(" .")
        if lugar.upper() in ("NADA", "NO", "NINGUNO", ""):
            lugar = ""
    except Exception:  # noqa: BLE001
        lugar = ""
    if not lugar:
        # RESPALDO sin modelo: el regex de siempre.
        import re as _re3
        _m = _re3.search(r"\b(?:estoy en|estoy por|me quedo en|ando por|"
                         r"llegue a|llegué a|estoy de viaje en)\s+"
                         r"([A-Za-zÁÉÍÓÚÑáéíóúñ' -]{3,40})",
                         (texto or ""), _re3.I)
        if not _m:
            return ""
        lugar = _m.group(1).strip(" .,;!?")
        for _corte in (" y ", " para ", " que ", " hasta ", ",", " este "):
            lugar = lugar.split(_corte)[0].strip()
    if len(lugar) < 3:
        return ""
    try:
        import llamada_espontanea as _le
        if _le.guardar_lugar(lugar):
            print("  [espontanea] lugar guardado: %s" % lugar)
            return lugar
    except Exception as _el:  # noqa: BLE001
        print("  [espontanea] %r" % (_el,))
    return ""


def _autoprogramar(pedido):
    """Le pide a un agente que EDITE el codigo de Vera con ese pedido."""
    try:
        encargo = (
            "Sos el programador de Vera (asistente de voz de Leandro, en "
            "rioplatense). Pedido de Leandro, textual:\n\n"
            f"\"{pedido}\"\n\n"
            "REGIMEN: toca el codigo en /workspace (el repo real es "
            "/workspace/project/46f8fa06c9da45968718351458471c11). "
            "Hace el cambio MINIMO que resuelve el pedido, sin romper nada. "
            "Despues de editar, VERIFICA que compile (python3 -m py_compile) y "
            "si es JS/HTML, que el bloque <script> pase node --check. "
            "Al final contesta en 2-3 frases que cambiaste y si compila. "
            "NO reinicies servicios: eso lo hace Leandro."
        )
        return _programar(encargo) or ""
    except Exception as exc:  # noqa: BLE001
        print("  [autoprogramar] %r" % (exc,))
        return ""


def _clasificar(texto):
    """(va_al_agente, es_estudio) del clasificador UNICO (mismo pedido, cacheado)."""
    _v = _clasificar_todo(texto)
    return _v["va"], _v["est"]


# ── PEDIR MUSICA GENERADA POR VOZ (15/12) ──────────────────────────────────
# Leandro: *"quiero poder pedir eso por voz"*. Antes "generame cumbia lenta con
# ia" caia en el AGENTE, que contestaba "abrí la PWA y escribí...". Ahora lo
# arranca: la playlist se genera en segundo plano y la radio la va pasando.
_GEN_VERBOS = ("poneme", "poneme ", "generame", "generame ", "genera",
               "generá", "generáme",
               "hacete", "hacéte", "haceme", "hacéme", "armame", "armá", "arma ",
               "componeme", "componé", "compone", "creame", "creá", "crea ",
               "inventame", "inventá", "inventa ", "quiero que me")

_GEN_BASURA = r"(?:una|un|la|el|los|las|playlist|lista|cola|temas|tema|musica|música|canciones|cancion|canción|pista|pistas|radio|levyra|en|de|del|con|ia|inteligencia|artificial|por|favor|che|vera|dale|que|me|se|genere|generes)"


def _tiene_forma_generar(texto):
    """Respaldo ESTRUCTURAL: verbo de generar + (ia | playlist | temas)."""
    _t = _norm_txt_aud(texto)
    return (any(v in _t for v in _GEN_VERBOS)
            and any(x in _t for x in (" ia", "inteligencia artificial",
                                      "playlist", "temas", "canciones",
                                      "musica nueva", "componer", "cola",
                                      "levyra", "radio")))


def _vibe_de_pedido(texto):
    """La VIBRA que queda del pedido: 'generame cumbia lenta con ia' -> 'cumbia lenta'."""
    import re as _re
    t = (texto or "").strip()
    t = _re.sub(r"^\s*(che|vera|dale|hola|por favor)[\s,]+", "", t, flags=_re.I)
    # fuera el verbo del principio (con el "me" pegado si esta)
    t = _re.sub(r"^\s*(?:" + "|".join(_GEN_VERBOS) + r")\b[\s,]*", "", t,
                flags=_re.I)
    # "quiero que me armes/hagas/generes..." -> sacar el verbo conjugado
    t = _re.sub(r"^\s*(armes|armés|hagas|hagás|generes|generés|compongas|"
                r"crees|creés|inventes|pongas|pones)\b[\s,]*", "", t, flags=_re.I)
    # el numero ("4 temas de X") va antes del relleno, si no queda "temas de X"
    t = _re.sub(r"^\s*\d{1,2}\s*", "", t)
    # fuera el relleno: "una playlist de", "temas de", "musica con ia"...
    for _ in range(6):
        _antes = t
        t = _re.sub(r"^\s*" + _GEN_BASURA + r"\s+", "", t, flags=_re.I)
        t = _re.sub(r"\s+" + _GEN_BASURA + r"\s*$", "", t, flags=_re.I)
        if t == _antes:
            break
    t = _re.sub(r"\b(con|usando)\s+(la\s+)?(ia|inteligencia artificial)\b", "",
                t, flags=_re.I)
    t = _re.sub(r"\b(por favor|che|dale|gracias)\b", "", t, flags=_re.I)
    t = " ".join(t.replace(",", " ").replace(".", " ").split())
    if len(t) < 3:
        return ""
    return t[:80]


def _generar_por_voz(texto):
    """Si el pedido es 'armá/generá una playlist de X', la arranca y contesta.

    Devuelve "" si el pedido no es de generar musica (sigue el camino normal).
    """
    # GUARDA (01/01): una CORTESIA no genera musica. Leandro dijo
    # "buenisimo che gracias" y Vera le armo "8 temas de buenisimo con IA"
    # (la vibe salia de la unica palabra que no era relleno).
    try:
        if _es_cortesia(texto):
            return ""
        _tl0 = _norm_txt_aud(texto)
        # "abrime levyra y poneme los Stones" NO es generar musica: es abrir
        # una app en el celu (01/01).
        if re.match(r"^(abrime|abri|abre)\s", _tl0):
            return ""
        if not any(w in _tl0 for w in (
                "tema", "temas", "cancion", "canciones", "playlist",
                "musica", "pista", "pistas", "radio", "levyra", "cola",
                "tanda", "album")):
            return ""
    except Exception:  # noqa: BLE001
        pass
    try:
        _i = _intencion(texto)
    except Exception:  # noqa: BLE001
        _i = None
    if _i != "generar" and not _tiene_forma_generar(texto):
        return ""
    # Si el pedido es de PONER musica (un tema que ya existe), no se genera...
    # SALVO que diga LEVYRA / PLAYLIST / COLA: ahi lo que quiere es la cola
    # (Leandro: *"poneme playlist de blues con guitarra en levyra"* -> el camino
    # de "poneme" lo mandaba a la radio de blues, que no abre nada).
    _t = _norm_txt_aud(texto)
    _pide_levyra = ("levyra" in _t or "playlist" in _t or "cola" in _t)
    if (not _pide_levyra
            and any(x in _t for x in ("poneme", "poner", "reproduc", "que suene"))):
        return ""
    vibe = _vibe_de_pedido(texto) or "musica variada"
    # LEVYRA vs MUSICA GENERADA: si nombra levyra/cola/youtube, la arma Levyra
    # (temas reales); si no, la playlist de musica sintetizada de siempre.
    if _pide_levyra or any(x in _t for x in ("youtube", "canciones")):
        try:
            import sys as _sgl
            _sgl.path.insert(0, BASE_PROYECTO)
            import radio_levyra as _rlv3
            # UNO POR UNO: se guarda la vibra y la pagina pide el tema que
            # sigue. Nada de lista fija (Levyra la repetia en versiones).
            _rlv3.fijar_vibe(vibe)
            # LISTA, NO TEMA POR TEMA (25/12): la pagina manda la lista entera
            # al importador de Levyra (y el server la va ampliando).
            try:
                _EXTRA.levyra_lista = True
                _EXTRA.levyra_cola = False
            except Exception:  # noqa: BLE001
                pass
            print("  [generar] Levyra: LISTA para %r" % (vibe,))
            # CONTESTAR CON LA COLA REAL (31/12): el texto fijo hacia que
            # Leandro repitiera el pedido seis veces sin saber si sonaba.
            _st = {}
            try:
                _st = _rlv3.estado() or {}
            except Exception:  # noqa: BLE001
                _st = {}
            _n = len(_st.get("cola") or [])
            _enc = _st.get("en_curso") or {}
            _q = (_enc.get("q") or "").strip()
            if _q and _n:
                return ("Dale: suena %s en Levyra, %d temas en la cola."
                        % (_q, _n))
            if _n:
                return ("Te armé la lista de %s en Levyra: %d temas, arranca "
                        "cuando el celu enganche." % (vibe, _n))
            return ("Te armé la lista de %s, pero la cola vino vacía: no la "
                    "pude traer." % vibe)
        except Exception as _egl:  # noqa: BLE001
            print("  [generar] cola levyra fallo: %r" % (_egl,))
    auto = bool(__import__("re").search(
        r"\b(sola|solo|siempre|infinita|infinite|no pares|siga|sigue)\b", _t))
    # "generame 12 temas de X" -> 12 (si no dice, 8).
    n = 8
    _mn = __import__("re").search(r"\b(\d{1,2})\s*(temas|canciones|pistas)?\b", _t)
    if _mn:
        try:
            n = max(2, min(16, int(_mn.group(1))))
        except ValueError:
            n = 8
    try:
        import sys as _sg
        _sg.path.insert(0, BASE_PROYECTO)
        import radio_playlist as _rpl
        r = _rpl.arrancar(vibe, n, auto, pedido=texto)
    except Exception as _exc:  # noqa: BLE001
        print("  [generar] %r" % (_exc,))
        return "No pude arrancar la playlist, che."
    if not r.get("ok"):
        return "No pude arrancar la playlist: %s." % (r.get("error") or "error")
    print("  [generar] playlist de %r (%d temas, auto=%s)" % (vibe, n, auto))
    return ("Dale: te armo %d temas de %s con IA. Van entrando a la radio a "
            "medida que se generan%s." % (n, vibe,
                                          " y sigo agregando" if auto else ""))


def _ia_decide_agente(texto):
    """True/False/None: si el pedido va al AGENTE GENERAL (via `_clasificar`)."""
    _va, _ = _clasificar(texto)
    return _va


# ── VELOCIDAD (15/12): "necesito en el momento" ────────────────────────────
# El agente (DeepSeek) tarda 8-27 s. Para un saludo eso es inaceptable, asi que
# la CORTESIA la contesta el modelo chico local (~0,3 s) y, cuando el pedido si
# va al agente, se dice algo corto al segundo y medio para que no parezca muerta.
_AVISOS_RAPIDOS = ("Dale, ya te digo.", "A ver...", "Ya te digo.",
                   "Un toque.", "Dame un segundo.")


def _aviso_rapido():
    import random as _rr
    return _rr.choice(_AVISOS_RAPIDOS)


def _es_cortesia(texto):
    """True si es saludo/cortesia/charla sobre la charla (sin pedido real)."""
    import re as _rel
    import unicodedata as _udl
    t = (texto or "").strip().lower()
    if not t or len(t) > 40:
        return False
    _plano = "".join(c for c in _udl.normalize("NFD", t)
                     if _udl.category(c) != "Mn")
    _palabras = [p for p in _rel.sub(r"[^a-z ]", " ", _plano).split()]
    _relleno = {
        "hola", "holis", "buenas", "buen", "dia", "dias", "tardes", "noches",
        "ey", "che", "que", "tal", "como", "estas", "esta", "va", "todo",
        "bien", "gracias", "dale", "ok", "oka", "listo", "perfecto", "genial",
        "si", "no", "nada", "te", "consulto", "pregunto", "me", "escuchas",
        "ahi", "vos", "y", "el", "la", "de", "a", "un", "una", "entendes",
        "entendiste", "verdad", "amigo", "maestro", "decia", "dije", "lo",
        "decis", "dejaste", "andar", "andamos", "contesta", "contestas",
        "respondes", "entiendes", "ahi", "bueno", "genial", "joya",
    }
    return not [p for p in _palabras if p not in _relleno and len(p) > 2]


def _arreglar_voseo(t):
    """Arregla el mixeo voseo/usted tipico ('le necesita' -> 'necesitas')."""
    import re as _rv
    s = t or ""
    s = _rv.sub(r"\bde qu[eé] m[aá]s le necesita",
                "qué más necesitás", s, flags=_rv.I)
    s = _rv.sub(r"\ble necesita\b", "necesitás", s, flags=_rv.I)
    s = _rv.sub(r"\ble puedo ayudar\b", "te puedo ayudar", s, flags=_rv.I)
    s = _rv.sub(r"\ble ayudo\b", "te ayudo", s, flags=_rv.I)
    s = _rv.sub(r"\ble ayudar\b", "te ayudo", s, flags=_rv.I)
    s = _rv.sub(r"\ba usted\b", "a vos", s, flags=_rv.I)
    s = _rv.sub(r"\ble (gusta|parece|interesa|sirve)\b", r"te \1", s,
                flags=_rv.I)
    return s


def _saludo_natural(t):
    """Convierte un saludo frio/de asistente ('Buenas tardes, \u00bfpuedo hacerle
    algo hoy?') en uno rioplatense natural; deja los saludos buenos como estan."""
    txt = (t or "").strip()
    if not txt:
        return txt
    import re as _r
    _cli = (r"puedo (?:hacerte|hacerle|ayudarte|ayudarle)|en qu\u00e9 (?:te |le )?"
            r"puedo ayudar|qu\u00e9 necesit|en qu\u00e9 te (?:doy una mano|ayudo)")
    if _r.search(_cli, txt, _r.I):
        m = _r.match(r"^\s*(buenas(?:\s+tardes|\s+noches|\s+d[i\u00ed]as)?|"
                     r"buen d[i\u00ed]a|hola|ey|qu\u00e9 tal)", txt, _r.I)
        _ini = m.group(1).strip() if m else "Hola"
        return _ini + ", \u00bfc\u00f3mo and\u00e1s?"
    # voseo: 'le' -> 'te' en verbos comunes (por si queda alguno)
    txt = _r.sub(r"\b(hacer|ayudar|decir|contar|mostrar|pasar|traer|llevar|dar)le\b",
                 r"\1te", txt, flags=_r.I)
    txt = _r.sub(r"\ble puedo\b", "te puedo", txt, flags=_r.I)
    return txt


def _charla_rapida(texto):
    """Respuesta corta con el modelo CHICO local (~0,3 s). "" si no pudo."""
    try:
        import sys as _sc
        _sc.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import egm as _eg
        _sis = ("Sos Vera, la asistente de Leandro. Hablas rioplatense (voseo), "
                "calida y breve. Contesta en UNA linea, sin preambulos, sin "
                "comillas, sin explicar que sos una IA. Voseo correcto: 'vos, "
                "tenés, podés, querés'; NUNCA 'usted' ni 'le' para el usuario. "
                "NUNCA digas 'en qué puedo ayudarte' ni frases de asistente; "
                "saludá corto y natural.")
        return _arreglar_voseo((_eg._llm(_sis, texto, max_tokens=60,
                         clasificar=True,
                         modelo=os.environ.get("OLLAMA_CHARLA", "qwen2.5:0.5b"))
                or "").strip())
    except Exception as exc:  # noqa: BLE001
        print("  [charla-rapida] %r" % (exc,))
        return ""


def _amerita_agente(texto):
    """True si el pedido va al AGENTE GENERAL.

    DECIDE LA IA (`_ia_decide_agente`). La lista de abajo queda SOLO como
    respaldo para cuando no hay modelo: si no, se cuela cualquier cosa.

    Los tramites instantaneos (musica, silencio, hora) NO se consultan al modelo
    ni van al agente: tienen su camino y contestar por el agente sumaria 10-60 s.
    """
    t = (texto or "").strip().lower()
    # OJO (09/12): antes `len(t) < 6` mandaba las frases cortas a la cascada de
    # modelos. Leandro: *"el principal tiene que ser el agente openhands con
    # DeepSeek"*. Ahora solo se exige algo de texto (>=2): "gracias", "dale",
    # "hola" tambien van al AGENTE, que es el cerebro principal.
    if len(t) < 2:
        return False
    # TRAMITES: los reconoce la IA (musica, silencio, volumen, hora). Tienen su
    # camino instantaneo y NUNCA van al agente (sumaria 10-60 s). Antes esto era
    # una lista de frases: "poneme", "silencio", "que hora"... Leandro:
    # *"sin hardcodear palabras específicas de trigger"*.
    _i_tra = _intencion(texto)
    if _i_tra in ("musica", "silencio", "volumen", "hora", "generar"):
        return False
    # CHARLA CORTA OBVIA: no gasta un pedido al modelo (con NVIDIA en 429 cada
    # clasificacion cuesta el timeout entero: se midieron 58 s por un "hola").
    # Solo corta saludos/cortesias y preguntas sobre la charla; el resto va al
    # modelo.
    import re as _rel
    import unicodedata as _udl
    _plano = "".join(c for c in _udl.normalize("NFD", t)
                     if _udl.category(c) != "Mn")
    _palabras = [p for p in _rel.sub(r"[^a-z ]", " ", _plano).split()]
    _relleno = {
        "hola", "holis", "buenas", "buen", "dia", "dias", "tardes", "noches",
        "ey", "che", "que", "tal", "como", "estas", "esta", "va", "todo",
        "bien", "gracias", "dale", "ok", "oka", "listo", "perfecto", "genial",
        "si", "no", "nada", "te", "consulto", "pregunto", "me", "escuchas",
        "ahi", "vos", "y", "el", "la", "de", "a", "un", "una", "entendes",
        "entendiste", "verdad", "amigo", "maestro", "que", "decia", "dije",
        "decis", "dejaste", "andar", "andamos", "contesta", "contestas",
        "respondes", "entiendes",
    }
    _con_contenido = [p for p in _palabras if p not in _relleno and len(p) > 2]
    # CHARLA DE CORTESIA (09/12). Leandro: *"el principal tiene que ser el agente
    # openhands con DeepSeek"*. Antes la cortesia se SALTEABA el agente y la
    # contestaba la cascada de modelos (NVIDIA/LLM7/Ollama). Ahora:
    #   - por defecto el AGENTE es el principal para TODO (incluida la cortesia);
    #   - si se pone CORTESIA_RAPIDA=1, la cortesia va al camino rapido (1.3 s)
    #     en vez de esperar 5-15 s al agente.
    if _es_cortesia(texto):
        print("  [charla] cortesia: la contesta el AGENTE (directo, sin analizar)")
        return True
    # AGENTE POR DEFECTO (pedido de Leandro: *"Openhands principio de cascada"*).
    # Si no es un tramite ni charla obvia, VA AL AGENTE. El agente decide y, si
    # no puede, la cascada sigue. El agente corre con DeepSeek free de OpenHands.
    print("  [agente] es el PRIMER paso (no se clasifica)")
    return True
    # (inalcanzable; queda documentado el respaldo que habia)
    # RESPALDO sin modelo: la lista de siempre.
    claves = ("buscame", "búscame", "buscá", "busca ", "averigua", "averiguá",
              "consegui", "conseguí", "resolveme", "resolvé", "encargate",
              "encargáte", "hacelo vos", "hacelo", "vos eso",
              "cuanto sale", "cuánto sale", "cuanto cuesta", "precio",
              "hotel", "hostel", "alojamiento", "vuelo", "pasaje",
              "como llego", "como voy", "cuanto tardo", "que visitar",
              "que puedo visitar", "que hacer", "itinerario", "viaje",
              "estudia", "estudiá", "aprende", "investiga", "que sabes",
              "comparame", "que me conviene", "conviene", "planific",
              "mapa", "mapas", "ruta", "recorrido", "aeropuerto", "distancia",
              "barajas", "ezeiza", "aeroparque", "como llegar", "ir a ")
    return any(k in t for k in claves)


def _espontaneo_antes(texto):
    """PANELES ESPONTANEOS: si el pedido amerita pensar, arranca el trabajo en
    segundo plano (web + arbol con goldfish) y, si YA hay un resultado de este
    tema, lo devuelve para contestar con eso.

    Devuelve (mensaje_listo_o_None, aviso_o_None):
      - mensaje: texto para contestar YA (resultado que habia quedado listo)
      - aviso:   que decir mientras se piensa (el cliente lo usa como "lo pienso")
    """
    try:
        import sys as _se
        _se.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import espontaneo as _esp
        # 1) resultado ya listo de ESTE tema (lo dejo el turno anterior)
        _r = _esp.recoger(texto)
        if _r and _r.get("res"):
            _txt = _esp.render(_r)
            if _txt:
                print("  [espontaneo] contesto con el arbol ya listo")
                return _txt, None
        # 2) si amerita (o lo PIDIO explicitamente), arrancarlo
        _pidio = _esp.pide_panel(texto)
        if _esp.lanzar(texto):
            print("  [espontaneo] arbol lanzado (pedido=%s)" % _pidio)
            if _pidio:
                return None, ("dale, convoco los paneles con la web y el arbol, "
                              "ya te digo")
            return None, ("esto amerita pensarlo, dame un toque que lo miro "
                          "con los pichones y la web")
    except Exception as _ee:  # noqa: BLE001
        print("  [espontaneo] %r" % (_ee,))
    return None, None


def pensar_stream(texto, historial=None, datos=None):
    """Generador: emite la respuesta TOKEN A TOKEN mientras el modelo la produce.

    AHORA ES EL MISMO CEREBRO que `pensar()`: pistas (memoria, universidad,
    mundo, popper, matematica), HERRAMIENTAS (agenda, buscar web, programar) y
    goldfish. La unica diferencia es que va emitiendo por trozos.

    Si el pedido va a tardar, emite PRIMERO `AVISO_PENSAR` para que el cliente
    diga "bueno, ahi lo pienso" al instante (latencia percibida baja).
    """
    # HORA DEL CELULAR: el PWA manda su hora/zona; la uso para la hora y el
    # saludo (antes el server estaba adelantado respecto del lugar real).
    try:
        _d_cli = datos or {}
        _EXTRA.hora_cli = str(_d_cli.get("hora") or "")
        _EXTRA.fecha_cli = str(_d_cli.get("fecha") or "")
        _EXTRA.tz_cli = str(_d_cli.get("tz") or "")
    except Exception:  # noqa: BLE001
        pass
    # HORA/FECHA: dato EXACTO y local. Antes caia en la cascada de la nube
    # (NVIDIA 400 / LLM7 429) y Vera no contestaba NADA a "que hora es".
    try:
        _hora = _verificar_hora(texto)
        if _hora:
            yield _hora["ok"]
            return
    except Exception as _eh:  # noqa: BLE001
        print("  [hora] %r" % (_eh,))

    # VENTANA (01/01): "en estos dos dias llamame con X".
    try:
        _rvw3 = _llamar_ventana(texto)
        if _rvw3:
            yield _rvw3
            return
    except Exception:  # noqa: BLE001
        pass
    # LLAMADA AHORA: "llamame" (sin condicion) -> se manda el ring YA.
    try:
        if _pide_llamada_ahora(texto):
            yield _llamar_ahora(texto)
            return
    except Exception as _ela2:  # noqa: BLE001
        print("  [llamar ahora stream] %r" % (_ela2,))

    # TRANSPORTE por voz: tiempos, transito y lineas.
    try:
        _trv = _transporte_de_paso(texto, canal="voz")
        if _trv:
            yield _trv
            return
    except Exception as _etv:  # noqa: BLE001
        print("  [transporte voz] %r" % (_etv,))

    # NAVEGAR (accion concreta, antes que el agente: son segundos, no minutos).
    try:
        _navs = _navegar_de_paso(texto, canal="voz")
        if _navs:
            yield _navs
            return
    except Exception as _env:  # noqa: BLE001
        print("  [navegar voz] %r" % (_env,))

    # PEDIR MUSICA GENERADA POR VOZ (15/12): "generame cumbia lenta con ia" tiene
    # que ARMARLA, no mandarlo a la PWA. Va antes del agente y antes de la musica
    # de siempre (Levyra busca temas que existen; esto los compone).
    try:
        _gen = _generar_por_voz(texto)
        if _gen:
            yield _gen
            return
    except Exception as _eg:  # noqa: BLE001
        print("  [generar] %r" % (_eg,))

    # COMANDOS PRIMERO: "silencio", "pausa", "abrime Ajustes", "toca enviar",
    # "que dice la pantalla"... los resuelve el server, NO el modelo.
    # POR QUE ACA (02/01): la PWA y la APK entran por /texto_stream, y aca el
    # AGENTE corria antes que este chequeo -> "abri Ajustes y activa el modo
    # avion" se lo llevaba el LLM y contestaba "no tengo manos" / "dale, dame un
    # segundo" (medido en la charla del 01/01 23:00). En `pensar()` el celu ya
    # va primero; el stream tenia que hacer lo mismo.
    # Va DESPUES de navegar/transporte/mapa: "abrime el mapa de Madrid" es el
    # camino del MAPA, no una accion del telefono.
    try:
        _cmd_msg = _comando_directo(texto, datos)
        if _cmd_msg:
            yield _cmd_msg
            return
    except Exception as _ec:  # noqa: BLE001
        print("  [comando directo] %r" % (_ec,))

    # CORTESIA: la contesta el AGENTE (pedido de Leandro), con un encargo
    # 'es un saludo: directo, menos thinking, una linea, gramatica correcta'.
    # Si el agente no contesta, mas abajo cae al modelo chico como respaldo.

    # ─── AGENTE PRIMERO (tiene PRIORIDAD sobre las herramientas) ───
    # Pedido de Leandro: "el agente se tiene que anticipar para revisar; tiene
    # prioridad sobre las herramientas". El agente LEE el pedido, decide y, si
    # hace falta, usa la herramienta. Antes el mapa/musica contestaban ANTES y
    # el agente ni veia el pedido -> el usuario no veia su charla.
    # Las herramientas quedan como RESPALDO (si el agente no contesta).
    if _amerita_agente(texto):
        try:
            # SIN AVISO "lo pienso" ACA (08/12): el agente contesta en ~5 s y el
            # aviso salia en CASI TODOS los turnos ("Dale, te pienso un toque",
            # "A ver lo pienso un toque"...). El aviso queda solo para los
            # caminos que de verdad tardan (goldfish, leyes, pedido pesado).
            _mapa_antes = _MAP_PEND.get("ts", 0.0)
            # EN HILO: si el agente no contesta en 1,5 s se dice algo corto YA
            # (Leandro: *"necesito en el momento"*). Si contesta antes, no se
            # dice nada y la respuesta sale limpia.
            import threading as _thag
            _caja_ag = {}

            _hc_local = getattr(_EXTRA, "hora_cli", "") or ""
            _fc_local = getattr(_EXTRA, "fecha_cli", "") or ""

            def _correr_agente():
                try:
                    try:
                        _EXTRA.hora_cli = _hc_local
                        _EXTRA.fecha_cli = _fc_local
                    except Exception:  # noqa: BLE001
                        pass
                    _caja_ag["r"] = _agente_general(texto, canal="voz",
                                                    corto=True,
                                                    saludo=_es_cortesia(texto))
                except Exception as _eag:  # noqa: BLE001
                    _caja_ag["e"] = _eag

            _hilo_ag = _thag.Thread(target=_correr_agente, daemon=True)
            _hilo_ag.start()
            _hilo_ag.join(1.5)
            if _hilo_ag.is_alive():
                # SIN 'DALE, YA TE DIGO' (01/01): Leandro: 'por momentos va
                # incorrecto' (lo decia y despues no decia nada). Se saca el
                # aviso hablado: solo queda el keepalive del centinela, que no
                # se escucha.
                # KEEPALIVE (31/12): el agente puede tardar 30-40 s. Sin datos
                # en ese lapso, el proxy/cliente corta la conexion y la
                # respuesta NO llega (Leandro: *'dice ya te digo y no dice
                # nada'*). Se manda el centinela cada ~8 s para mantener
                # viva la conexion y el indicador de 'pensando'.
                while _hilo_ag.is_alive():
                    _hilo_ag.join(8)
                    if _hilo_ag.is_alive():
                        yield AVISO_PENSAR
            _rag0 = _caja_ag.get("r") or ""
            if _rag0 and _es_cortesia(texto):
                _rag0 = _saludo_natural(_rag0)
            if _rag0:
                # AUDITOR EN EL MOMENTO (09/12): el agente inventaba lugares
                # ("Congreso de Tucuman a ATOCHA" cuando pidio Puente Saavedra).
                # Se contrasta con la verdad ANTES de contestar.
                # SALTEADO EN RESPUESTAS CORTAS: el auditor es OTRA llamada al
                # modelo antes de contestar (2-5 s mas). Una respuesta corta no
                # tiene datos que inventar (Leandro: *"necesito en el momento"*).
                if len(_rag0) > 90:
                    try:
                        _rag0, _ver = _auditar_respuesta(texto, _rag0,
                                                         datos_verificados=True)
                        print("  [auditor] veredicto: %s" % _ver)
                    except Exception as _eaud:  # noqa: BLE001
                        print("  [auditor] %r" % (_eaud,))
                else:
                    print("  [auditor] salteado (respuesta corta)")
                # Si el agente decidio mostrar el mapa, se prepara la webapp.
                try:
                    if (_MAP_PEND.get("ts", 0.0) == _mapa_antes
                            and _pide_ver_mapa(texto)):
                        _u0, _c0 = _abrir_mapa(texto)
                        if _u0:
                            _MAP_PEND.update({"url": _u0, "q": _c0,
                                              "ts": time.time()})
                            print("  [mapa] el agente pidio el mapa: %s" % _u0[:80])
                except Exception:  # noqa: BLE001
                    pass
                yield _rag0
                return
        except Exception as _eag0:  # noqa: BLE001
            print("  [agente-prioridad] %r" % (_eag0,))

    # RESPALDO de cortesia: si el agente no contesto, modelo chico local.
    if _es_cortesia(texto):
        _rc = _saludo_natural(_charla_rapida(texto))
        if _rc:
            yield _rc
            return

    # MAPA POR VOZ (RESPALDO): si el agente no contesto.
    try:
        if _pide_ver_mapa(texto):
            _url, _consulta = _abrir_mapa(texto)
            if _url:
                _MAP_PEND.update({"url": _url, "q": _consulta,
                                  "ts": time.time()})
                print("  [mapa] abro la webapp: %s" % _url[:90])
                # AVISAR AL AGENTE para que el usuario VEA su pedido en el chat
                # (antes los pedidos de mapa no llegaban nunca al agente).
                try:
                    import threading as _thm2
                    import agente_general as _agm2
                    _thm2.Thread(target=_agm2.mandar, daemon=True,
                                 kwargs={"texto": texto, "espera": 60, "vigilar": False}).start()
                except Exception as _eam2:  # noqa: BLE001
                    print("  [mapa] no pude avisar al agente: %r" % (_eam2,))
                # La URL NO se lee en voz alta: va aparte (la PWA la abre).
                return ("Te abro el mapa" +
                        (" con " + _consulta if _consulta else "") +
                        ". Ya te lo abro aparte.")
    except Exception as _emv:  # noqa: BLE001
        print("  [mapa] %r" % (_emv,))

    # PANELES DE GOLDFISH CON ARBOL: A PEDIDO (pedido de Leandro).
    # *"los paneles de goldfish espontaneos con arbol mantenerlos pero a pedido
    # con acceso web si o si"*. Ya NO se disparan solos: solo cuando el usuario
    # pide un panel/arbol/junta, y siempre buscando material real en la web.
    try:
        _p = _paneles_a_pedido(texto)
        if _p:
            yield _p
            return
        _ya, _aviso = ((None, None) if os.environ.get("ESPONTANEO", "0") != "1"
                       else _espontaneo_antes(texto))
        if _ya:
            yield _ya
            return
        if _aviso:
            yield AVISO_PENSAR
    except Exception as _ese:  # noqa: BLE001
        print("  [espontaneo-stream] %r" % (_ese,))

    _EXTRA.canal = "voz"
    # DESCUBRIMIENTO DE LEYES, AUTOMATICO: si el pedido pide leyes/regularidades
    # (lo decide el MODELO), se resuelve aca y se emite el resultado completo.
    # GUARD ESTRUCTURAL (no lista de palabras): solo consulto al clasificador si
    # el pedido es un pedido real (>=4 palabras) y NO es un saludo corto.
    # OJO (medido 28/11): "me entendiste lo que te dije" tiene 6 palabras, paso
    # el guard, el modelo dudo, y se disparo un DESCUBRIMIENTO DE LEYES: 116 s
    # de espera por una pregunta sobre la charla. Se exige ademas una senal de
    # contenido matematico/de patron, que es lo unico que ese camino resuelve.
    _t = (texto or "").strip()
    _tl = _t.lower()
    _hay_patron = any(k in _tl for k in (
        "ley", "leyes", "patron", "patron", "regularidad", "formula",
        "formula", "matematic", "matemátic", "numero", "numeros", "número",
        "numeros", "secuencia", "sucesion", "teorema", "demostra",
        "proporcion", "proporción", "estadistic", "promedio", "tendencia"))
    if len(_t.split()) >= 4 and _hay_patron:
        try:
            import sys as _sls
            _sls.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import leyes as _ly
            if _pide_leyes(_t):
                yield AVISO_PENSAR
                yield _ly.render(_ly.descubrir(_t, n_paneles=2, n_equipo=3))
                return
        except Exception:  # noqa: BLE001
            pass
    # PISTAS: igual que pensar() -> la app hereda TODO lo aprendido.
    try:
        sistema_extra = _pistas_extra(texto)
    except Exception:  # noqa: BLE001
        sistema_extra = ""
    # MEMORIA COMPARTIDA: la VOZ tambien tiene que saber lo que se hablo por
    # Telegram/agenda/llamada (mismo bloque que en pensar()). Sin esto, "me
    # mude a Cordoba" dicho en el bot no lo sabia la voz.
    try:
        import cerebro as _cerms
        _ults = _cerms.leer_diario(10)
        if _ults:
            _lins = []
            for _t2 in _ults[-10:]:
                _u2 = str(_t2.get("usuario") or "").strip()
                if _u2:
                    _lins.append("- [%s] el usuario dijo: %s"
                                 % (_t2.get("canal", "?"), _u2))
            if _lins:
                sistema_extra = (sistema_extra or "") + (
                    "\n\nLO QUE YA HABLARON (otros canales incluidos; usalo "
                    "para no contradecirte y para recordar datos personales):\n"
                    + "\n".join(_lins))
    except Exception as _emds:  # noqa: BLE001
        print("  [memoria compartida stream] %r" % (_emds,))
    _EXTRA.sistema = ("\n" + sistema_extra.strip()) if sistema_extra else ""
    # AVISO: si el pedido puede tardar, aviso ANTES de hacer nada (los tools
    # lentos, como el debate de pensadores, tambien avisan). Los instantaneos
    # (agenda, reglas) NO estan en `_pedido_pesado` -> contestan directo.
    if _pedido_pesado(texto):
        yield AVISO_PENSAR
    try:
        # HERRAMIENTAS ELIMINADAS DE ACA (pedido de Leandro: *"el cerebro inicial
        # tiene que ser el mismo de openhands"*). `_usar_herramienta` incluye la
        # UNIVERSIDAD, que estudiaba un tema al azar y tardaba 284 s ANTES de que
        # el agente viera el pedido. Ahora el agente decide; las herramientas
        # quedan como respaldo mas abajo.
        _EXTRA.es_herramienta = False
        mensajes = _mensajes(texto, historial)
        gen = None
        if NVIDIA_KEY:
            gen = _pedir_stream(f"{NVIDIA_BASE}/chat/completions",
                                "qwen/qwen4-35b-a3b", mensajes,
                                {"Authorization": f"Bearer {NVIDIA_KEY}"})
        # BUFFER del arranque: si el modelo decide usar una HERRAMIENTA, lo dice
        # como primera palabra ("REVISAR_AGENDA ..."). Junto el principio y, si
        # es una herramienta, la EJECUTO en vez de leer el comando crudo.
        buf = ""
        decidido = False
        for trozo in (gen or []):
            if not isinstance(trozo, str) or not trozo:
                continue
            if not decidido:
                buf += trozo
                if len(buf) < 16 and "\n" not in buf:
                    continue          # todavia puede ser un comando
                herr = _respuesta_es_herramienta(buf.strip())
                if herr:
                    yield herr        # la herramienta contesto
                    return
                decidido = True
                yield buf         # era respuesta normal: la suelto y sigo
                continue
            yield trozo
        if not decidido and buf:
            herr = _respuesta_es_herramienta(buf.strip())
            yield herr if herr else buf
            decidido = True
        if not decidido:
            # Respaldo sin streaming: LLM7 (de una).
            r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407", texto, historial, timeout=12)
            if r:
                yield _respuesta_es_herramienta(r) or r
        # AVISO DE REVISION: lo dijo el MODELO -> el cliente lo manda al goldfish
        # revisor. Si lo corrige, dice "che, me corrijo" + la version corregida.
        yield AVISO_REVISAR
    finally:
        _EXTRA.sistema = ""


def pensar_ollama(texto, historial=None):
    """Cerebro local: SIN TOPES (corre en la CPU propia)."""
    cuerpo = json.dumps({"model": OLLAMA_MODELO, "messages": _mensajes(texto, historial),
                         "stream": False, "think": False}).encode()
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=cuerpo, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        resp = (d.get("message", {}).get("content") or "").strip()
        if _es_eco_de_prompt(resp):
            print("  [ollama] eco del prompt, lo descarto")
            return None
        return resp or None
    except Exception as exc:  # noqa: BLE001
        print(f"  [ollama] fallo: {exc!r}")
        return None


def _contexto():
    """Arma contexto fresco para que el saludo no sea siempre lo mismo.

    Junta la hora/dia y los eventos de la agenda de hoy/mañana.
    """
    import datetime as _dt
    # El server corre en UTC. La hora que diga tiene que ser la del LUGAR
    # donde esta Leandro (por defecto Madrid; si el GPS/diario dice Buenos
    # Aires, se usa esa).
    _tz = _tz_lugar()
    _lbl = {"Europe/London": "hora de Reino Unido",
            "America/Argentina/Buenos_Aires": "hora de Buenos Aires, Argentina",
            "Europe/Madrid": "hora de Madrid, España"}.get(_tz, "hora local")
    try:
        from zoneinfo import ZoneInfo
        ahora = _dt.datetime.now(ZoneInfo(_tz))
    except Exception:  # noqa: BLE001
        ahora = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=1)))
    dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    _hc = getattr(_EXTRA, "hora_cli", "") or ""
    _fc = getattr(_EXTRA, "fecha_cli", "") or ""
    if _hc and _fc:
        partes = ["Ahora es %s a las %s (hora del celular)." % (_fc, _hc)]
    else:
        partes = [f"Ahora es {dias[ahora.weekday()]} {ahora.day}/{ahora.month} "
                  f"a las {ahora.hour}:{ahora.minute:02d} ({_lbl})."]
    # Eventos de la agenda (si esta).
    ruta = os.path.join(BASE_PROYECTO, "agenda", "eventos.json")
    try:
        with open(ruta, encoding="utf-8") as f:
            eventos = json.load(f)
        hoy = ahora.strftime("%Y-%m-%d")
        manana = (ahora + _dt.timedelta(days=1)).strftime("%Y-%m-%d")
        proximos = [e for e in eventos
                    if e.get("fecha") in (hoy, manana) and not e.get("hecho")]
        if proximos:
            lista = "; ".join(f"{e.get('fecha')} {e.get('hora')} {e.get('titulo')}"
                              for e in proximos[:4])
            partes.append(f"Eventos en la agenda: {lista}.")
    except (OSError, ValueError):
        pass
    return " ".join(partes)


def saludo_dinamico(motivo=None):
    """Un saludo fresco, decidido por el modelo (NUNCA hardcodeado).

    Le paso el contexto y, si hay, el motivo de la llamada; dejo que elija
    que decir. Si todos los cerebros fallan, devuelve None.
    """
    contexto = _contexto()
    if motivo:
        contexto += f" Motivo de esta llamada: {motivo}."
    # Gemma ignora la temperature (siempre da lo mismo). La variedad se logra
    # dandole un ESTILO al azar en cada llamada.
    estilos = (
        "arranca con 'Hola' y pregunta como esta",
        "arranca con 'Che' y tira algo del contexto si viene al caso",
        "arranca con 'Buenas' y ofrece una mano",
        "arranca preguntando si interrumpis algo",
        "arranca con '¿Qué tal?' y comenta la hora del dia",
        "arranca directo con un comentario corto, sin saludar formal",
        "arranca con 'Ey' y pregunta en que andas",
    )
    if motivo:
        # El motivo YA trae el contenido concreto (ej. 'el Prado y el Palacio
        # Real'): el saludo lo dice natural, no lo reemplaza por una generalidad.
        estilo = (f"saluda y contale esto de forma natural, sin copiarlo "
                  f"literal: {motivo}")
    else:
        estilo = random.choice(estilos)
    sistema = (
        "Sos Vera, una asistente argentina que atiende por telefono. Hablas en "
        "rioplatense (voseo correcto, NUNCA 'usted' ni 'le' para el usuario), "
        "calida y directa. Estas por ATENDER una llamada: saluda y "
        "conta el motivo en UNA o DOS frases (maximo 30 palabras). Si el motivo "
        "es un TEMA (ej. 'cosas interesantes de Madrid'), NO repitas el motivo: "
        "contale 2 o 3 cosas CONCRETAS y utiles de ese tema, como si ya las "
        "hubieras averiguado. No inventes datos verificables. No te presentes "
        "por nombre ni digas que sos una IA. Nada de listas ni emojis. Responde "
        "SOLO el saludo, sin comillas. "
        f"Esta vez: {estilo}."
    )
    pedido = f"Contexto: {contexto}"
    # OLLAMA LOCAL PRIMERO: rapido y confiable (los cloud dan 400/429).
    try:
        import json as _j
        import urllib.request as _u
        _body = {"model": os.environ.get("OLLAMA_SALUDO", "llama3.2:3b"),
                 "messages": [{"role": "system", "content": sistema},
                              {"role": "user", "content": pedido}],
                 "stream": False, "options": {"num_predict": 90}}
        _req = _u.Request("http://127.0.0.1:11434/api/chat",
                          data=_j.dumps(_body).encode(),
                          headers={"Content-Type": "application/json"})
        with _u.urlopen(_req, timeout=60) as _r:
            _d = _j.loads(_r.read().decode())
            _c = ((_d.get("message") or {}).get("content") or "").strip()
            if _c:
                return _limpiar_saludo(_c)
    except Exception:  # noqa: BLE001
        pass
    if NVIDIA_KEY:
        for modelo in ("qwen/qwen4-35b-a3b", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"):
            r = _pedir(f"{NVIDIA_BASE}/chat/completions", modelo, pedido, None,
                       headers={"Authorization": f"Bearer {NVIDIA_KEY}"}, timeout=30,
                       herramientas=False, temperature=1.0, sistema=sistema)
            if r:
                return _limpiar_saludo(r)
    r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407", pedido, None, timeout=20,
               herramientas=False, temperature=1.0, sistema=sistema)
    if r:
        return _limpiar_saludo(r)
    # RESPALDO: la cascada de cerebro (incluye Ollama local).
    try:
        import cerebro as _C
        r = _C._llm(sistema, pedido, max_tokens=90, temperatura=0.8)
        if r:
            return _limpiar_saludo(r)
    except Exception:  # noqa: BLE001
        pass
    return None


def frase_pensando(texto=None):
    """Una frase CORTA para AVISAR que va a pensar, ANTES de pensar de verdad.

    NO esta hardcodeada: la genera el modelo, con estilo al azar para que no
    repita siempre lo mismo ("Bueno, ahi lo pienso", "Dale, dejame verlo"...).
    Si todos los cerebros fallan, devuelve None (el cliente no dice nada).
    """
    estilos = (
        "arranca con 'Bueno' y avisa que lo vas a pensar",
        "arranca con 'Dale' y pedi un segundo",
        "arranca con 'A ver' y deci que lo pensas un toque",
        "deci que te tomes un momento para pensarlo",
        "arranca con 'Mirá' y avisa que lo vas a revisar",
        "arranca con 'Ok' y deci que ya lo pensas",
        "avisa cortito que necesitas un momento para pensarlo bien",
    )
    sistema = (
        "Sos Vera, asistente argentina que atiende por telefono. El usuario te "
        "acaba de pedir algo que requiere PENSARLO. Responde UNA sola frase MUY "
        "CORTA (maximo 8 palabras) para AVISAR que lo vas a pensar, como una "
        "persona que dice 'bueno, ahi lo pienso'. NADA de la respuesta todavia. "
        "Rioplatense, calida, sin listas ni emojis. Responde SOLO la frase, sin "
        "comillas. Esta vez: " + random.choice(estilos) + ". "
        # NO COPIAR EL PEDIDO (fallo real: con un modelo chico, al pasarle el
        # pedido entero contestaba repitiendolo, y el usuario escuchaba lo que
        # el mismo acababa de decir).
        "PROHIBIDO repetir, citar o resumir lo que dijo el usuario. No uses sus "
        "palabras: es solo un aviso de que lo vas a pensar."
    )
    # El pedido NO se le pasa entero (invita a copiarlo). Alcanza con el tema.
    tema = " ".join((texto or "").split())[:60]
    pedido = (f"Tema (no lo repitas): {tema}" if tema
              else "El usuario pidio algo que hay que pensar.")
    r = None
    if NVIDIA_KEY:
        r = _pedir(f"{NVIDIA_BASE}/chat/completions", "qwen/qwen4-35b-a3b",
                   pedido, None, headers={"Authorization": f"Bearer {NVIDIA_KEY}"},
                   timeout=12, herramientas=False, temperature=1.0, sistema=sistema)
    if not r:
        r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407", pedido, None, timeout=10,
                   herramientas=False, temperature=1.0, sistema=sistema)
    return _limpiar_saludo(r)


def _limpiar_saludo(texto):
    """Saca comillas, el nombre propio y deja una sola frase corta."""
    t = (texto or "").strip().strip('"').strip("'").strip()
    t = _arreglar_voseo(t)
    # saca "soy Vera" / "Vera hablando" (no se presenta)
    t = t.replace("soy Vera", "").replace("Soy Vera", "").replace("Vera hablando", "")
    t = t.replace(", soy Vera", "").replace(", Vera", "")
    t = t.strip(" ,.;:-")
    if not t:
        return None
    # si se fue de largo, corta en la primera oracion
    for sep in (". ", "? ", "! "):
        if sep in t:
            t = t.split(sep)[0] + sep.strip()
            break
    if not t.endswith((".", "?", "!")):
        t += "."
    return t[0].upper() + t[1:] if t else None


def _pistas_extra(texto, sistema_extra=None):
    """Reune las PISTAS que alimentan a Vera antes de pensar.

    Memoria (mejora), conceptos/silogismos (abstraer), universidad, mundo,
    historia y el estado de su propia voz. Devuelve el texto a AGREGAR al
    sistema. Lo comparten `pensar()` y `pensar_stream()` para que la cabeza sea
    la misma con o sin streaming.
    """
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import mejora as _mej
        pistas = _mej.pistas(texto)
        if pistas:
            sistema_extra = (sistema_extra or "") + pistas
    except Exception:  # noqa: BLE001
        pass
    try:
        import abstraer as _abs
        ap = _abs.pistas_abstraccion(texto)
        if ap:
            sistema_extra = (sistema_extra or "") + ap
    except Exception:  # noqa: BLE001
        pass
    try:
        import universidad as _uni
        up = _uni.pistas(texto)
        if up:
            sistema_extra = (sistema_extra or "") + up
    except Exception:  # noqa: BLE001
        pass
    try:
        import mundo as _mundo
        mp = _mundo.pistas(texto)
        if mp:
            sistema_extra = (sistema_extra or "") + mp
    except Exception:  # noqa: BLE001
        pass
    try:
        import historia as _hist
        hp = _hist.pistas(texto)
        if hp:
            sistema_extra = (sistema_extra or "") + hp
    except Exception:  # noqa: BLE001
        pass
    try:
        _tw = (texto or "").lower()
        if any(k in _tw for k in ("voz", "hablas", "tu tono", "tu ritmo", "como suena",
                                  "cambiaste", "cambió la voz", "cambio la voz")):
            _ve = _estado_voz()
            if _ve:
                sistema_extra = (sistema_extra or "") + _ve
    except Exception:  # noqa: BLE001
        pass
    # GITHUB: si el pedido es sobre SUS repos, le doy el estado real (repos).
    try:
        import github as _gh
        gp = _gh.pistas(texto)
        if gp:
            sistema_extra = (sistema_extra or "") + gp
    except Exception:  # noqa: BLE001
        pass
    # GPU EN CPU: reglas de aceleracion (SIMD/FMA/BLAS) descubiertas por los
    # goldfish, para cuando el pedido es de rendimiento/vectorizacion.
    try:
        import gpu_cpu as _gpu
        gp = _gpu.pistas(texto)
        if gp:
            sistema_extra = (sistema_extra or "") + gp
    except Exception:  # noqa: BLE001
        pass
    # POPPER: las REGLAS VIGENTES del agente, para que las aplique y, si un caso
    # las contradice, las reformule en vez de ignorarlas.
    try:
        import popper as _pop
        pp = _pop.pistas("agente", texto)
        if pp:
            sistema_extra = (sistema_extra or "") + pp
    except Exception:  # noqa: BLE001
        pass
    # ABSTRACCION ACUMULADA -> A CUALQUIER PEDIDO: todo lo descubierto por los
    # goldfish (leyes verificadas, leyes logicas/silogismos, reglas de Popper y
    # silogismos del modulo abstraer) se le pasa SIEMPRE al modelo, ordenado por
    # cuanto aplica al pedido. Asi sirve hasta para "como hacer un guiso".
    try:
        import abstraer_mas as _am
        _bl = _am.resumen(texto, maxn=10)
        if _bl:
            sistema_extra = (sistema_extra or "") + _bl
    except Exception:  # noqa: BLE001
        pass
    # MATEMATICAS/ESTADISTICA: si el pedido pide criterio probabilistico, le paso
    # las reglas descubiertas (para que aconseje con numeros y supuestos).
    # MAPAS: distancias y tiempos REALES (OpenStreetMap/OSRM, gratis sin key).
    # Va en _pistas_extra para que lo hereden voz y texto, igual que el resto.
    try:
        import mapas as _map
        _mp = _map.pistas(texto)
        if _mp:
            sistema_extra = (sistema_extra or "") + _mp
    except Exception as _emp:  # noqa: BLE001
        print("  [mapas] %r" % (_emp,))
    try:
        import matematicas as _mat
        if _mat.parece_matematica(texto):
            mp = _mat.pistas(texto)
            if mp:
                sistema_extra = (sistema_extra or "") + mp
        # LOGICA: si el pedido es de razonamiento/logica, le paso las leyes.
        _tl = (texto or "").lower()
        if any(k in _tl for k in ("logica", "lógica", "silogismo", "deduci",
                                  "deducí", "razona", "implica", "se sigue",
                                  "es valido", "es válido")):
            _ll = _mat.leyes_logicas()
            if _ll:
                sistema_extra = (sistema_extra or "") + (
                    "\n\nLEYES LOGICAS (usalas para razonar y detectar "
                    "contradicciones):\n" +
                    "\n".join(f"- {x.get('regla')}: {x.get('formula')}" for x in _ll[:6]))
    except Exception:  # noqa: BLE001
        pass
    return sistema_extra or ""


def pensar(texto, historial=None, sistema_extra=None, canal=None):
    # CELU PRIMERO (01/01): "toca enviar" es una accion del telefono, no
    # "toca" de musica. Si no va primero, se lo lleva el camino de musica.
    try:
        _rcel0 = _celu_pedido(texto)
        if _rcel0:
            return _rcel0
    except Exception:  # noqa: BLE001
        pass
    # SILENCIO PRIMERO: "silencio"/"parala"/"cortala" tiene que callar YA, no
    # irse al cerebro general (antes contestaba "¿Necesitás algo?").
    try:
        _msg_ctl = _musica_control(texto)
        if _msg_ctl:
            return _msg_ctl
    except Exception:  # noqa: BLE001
        pass
    try:
        if _es_pedido_silencio(texto):
            _ok_sil, _det_sil = _silenciar_todo_seguro()
            print("  [silencio] %s" % _det_sil)
            _marcar_control("silencio")   # la APK manda STOP
            return "Listo, silencio."
    except Exception:  # noqa: BLE001
        pass

    # PEDIR MUSICA GENERADA POR VOZ (15/12): mismo camino que en el stream.
    try:
        _gen2 = _generar_por_voz(texto)
        if _gen2:
            return _gen2
    except Exception as _eg2:  # noqa: BLE001
        print("  [generar] %r" % (_eg2,))

    # MUSICA PRIMERO: si no, "poneme un blues" se lo lleva el agente y contesta
    # cualquier cosa. Y si el celu no puede, se AVISA en vez de prometer.
    try:
        _msg_mus, _ok_mus, _org_mus = _musica_encolar_seguro(texto, None)
        if _msg_mus:
            if _org_mus == "app":
                # la app tiene que abrir Levyra: se le pasa la consulta limpia
                try:
                    import musica as _musx
                    _EXTRA.tema_pedido = _musx._limpiar_query(texto) or texto
                except Exception:  # noqa: BLE001
                    _EXTRA.tema_pedido = texto
            return _msg_mus
    except Exception:  # noqa: BLE001
        pass

    # MEMORIA COMPARTIDA ENTRE CANALES (el pedido de Leandro).
    # El diario YA se escribia desde voz/telegram/llamada/agenda, pero NADIE lo
    # leia al responder: solo lo mostraba /diario. Por eso "me mude a Cordoba"
    # dicho por Telegram no lo sabia la voz. Ahora entra al contexto SIEMPRE.
    try:
        import sys as _smd
        _smd.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import cerebro as _cerm
        _ult = _cerm.leer_diario(10)
        if _ult:
            _lin = []
            for _t in _ult[-10:]:
                _u = str(_t.get("usuario") or "").strip()
                _v = str(_t.get("vera") or "").strip()
                _c = _t.get("canal", "?")
                if _u:
                    _lin.append("- [%s] el usuario dijo: %s" % (_c, _u))
            if _lin:
                _bloque = ("\n\nLO QUE YA HABLARON (otros canales incluidos; "
                           "usalo para no contradecirte y para recordar datos "
                           "personales que te conto):\n" + "\n".join(_lin))
                sistema_extra = (sistema_extra or "") + _bloque
    except Exception as _emd:  # noqa: BLE001
        print("  [memoria compartida] %r" % (_emd,))

    # ACCIONES EN EL CELU (01/01): abrir apps, tocar, escribir, ver la pantalla.
    try:
        _rcel2 = _celu_pedido(texto)
        if _rcel2:
            return _rcel2
    except Exception:  # noqa: BLE001
        pass
    # VENTANA (01/01): "en estos dos dias llamame con X" -> sin hora fija.
    try:
        _rvw2 = _llamar_ventana(texto)
        if _rvw2:
            return _rvw2
    except Exception:  # noqa: BLE001
        pass
    # LLAMADA AHORA: "llamame" (sin condicion) -> se manda el ring YA.
    try:
        if _pide_llamada_ahora(texto):
            return _llamar_ahora(texto)
    except Exception as _ela:  # noqa: BLE001
        print("  [llamar ahora] %r" % (_ela,))

    # LLAMADA ESPONTANEA: si dice donde esta, se guarda (Vera despues lo llama
    # sola cuando encuentra algo en la web). Si pide que lo llame, se confirma.
    try:
        _lugar = _guarda_lugar_si_dice(texto)
        if _lugar and _pide_llamada_espontanea(texto):
            return ("Listo, tomo nota: estas en " + _lugar + ". Cuando encuentre "
                    "algo que te sirva te llamo yo.")
        if _pide_llamada_espontanea(texto):
            return ("Dale, quedamos asi: si encuentro algo que te sirva, te llamo.")
    except Exception as _ele:  # noqa: BLE001
        print("  [espontanea] %r" % (_ele,))

    # AUTO-PROGRAMACION (pedido de Leandro: "corregimos al vuelo"): si pide que
    # Vera se cambie el codigo, se lanza un AGENTE que edita los archivos.
    # Va PRIMERO: es una accion, no una charla.
    if _pide_autoprogramarse(texto):
        _rap = _autoprogramar(texto)
        if _rap:
            return _rap
        return ("Quise corregirme el codigo pero no pude lanzar el agente. "
                "Fijate que el sandbox este despierto.")

    # TRANSPORTE: a pie / auto / bici, transito y lineas.
    try:
        _trp = _transporte_de_paso(texto, canal=canal or "texto")
        if _trp:
            return _trp
    except Exception as _etp:  # noqa: BLE001
        print("  [transporte texto] %r" % (_etp,))

    # NAVEGAR (accion concreta): "llevame a X" -> giros + abre el mapa.
    try:
        _navm = _navegar_de_paso(texto, canal=canal or "texto")
        if _navm:
            return _navm
    except Exception as _enm:  # noqa: BLE001
        print("  [navegar texto] %r" % (_enm,))

    # IA PRINCIPAL (AGENTE GENERAL): mismo mecanismo que la agenda. El agente
    # CORRE los comandos (mapas, web, universidad) y contesta con datos reales.
    # CASCADA: si no contesta o falla, sigue el cerebro de abajo. Nunca corta.
    if _amerita_agente(texto):
        try:
            _mapa_antes_t = _MAP_PEND.get("ts", 0.0)
            _rag = _agente_general(texto, canal=canal or "texto", corto=True)
            if _rag:
                # AUDITOR EN EL MOMENTO (09/12), igual que en el camino de voz.
                try:
                    _rag, _ver2 = _auditar_respuesta(texto, _rag,
                                                     datos_verificados=True)
                    print("  [auditor] veredicto: %s" % _ver2)
                except Exception as _eaud2:  # noqa: BLE001
                    print("  [auditor] %r" % (_eaud2,))
                # EL AGENTE TIENE PRIORIDAD, PERO EL MAPA SE ABRE IGUAL: sin
                # esto el agente contestaba y volvia sin dejar el pendiente ->
                # la PWA no abria nada y quedaba "me aparece sin datos".
                # (pensar_stream ya lo hacia; este camino NO.)
                try:
                    if (_MAP_PEND.get("ts", 0.0) == _mapa_antes_t
                            and _pide_ver_mapa(texto)):
                        _u0t, _c0t = _abrir_mapa(texto)
                        if _u0t:
                            _MAP_PEND.update({"url": _u0t, "q": _c0t,
                                              "ts": time.time()})
                            print("  [mapa] el agente pidio el mapa (texto): %s"
                                  % _u0t[:80])
                except Exception:  # noqa: BLE001
                    pass
                return _rag
        except Exception as _eag:  # noqa: BLE001
            print("  [agente-general] %r" % (_eag,))

    # MAPA POR VOZ (tambien en el canal TEXTO): "abrime/mostrame el mapa".
    # FALLO REAL repetido: el mapa solo estaba en pensar_stream() -> por /texto
    # y Telegram derivaba a "anda a Google Maps".
    try:
        if _pide_ver_mapa(texto):
            _url_m, _cons_m = _abrir_mapa(texto)
            if _url_m:
                _MAP_PEND.update({"url": _url_m, "q": _cons_m, "ts": time.time()})
                print("  [mapa] abro la webapp (texto): %s" % _url_m[:90])
                # QUE EL USUARIO VEA SU PEDIDO EN EL CHAT DEL AGENTE: se le manda
                # igual (sin esperar la respuesta, que ya la damos nosotros).
                try:
                    import threading as _thm
                    import agente_general as _agm
                    _thm.Thread(target=_agm.mandar, daemon=True,
                                kwargs={"texto": texto, "espera": 60, "vigilar": False}).start()
                except Exception as _eam:  # noqa: BLE001
                    print("  [mapa] no pude avisar al agente: %r" % (_eam,))
                # NO leer la URL por voz (es larguisima y no se puede dictar).
                # La URL va APARTE: la PWA la abre sola y ademas se muestra
                # como boton. Leandro: "tenes que poner la URL de mapa aparte".
                return ("Te abro el mapa" +
                        (" con " + _cons_m if _cons_m else "") +
                        ". Ya te lo abro aparte.")
    except Exception as _emv2:  # noqa: BLE001
        print("  [mapa texto] %r" % (_emv2,))

    # PANELES DE GOLDFISH CON ARBOL: A PEDIDO (con web obligatoria).
    try:
        _pt = _paneles_a_pedido(texto)
        if _pt:
            # El panel tarda (arbol + web + debate). En vez de bloquear el turno
            # 4 minutos, se avisa y el resultado se publica en el chat cuando
            # este listo. Pedido: que aparezca en el chat, no que cuelgue.
            return ("Dale, les pedi a los goldfish que lo piensen con material "
                    "de la web. Te dejo el resultado en el chat del agente.")
        _ya_t, _aviso_t = ((None, None) if os.environ.get("ESPONTANEO", "0") != "1"
                           else _espontaneo_antes(texto))
        if _ya_t:
            return _ya_t
        if _aviso_t:
            print("  [espontaneo] %s" % _aviso_t)
    except Exception as _est:  # noqa: BLE001
        print("  [espontaneo-texto] %r" % (_est,))

    """Cascada de cerebros gratis + herramientas (buscar web, programar).

    `sistema_extra` son instrucciones extra de quien llama (ej: la agenda). Se
    AGREGAN a la personalidad de Vera. Todas las respuestas pasan por
    `_sacar_muletilla`: aunque el modelo tire una frase de chatbot, Vera no la dice.

    AUTOMEJORA: antes de responder aplica las lecciones que saco de correcciones
    y reflexiones parecidas; despues guarda el caso. Como los tres canales (voz,
    Telegram, agenda) pasan por aca, todos comparten lo aprendido.
    """
    _EXTRA.canal = canal or "voz"
    # AUTOMATICO (sin listas): si el pedido pide descubrir leyes/regularidades, el
    # MODELO lo entiende y se dispara el descubrimiento con verificacion por codigo.
    try:
        import sys as _sla
        _sla.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import leyes as _ly
        if _pide_leyes(texto):
            return _ly.render(_ly.descubrir(texto, n_paneles=2, n_equipo=3))
    except Exception:  # noqa: BLE001
        pass
    sistema_extra = _pistas_extra(texto, sistema_extra)
    _EXTRA.sistema = ("\n" + sistema_extra.strip()) if sistema_extra else ""
    try:
        r = _pensar_crudo(texto, historial)
    finally:
        _EXTRA.sistema = ""
    if not r:
        return r
    r = _sacar_muletilla(r)
    # SIN REGLA DE OPINION (01/01): Leandro: *"saca esos harness de
    # reglas que la IA vea segun el momento"*. Se saco el reintento
    # forzado cuando esquivaba una opinion.
    return r


def _pensar_crudo(texto, historial=None):
    """La cascada en si (sin el filtro de muletillas)."""
    # 1) EL CEREBRO ES EL AGENTE OPENHANDS, PERO CON EL GATE.
    # FALLO REAL (28/11): aca se llamaba al agente SIEMPRE, sin pasar por
    # `_amerita_agente`. Un "hola che como estas" se iba al agente y tardaba
    # 15 s (antes 1 s) -> se sentia como "server caido". El gate de cortesia y
    # de tramites tiene que aplicarse TAMBIEN en este camino.
    if _amerita_agente(texto):
        try:
            import agente_general as _agc
            _rc = _agc.resolver(texto, canal="voz", corto=True, espera=90,
                                intencion=_intencion(texto))
            if _rc:
                _EXTRA.es_herramienta = True
                return _rc
        except Exception as _ec:  # noqa: BLE001
            print("  [agente-crudo] %r -> sigo con herramientas" % (_ec,))
    # 1b) RESPALDO: herramientas (solo si el agente no contesto).
    resultado = _usar_herramienta(texto, historial)
    if resultado is not None:
        _EXTRA.es_herramienta = True
        return resultado
    _EXTRA.es_herramienta = False

    # 2) Cascada de cerebros. Si alguno decide usar una herramienta, se ejecuta.
    #    NVIDIA primero (GPU, rapido). OJO: solo el bolt-e4b (0.4s). El
    #    ultra-550b RAZONA y tarda ~5.4s -> sacado de la CHARLA (solo queda como
    #    respaldo del AGENTE). Timeouts cortos: si un cerebro se cuelga, no
    #    arrastra el turno (antes 40/20/60s).
    # TOPE GLOBAL DEL TURNO (09/12). Leandro: *"cuelga pensando hasta para decir
    # gracias"*. Los timeouts por cerebro se SUMAN: NVIDIA 15s + LLM7 8s +
    # Ollama + OpenRouter 20s x modelos = mas de 1 minuto mudo. Ahora, si el
    # turno ya paso del tope, NO se prueba el proveedor siguiente: se devuelve lo
    # que haya (o una respuesta corta) en vez de seguir esperando.
    import time as _tt
    _t0_turno = _tt.time()
    _TOPE_TURNO = float(os.environ.get("TOPE_TURNO_SEG", "12"))

    def _sin_tiempo():
        return (_tt.time() - _t0_turno) > _TOPE_TURNO

    if NVIDIA_KEY:
        for modelo in ("qwen/qwen4-35b-a3b",):
            r = _pedir(f"{NVIDIA_BASE}/chat/completions", modelo, texto, historial,
                       headers={"Authorization": f"Bearer {NVIDIA_KEY}"}, timeout=15)
            if r:
                return _respuesta_es_herramienta(r) or r
    else:
        # SIN KEY DE NVIDIA: se va DIRECTO a Ollama (local, ~1 s). Antes se
        # probaba LLM7 primero con timeout 12 s y el modelo "mistral-Nemo" da
        # 400 (ya no existe), asi que cada "hola" tardaba 20-35 s. Medido.
        r = pensar_ollama(texto, historial)
        if r: return r
    # LLM7 solo si NVIDIA no esta o fallo; con timeout corto (el modelo viejo
    # daba 400 al instante, pero el anonimo se satura con 429 y hay que cortarlo).
    if _sin_tiempo():
        print("  [cascada] paso el tope de %ss: corto aca" % _TOPE_TURNO)
        return None
    r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407", texto, historial, timeout=8)
    if r:
        return _respuesta_es_herramienta(r) or r
    r = pensar_ollama(texto, historial)
    if r: return r
    if not OPENROUTER_KEY: return None
    for modelo in MODELOS:
        if _sin_tiempo():
            print("  [cascada] paso el tope: no pruebo mas modelos")
            break
        r = _pedir(f"{OPENROUTER_BASE}/chat/completions", modelo, texto, historial,
                   headers={"Authorization": f"Bearer {OPENROUTER_KEY}"}, timeout=10)
        if r: return r
    # NUNCA MUDO (09/12): si ningun cerebro contesto (todos topados o el tope de
    # tiempo se paso), se devuelve una frase corta en vez de None. Antes el turno
    # quedaba en silencio y el usuario pensaba que "se colgo".
    print("  [cascada] ningun cerebro contesto: respuesta de cortesia")
    return ("Uy, me quede sin cabeza un segundo. Decime de nuevo, "
            "porfa.")


def _interpretar(texto, historial=None):
    """EL MODELO decide que hacer (vibe coding, nada hardcodeado).

    Le pido que devuelva un JSON con la intencion y los datos. Asi entiende
    "buscame X y llamame en 2 min con eso" sin listas de palabras clave.
    """
    sistema = (
        "Sos el interprete de pedidos de Vera (asistente por voz argentina). "
        "Lee lo que dice el usuario y devolve SOLO un JSON con lo que hay que "
        "hacer. Formato exacto:\n"
        '{"accion": "charlar"|"buscar_web"|"revisar_agenda"|"escribir_agenda"|"programar"|"llamar_mas_tarde"|"anotar_tarea",'
        ' "consulta": "texto a buscar o consultar (si aplica)",'
        ' "minutos": numero (si pide que lo llames DENTRO de X minutos, si no 0),'
        ' "hora": "HH:MM" (si pide que lo llames a una HORA del dia, si no ""),'
        ' "resumen": "que le vas a decir cuando lo llames (si aplica)"}\n\n'
        "Reglas:\n"
        "- Si pide que le busques algo en la web -> buscar_web.\n"
        "- Si pide que lo llames en X minutos -> llamar_mas_tarde con los minutos.\n"
        "- Si pide que lo llames A UNA HORA (ej: 'a las 18', 'a partir de las 18', "
        "'a las 9 de la mañana') -> llamar_mas_tarde con 'hora' en formato 24h "
        "'HH:MM' (18:00) y 'minutos' en 0. OJO: 'a partir de las 18' = a las 18:00.\n"
        "- Si pide ambas (buscar y llamar despues) -> llamar_mas_tarde, y poné en "
        "'consulta' lo que hay que buscar y en 'resumen' que queres contarle.\n"
        "- Si pregunta por su agenda/turnos -> revisar_agenda.\n"
        "- Si pide AGREGAR, CAMBIAR o BORRAR algo de la agenda (ej: 'agendame el "
        "lunes a las 10 el dentista', 'borrame el turno del dentista', 'cambia "
        "el turno a las 11') -> escribir_agenda, y poné en 'consulta' el pedido "
        "tal cual, con la fecha/hora si la dijo.\n"
        "- Si pide que le ANOTES algo / recordar algo (ej: 'anotame que tengo "
        "que llamar al contador', 'recordame comprar pan') -> anotar_tarea, y "
        "poné en 'consulta' lo que hay que recordar.\n"
        "- Si pide cambiar tu codigo -> programar.\n"
        "- Si es charla normal -> charlar.\n"
        "- 'minutos' puede ser decimal (media hora = 30). 'en un rato' = 10.\n"
        "- NUNCA uses 'hora' para algo que no sea una hora del reloj dicha por el "
        "usuario. Si no dijo una hora, 'hora' va vacio.\n"
        "Responde SOLO el JSON, sin nada mas."
    )
    user = texto if not historial else f"{texto}"
    r = None
    if NVIDIA_KEY:
        r = _pedir(f"{NVIDIA_BASE}/chat/completions", "qwen/qwen4-35b-a3b",
                   user, None, headers={"Authorization": f"Bearer {NVIDIA_KEY}"},
                   timeout=12, herramientas=False, temperature=0.2, sistema=sistema)
    if not r:
        r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407", user, None, timeout=10,
                   herramientas=False, temperature=0.2, sistema=sistema)
    if not r:
        return None
    import re as _re
    m = _re.search(r"\{.*\}", r, _re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    return d


def _resumir_con_info(pedido, info, historial=None):
    """Le pide al modelo que EXPLIQUE la info con sus palabras (no leer crudo)."""
    prompt = (
        f"El usuario te pidio: {pedido}\n\n"
        f"Esto encontre en internet:\n{info}\n\n"
        "Contestale en UNA o DOS frases, con TUS palabras, como un consejo "
        "directo y natural en rioplatense. NO leas el texto de internet tal cual, "
        "NO digas 'el documento dice', NO listes fuentes. Sintetizá lo util."
    )
    r = None
    if NVIDIA_KEY:
        r = _pedir(f"{NVIDIA_BASE}/chat/completions", "qwen/qwen4-35b-a3b",
                   prompt, None, headers={"Authorization": f"Bearer {NVIDIA_KEY}"},
                   timeout=30, herramientas=False, temperature=0.5)
    if not r:
        r = _pedir(LLM7_URL, "mistral-Nemo-Instruct-2407", prompt, None,
                   timeout=20, herramientas=False, temperature=0.5)
    return r


def _proximo_momento(hora_txt):
    """Convierte "HH:MM" (hora de Buenos Aires) al epoch del proximo momento.

    Si la hora ya paso hoy, devuelve la de MAÑANA (asi "a las 18" a las 20:00
    significa mañana 18:00, no "ya paso"). Devuelve None si no se entiende.
    """
    import datetime as _dt
    import re as _re
    m = _re.match(r"^\s*(\d{1,2})\s*[:.\s]?\s*(\d{2})?\s*(hs?|horas?)?\s*$",
                  str(hora_txt or "").lower().replace("hs", "").strip())
    if not m:
        return None
    try:
        hh = int(m.group(1))
        mm = int(m.group(2) or 0)
    except (TypeError, ValueError):
        return None
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("America/Argentina/Buenos_Aires")
    except Exception:  # noqa: BLE001
        tz = _dt.timezone(_dt.timedelta(hours=-3))
    ahora = _dt.datetime.now(tz)
    objetivo = ahora.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if objetivo <= ahora:
        objetivo += _dt.timedelta(days=1)
    return objetivo.timestamp()


def _usar_herramienta(texto, historial=None):
    """El MODELO decide que hacer (vibe coding). Ejecuta y devuelve texto o None."""
    # UNIVERSIDAD DE LOS GOLDFISH: activar/desactivar, pedir que estudien, o ver
    # lo que saben. Los goldfish salen a aprender (web + modelo) y lo INCORPORAN.
    try:
        import sys as _su
        _su.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import universidad as _uni
        import mundo as _mundo
        import popper as _pop
        import matematicas as _mat
        # SILOGISMOS / LEYES LOGICAS: "descubri un silogismo sobre X", "sacame una
        # ley logica de X" -> los goldfish proponen y jcode verifica con tabla de verdad.
        _ts = (texto or "").lower()
        if any(k in _ts for k in ("silogismo", "ley logica", "ley lógica",
                                  "regla logica", "regla lógica",
                                  "razonamiento valido", "forma logica")):
            try:
                import sys as _ssl
                _ssl.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import leyes as _ly
                _tema = texto
                for _k in ("silogismo sobre", "silogismo de", "silogismo",
                           "ley logica sobre", "ley lógica sobre", "ley logica de",
                           "ley lógica de", "ley logica", "ley lógica",
                           "regla logica sobre", "regla lógica sobre",
                           "regla logica", "regla lógica", "forma logica"):
                    if _k in _ts:
                        _tema = texto[_ts.index(_k) + len(_k):].strip(" :,de")
                        break
                return _ly.render_logica(_ly.descubrir_logica(_tema or texto,
                                                              n_paneles=1, n_equipo=2))
            except Exception as _esl:  # noqa: BLE001
                log(f"silogismos fallo: {_esl!r}")
        # GITHUB: consultas sobre SUS repos ("que repos tengo", "busca X en mi
        # github", "leeme <archivo> de <repo>", "ultimos commits de <repo>").
        _tg = (texto or "").lower()
        if any(k in _tg for k in ("github", "repositorio", "que repos tengo",
                                  "mis repos", "mi repo", "mis repositorios")):
            try:
                import sys as _sg
                _sg.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import github as _gh
                if not _gh.hay_token():
                    return "No tengo el token de GitHub, che."
                if any(k in _tg for k in ("que repos", "mis repos", "repositorios",
                                          "que repositorios")):
                    rs = _gh.repos(10)
                    if not rs:
                        return "No pude leer tus repos, che."
                    return "Tus repos en GitHub:\n" + "\n".join(
                        f"- {r['full_name']} ({r['lang']}, act {r['updated']})"
                        for r in rs)
                # "ultimos commits de <repo>"
                if "commit" in _tg:
                    for r in _gh.repos(10):
                        if r["full_name"].split("/")[-1].lower() in _tg:
                            cs = _gh.commits(r["full_name"], 5)
                            return (f"Ultimos commits de {r['full_name']}:\n" +
                                    "\n".join(f"- {c['sha']} {c['fecha']} {c['msg']}"
                                              for c in cs))
                # "busca X en mi github"
                if any(k in _tg for k in ("busca", "buscá", "encontra", "encontrá")):
                    q = texto
                    for k in ("busca en mi github", "busca en github", "busca",
                              "buscá en mi github", "buscá"):
                        if k in _tg:
                            q = texto[_tg.index(k) + len(k):].strip(" :,")
                            break
                    hits = _gh.buscar_codigo(q, n=6)
                    if not hits:
                        return f"No encontre nada de '{q}' en tus repos."
                    return f"Encontre en GitHub:\n" + "\n".join(
                        f"- {h['repo']}/{h['archivo']}" for h in hits)
                return "Decime que queres: 'que repos tengo', 'busca X en mi github'."
            except Exception as _egh:  # noqa: BLE001
                log(f"github fallo: {_egh!r}")
        # DESCUBRIMIENTO DE LEYES (vibecoding: jcode escribe y CORRE el test).
        # SIN LISTAS de palabras: se lo pregunto al MODELO (`leyes.es_pedido`),
        # asi entiende CUALQUIER forma de pedirlo.
        try:
            import sys as _sl
            _sl.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import leyes as _ly
            if _pide_leyes(texto):
                return _ly.render(_ly.descubrir(texto, n_paneles=2, n_equipo=3))
        except Exception as _el:  # noqa: BLE001
            log(f"leyes fallo: {_el!r}")
        # SWARM DE GOLDFISH: N paneles COMPLETOS de agentes jcode EN PARALELO,
        # que despues se critican entre si. Sirve para voz, bots y agenda.
        if any(k in (texto or "").lower() for k in ("swarm", "panel de paneles",
                                                    "equipo de paneles",
                                                    "varios paneles")):
            try:
                import sys as _sw
                _sw.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import swarm as _swm
                _pedido = texto
                for _k in ("swarm de", "swarm", "panel de paneles", "varios paneles"):
                    if _k in _pedido.lower():
                        _pedido = _pedido.lower().split(_k, 1)[1].strip(" :,")
                        break
                _r = _swm.swarm(_pedido or texto, n=3)
                return _swm.render(_r)
            except Exception as _es:  # noqa: BLE001
                log(f"swarm fallo: {_es!r}")
        # GPU EN CPU: medir los speedups, ver las reglas, o APLICAR una funcion
        # de verdad (matmul/softmax/dot/conv). "gpu en cpu" es el gatillo.
        _tg = (texto or "").lower()
        if any(k in _tg for k in ("gpu en cpu", "gpu-en-cpu", "gpu en el cpu",
                                  "gpu sin gpu", "acelerar con la cpu")):
            try:
                import gpu_cpu as _gpu
                if any(k in _tg for k in ("medir", "mide", "medicion", "tabla",
                                          "speedup", "cuanto mejora")):
                    return _gpu.tabla()
                if any(k in _tg for k in ("reglas", "que reglas", "leyes")):
                    _rs = _gpu.descubrir_reglas(enriquecer=False)
                    return "Reglas GPU en CPU (goldfish):\n" + "\n".join(
                        f"- {r['regla']}" for r in _rs)
                if any(k in _tg for k in ("descubri", "descubrí", "nuevas reglas",
                                          "inventa", "inventá")):
                    _rs = _gpu.descubrir_reglas(enriquecer=True)
                    return "Reglas GPU en CPU (base + nuevas de los goldfish):\n" + \
                        "\n".join(f"- {r['regla']}" for r in _rs)
                # si no, APLICO una funcion de verdad (o la de por defecto)
                return _gpu.aplicar(texto)
            except Exception as _eg:  # noqa: BLE001
                log(f"gpu_cpu fallo: {_eg!r}")
        # AGENDA: si el pedido es sobre lo que tiene pendiente, la CONSULTO
        # directo (sin depender de que el modelo emita REVISAR_AGENDA, que los
        # modelos chicos no hacen). Asi la app SIEMPRE puede leer la agenda.
        _tag = (texto or "").lower()
        if any(k in _tag for k in ("agenda", "calendario", "que tengo anotado",
                                   "qué tengo anotado", "que tengo para",
                                   "qué tengo para", "mis turnos", "mis eventos",
                                   "que tengo pendiente", "qué tengo pendiente",
                                   "tengo algo", "que hay en la agenda",
                                   "qué hay en la agenda", "que tengo hoy",
                                   "qué tengo hoy", "que tengo manana",
                                   "qué tengo mañana")):
            # Formato HABLABLE, instantaneo (sin modelo: leer fechas crudas en
            # voz suena robotico y pasar por el modelo tarda 17s si se satura).
            return _agenda_dicha(texto)
        # MATEMATICAS: descubrir reglas y aconsejar con criterio probabilistico.
        _tm = (texto or "").lower()
        if any(k in _tm for k in ("descubri reglas matematicas", "descubrí reglas matemáticas",
                                  "reglas matematicas", "reglas matemáticas",
                                  "reglas estadisticas", "reglas estadísticas")):
            if "descubri" in _tm or "descubrí" in _tm:
                _r = _mat.descubrir(texto)
                return ("Descubri reglas matematicas/estadisticas:\n" +
                        "\n".join(f"- {x.get('regla')}" for x in _r)) if _r \
                    else "No pude descubrir reglas, che."
            return _mat.listar()
        # DESCUBRIR UN TEOREMA PURO (matematica/logica, estilo Pitagoras).
        if any(k in _tm for k in ("descubri un teorema", "descubrí un teorema",
                                  "descubri teorema", "descubrí teorema",
                                  "inventa un teorema", "inventá un teorema",
                                  "formula un teorema", "formulá un teorema",
                                  "un teorema de", "teorema nuevo")):
            _t = texto
            for _m in ("descubri un teorema sobre", "descubrí un teorema sobre",
                       "inventa un teorema sobre", "inventá un teorema sobre",
                       "formula un teorema sobre", "formulá un teorema sobre",
                       "descubri un teorema de", "descubrí un teorema de",
                       "un teorema de", "descubri un teorema", "descubrí un teorema",
                       "teorema nuevo sobre"):
                if _m in _tm:
                    _t = texto[_tm.index(_m) + len(_m):].strip(" :,-")
                    break
            _g = _mat.descubrir_teorema(_t or texto)
            if not _g:
                return "No pude formular un teorema, che. Decime el area."
            log(f"📐 teorema: {_g.get('regla')}")
            return (f"Formule un teorema:\n*{_g.get('regla')}*\n"
                    f"Formula: {_g.get('formula','')}\n"
                    f"Hipotesis: {_g.get('hipotesis','')}\n"
                    f"Tesis: {_g.get('tesis','')}\n"
                    f"Demo: {_g.get('demo','')}\n"
                    f"Uso: {_g.get('uso','')}")
        # USO de un teorema (aplicarlo a un caso).
        if any(k in _tm for k in ("usa el teorema", "usá el teorema",
                                  "aplica el teorema", "aplicá el teorema",
                                  "como se usa el teorema", "cómo se usa el teorema",
                                  "para que sirve el teorema", "para qué sirve el teorema",
                                  "dame uso de")):
            _t = texto
            for _m in ("usa el teorema", "usá el teorema", "aplica el teorema",
                       "aplicá el teorema", "dame uso de", "para que sirve el teorema",
                       "para qué sirve el teorema"):
                if _m in _tm:
                    _t = texto[_tm.index(_m) + len(_m):].strip(" :,-")
                    break
            _c = ""
            if " para " in _t:
                _teo, _, _c = _t.partition(" para ")
            else:
                _teo = _t
            _r = _mat.usar_teorema(_teo or None, _c)
            if _r:
                return _r
        # RAZONAR un problema ENCADENANDO teoremas + reglas + logica.
        if any(k in _tm for k in ("razona sobre", "razoná sobre", "razona con",
                                  "razoná con", "razona esto", "razoná esto",
                                  "resolvelo razonando", "resolvelo con logica",
                                  "resolvelo con lógica", "mejora tu razonamiento",
                                  "razona paso a paso", "razoná paso a paso")):
            _p = texto
            for _m in ("razona sobre", "razoná sobre", "razona con", "razoná con",
                       "razona esto", "razoná esto", "razona paso a paso",
                       "razoná paso a paso", "resolvelo razonando"):
                if _m in _tm:
                    _p = texto[_tm.index(_m) + len(_m):].strip(" :,-")
                    break
            _r = _mat.razonar(_p or texto)
            if _r.get("razonamiento"):
                log(f"📐 razonar: {len(_r.get('usadas', []))} regla(s)")
                return _r["razonamiento"]
        # DESCUBRIR LEYES ORIGINALES (no de manual).
        if any(k in _tm for k in ("descubri leyes originales", "descubrí leyes originales",
                                  "leyes originales", "reglas originales",
                                  "inventa una ley", "inventá una ley",
                                  "leyes propias", "reglas propias",
                                  "descubri una regla original",
                                  "descubrí una regla original")):
            _t = texto
            for _m in ("descubri leyes originales", "descubrí leyes originales",
                       "leyes originales sobre", "reglas originales sobre",
                       "inventa una ley sobre", "inventá una ley sobre",
                       "leyes originales", "reglas originales", "leyes propias"):
                if _m in _tm:
                    _t = texto[_tm.index(_m) + len(_m):].strip(" :,-")
                    break
            _r = _mat.descubrir_original(_t or texto)
            if not _r:
                return "No pude descubrir una ley original, che. Probá con un tema mas concreto."
            return ("Descubri leyes ORIGINALES (propias, no de manual):\n" +
                    "\n".join(f"- {x.get('regla')} [{x.get('formula','')}]"
                              f"{(' (se refuta si: ' + x['refuta'] + ')') if x.get('refuta') else ''}"
                              for x in _r))
        # APLICAR a un PROBLEMA COTIDIANO (cualitativo) -> mejores alternativas.
        if any(k in _tm for k in ("aplica eso a", "aplicá eso a", "aplicalo a",
                                  "aplica el criterio a", "aplicá el criterio a",
                                  "que me conviene con", "que hago con",
                                  "qué hago con", "mejores alternativas",
                                  "dame alternativas", "que alternativas tengo",
                                  "qué alternativas tengo", "aplica la matematica a",
                                  "aplicá la matemática a", "aplica la logica a",
                                  "aplicá la lógica a")):
            _p = texto
            for _m in ("aplica eso a", "aplicá eso a", "aplicalo a",
                       "aplica el criterio a", "aplicá el criterio a",
                       "aplica la matematica a", "aplicá la matemática a",
                       "aplica la logica a", "aplicá la lógica a",
                       "mejores alternativas sobre", "dame alternativas sobre"):
                if _m in _tm:
                    _p = texto[_tm.index(_m) + len(_m):].strip(" :,-")
                    break
            _r = _mat.aplicar(_p or texto)
            if _r.get("recomendacion"):
                log(f"📐 aplicar: {len(_r.get('reglas', []))} regla(s)")
                return _r["recomendacion"]
        # JERARQUIA DE REGLAS (vertical) + paralelas (horizontal) + logica.
        if any(k in _tm for k in ("complejiza la regla", "complejizá la regla",
                                  "complejiza las reglas", "complejizá las reglas",
                                  "arma jerarquia", "armá jerarquía",
                                  "jerarquia de reglas", "jerarquía de reglas",
                                  "deriva reglas", "derivá reglas")):
            _t = texto
            for _m in ("complejiza la regla", "complejizá la regla",
                       "complejiza las reglas", "complejizá las reglas",
                       "deriva reglas", "derivá reglas"):
                if _m in _tm:
                    _t = texto[_tm.index(_m) + len(_m):].strip(" :,-")
                    break
            _r = _mat.complejizar(_t or None)
            _p = (_r.get("padre") or {}).get("regla", "")
            _h = len(_r.get("hijos", [])); _he = len(_r.get("hermanas", []))
            log(f"📐 jerarquia: {_h} derivadas + {_he} paralelas")
            return (f"Listo, complejice la regla \"{_p}\": {_h} derivadas "
                    f"(mas especificas) y {_he} paralelas (mismo nivel).")
        if any(k in _tm for k in ("leyes logicas", "leyes lógicas",
                                  "reglas logicas", "reglas lógicas",
                                  "leyes de la logica", "leyes de la lógica")):
            _l = _mat.leyes_logicas()
            return ("Cargue las leyes logicas:\n" +
                    "\n".join(f"- {x.get('regla')} [{x.get('formula')}]" for x in _l))
        if any(k in _tm for k in ("arbol de reglas", "árbol de reglas",
                                  "jerarquia de leyes", "jerarquía de leyes",
                                  "mostrame el arbol", "mostrame el árbol",
                                  "mostrame la jerarquia", "mostrame la jerarquía")):
            return _mat.arbol()
        if any(k in _tm for k in ("aconsejame con criterio", "criterio probabilistico",
                                  "que probabilidad", "qué probabilidad",
                                  "cuanta probabilidad", "cuánta probabilidad",
                                  "probabilidad de que", "que chance hay",
                                  "qué chance hay", "cuantas chances",
                                  "matematicamente me conviene",
                                  "matemáticamente me conviene",
                                  "por probabilidad me conviene")):
            _r = _mat.aconsejar(texto)
            if _r.get("consejo"):
                log(f"📐 matematica: {len(_r.get('reglas', []))} regla(s)")
                return _r["consejo"]
        # POPPER: ver las reglas vigentes o reformular una con un ejemplo nuevo.
        # "que reglas tenes" / "mostrame las reglas" -> las lista.
        _tw = (texto or "").lower()
        if any(k in _tw for k in ("que reglas", "qué reglas", "mostrame las reglas",
                                  "que reglas tenes", "qué reglas tenés",
                                  "cuales son tus reglas", "cuáles son tus reglas")):
            _amb = "agente"
            for _pref in ("goldfish", "depto"):
                if _pref in _tw:
                    _amb = f"{_pref}:{_tw.split(_pref, 1)[1].strip().split()[0][:30]}" if _tw.split(_pref, 1)[1].strip() else _amb
                    break
            return _pop.listar(_amb) or "No tengo reglas guardadas todavia."
        # "reformula la regla <X> porque <ejemplo>" -> aplica Popper de verdad.
        if any(k in _tw for k in ("reformula la regla", "reformulá la regla",
                                  "refuta la regla", "refutá la regla",
                                  "refuta esta regla", "refutá esta regla")):
            _cuerpo = texto
            for _marca in ("reformula la regla", "reformulá la regla",
                           "refuta la regla", "refutá la regla",
                           "refuta esta regla", "refutá esta regla"):
                if _marca in _tw:
                    _cuerpo = texto[_tw.index(_marca) + len(_marca):].strip(" :,-")
                    break
            _partes = _cuerpo.split(" porque ")
            if len(_partes) >= 2:
                _regla, _ejemplo = _partes[0].strip(), " porque ".join(_partes[1:]).strip()
                _r = _pop.refutar("agente", _regla, _ejemplo, "pedido por voz")
                if _r:
                    log(f"🔬 popper: regla reformulada a v{_r.get('version')}")
                    return (f"Listo, reformule la regla. Ahora dice: "
                            f"\"{_r.get('regla')}\" (version {_r.get('version')}).")
            # Sin "porque": conjetura la regla tal cual.
            if _cuerpo:
                _r = _pop.conjeturar("agente", _cuerpo, fuente="voz")
                if _r:
                    return f"Anote la regla: \"{_r.get('regla')}\"."
        # MUNDO DE LOS GOLDFISH: simular paises/regimenes/economia que evolucionan.
        if _mundo.parece_activar(texto):
            _d = _mundo.crear_mundo()
            log(f"🌍 mundo creado ({len(_d.get('paises', {}))} paises)")
            return _mundo.contar("voz")
        if _mundo.parece_desactivar(texto):
            _dd = _mundo._leer()
            _dd["activo"] = False
            _mundo._guardar(_dd)
            return "Listo, pause el mundo de los goldfish. Queda guardado para seguir."
        if _mundo.parece_paso(texto) and _mundo.existe():
            _r = _mundo.paso()
            log(f"🌍 mundo turno {_r.get('turno')}")
            return _mundo.contar("voz")
        if _mundo.parece_contar(texto) and _mundo.existe():
            return _mundo.contar("voz")
        # SAGA: la historia del mundo EN PROSA desde el principio (a pedido).
        if _mundo.existe() and any(k in (texto or "").lower() for k in (
                "saga", "historia del mundo", "contame la historia del mundo",
                "narrativa del mundo", "el mundo desde el principio",
                "narra el mundo", "narrame el mundo")):
            try:
                _sag = _mundo.saga()
                if _sag:
                    _mundo.enviar_saga()
                    log("🌍 saga del mundo enviada")
                    return ("Te mande la saga completa del mundo por Telegram. "
                            + _sag[:600])
            except Exception as _es:  # noqa: BLE001
                log(f"saga fallo: {_es!r}")
        # RESUMEN del mundo: narrativo y/o grafico (a pedido).
        _tw = (texto or "").lower()
        _pide_resumen = (
            ("mundo" in _tw or "pais" in _tw or "pais" in _tw or
             "paises" in _tw or "paises" in _tw) and
            any(k in _tw for k in ("resumen", "reporte", "informe", "grafico",
                                   "gráfico", "narrativo", "data", "completo")))
        if _mundo.existe() and _pide_resumen:
            try:
                import resumen as _res
                _t = _tw
                if "grafico" in _t or "gráfico" in _t or "reporte" in _t or \
                        "informe" in _t or "completo" in _t or "data" in _t:
                    _n = _res.enviar_paginas()
                    # ADEMAS mando el NARRATIVO a Telegram (el usuario lo pidio).
                    try:
                        import bots as _bt
                        _bt.escribir("🌍 " + _res.narrativo()[:3900])
                    except Exception:  # noqa: BLE001
                        pass
                    log(f"🌍 mande el reporte ({_n} paginas) + narrativo")
                    return f"Listo, te mande el reporte del mundo ({_n} paginas) y el resumen narrativo."
                _tipo = "narrativo" if "narrativo" in _t else "ambos"
                _res.enviar(_tipo)
                log(f"🌍 mande el resumen ({_tipo})")
                return "Listo, te mande el resumen del mundo por Telegram."
            except Exception as _er:  # noqa: BLE001
                log(f"resumen fallo: {_er!r}")
        # DEBATE DE PENSADORES: el MODELO decide si conviene (por disciplina o
        # escuela) y GENERA los pensadores reales (sin hardcodear).
        try:
            import pensadores as _pen
            _tw = (texto or "").lower()
            _expl = _pen.parece_debate(texto)
            # Solo consulto al modelo si PARECE una pregunta de opinion (para no
            # meter latencia en cada mensaje).
            _parece_preg = ("?" in texto or any(k in _tw for k in (
                "que opinas", "qué opinás", "que pensas", "qué pensás", "conviene",
                "esta bien", "está bien", "es mejor", "o es mejor", "cual es mejor",
                "cuál es mejor", "deberia", "debería", "que harias", "qué harías")))
            if _expl or _parece_preg:
                _modo, _tema2, _debatir = (("escuela", "", True) if _expl
                                           else _pen.conviene(texto))
                if _debatir:
                    _tema = (_tema2 or _pen._tema_limpio(texto))[:80] or "el tema"
                    _r = _pen.debatir(_tema, _modo, None, "voz")
                    if _r and not _r.get("error"):
                        log(f"🧠 debate {_modo}: {_r.get('panel')}")
                        return _pen.render(_r, "voz")[:1200]
        except Exception as _ep:  # noqa: BLE001
            log(f"pensadores fallo: {_ep!r}")
        # EQUIPOS DE GOLDFISH: "llama al equipo de X" -> arma equipo + subdivisiones
        # al vuelo y transmite el CONSENSO. Le paso MATERIAL CONCRETO (si el texto
        # menciona un archivo, lo lee; si no, la idea tal cual).
        try:
            import equipos as _eqp
            if _eqp.parece_llamar(texto):
                _tema = _eqp.tema_de(texto) or "un tema general"
                _mat = _eqp.material_concreto(texto)
                _r = _eqp.revisar(_tema, _mat)
                if _r and not _r.get("error"):
                    log(f"👥 equipo '{_r.get('equipo')}': {_r.get('n')} subdivisiones")
                    return _eqp.render(_r, "voz")[:1200]
        except Exception as _ee:  # noqa: BLE001
            log(f"equipos fallo: {_ee!r}")
        # CONGRESO DE GOLDFISH: "convoca un congreso sobre X" -> comisiones +
        # conocimiento utilizable que queda guardado.
        try:
            import congreso as _cong
            if _cong.parece_congreso(texto):
                _tema = _cong.tema_de(texto) or "un tema general"
                _r = _cong.sesionar(_tema)
                log(f"🏛️ congreso sobre '{_tema}': {len(_r.get('acta', []))} comisiones")
                return _cong.render(_r, "voz")[:1200]
        except Exception as _ec:  # noqa: BLE001
            log(f"congreso fallo: {_ec!r}")
        if _uni.parece_activacion(texto):
            _uni.activar()
            _r = _uni.estudiar()   # ya arranca a estudiar un tema
            log(f"🎓 universidad ACTIVADA; estudie: {_r.get('tema')}")
            return ("Listo, active la universidad de los goldfish. Ya estudiaron "
                    f"{_r.get('tema')} y lo incorporaron: "
                    + "; ".join(_r.get("hechos", [])[:3]))
        # ALIMENTADOR HISTORICO: aprende historia/economia reales de la web.
        try:
            import historia as _hist
            if _hist.parece_alimentar(texto):
                _hist.activar()
                _rs = _hist.alimentar_varios(3)
                log(f"📚 alimentador historico ACTIVADO ({len(_rs)} temas)")
                return _hist.resumen("voz")
            if _hist.parece_desactivar(texto):
                _hist.desactivar()
                return "Listo, pause el alimentador historico."
        except Exception as _eh:  # noqa: BLE001
            log(f"historia fallo: {_eh!r}")
        if _uni.parece_desactivacion(texto):
            _uni.desactivar()
            log("🎓 universidad DESACTIVADA")
            return "Listo, pause la universidad de los goldfish."
        if _uni.parece_estudio(texto):
            _tema = _uni._tema_de(texto) or None
            _silencio = _uni._quiere_silencio(texto)
            _r = _uni.estudiar(_tema)
            log(f"🎓 estudie: {_r.get('tema')} ({len(_r.get('hechos', []))} hechos)"
                + (" [silencio]" if _silencio else ""))
            if _silencio:
                # El usuario pidio NO contarle: aprendo y aviso corto.
                return ("Listo, fui a aprender " + str(_r.get("tema"))
                        + " y lo guarde. Cuando quieras te cuento.")
            if not _r.get("hechos"):
                return "Fui a estudiar pero no encontre material util, che."
            return ("Fui a estudiar " + str(_r.get("tema")) + " y aprendi: "
                    + "; ".join(_r.get("hechos", [])[:4]))
        if any(k in (texto or "").lower() for k in ("que sabes de la universidad",
                                                    "que aprendieron los goldfish",
                                                    "que estudiaste", "que sabe la universidad")):
            return _uni.resumen("voz")
    except Exception as _e:  # noqa: BLE001
        log(f"universidad fallo: {_e!r}")
    # CRITICAR IDEA: sin comando. Si el usuario TIRA UNA IDEA (parece_idea), el
    # agente la critica directo con el panel EGM. Si ademas dice "criticame",
    # tambien entra aca.
    try:
        import sys as _s2
        _s2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import egm as _eg
        import critica as _cr
        _t = (texto or "").lower()
        # CRITICA MUTUA (dialogo): abrir sesion, contestar al panel, o cerrar+consenso.
        _clave = "voz"
        if _cr.activa(_clave) and _cr.quiere_cerrar(texto):
            _r = _cr.cerrar_txt(_clave, "voz")
            if _r:
                log("🐠 cerré la critica (consenso)")
                return _r["texto"]
        if _cr.parece_critica(texto):
            _r = _cr.abrir(_clave, texto, "voz")
            if _r.get("error"):
                return _r["error"]
            log("🐠 abrí una critica mutua")
            return _r["texto"] + " Contestame y te respondo. Deci cerrar para el consenso."
        if _cr.activa(_clave):
            _r = _cr.responder_txt(_clave, texto, "voz")
            if _r:
                _extra = " Deci cerrar para el consenso." if _r.get("cerrar") else ""
                return _r["texto"] + _extra
        _expl = any(k in _t for k in ("criticame", "critica mi idea", "criticá mi idea",
                                      "destrozame la idea", "que opinas de mi idea",
                                      "criticame la idea", "critica esta idea"))
        if _expl or _eg.parece_idea(texto):
            _idea = texto
            for _g in ("criticame", "critica mi idea", "criticá mi idea",
                       "destrozame la idea", "criticame la idea", "critica esta idea",
                       "que opinas de mi idea"):
                _idea = _idea.lower().replace(_g, "").strip(" ,.:")
            _r = _eg.criticar_idea(_idea)
            if _r and not _r.get("error"):
                # El DIALOGO: cada Goldfish critica y se rectifican entre si.
                _dlg = {"panel": _r.get("panel", []),
                        "intervenciones": _r.get("dialogo", [])}
                # En VOZ, acoto: no leer un muro. Prioriza criticas + rectificaciones.
                _out = _eg.render_dialogo(_dlg, "voz", max_inter=7, max_chars=1100)
                if _r.get("consenso"):
                    _out += " " + _eg.render_consenso(_r["consenso"], "voz")
                if _r.get("preguntas"):
                    _out += " Preguntas que tu idea no responde: " + \
                            "; ".join(_r["preguntas"])
                log(f"🐠 dialogo de goldfish ({len(_r.get('dialogo', []))} "
                    f"intervenciones, {_r.get('rondas')} rondas)")
                return _out
    except Exception:  # noqa: BLE001
        pass
    # OPTIMIZAR / AUTOMODIFICAR: los Goldfish de codigo buscan DONDE mejorar.
    # - Si el usuario PIDIO automodificarse ("automodificate", "mejorate") ->
    #   aplica DIRECTO (si es seguro y por consenso), sin pedir permiso.
    # - Si solo pide "optimizame" -> propone y pide permiso.
    try:
        import sys as _so
        _so.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import codigo as _codo
        _auto = _codo.parece_automodificacion(texto)
        if _auto or _codo.parece_optimizacion(texto):
            _ro = _codo.optimizar_codigo(texto, directo=_auto)
            if _ro and not _ro.get("error"):
                if _ro.get("aplicado"):
                    log("🐠 me automodifique (directo, por consenso)")
                    return ("Dale, lo aplique yo (por consenso del panel): "
                            + (_ro.get("propuesta") or "")[:400])
                log("🐠 propuse una optimizacion (pido permiso)")
                return ("Che, para eso te propongo esto (no toque nada, decime si va): "
                        + (_ro.get("propuesta") or "")[:500])
    except Exception:  # noqa: BLE001
        pass
    # CODIGO RIGIDO: si el usuario reporta que el sistema hizo mal (fecha, logica),
    # los Goldfish miran el CODIGO. Si el arreglo es OBVIO, lo aplican SOLO;
    # si hay alternativas, le preguntan.
    try:
        import sys as _sc
        _sc.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import codigo as _cod
        if _cod.parece_bug(texto):
            _r = _cod.corregir_codigo(texto)
            log(f"🐠 código: {'APLICADO' if _r.get('aplicado') else 'pregunta'}")
            return _r.get("texto", "")[:600]
    except Exception:  # noqa: BLE001
        pass
    # MUSICA: deteccion por palabras (rapida, no gasta el modelo). Si pide musica,
    # devuelvo la linea TERMUX para que el celu abra la app (Spotify/VLC/etc).
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import musica as _mus
        _l = _mus.linea_para_termux(texto)
        if _l:
            _p = _mus.pedido(texto)
            _mus.encolar(texto)
            _cons = (_p.get("consulta") or "").strip()
            log(f"🎵 musica: {_cons} -> {_p['servicio']}")
            # NO repito la frase entera del usuario (sonaba a que yo decia lo
            # mismo que el). Digo el tema buscado y el servicio, corto.
            _serv = {"youtube-app": "YouTube", "youtube_music": "YouTube Music",
                     "youtube": "YouTube", "spotify": "Spotify",
                     "deezer": "Deezer", "vlc": "VLC"}.get(
                         _p.get("servicio"), _p.get("servicio") or "la app")
            if _cons and _cons.lower() != "musica":
                return f"Listo, te pongo {_cons} en {_serv}."
            return f"Listo, te abro {_serv} para que elijas."
    except Exception:  # noqa: BLE001
        pass
    d = _interpretar(texto, historial)
    if not d:
        return None
    accion = (d.get("accion") or "charlar").lower()
    consulta = (d.get("consulta") or texto).strip()
    resumen = (d.get("resumen") or "").strip()

    if accion == "llamar_mas_tarde":
        # Dos formas de agendar:
        #  a) "en X minutos"  -> minutos > 0.
        #  b) "a las 18"      -> hora "HH:MM" (hora del reloj, Buenos Aires).
        # La hora MANDA si vino: "a partir de las 18" es a las 18:00, no "en un rato".
        hora_txt = str(d.get("hora") or "").strip()
        minutos = d.get("minutos") or 0
        try:
            minutos = float(minutos)
        except (TypeError, ValueError):
            minutos = 0
        cuando = None
        etiqueta = ""
        # GOLDFISH: verifico la HORA que el modelo saco (por si "a las 3 de la
        # tarde" quedo 03:00). Corrijo sola antes de agendar.
        try:
            import sys as _sh
            _sh.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import codigo as _codh
            _hh, _ch = _codh.verificar_salida(texto, {"hora": hora_txt})
            if _ch.get("hora") and str(_ch["hora"]) != hora_txt:
                log(f"🐠 hora corregida: {hora_txt} -> {_ch['hora']}")
                hora_txt = str(_ch["hora"])
        except Exception:  # noqa: BLE001
            pass
        if hora_txt:
            cuando = _proximo_momento(hora_txt)
            if cuando:
                etiqueta = f"a las {hora_txt}"
        if cuando is None:
            if minutos <= 0:
                minutos = 10
            cuando = time.time() + minutos * 60
            etiqueta = f"en {int(minutos)} min"
        log(f"📞 llamar mas tarde: {etiqueta}")
        # Junta info de la web si la pidio.
        info = ""
        if consulta and any(k in (texto or "").lower() for k in ("web", "internet", "busc", "google")):
            info = _buscar_web(consulta)
            log(f"   (busque en la web: {consulta[:50]!r})")
        # Le pide al modelo que arme el resumen que dira en la llamada.
        if info:
            resumen = _resumir_con_info(texto, info, historial) or resumen or consulta
        try:
            import sys as _sys
            _sys.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import recordatorios as _rec
            _rec.agregar(cuando, tema=texto, info=info,
                         motivo=resumen or f"Me pediste que te llame por: {texto}")
        except Exception as exc:  # noqa: BLE001
            log(f"   [recordatorio] fallo: {exc!r}")
            return "No pude agendar la llamada, che."
        return f"Dale, te llamo {etiqueta} con eso."

    if accion == "buscar_web":
        log(f"🌐 buscar_web: {consulta[:60]!r}")
        info = _buscar_web(consulta)
        r = _resumir_con_info(texto, info, historial)
        return r or info

    if accion == "revisar_agenda":
        log(f"📅 revisar_agenda: {consulta[:60]!r}")
        info = _revisar_agenda(consulta)
        r = _resumir_con_info(texto, info, historial)
        return r or info

    if accion == "programar":
        log(f"🔧 programar: {consulta[:60]!r}")
        return _programar(consulta)

    if accion == "escribir_agenda":
        log(f"📅 escribir agenda: {consulta[:60]!r}")
        # El modelo traduce el pedido a datos del evento (crear/editar/borrar).
        sistema = (
            "Traduci el pedido a un JSON para la agenda. Formato:\n"
            '{"accion":"crear"|"editar"|"borrar", "fecha":"YYYY-MM-DD", '
            '"hora":"HH:MM", "titulo":"...", "hasta":"HH:MM"}\n'
            "MUY IMPORTANTE: si el usuario dice 'ese evento', 'eso', 'el del "
            "dentista' o algo asi, mira la CONVERSACION de arriba para saber de "
            "que evento habla y poné ESE titulo exacto. USA EXACTAMENTE la fecha "
            "del contexto (hoy es esa). NUNCA inventes el anio. "
            "Responde SOLO el JSON."
        )
        # Le paso la charla reciente para que entienda "ese evento".
        conv = ""
        for msg in (historial or [])[-6:]:
            conv += f"{msg.get('role','')}: {msg.get('content','')}\n"
        pedido = f"HOY ES {_contexto()}\nCONVERSACION:\n{conv}\nPedido actual: {consulta}"
        datos = None
        if NVIDIA_KEY:
            r = _pedir(f"{NVIDIA_BASE}/chat/completions", "qwen/qwen4-35b-a3b",
                       pedido, None, headers={"Authorization": f"Bearer {NVIDIA_KEY}"},
                       timeout=25, herramientas=False, temperature=0.2, sistema=sistema)
            if r:
                import re as _re
                mm = _re.search(r"\{.*\}", r, _re.S)
                if mm:
                    try:
                        datos = json.loads(mm.group(0))
                    except ValueError:
                        datos = None
        if not datos:
            return "No entendi bien el turno, che. Decime fecha, hora y que es."
        sub = datos.pop("accion", "crear")
        # La FECHA la calcula el codigo (el modelo la inventaba: ponia 2024).
        fecha_ok = _resolver_fecha(consulta)
        if fecha_ok:
            datos["fecha"] = fecha_ok
        # GOLDFISH PROACTIVO: reviso TODOS los campos (fecha, hora, titulo) SIN
        # que me lo pida. Si el usuario dijo "de la tarde" y quedo 03:00, o "este
        # lunes" y quedo en el pasado, lo corrijo sola.
        try:
            import sys as _sc
            _sc.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import codigo as _cod
            _datos2, _corr = _cod.verificar_salida(texto, datos)
            if _corr:
                log(f"🐠 corregi: {_corr}")
                datos = _datos2
        except Exception:  # noqa: BLE001
            pass
        # Si es borrar/editar y no vino id, busco el evento por titulo.
        if sub in ("borrar", "editar") and "id" not in datos:
            try:
                import urllib.request as _ur
                with _ur.urlopen(f"{AGENDA_URL}/api/eventos", timeout=5) as rr:
                    evs = json.loads(rr.read().decode())
                tit = (datos.get("titulo") or "").lower().strip()
                # Fecha que dijo el usuario (para buscar por dia si no hay titulo).
                fecha_pedida = _resolver_fecha(consulta) or (datos.get("fecha") or "").strip()
                del_dia = [e for e in evs if e.get("fecha") == fecha_pedida] if fecha_pedida else []
                # SI DIO UNA FECHA, MANDA LA FECHA: solo miro eventos de ese dia.
                if del_dia:
                    if len(del_dia) == 1:
                        datos["id"] = del_dia[0].get("id")
                        datos["titulo"] = del_dia[0].get("titulo")
                    else:
                        # varios ese dia: si el titulo desambigua, uso ese.
                        for e in del_dia:
                            if tit and ((e.get("titulo") or "").lower().strip() == tit
                                        or tit in (e.get("titulo") or "").lower()):
                                datos["id"] = e.get("id")
                                datos["titulo"] = e.get("titulo"); break
                        if "id" not in datos:
                            nombres = ", ".join(e.get("titulo", "") for e in del_dia[:3])
                            return f"Ese dia tenes varios: {nombres}. Cual cambio?"
                elif tit:
                    # Sin fecha: busco por titulo (exacto, luego el mas parecido).
                    for e in evs:
                        if (e.get("titulo") or "").lower().strip() == tit:
                            datos["id"] = e.get("id"); break
                    if "id" not in datos:
                        mejor, puntos = None, 0
                        for e in evs:
                            et = (e.get("titulo") or "").lower().strip()
                            if not et:
                                continue
                            p = 0
                            if et in tit or tit in et:
                                p = len(et)
                            elif any(w in tit for w in et.split() if len(w) > 3):
                                p = len(et) // 2
                            if p > puntos:
                                mejor, puntos = e, p
                        if mejor and puntos > 0:
                            datos["id"] = mejor.get("id")
                            datos["titulo"] = mejor.get("titulo")
            except Exception:
                pass
        res = _escribir_agenda(sub, datos)
        if res is None:
            return "No pude tocar la agenda, che."
        if sub == "crear":
            return f"Dale, lo agende: {datos.get('titulo','')} el {datos.get('fecha','')} a las {datos.get('hora','')}."
        if sub == "borrar":
            return f"Listo, borre {datos.get('titulo','')}."
        return f"Listo, cambie {datos.get('titulo','')}."

    if accion == "anotar_tarea":
        log(f"📝 anotar tarea: {consulta[:60]!r}")
        try:
            import sys as _sys
            _sys.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import tareas as _tar
            _tar.agregar(consulta)
            return f"Dale, lo anoté: {consulta}."
        except Exception as exc:  # noqa: BLE001
            log(f"   [tareas] fallo: {exc!r}")
            return "No pude anotarlo, che."

    return None


class ServidorVoz(ThreadingHTTPServer):
    """ThreadingHTTPServer que no escupe tracebacks de cortes de conexion.

    `socketserver` imprime la traza de cualquier excepcion del handler, y
    handle_error se busca en el SERVIDOR, no en el handler: definirlo en
    Handler (como estaba) no tenia efecto. El cliente que cierra la app o
    cambia de canal corta el socket a mitad del readline del request line y
    produce ConnectionResetError (Errno 104), que no es un fallo real.
    """

    def handle_error(self, request, client_address):
        import sys as _sys
        e = _sys.exc_info()[1]
        if isinstance(e, (BrokenPipeError, ConnectionResetError,
                          ConnectionAbortedError)):
            return
        if isinstance(e, OSError) and getattr(e, "errno", None) in (32, 103, 104, 110):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"   # necesario para streaming chunked (barge-in)

    def log_message(self, *a):
        pass

    def _log_pedido(self, metodo):
        """Registro corto de pedidos: sirve para saber si el celu pregunta."""
        try:
            ruta = (self.path or "").split("?")[0]
            if not ruta.startswith(("/pendiente", "/cola", "/now_playing",
                                    "/playlist", "/saltear", "/audio_url")):
                return
            with open("/tmp/requests.log", "a", encoding="utf-8") as f:
                f.write("%s %s %s %s\n" % (time.strftime("%H:%M:%S"), metodo,
                                           ruta,
                                           (self.headers.get("User-Agent") or "")[:24]))
        except Exception:  # noqa: BLE001
            pass

    def handle_error(self, request, client_address):
        """Corta el traceback de los cortes de conexion (15/12).

        `socketserver` imprime la traza completa de CUALQUIER excepcion del
        handler, y el cliente que cierra el stream de radio/SSE produce
        `BrokenPipeError`/`ConnectionResetError` todo el tiempo. Esos NO son
        fallos: son el usuario cambiando de canal o cerrando la app. Se ignoran
        en silencio; el resto se delega a la implementacion de la stdlib.
        """
        import sys as _sys
        e = _sys.exc_info()[1]
        if isinstance(e, (BrokenPipeError, ConnectionResetError,
                          ConnectionAbortedError)):
            return
        if isinstance(e, OSError) and getattr(e, "errno", None) in (32, 103, 104, 110):
            return
        super().handle_error(request, client_address)

    def _enviar(self, code, cuerpo, tipo="application/json; charset=utf-8"):
        if isinstance(cuerpo, str):
            cuerpo = cuerpo.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Access-Control-Allow-Origin", "*")
        # NO CACHEAR: sin esto Chrome se queda con la version vieja de la
        # pagina por horas y los arreglos (eco, voz) no llegan al celu.
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.end_headers()
        try:
            self.wfile.write(cuerpo)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()

    def do_HEAD(self):
        """HEAD para los archivos grandes (APKs, scripts).

        SIN ESTO el server contesta 501 y algunos clientes (curl con -I,
        navegadores, gestores de descarga) abortan ANTES de bajar: es el
        "no se pudo descargar" que aparecia al instalar el APK. Se responde lo
        mismo que el GET pero sin cuerpo.
        """
        ruta = self.path.split("?")[0]
        archivos = {
            "/levyra-vera.apk": "apk/levyra-vera.apk",
            # SEGUNDA APP (01/01): se instala al lado de la vieja (otra firma).
            "/vera-v2.apk": "apk/vera-v2.apk",
            "/vera.apk": "apk/vera.apk",
            # version DEBUG (firma distinta): para cuando Play Protect
            # bloquea la de release o al reves.
            "/vera-debug.apk": "apk/vera-debug.apk",
            "/vera-debug.apk.sha256": "apk/vera-debug.apk.sha256",
            "/levyra-vera.apk.sha256": "apk/levyra-vera.apk.sha256",
            "/vera.apk.sha256": "apk/vera.apk.sha256",
            "/instalar_apks.sh": "instalar_apks.sh",
            "/termux_musica2.sh": "termux_musica2.sh",
        }
        rel = archivos.get(ruta)
        if not rel:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        ruta_fs = os.path.join(BASE_PROYECTO, rel)
        try:
            tam = os.path.getsize(ruta_fs)
        except OSError:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        tipo = ("application/vnd.android.package-archive"
                if rel.endswith(".apk") else
                "text/x-shellscript; charset=utf-8")
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(tam))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        self._log_pedido("GET")
        ruta = self.path.split("?")[0]
        if ruta == "/now_playing":
            try:
                _n = dict(_NOW)
                # 3 min: la pagina manda un latido cada 25 s, pero si el
                # telefono se durmio un toque no queremos decir "nada sonando".
                _n["fresco"] = (time.time() - float(_n.get("ts") or 0)) < 180
                # SI HACE FALTA OTRA TANDA: lo decide el encolado (radio_levyra)
                # y lo usa la pagina /ahora para pedirla y mandarla a Levyra.
                try:
                    import sys as _sgnp
                    _sgnp.path.insert(0, BASE_PROYECTO)
                    import radio_levyra as _rlnp
                    _n["pedir_lista"] = bool(_rlnp.estado().get("pedir_lista"))
                except Exception:  # noqa: BLE001
                    _n["pedir_lista"] = False
                # NO SE INVENTA: si el celular no reporta, la pagina muestra
                # "nada sonando". Antes se completaba con lo que el server HABIA
                # ENTREGADO y no tenia nada que ver con lo que suena.
                self._enviar(200, json.dumps(_n, ensure_ascii=False))
            except Exception as _enp:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_enp)[:150]}))
            return
        if ruta in ("/levyra", "/link"):
            # Levyra BAJA la URL: http(s) y que devuelva la lista (M3U con ids).
            self.send_response(302)
            self.send_header("Location", "/playlist.m3u")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if ruta == "/playlist_link" and (self.headers.get("User-Agent") or "") == "Vera":
            # CAMINO VIEJO DE LA APP (23/12): cuando la app pega aca sola
            # (User-Agent "Vera") se le contesta que no hay nada. Ese camino era
            # el que pedia la tanda y la reproducia en el acto (se encimaba).
            # La app tiene que usar /pendiente, que solo agrega.
            self._enviar(200, json.dumps({"ok": False, "hay": False}))
            return
        if ruta == "/playlist_link":
            # M3U con `#EXTINF:<seg>` REAL (por defecto) o el link
            # `levyra://playlist?...` con `?formato=levyra`.
            # POR QUE M3U: Levyra arma los temas del link compartido con
            # duracion 0 FIJA; por el archivo M3U si lee la duracion. La APK de
            # Vera manda M3U como ACTION_VIEW y el link como ACTION_SEND.
            try:
                import sys as _sglk
                _sglk.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rllk
                _lfk = "levyra" if "formato=levyra" in (self.path or "") else "m3u"
                _guardar = "guardar=1" in (self.path or "")
                _lk = (_rllk.link_de_la_cola(20) if _lfk == "levyra"
                       else _rllk.m3u_de_la_cola(20, guardar=_guardar))
                self._enviar(200, json.dumps(_lk, ensure_ascii=False))
            except Exception as _elk:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_elk)[:200]}))
            return
        if ruta.startswith("/audio/"):
            # AUDIO DIRECTO (18/12): Vera BAJA el audio a disco y lo sirve como
            # archivo (con Range). Levyra lo reproduce sin su extractor, que es
            # lo que se rompio en el celu. Proxy de la URL de googlevideo NO
            # sirve: la URL esta atada a la IP y da 403.
            try:
                import sys as _sga
                _sga.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rla
                _vid = ruta.split("/audio/", 1)[1].split("?")[0][:24]
                if not _rla._vid_ok(_vid):
                    self._enviar(400, "id invalido\n", "text/plain; charset=utf-8")
                    return
                _dir = "/workspace/subwave/audio"
                os.makedirs(_dir, exist_ok=True)
                _f = os.path.join(_dir, _vid + ".m4a")
                if not os.path.exists(_f) or os.path.getsize(_f) < 20000:
                    _rla._bajar_audio(_vid, _f)
                if not os.path.exists(_f) or os.path.getsize(_f) < 20000:
                    self._enviar(404, "no pude bajar el audio\n",
                                 "text/plain; charset=utf-8")
                    return
                _tot = os.path.getsize(_f)
                _ini, _fin = 0, _tot - 1
                _rng = self.headers.get("Range") or ""
                _parcial = False
                if _rng.startswith("bytes="):
                    _p = _rng[6:].split("-")
                    try:
                        if _p[0]:
                            _ini = int(_p[0])
                        if len(_p) > 1 and _p[1]:
                            _fin = int(_p[1])
                    except ValueError:
                        pass
                    _fin = min(_fin, _tot - 1)
                    _parcial = True
                self.send_response(206 if _parcial else 200)
                self.send_header("Content-Type", "audio/mp4")
                self.send_header("Content-Length", str(_fin - _ini + 1))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Access-Control-Allow-Origin", "*")
                if _parcial:
                    self.send_header("Content-Range",
                                     "bytes %d-%d/%d" % (_ini, _fin, _tot))
                self.end_headers()
                with open(_f, "rb") as _fh:
                    _fh.seek(_ini)
                    _falta = _fin - _ini + 1
                    while _falta > 0:
                        _ch = _fh.read(min(65536, _falta))
                        if not _ch:
                            break
                        self.wfile.write(_ch)
                        _falta -= len(_ch)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            except Exception as _ea:  # noqa: BLE001
                try:
                    self._enviar(500, "audio: %s\n" % str(_ea)[:120],
                                 "text/plain; charset=utf-8")
                except Exception:  # noqa: BLE001
                    pass
            return
        if ruta in ("/coleccion.m3u", "/coleccion"):
            try:
                import sys as _sgc
                _sgc.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlc
                _dc = _rlc.coleccion_m3u(10)
                if not _dc.get("ok"):
                    self._enviar(503, (_dc.get("error") or "armando") + "\n",
                                 "text/plain; charset=utf-8")
                    return
                self._enviar(200, _dc["link"], "audio/x-mpegurl; charset=utf-8")
            except Exception as _ec:  # noqa: BLE001
                self._enviar(500, str(_ec)[:200], "text/plain; charset=utf-8")
            return
        if ruta.startswith("/playlist_yt"):
            # COLECCION DE YOUTUBE (19/12): le pasas el link de una lista de
            # YouTube y devuelve el M3U con los temas (id + duracion reales).
            try:
                import sys as _sgy
                _sgy.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rly
                import urllib.parse as _up
                _q = _up.parse_qs((self.path or "").split("?", 1)[-1])
                _url = (_q.get("url") or [""])[0]
                if not _url:
                    self._enviar(400, "falta ?url=<link de la lista>\n",
                                 "text/plain; charset=utf-8")
                    return
                _m = _rly.m3u_de_playlist_yt(_url)
                if not _m.get("ok"):
                    self._enviar(502, (_m.get("error") or "no pude leer la lista") + "\n",
                                 "text/plain; charset=utf-8")
                    return
                self._enviar(200, _m["link"], "audio/x-mpegurl; charset=utf-8")
            except Exception as _ey:  # noqa: BLE001
                self._enviar(500, str(_ey)[:200], "text/plain; charset=utf-8")
            return
        if ruta in ("/playlist_json", "/playlist.json"):
            # LISTA EN JSON (18/12): para el importador de Levyra. Sin video id,
            # asi Levyra busca cada tema en su catalogo (esas si suenan).
            try:
                import sys as _sgj
                _sgj.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlj
                _dj = _rlj.json_de_la_cola(
                    10, con_dur=("sin_dur" not in (self.path or "")))
                if ruta == "/playlist.json":
                    if not _dj.get("ok"):
                        self._enviar(503, (_dj.get("error") or "armando") + "\n",
                                     "text/plain; charset=utf-8")
                        return
                    self._enviar(200, _dj["link"], "application/json; charset=utf-8")
                else:
                    self._enviar(200, json.dumps(_dj, ensure_ascii=False))
            except Exception as _ej:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ej)[:200]}))
            return
        if ruta in ("/playlist.m3u", "/vera.m3u"):
            # M3U con URLs de YouTube (video id): Levyra saca el directCatalogId
            # y los temas SON REPRODUCIBLES. Solo "Artista - Tema" los importa
            # VACIOS (Leandro: *"importa sin sonar"*).
            try:
                import sys as _sgm3
                _sgm3.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlm3
                _d3 = _rlm3.estado()
                _env3 = [x for x in (_d3.get("enviada") or [])
                         if isinstance(x, dict) and x.get("id")]
                if not _env3:
                    _env3 = [x for x in (_d3.get("cola") or [])
                             if isinstance(x, dict) and x.get("id")][:10]
                _l3 = ["#EXTM3U",
                       "#PLAYLIST:Vera " + (_d3.get("vibe") or "")[:40]]
                for _x3 in _env3:
                    _sg3 = 0
                    try:
                        _sg3 = int(_x3.get("dur_real")
                                   or _x3.get("dur") or 0)
                    except (TypeError, ValueError):
                        _sg3 = 0
                    # Duracion REAL en el EXTINF: con -1 Levyra importa
                    # la lista con 0:00 en todos los temas.
                    _l3.append("#EXTINF:%d," % _sg3
                               + str(_x3.get("q") or ""))
                    _l3.append("https://www.youtube.com/watch?v="
                               + str(_x3.get("id")))
                if len(_l3) <= 2:
                    self._enviar(503, "armando la lista\n",
                                 "text/plain; charset=utf-8")
                    return
                self._enviar(200, "\n".join(_l3) + "\n",
                             "audio/x-mpegurl; charset=utf-8")
            except Exception as _e3:  # noqa: BLE001
                self._enviar(500, str(_e3)[:200], "text/plain; charset=utf-8")
            return

        if ruta == "/intent_levyra":
            try:
                _its = list(_INTENTS)
                del _INTENTS[:]
                self._enviar(200, json.dumps({"items": _its},
                                             ensure_ascii=False))
            except Exception as _ei:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ei)[:150]}))
            return
        if ruta == "/intents_levyra.py":
            # El script que corre en Termux (se lo baja con curl).
            try:
                with open(os.path.join(BASE_PROYECTO, "intents_levyra.py"),
                          "rb") as _f:
                    _src = _f.read()
                self._enviar(200, _src.decode("utf-8", "replace"),
                             "text/plain; charset=utf-8")
            except OSError as _eo:
                self._enviar(404, str(_eo)[:120], "text/plain; charset=utf-8")
            return
        if ruta == "/cola_lote_json":
            # Igual que /cola_lote pero con la DURACION TOTAL: la app la usa
            # para mandar la lista siguiente cuando se cumple el tiempo, sin
            # depender de que Levyra se calle (a veces sigue con la misma lista).
            try:
                import sys as _sgj
                _sgj.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlj
                _tj = _rlj.lote_json(20)
                self._enviar(200, json.dumps(_tj, ensure_ascii=False))
            except Exception as _ej:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ej)[:200]}))
            return
        if ruta == "/cola_lote":
            # UNA TANDA NUEVA de temas (texto) para volver a mandarle a Levyra
            # cuando se termina la anterior.
            try:
                import sys as _sgl2
                _sgl2.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rll
                _tanda = _rll.lote(10)
                self._enviar(200, "\n".join(_tanda),
                             "text/plain; charset=utf-8")
            except Exception as _el2:  # noqa: BLE001
                self._enviar(500, str(_el2)[:200], "text/plain; charset=utf-8")
            return
        if ruta == "/cola_texto":
            # La cola como TEXTO (una linea por tema): se le manda a Levyra por
            # ACTION_SEND, que es la unica via que expone para importar listas.
            try:
                import sys as _sgt
                _sgt.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlt
                _d = _rlt.estado()
                _txt = "\n".join(x["q"] for x in (_d.get("cola") or []))
                self._enviar(200, _txt, "text/plain; charset=utf-8")
            except Exception as _et:  # noqa: BLE001
                self._enviar(500, str(_et)[:200], "text/plain; charset=utf-8")
            return
        if ruta in ("/ahora", "/ahora.html"):
            self._enviar(200, _html_ahora(), "text/html; charset=utf-8")
            return
        if ruta == "/cola_levyra":
            # La cola que armo la IA para Levyra. La PWA la manda al puente
            # `VeraOido.cola(...)` y el celu la va pasando.
            try:
                import sys as _sgc
                _sgc.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlv
                self._enviar(200, json.dumps(_rlv.estado(), ensure_ascii=False))
            except Exception as _ecl:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ecl)[:200]}))
            return
        if ruta in ("/playlists", "/playlists.json"):
            try:
                import sys as _sgpl2
                _sgpl2.path.insert(0, BASE_PROYECTO)
                import radio_playlist as _rpl2
                self._enviar(200, json.dumps(_rpl2.listar_playlists(),
                                             ensure_ascii=False))
            except Exception as _epl2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_epl2)[:200]}))
            return
        if ruta == "/playlist_estado":
            # Progreso de la playlist que se esta generando sola (vibecoding).
            try:
                import sys as _sgpl
                _sgpl.path.insert(0, BASE_PROYECTO)
                import radio_playlist as _rplg
                self._enviar(200, json.dumps(_rplg.estado(), ensure_ascii=False))
            except Exception as _epl:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_epl)[:200]}))
            return
        if ruta == "/pasos":
            # Lo que el AGENTE va haciendo (comandos + salidas), para que el
            # chat lo muestre en vivo mientras trabaja.
            try:
                from urllib.parse import urlparse as _upp, parse_qs as _pqp
                _qp = _pqp(_upp(self.path).query)
                _desde = float((_qp.get("desde") or ["0"])[0] or 0)
                if (_qp.get("limpiar") or [""])[0] == "1":
                    with _PASOS_LOCK:
                        _PASOS_AGENTE.clear()
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                with _PASOS_LOCK:
                    _ls = [p for p in _PASOS_AGENTE if p["t"] > _desde]
                self._enviar(200, json.dumps({"pasos": _ls}, ensure_ascii=False))
            except Exception as _exp:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exp)[:200]}))
            return
        if ruta == "/ubicacion":
            # La PWA reporta su posicion; "llevame a X" la usa como origen.
            try:
                from urllib.parse import urlparse as _upu, parse_qs as _pqu
                _qu = _pqu(_upu(self.path).query)
                if (_qu.get("get") or [""])[0] == "1":
                    _u = dict(_ubicacion_reciente() or {})
                    _pd = float(_UBICACION.get("pedir") or 0)
                    _u["pedir"] = bool(_pd) and (time.time() - _pd) < 60
                    _u["tiene"] = bool(_ubicacion_reciente())
                    self._enviar(200, json.dumps(_u))
                    return
                _la = float((_qu.get("lat") or ["0"])[0])
                _lo = float((_qu.get("lon") or ["0"])[0])
                _UBICACION.update({"lat": _la, "lon": _lo, "ts": time.time(),
                                   "nombre": (_qu.get("nombre") or [""])[0],
                                   "pedir": 0})
                self._enviar(200, json.dumps({"ok": True}))
            except Exception as _eu3:  # noqa: BLE001
                self._enviar(400, json.dumps({"error": str(_eu3)[:120]}))
            return
        if ruta == "/mapa_pedido":
            # La PWA consulta esto: si hay un mapa pedido por voz, lo abre.
            try:
                from urllib.parse import urlparse as _upm, parse_qs as _pqm
                _qm = _pqm(_upm(self.path).query)
                if (_qm.get("hecho") or [""])[0] == "1":
                    _MAP_PEND.update({"url": "", "q": "", "ts": 0.0})
                self._enviar(200, json.dumps({
                    "url": _MAP_PEND.get("url", ""),
                    # VETO (01/01): si el pedido es una ORDEN ("poneme el
                    # mapa"), no se manda como texto: la PWA lo mostraba en el
                    # aviso de la esquina ("Mapa listo: poneme...").
                    "q": ("" if _es_comando_no_lugar(_MAP_PEND.get("q", ""))
                          else _MAP_PEND.get("q", "")),
                    # `ts` permite a la PWA distinguir un pedido NUEVO del mismo
                    # lugar (si no, el segundo se descartaba como repetido).
                    "ts": _MAP_PEND.get("ts", 0.0),
                }, ensure_ascii=False))
            except Exception as _exm:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exm)[:200]}))
            return
        if ruta == "/diario":
            # MEMORIA COMPARTIDA por GET: es el comando que se le da al agente
            # ("curl -s '<V>/diario?n=12'"). Antes solo existia por POST, asi que
            # el agente recibia 404 y contestaba sin memoria de lo hablado.
            _n = 25
            try:
                from urllib.parse import urlparse as _ud4, parse_qs as _qd4
                _n = int((_qd4(_ud4(self.path).query).get("n") or ["25"])[0])
            except Exception:  # noqa: BLE001
                pass
            _t = []
            try:
                import sys as _sd4
                _sd4.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import cerebro as _ce4
                _t = _ce4.leer_diario(_n)
            except Exception as exc:  # noqa: BLE001
                print(f"  [diario] {exc!r}")
            self._enviar(200, json.dumps({"turnos": _t}, ensure_ascii=False))
            return
        if ruta == "/espontanea":
            # Estado de la llamada espontanea + disparo manual (para probar).
            try:
                import sys as _se2
                _se2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import llamada_espontanea as _le2
                from urllib.parse import urlparse as _upe, parse_qs as _pqe
                _qe = _pqe(_upe(self.path).query)
                if (_qe.get("probar") or [""])[0] == "1":
                    _r = _le2.intentar_llamada(seco=True)
                elif (_qe.get("lugar") or [""])[0]:
                    _le2.guardar_lugar(_qe["lugar"][0])
                    _r = {"ok": True, "lugar": _qe["lugar"][0],
                          "estado": _le2.estado()}
                else:
                    _r = _le2.estado()
                self._enviar(200, json.dumps(_r, ensure_ascii=False))
            except Exception as _ee2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ee2)[:200]}))
            return
        if ruta in ("/musica_manifest.json", "/musica_icono.svg"):
            # PWA de la app de musica (29/11): para "Agregar a pantalla de
            # inicio" en Android. El manifest es lo que la vuelve instalable.
            _nom = ruta.lstrip("/")
            _tipo = ("application/manifest+json" if _nom.endswith(".json")
                     else "image/svg+xml")
            try:
                with open(os.path.join(AQUI, _nom), "rb") as _fpw:
                    self._enviar(200, _fpw.read(), _tipo)
            except OSError as _epw:
                self._enviar(404, json.dumps({"error": str(_epw)}))
            return
        if ruta in ("/iptv.m3u", "/iptv"):
            # M3U FORMATO IPTV (19/12): igual que las listas de iptv-org.
            try:
                import sys as _sgi
                _sgi.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rli
                _di = _rli.iptv_m3u(10)
                if not _di.get("ok"):
                    self._enviar(503, (_di.get("error") or "armando") + "\n",
                                 "text/plain; charset=utf-8")
                    return
                self._enviar(200, _di["link"], "audio/x-mpegurl; charset=utf-8")
            except Exception as _ei:  # noqa: BLE001
                self._enviar(500, str(_ei)[:200], "text/plain; charset=utf-8")
            return
        if ruta in ("/link.txt", "/link_levyra"):
            # EL LINK DE LEVYRA COMO TEXTO (19/12): para copiarlo/pegarlo.
            try:
                import sys as _sgl2
                _sgl2.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rll2
                _lk2 = _rll2.link_de_la_cola(20)
                if not _lk2.get("ok"):
                    self._enviar(503, (_lk2.get("error") or "armando") + "\n",
                                 "text/plain; charset=utf-8")
                    return
                self._enviar(200, _lk2["link"] + "\n", "text/plain; charset=utf-8")
            except Exception as _el3:  # noqa: BLE001
                self._enviar(500, str(_el3)[:200], "text/plain; charset=utf-8")
            return
        if ruta.startswith("/guardar_pendiente"):
            # La pagina pregunta si quedo una lista sin guardar en Levyra.
            try:
                import sys as _sgp
                _sgp.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlp
                self._enviar(200, json.dumps(_rlp.guardar_pendiente(),
                                             ensure_ascii=False))
                print("  [cola] guardar_pendiente consultado -> %s"
                      % json.dumps(_rlp.guardar_pendiente(), ensure_ascii=False),
                      flush=True)
            except Exception as _ep:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ep)[:120]}))
            return
        if ruta.startswith("/arranque"):
            # PLAYLIST NUEVA ARMADA (25/12): la APK pregunta si hay que
            # arrancar a sonar ya (autoplay en cuanto se arma la lista).
            try:
                import sys as _sgar
                _sgar.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlar
                _ra = _rlar.arranque()
                if _ra.get("hay"):
                    print("  [arranque] ts=%.1f vibe=%r"
                          % (float(_ra.get("ts") or 0), _ra.get("vibe")),
                          flush=True)
                self._enviar(200, json.dumps(_rlar.arranque(),
                                             ensure_ascii=False))
            except Exception as _ear:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ear)[:160]}))
            return
        if ruta.startswith("/tanda"):
            # TANDA CON CRITERIO IA (25/12): la APK la pide al EMPEZAR el tema
            # de cierre. Devuelve varios temas de una (radio_levyra.tanda) para
            # que ya esten en la playlist cuando el tema termine.
            try:
                import sys as _sgt2
                _sgt2.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rltd
                from urllib.parse import urlparse as _uptd, parse_qs as _pqtd
                _qtd = _pqtd(_uptd(self.path).query)
                if (_qtd.get("v") or [""])[0] != "2":
                    self._enviar(200, json.dumps({"ok": False, "hay": False,
                                                  "vieja": True}))
                    return
                _ntd = (_qtd.get("n") or ["8"])[0]
                _rtd = _rltd.tanda(_ntd)
                print("  [tanda] %s" % json.dumps(_rtd)[:200], flush=True)
                self._enviar(200, json.dumps(_rtd, ensure_ascii=False))
            except Exception as _etd:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_etd)[:160]}))
            return
        if ruta.startswith("/pendiente"):
            # ENCOLADO UNICO (23/12): el server entrega UN tema y no entrega
            # otro hasta que se cumple su duracion (radio_levyra.pendiente).
            # Con ?suena=0 el cliente avisa que NO hay nada sonando y se le da
            # el siguiente en el acto (salteo a mano).
            try:
                import sys as _sgp2
                _sgp2.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlp2
                from urllib.parse import urlparse as _upp2, parse_qs as _pqp2
                _qp2 = _pqp2(_upp2(self.path).query)
                # SOLO LA APK NUEVA (v=2): la vieja pregunta cada 1,5 s y se
                # lleva los temas para TOCARLOS (no los encola), cortando la
                # lista. Si no trae v=2 se le contesta "sonando" y no se le da
                # nada (sigue viva pero no rompe la radio).
                # 30/12: LEVYRA (parche 6, extra `levyra.server`) pregunta SIN
                # `v=2` y se la trataba como APK vieja -> nunca recibia el tema.
                _uac = (self.headers.get("User-Agent") or "").lower()
                _es_levyra = ("levyra" in _uac
                              or (_qp2.get("levyra") or [""])[0] == "1")
                if (_qp2.get("v") or [""])[0] != "2" and not _es_levyra:
                    self._enviar(200, json.dumps({"ok": False, "hay": False,
                                                  "sonando": True, "vieja": True}))
                    return
                # 30/12: UNA SOLA FUENTE. Antes se servia  y
                # esos mismos temas seguian en , asi que Levyra los
                # recibia duplicados/desordenados y SALTABA temas. Ahora todo
                # sale de la cola, en orden, con el buffer como unico tope.
                _suena2 = (_qp2.get("suena") or [""])[0].strip().lower()
                if _suena2 in ("0", "no", "false"):
                    # El cliente dice que NO suena nada (adelanto a mano, barra
                    # al final, fin del tema): se entrega el siguiente ya.
                    _rlp2.reportar_sonando(False)
                    _rp2 = _rlp2.saltear()
                else:
                    if _suena2 in ("1", "si", "true"):
                        _rlp2.reportar_sonando(True)
                    _rp2 = _rlp2.pendiente()
                self._enviar(200, json.dumps(_rp2, ensure_ascii=False))
            except Exception as _ep2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ep2)[:160]}))
            return
        if ruta.startswith("/sono"):
            # DESACTIVADO (23/12): la app tenia DOS caminos y este era el que se
            # encimaba: al arrancar el tema N pedia la tanda y la reproducia en
            # el acto. El unico camino valido es /pendiente (agrega sin sonar) y
            # el play al terminar el tema. Esto se deja contestando "no hay"
            # para no tocar la APK.
            self._enviar(200, json.dumps({"ok": False, "hay": False}))
            return
        if ruta.startswith("/alternativa"):
            # BUSQUEDA ALTERNATIVA (19/12): si un video no resuelve (400/ERROR),
            # se busca otro id para el mismo tema y se devuelve.
            try:
                import sys as _sga2
                _sga2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import urllib.parse as _upa
                _qa = _upa.parse_qs((self.path or "").split("?", 1)[-1])
                _q = (_qa.get("q") or [""])[0].strip()
                if not _q:
                    self._enviar(400, json.dumps({"error": "falta ?q="}))
                    return
                import subprocess as _sp
                import sys as _sysa
                r = _sp.run([_sysa.executable, "-m", "yt_dlp", "--no-warnings",
                             "--skip-download", "--flat-playlist",
                             "--print", "%(id)s", "ytsearch3:" + _q],
                            capture_output=True, text=True, timeout=60)
                ids = [l.strip() for l in (r.stdout or "").splitlines() if l.strip()]
                self._enviar(200, json.dumps({"id": ids[0] if ids else "",
                                              "otros": ids[1:3]}))
            except Exception as _ea2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ea2)[:160]}))
            return
        if ruta.startswith("/egm"):
            # PANEL DE GOLDFISH (19/12): corre el EGM (swarm de paneles) sobre
            # el pedido y devuelve el debate. Lo usa /panel para que el propio
            # bot diagnostique lo que falla (ej: la lista que no se guarda).
            try:
                import sys as _sge
                _sge.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import urllib.parse as _upe
                _qe = _upe.parse_qs((self.path or "").split("?", 1)[-1])
                _ped = (_qe.get("pedido") or [""])[0].strip()
                if not _ped:
                    self._enviar(400, json.dumps({"error": "falta ?pedido="}))
                    return
                import swarm as _sw2
                _r2 = _sw2.swarm(_ped[:1200], n_paneles=3)
                _txt2 = _sw2.render(_r2)
                self._enviar(200, json.dumps({"texto": _txt2}, ensure_ascii=False))
            except Exception as _ee:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ee)[:200]}))
            return
        if ruta in ("/log_cel", "/log_cel.txt"):
            try:
                with open("/tmp/cliente.log", "r", encoding="utf-8",
                          errors="replace") as _flg2:
                    _l2 = _flg2.readlines()[-80:]
                self._enviar(200, "".join(_l2), "text/plain; charset=utf-8")
            except Exception as _el2:  # noqa: BLE001
                self._enviar(200, "(sin log: %s)" % _el2, "text/plain; charset=utf-8")
            return
        if ruta in ("/panel", "/panel.html", "/paneles"):
            # PANEL DE LA LISTA (19/12): arbol de la cola + test del link de
            # Levyra (decodifica el codec y muestra los temas).
            try:
                with open(os.path.join(AQUI, "panel.html"), "rb") as _fpn:
                    self._enviar(200, _fpn.read(), "text/html; charset=utf-8")
            except Exception as _epn:  # noqa: BLE001
                self._enviar(404, "no encontre panel.html: %s" % _epn)
            return
        if ruta in ("/lista", "/lista.html", "/playlist"):
            # LISTA DE VERA (17/12): playlist que suena en el WebView con el
            # reproductor de YouTube. No depende del extractor de Levyra, que es
            # lo que venia fallando en el celu de Leandro.
            try:
                with open(os.path.join(AQUI, "lista.html"), "rb") as _fli:
                    self._enviar(200, _fli.read(), "text/html; charset=utf-8")
            except Exception as _eli:  # noqa: BLE001
                self._enviar(404, "no encontre lista.html: %s" % _eli)
            return
        if ruta in ("/musica.html", "/musica_app", "/reproductor"):
            # APP DE MUSICA (29/11): muestra QUE SUENA (portada + titulo) y la
            # cola. Pedido de Leandro: *"una app que me muestre foto de lo que
            # escucho en mpv termux y playlist"*.
            try:
                with open(os.path.join(AQUI, "musica.html"), "rb") as _fmu:
                    self._enviar(200, _fmu.read(),
                                 "text/html; charset=utf-8")
            except OSError as _efu:
                self._enviar(404, json.dumps({"error": str(_efu)}))
            return
        if ruta in ("/mapa.html", "/mapa"):
            # WEBAPP DEL MAPA: pagina con Leaflet (OpenStreetMap) que dibuja el
            # recorrido REAL. Pedido de Leandro: "que haya webapp que me muestre
            # el mapa si se lo pido".
            if ruta == "/mapa.html":
                try:
                    with open(os.path.join(BASE_PROYECTO, "agenda",
                                           "mapa.html"), "rb") as _fm:
                        _html = _fm.read()
                    # SIN CACHE (30/11): sin esto el CELU seguia usando la
                    # version vieja del mapa y Leandro veia los arreglos como
                    # si no existieran (*"por que decis que arreglas y esta
                    # igual"*). Se manda ETag por hash para no re-descargar
                    # de mas, pero siempre se revalida.
                    import hashlib as _hl
                    _etag = '"' + _hl.md5(_html).hexdigest()[:16] + '"'
                    if (self.headers.get("If-None-Match") or "") == _etag:
                        self.send_response(304)
                        self.send_header("ETag", _etag)
                        self.send_header("Cache-Control", "no-cache")
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type",
                                     "text/html; charset=utf-8")
                    self.send_header("Cache-Control",
                                     "no-cache, no-store, must-revalidate")
                    self.send_header("Pragma", "no-cache")
                    self.send_header("Expires", "0")
                    self.send_header("ETag", _etag)
                    self.send_header("Content-Length", str(len(_html)))
                    self.end_headers()
                    self.wfile.write(_html)
                except OSError as _efm:
                    self._enviar(404, json.dumps({"error": str(_efm)}))
                return
        if ruta in ("/saber", "/mapa", "/quehacer", "/buscar", "/geo",
                    "/direccion", "/inversa", "/direcciones", "/ruta_dir",
                    "/navegar", "/sugerir", "/ficha", "/transporte",
                    "/transporte.json"):
            # HERRAMIENTAS consultables por GET (el agente las llama con curl
            # simple, sin body). /saber?tema=X, /mapa?texto=X, etc.
            try:
                import sys as _shg
                _shg.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                from urllib.parse import urlparse as _upg, parse_qs as _pqg
                _q = _pqg(_upg(self.path).query)
                _txt = (_q.get("tema") or _q.get("texto") or _q.get("q")
                        or [""])[0]
                _r = {}
                if ruta == "/saber":
                    import universidad as _ung
                    _r = {"apuntes": _ung.apuntes_para(_txt or "general")[:8]}
                elif ruta == "/mapa":
                    # UN SOLO CAMINO (08/12): la misma funcion que usa el POST.
                    # Antes esto era una copia larga y el POST usaba `pistas()`;
                    # cualquier arreglo en uno dejaba al otro roto.
                    _r = {"datos": _datos_mapa(_txt, {
                        "olat": (_q.get("olat") or [""])[0],
                        "olon": (_q.get("olon") or [""])[0],
                        "dlat": (_q.get("dlat") or [""])[0],
                        "dlon": (_q.get("dlon") or [""])[0],
                        "plat": (_q.get("plat") or [""])[0],
                        "plon": (_q.get("plon") or [""])[0]})}
                elif ruta == "/quehacer":
                    import mapas as _mpg2
                    _r = {"datos": _mpg2.que_hacer(_txt) or ""}
                elif ruta == "/buscar":
                    import cerebro as _cbg
                    _r = {"resultados": _cbg.buscar_web(_txt) or ""}
                elif ruta in ("/transporte.json", "/transporte"):
                    # LINEA DE TRANSPORTE PUBLICO (27/12): puntos para TRAZARLA en el mapa.
                    try:
                        from urllib.parse import urlparse as _upt, parse_qs as _pqt
                        _qt = _pqt(_upt(self.path).query)
                        # MODO PARADAS: agenda/mapa.html pide /transporte?lat=&lon= y espera
                        # {paradas:[{nombre,tipo,lat,lon}]}. PRIMERO el GTFS local (2797 paradas,
                        # instantaneo y sin depender de Overpass); si no hay, Overpass.
                        _qlat = (_qt.get("lat") or [""])[0]
                        _qlon = (_qt.get("lon") or [""])[0]
                        if _qlat and _qlon:
                            _fuente = "gtfs"
                            _par = []
                            _lineas_cerca = []
                            _recs = []
                            _feed = None
                            _st_ok = False
                            try:
                                import gtfs as _gtp
                                _feed = _gtp.cargar()
                                if _feed and getattr(_feed, "stops", None):
                                    _v = []
                                    _sr = getattr(_feed, "stop_routes", None) or {}
                                    _st_ok = bool(getattr(_feed, "_st_listo", False))
                                    if not _st_ok:
                                        try:
                                            import threading as _thgt
                                            _thgt.Thread(target=_feed._st, daemon=True).start()
                                        except Exception:  # noqa: BLE001
                                            pass
                                    for _sid, _pv in _feed.stops.items():
                                        _d = _gtp._dist_km(float(_qlat), float(_qlon), _pv[0], _pv[1])
                                        if _d <= 1.5:
                                            _lns = ""
                                            if _st_ok and _sr.get(_sid):
                                                _rts = sorted({_gtp.nombre_corto(_x)
                                                               for _x in _sr.get(_sid, ())})
                                                _lns = " \u00b7 ".join(_rts[:8])
                                            _v.append((_d, {"nombre": _pv[2] or "parada", "tipo": "tren",
                                                            "lat": _pv[0], "lon": _pv[1], "lineas": _lns}))
                                    _v.sort(key=lambda x: x[0])
                                    _par = [x[1] for x in _v[:14]]
                            except Exception as _egp:  # noqa: BLE001
                                print("  [transporte] gtfs paradas: %r" % (_egp,), flush=True)
                            if not _par:
                                _fuente = "overpass"
                                try:
                                    import sys as _smp
                                    _smp.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                                    import mapas as _mpt
                                    _ps = _mpt._paradas_overpass(float(_qlat), float(_qlon), 900, 14)
                                except Exception as _eps:  # noqa: BLE001
                                    print("  [transporte] overpass fallo: %r" % (_eps,), flush=True)
                                    _ps = []
                                for _p in (_ps or []):
                                    if isinstance(_p, dict):
                                        _par.append({"nombre": _p.get("nombre") or _p.get("name") or "",
                                                     "tipo": _p.get("tipo") or "parada",
                                                     "lat": _p.get("lat"), "lon": _p.get("lon"),
                                                     "lineas": _p.get("lineas") or ""})
                                    else:
                                        _t = list(_p) + ["", "", None, None, ""]
                                        _par.append({"nombre": str(_t[0]), "tipo": str(_t[1] or "parada"),
                                                     "lat": _t[2], "lon": _t[3],
                                                     "lineas": str(_t[4] or "")})
                            _vistos = []
                            for _pp in _par:
                                for _l in (_pp.get("lineas") or "").split(" \u00b7 "):
                                    _l = _l.strip()
                                    if _l and _l not in _vistos:
                                        _vistos.append(_l)
                            _lineas_cerca = [{"linea": _l, "tipo": "tren"}
                                             for _l in _vistos[:12]]
                            # TRAZAR EL RECORRIDO si hay DESTINO (30/12): con el feed UK local
                            # (gtfs.trazar), instantaneo en el caso normal. Devuelve el trazado
                            # para que el mapa dibuje la linea y los pines 'toma aca / bajate aca'.
                            try:
                                _dtxt = (_qt.get("texto") or _qt.get("q") or [""])[0].strip()
                                try:
                                    _dlat = float((_qt.get("dlat") or [""])[0])
                                    _dlon = float((_qt.get("dlon") or [""])[0])
                                except (TypeError, ValueError):
                                    _dlat = _dlon = None
                                if (_dtxt or _dlat is not None) and _feed is not None and _st_ok:
                                    if _dlat is None and _dtxt:
                                        try:
                                            import mapas as _mtp
                                            _dgeo = _mtp.direccion(_dtxt)
                                            if _dgeo and _dgeo.get("lat"):
                                                _dlat = float(_dgeo["lat"])
                                                _dlon = float(_dgeo["lon"])
                                        except Exception:  # noqa: BLE001
                                            pass
                                    if _dlat is not None and _dlon is not None:
                                        _pts, _nom = _feed.trazar(float(_qlat), float(_qlon),
                                            float(_dlat), float(_dlon), tope_s=6.0)
                                        if _pts and len(_pts) >= 2:
                                            _km = 0.0
                                            for _i in range(len(_pts) - 1):
                                                _km += _gtp._dist_km(_pts[_i][0], _pts[_i][1],
                                                    _pts[_i + 1][0], _pts[_i + 1][1])
                                            def _nodo(_la, _lo):
                                                _c = _feed._parada_cerca(float(_la), float(_lo), 5.0)
                                                if not _c:
                                                    return {}
                                                _sv = _feed.stops.get(_c[0])
                                                return {"lat": (_sv[0] if _sv else float(_la)),
                                                    "lon": (_sv[1] if _sv else float(_lo)),
                                                    "nombre": _c[1], "dist_m": _c[2] * 1000.0}
                                            _recs = [{"linea": _gtp.nombre_corto(_nom),
                                                "tipo": "tren", "km": round(_km, 1),
                                                "puntos": [[_p[0], _p[1]] for _p in _pts],
                                                "sube": _nodo(_qlat, _qlon),
                                                "baja": _nodo(_dlat, _dlon)}]
                                            print("  [transporte] trazado: %s (%d puntos)"
                                                % (_recs[0]["linea"], len(_pts)), flush=True)
                            except Exception as _etr:  # noqa: BLE001
                                print("  [transporte] trazar: %r" % (_etr,), flush=True)
                            print("  [transporte] paradas cerca: %d (%s) lineas: %d"
                                  % (len(_par), _fuente, len(_lineas_cerca)), flush=True)
                            self._enviar(200, json.dumps({"paradas": _par, "fuente": _fuente,
                                                          "lineas_cerca": _lineas_cerca,
                                                          "recorridos": _recs,
                                                          "recorrido": (_recs[0] if _recs else None),
                                                          "alternativas": []}, ensure_ascii=False))
                            return
                        _o = (_qt.get("o") or _qt.get("origen") or [""])[0]
                        _d = (_qt.get("d") or _qt.get("destino") or [""])[0]
                        import sys as _sgt
                        _sgt.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                        import mapas as _mpt
                        _pts, _nom = _mpt.puntos_transporte(_o, _d)
                        self._enviar(200, json.dumps({"ok": bool(_pts), "linea": _nom,
                                                      "puntos": _pts}, ensure_ascii=False))
                    except Exception as _etr:  # noqa: BLE001
                        self._enviar(500, json.dumps({"error": str(_etr)[:200]}))
                    return
                elif ruta == "/direccion":
                    # DIRECCION EXACTA -> lat/lon (calle + numero)
                    import mapas as _mpd
                    _r = _mpd.direccion(_txt) or {"error": "no encontrada"}
                elif ruta == "/inversa":
                    # COORDENADAS -> direccion legible
                    import mapas as _mpi
                    _la = (_q.get("lat") or [""])[0]
                    _lo = (_q.get("lon") or [""])[0]
                    _r = {"direccion": _mpi.que_hay_en(_la, _lo)}
                elif ruta == "/direcciones":
                    # VARIAS coincidencias (para desambiguar)
                    import mapas as _mpv
                    _r = {"coincidencias": _mpv.buscar_direcciones(_txt)}
                elif ruta == "/transporte":
                    # TRANSPORTE para el MAPA: tiempos (pie/bici/auto/publico),
                    # transito y LINEAS cercanas. Antes NO existia este endpoint
                    # -> el mapa no tenia como pedirlas (Leandro: *"el mapa
                    # continua sin darme transporte publico"*).
                    import json as _jt
                    import mapas as _mpt
                    def _c3(n):
                        try:
                            return float((_q.get(n) or [""])[0])
                        except (TypeError, ValueError):
                            return None
                    _la = _c3("lat"); _lo = _c3("lon")
                    _dlat = _c3("dlat"); _dlon = _c3("dlon")
                    _txt_t = (_q.get("texto") or _q.get("q") or [""])[0].strip()
                    # &ciudad= fuerza el GTFS de otra ciudad (selector del
                    # mapa). Leandro: *"quiero saber los bondis y subte de
                    # Madrid estando acá"*.
                    _ciudad_tp = (_q.get("ciudad") or [""])[0].strip() or None
                    if _la is None:
                        _u = _ubicacion_reciente()
                        if _u:
                            _la, _lo = _u["lat"], _u["lon"]
                    if _la is None:
                        _r = {"error": "no se desde donde"}
                    else:
                        _o3 = {"lat": _la, "lon": _lo, "nombre": "origen"}
                        _d3 = None
                        if _dlat is not None and _dlon is not None:
                            _d3 = {"lat": _dlat, "lon": _dlon,
                                   "nombre": _txt_t or "destino"}
                        elif _txt_t:
                            # IGUAL QUE /navegar: primero el RECUADRO alrededor
                            # del origen. Sin esto, "Palermo" desde CABA caia en
                            # Portugal y no salia ningun colectivo.
                            try:
                                _d3 = _mpt.geocodificar_cerca(_txt_t, _o3, 60)
                            except Exception:  # noqa: BLE001
                                _d3 = None
                            if not _d3:
                                try:
                                    _d3 = _mpt.geocodificar(
                                        _txt_t, _mpt.ciudad_del_texto(_txt_t))
                                except Exception:  # noqa: BLE001
                                    _d3 = None
                        # ORDEN CORRECTO (29/11): primero las LINEAS DIRECTAS
                        # (lo que el usuario pidio) y despues las alternativas,
                        # que las usan. Antes estaba al reves y el endpoint
                        # tiraba "cannot access local variable '_dirs'".
                        # PRESUPUESTO DEL ENDPOINT (29/11): medido 41 s con
                        # Overpass saturado -> el mapa se quedaba "buscando".
                        # 12 s de tope: contesta con lo que tenga y el mapa
                        # reintenta solo (los recorridos van en otro hilo).
                        # 8 s es el techo: el mapa tiene que contestar YA.
                        # Si Overpass esta lento, se muestran los tiempos y el
                        # mapa reintenta (el endpoint se llama solo).
                        _t_ini = __import__("time").time()
                        _TOT = 8.0

                        def _resta(_min=3.0):
                            """Segundos que quedan del presupuesto.

                            OJO (29/11): devolvia `max(_min, ...)`, o sea un
                            MINIMO de 3 s por llamada. Con 4 llamadas eran 12 s
                            garantizados AUNQUE ya se hubiera pasado del total
                            -> el tope de 8 s no se respetaba nunca.
                            Ahora devuelve lo que queda (0 si se agoto) y el
                            que llama decide: si es 0, NO se hace la consulta.
                            """
                            _q = _TOT - (__import__("time").time() - _t_ini)
                            return max(0.0, _q)

                        # GTFS LOCAL PRIMERO (29/11): el mapa usa el GTFS
                        # descargado. Es INSTANTANEO (0,01 s), oficial, y no
                        # depende de Overpass (que se cae y tarda 20 s).
                        # Overpass queda solo como respaldo si no hay GTFS.
                        _dirs = []
                        # La ciudad sale de las coordenadas, salvo que la
                        # hayan elegido a mano.
                        if not _ciudad_tp:
                            _c_o = _gba_c = None
                            try:
                                import gtfs_ba as _gcc
                                _c_o = _gcc.ciudad_de(_o3.get("lat"), _o3.get("lon"))
                            except Exception:  # noqa: BLE001
                                _c_o = None
                            _ciudad_tp = _c_o
                        try:
                            import gtfs_ba as _gba
                            if _gba.hay_datos(_ciudad_tp) and _d3:
                                _dirs = _gba.lineas_directas(
                                    _o3, _d3, ciudad=_ciudad_tp) or []
                        except Exception as _exg:  # noqa: BLE001
                            print("  [gtfs] %r" % (_exg,))
                            _dirs = []
                        if not _dirs and _d3:
                            _ck_dirs = ("directas:700:%.3f,%.3f->%.3f,%.3f"
                                        % (round(_o3["lat"], 3),
                                           round(_o3["lon"], 3),
                                           round(_d3["lat"], 3),
                                           round(_d3["lon"], 3)))
                            _cach = _mpt._cache_leer(_ck_dirs)
                            if isinstance(_cach, list) and _cach:
                                _dirs = _cach
                        # Las paradas solo si sobra tiempo Y no hay lineas
                        # directas (si hay directas, son relleno).
                        _cerca = []
                        if not _dirs and _resta(0) > 3:
                            _cerca = _mpt._con_limite(
                                lambda: _mpt.lineas_en_paradas(_o3),
                                _resta(3), []) or []
                        _alts = []
                        if _d3:
                            # Se le pasa TODO lo ya calculado (lineas, tiempos
                            # y transito): cada consulta repetida se sumaba al
                            # cuelgue.
                            # Tiempos y transito son de las consultas MAS
                            # rapidas (1 s): van primero si hay lugar.
                            _tt_a = _mpt._con_limite(
                                lambda: _mpt.tiempos_transporte(_o3, _d3),
                                min(5, _resta()), {})
                            _tr_a = _mpt._con_limite(
                                lambda: _mpt.transito(_o3, _d3),
                                min(4, _resta()), {})
                            _alts = _mpt.alternativas(
                                _o3, _d3, _txt_t, _directas=_dirs,
                                _tt=_tt_a, _tr=_tr_a) or []
                        _lin = {}
                        if _resta() > 2:
                            _lin = _mpt._con_limite(
                                lambda: _mpt.lineas_transporte(_o3),
                                _resta(), {}) or {}
                        _tr = _tr_a if _d3 else {}
                        # LOS RECORRIDOS (29/11). Antes se trazaba SOLO el de
                        # la primera linea que andaba (`break`) y el mapa
                        # mostraba una sola linea aunque habia varias: Leandro,
                        # *"me tira varias alternativas de bondis pero me
                        # muestra recorrido de una unicamente"*.
                        # Ahora se trazan TODAS las lineas directas. Cada una
                        # queda cacheada: la primera vez tarda, despues es
                        # instantaneo.
                        # RECORRIDOS EN SEGUNDO PLANO (29/11): trazar cada
                        # linea cuesta 10-70 s segun como este Overpass, y el
                        # mapa se quedaba "buscando" todo ese tiempo (Leandro:
                        # *"cuelga en el buscando transporte"*).
                        # Ahora el endpoint contesta YA con las lineas, y los
                        # recorridos se van calculando aparte: el mapa los pide
                        # de nuevo en unos segundos y aparecen.
                        _recs = []
                        if _dirs and _d3:
                            _krec = "recs:%.4f,%.4f->%.4f,%.4f" % (
                                _o3["lat"], _o3["lon"], _d3["lat"], _d3["lon"])
                            _guardados = _mpt._cache_leer(_krec) or {}
                            # QUE LINEAS FALTAN (29/11): antes era
                            # `if not _recs:` -> si YA habia UNA ruta cacheada,
                            # NUNCA se trazaban las demas y el mapa mostraba el
                            # recorrido de una sola linea (Leandro: *"me muestra
                            # el recorrido de una de las lineas en lugar de las
                            # distintas alternativas"*).
                            _faltan = []
                            for _dl in _dirs:
                                _rec = (_guardados or {}).get(_dl["linea"])
                                if _rec:
                                    _recs.append(_rec)
                                else:
                                    _faltan.append(_dl)
                            if _faltan:
                                # CON GTFS ES INSTANTANEO (29/11): los
                                # recorridos se arman EN EL MISMO PEDIDO (0,01 s
                                # por linea), sin hilo ni reintentos. El hilo
                                # solo se usa si hay que caer a Overpass.
                                _todo_gtfs = False
                                try:
                                    import gtfs_ba as _gbz
                                    # CON LA CIUDAD (30/11): sin esto, en
                                    # Madrid daba False (preguntaba por el
                                    # indice de Buenos Aires), no trazaba nada
                                    # en el pedido y todo caia al hilo ->
                                    # "se cuelga en trazando recorrido".
                                    _todo_gtfs = _gbz.hay_datos(_ciudad_tp)
                                except Exception:  # noqa: BLE001
                                    _todo_gtfs = False
                                if _todo_gtfs:
                                    for _dl in _faltan:
                                        try:
                                            _r = _gbz.recorrido(_dl["linea"],
                                                                _o3, _d3,
                                                                ciudad=_ciudad_tp,
                                                                nombre_destino=(
                                                                    _txt_t or ""))
                                        except Exception:  # noqa: BLE001
                                            _r = None
                                        if _r:
                                            _r["tipo"] = _dl["tipo"]
                                            _r["ramal"] = _dl.get("ramal") or ""
                                            _recs.append(_r)
                                            _guardados[_dl["linea"]] = _r
                                    if _guardados:
                                        _mpt._cache_guardar(_krec, _guardados)
                                # Se trazan SOLO las que faltan, en un hilo.
                                import threading as _thr
                                _dirs_faltan = ([] if _todo_gtfs
                                                else list(_faltan))

                                def _trazar():
                                    # UNA SOLA CONSULTA PARA TODAS (29/11):
                                    # antes era un `for` con una consulta
                                    # pesada por linea -> 6 lineas = 2 minutos
                                    # (Leandro: *"es muy lento cuando hay
                                    # varias lineas"*).
                                    _hechos = dict(_guardados or {})
                                    try:
                                        # GTFS PRIMERO (29/11): los
                                        # recorridos salen de `shapes.txt`,
                                        # instantaneo y oficial. Overpass solo
                                        # para las lineas que el GTFS no tenga.
                                        _lote = {}
                                        try:
                                            import gtfs_ba as _gbr
                                            # CIUDAD: sin esto el hilo buscaba
                                            # en Buenos Aires aunque el viaje
                                            # fuera de Madrid -> no trazaba
                                            # nada y la UI quedaba en
                                            # "trazando el recorrido" PARA
                                            # SIEMPRE (Leandro: *"se cuelga en
                                            # trazando recorrido"*).
                                            if _gbr.hay_datos(_ciudad_tp):
                                                for _dd in _dirs_faltan:
                                                    _r = _gbr.recorrido(
                                                        _dd["linea"], _o3, _d3,
                                                        ciudad=_ciudad_tp,
                                                        nombre_destino=(
                                                            _txt_t or ""))
                                                    if _r:
                                                        _lote[_dd["linea"]] = _r
                                        except Exception as _exr2:  # noqa: BLE001
                                            print("  [gtfs-rec] %r" % (_exr2,))
                                        # Overpass SOLO si no hay GTFS de esa
                                        # ciudad (en Madrid el GTFS alcanza; y
                                        # Overpass de CABA no sabe nada de
                                        # Madrid, era otra fuente de cuelgue).
                                        _faltan_osm = ([] if _ciudad_tp else
                                                       [_d for _d in _dirs_faltan
                                                        if _d["linea"]
                                                        not in _lote])
                                        if _faltan_osm:
                                            try:
                                                _lote.update(
                                                    _mpt.recorridos_varias(
                                                        [_d["linea"] for _d
                                                         in _faltan_osm],
                                                        _o3, _d3) or {})
                                            except Exception:  # noqa: BLE001
                                                pass
                                    except Exception as _exl:  # noqa: BLE001
                                        print("  [recorridos] %r" % (_exl,))
                                        _lote = {}
                                    _tipo_de = {_d["linea"]: _d for _d in _dirs}
                                    for _ln, _r in (_lote or {}).items():
                                        _dl = _tipo_de.get(_ln) or {}
                                        _r["tipo"] = _dl.get("tipo") or "bus"
                                        _r["ramal"] = _dl.get("ramal") or ""
                                        _hechos[_ln] = _r
                                    if _hechos:
                                        _mpt._cache_guardar(_krec, _hechos)
                                _thr.Thread(target=_trazar, daemon=True).start()
                        # MISMO MOTOR QUE LOS PASOS (30/11). Leandro: *"en el
                        # ejemplo pasos te dan mas alternativas que transporte
                        # por que esa diferencia"*. /transporte solo listaba
                        # lineas DIRECTAS (2) mientras /navegar armaba tambien
                        # COMBINACIONES (7). Ahora se usa el mismo motor, asi
                        # los dos paneles dicen lo mismo.
                        _viajes_tp = []
                        if _d3:
                            try:
                                _pgv = _mpt.pasos_viaje(_o3, _d3,
                                                        ciudad=_ciudad_tp)
                                for _v in ((_pgv or {}).get("viajes") or []):
                                    _viajes_tp.append({
                                        "linea": _v.get("linea") or "",
                                        "min": _v.get("min_total") or 0,
                                        "pasos": len(_v.get("pasos") or []),
                                        "combinacion": any(
                                            p.get("tipo") == "combinar"
                                            for p in (_v.get("pasos") or [])),
                                    })
                            except Exception as _evt:  # noqa: BLE001
                                print("  [transporte viajes] %r" % (_evt,))
                        _r = {"alternativas": _alts,
                              "paradas": (_lin or {}).get("paradas") or [],
                              "lineas_directas": _dirs or [],
                              # Lo MISMO que muestran los pasos (con combos).
                              "viajes": _viajes_tp,
                              "lineas_cerca": _cerca or [],
                              # Lista con TODAS (para dibujarlas todas).
                              "recorridos": _recs,
                              # Se mantiene el campo viejo por compatibilidad.
                              "recorrido": _recs[0] if _recs else None,
                              "fuente": (_lin or {}).get("fuente") or "",
                              "transito": _tr}
                    self._enviar(200, _jt.dumps(_r, ensure_ascii=False))
                    return
                elif ruta == "/sugerir":
                    # AUTOCOMPLETAR tipo Google: mientras se escribe, devuelve
                    # coincidencias para desplegar en una lista.
                    # Pedido de Leandro: *"que despliegue resultados cuando
                    # escribo tipo el Google tambien por voz"*.
                    import json as _js
                    import mapas as _mps
                    _txt_s = (_q.get("q") or _q.get("texto") or [""])[0].strip()
                    _ciudad_s = (_q.get("ciudad") or [""])[0] or None
                    if len(_txt_s) < 2:
                        _r = {"sugerencias": []}
                    else:
                        # COMO GOOGLE MAPS (08/12): se busca en la ZONA del
                        # usuario, no en el planeta. Antes "obel" devolvia
                        # Obel de UGANDA/BULGARIA/BELFAST. Orden de la zona:
                        #   1) lat/lon que manda la PWA (GPS del celu),
                        #   2) la ultima ubicacion reportada a /ubicacion,
                        #   3) el centro de la ciudad elegida,
                        #   4) Buenos Aires (donde vive Leandro).
                        _centros = {
                            "madrid": {"lat": 40.4168, "lon": -3.7038},
                            "ba": {"lat": -34.6037, "lon": -58.3816},
                            "edimburgo": {"lat": 55.9533, "lon": -3.1883},
                        }
                        _cerca = None
                        # CIUDAD ELEGIDA A MANO: manda (sirve para buscar en UK
                        # aunque el mapa este centrado en Buenos Aires).
                        if (_ciudad_s or "").lower() in _centros:
                            _cerca = dict(_centros[(_ciudad_s or "").lower()])
                        if not _cerca:
                            try:
                                _la_s = float((_q.get("lat") or [""])[0])
                                _lo_s = float((_q.get("lon") or [""])[0])
                                _cerca = {"lat": _la_s, "lon": _lo_s}
                            except (TypeError, ValueError):
                                _cerca = None
                        if not _cerca:
                            try:
                                _cerca = _ubicacion_reciente()
                            except Exception:  # noqa: BLE001
                                _cerca = None
                        if not _cerca:
                            _cerca = {"lat": -34.6037, "lon": -58.3816}
                        try:
                            _sg = _mps.buscar_direcciones(
                                _txt_s, _ciudad_s, n=8, cerca=_cerca)
                        except Exception:  # noqa: BLE001
                            _sg = []
                        _r = {"sugerencias": _sg or []}
                    self._enviar(200, _js.dumps(_r, ensure_ascii=False))
                    return
                elif ruta == "/ficha":
                    # FICHA del lugar (tipo tocar un pin en Google Maps):
                    # nombre, direccion, que hay alrededor y como llegar.
                    import json as _jf
                    import mapas as _mpf
                    _txt_f = (_q.get("texto") or _q.get("q") or [""])[0].strip()
                    _lat_f = _lon_f = None
                    try:
                        _lat_f = float((_q.get("lat") or [""])[0])
                        _lon_f = float((_q.get("lon") or [""])[0])
                    except (TypeError, ValueError):
                        _lat_f = _lon_f = None
                    _nombre_f = (_q.get("nombre") or [""])[0]
                    if _lat_f is None and _txt_f:
                        _g = _mpf.geocodificar(_txt_f) or {}
                        _lat_f, _lon_f = _g.get("lat"), _g.get("lon")
                        _nombre_f = _nombre_f or _g.get("nombre") or _txt_f
                    if _lat_f is None:
                        _r = {"error": "no encontre el lugar"}
                    else:
                        _dir_inv = _mpf.que_hay_en(_lat_f, _lon_f) or ""
                        _cerca = ""
                        try:
                            _cerca = _mpf.que_hacer(_nombre_f or _dir_inv) or ""
                        except Exception:  # noqa: BLE001
                            pass
                        _r = {"lat": _lat_f, "lon": _lon_f,
                              "nombre": _nombre_f or _dir_inv,
                              "direccion": _dir_inv,
                              "que_hacer": _cerca[:900]}
                    self._enviar(200, _jf.dumps(_r, ensure_ascii=False))
                    return
                elif ruta == "/navegar":
                    # NAVEGACION tipo Google Maps: ruta + instrucciones de giro.
                    # Pedido de Leandro: "navegar en el mapa con el GPS, ir hacia
                    # un lugar a traves de la voz y buscador".
                    import json as _jn
                    import mapas as _mpn
                    _ds = (_q.get("desde") or [""])[0]
                    _hs = (_q.get("hasta") or _q.get("texto") or [""])[0]
                    _o = _d = None
                    def _par(ss):
                        try:
                            _la, _lo = ss.split(",")
                            return {"lat": float(_la), "lon": float(_lo)}
                        except (ValueError, AttributeError):
                            return None
                    _o = _par(_ds)
                    # La ciudad pedida a mano (selector del mapa) se usa como
                    # pista para geocodificar el destino.
                    _ciudad_q = (_q.get("ciudad") or [""])[0].strip() or None
                    # ORIGEN EN TEXTO (30/11): el mapa manda "desde" como
                    # TEXTO cuando lo escribis a mano ("Aeropuerto Madrid-
                    # Barajas T4"). Antes se ignoraba y se usaba el CENTRO de
                    # la ciudad -> el viaje salia desde el centro y las
                    # alternativas eran otras (Leandro: *"desde aeropuerto a
                    # museo del Prado dos alternativas y pasos muestra una"*).
                    if not _o and _ds.strip():
                        # PISTA DE CIUDAD OBLIGATORIA (08/12): con "Corrientes
                        # 1000" y sin pista, Nominatim devuelve **ROSARIO**
                        # (otra ciudad). Leandro: "le puse desde una direccion y
                        # falla". La pista sale, en orden: el texto, la ciudad
                        # del selector, la del GPS, o Buenos Aires.
                        _pista_o = _mpn.ciudad_del_texto(_ds) or ""
                        if not _pista_o and _ciudad_q:
                            _pista_o = {"madrid": "Madrid, España",
                                        "ba": "Buenos Aires, Argentina"}.get(
                                            _ciudad_q, "")
                        if not _pista_o:
                            try:
                                _urb0 = _ubicacion_reciente()
                                if _urb0:
                                    _pista_o = _mpn.ciudad_de(
                                        _urb0.get("lat"), _urb0.get("lon")) or ""
                            except Exception:  # noqa: BLE001
                                _pista_o = ""
                        try:
                            # DIRECCION EXACTA PRIMERO (08/12): `direccion()`
                            # usa USIG en CABA, que SI resuelve la ALTURA
                            # ("Corrientes 1000" exacto). `geocodificar` con
                            # Nominatim devolvia la avenida entera o Rosario.
                            _o = _mpn.direccion(
                                _ds, _pista_o or "Buenos Aires, Argentina"
                            ) or _mpn.geocodificar(
                                _ds, _pista_o or "Buenos Aires, Argentina"
                            ) or None
                        except Exception as _ego:  # noqa: BLE001
                            print("  [navegar origen] %r" % (_ego,))
                            _o = None
                    # SIN ORIGEN pero CON CIUDAD: se usa el centro de esa
                    # ciudad. Si no, el recuadro no existe y el destino se
                    # resuelve en CUALQUIER lado ("Museo del Prado" caia en
                    # Prado, Punta Chica, Victoria - un barrio de Tigre).
                    # GPS PRIMERO (08/12): la PWA reporta la ubicacion en
                    # /ubicacion y la VOZ ya la usa (`_ubicacion_reciente`),
                    # pero este endpoint la IGNORABA: sin `desde` ni `ciudad`
                    # quedaba sin origen -> "no pude resolver el destino".
                    # Ese era el bug de "Obelisco -> Retiro no muestra subte".
                    if not _o:
                        _urb = _ubicacion_reciente()
                        if _urb:
                            _o = _urb
                    if not _o and _ciudad_q:
                        _CENTROS = {
                            "madrid": {"lat": 40.4168, "lon": -3.7038,
                                       "nombre": "Puerta del Sol, Madrid"},
                            "ba": {"lat": -34.6037, "lon": -58.3816,
                                   "nombre": "Obelisco, Buenos Aires"},
                            "edimburgo": {"lat": 55.9533, "lon": -3.1883,
                                          "nombre": "Edimburgo, Escocia"},
                        }
                        _o = dict(_CENTROS.get(_ciudad_q) or {}) or None
                    if _hs:
                        _d = _par(_hs)
                        if not _d:
                            # IGUAL QUE LA VOZ (30/11): primero el RECUADRO
                            # alrededor del origen. Sin esto, "Palermo" desde
                            # Buenos Aires caia en PORTUGAL (3549 km) porque el
                            # endpoint usaba `geocodificar` pelado.
                            try:
                                if _o:
                                    _d = _mpn.geocodificar_cerca(_hs, _o, 60)
                            except Exception as _eg2:  # noqa: BLE001
                                print("  [navegar geo] %r" % (_eg2,))
                            if not _d:
                                # PISTA DE CIUDAD (08/12): sin esto
                                # `geocodificar("retiro")` devuelve RETIRO DE
                                # MADRID y el viaje Buenos Aires -> Madrid se
                                # cancela ("entre ciudades distintas"). Se usa
                                # la ciudad del ORIGEN (o del destino) como
                                # pista; `ciudad_del_texto` solo mira el texto
                                # ("retiro" no dice ciudad).
                                _pista = ""
                                try:
                                    if _o:
                                        _pista = _mpn.ciudad_de(
                                            _o.get("lat"), _o.get("lon")) or ""
                                except Exception:  # noqa: BLE001
                                    _pista = ""
                                _d = _mpn.geocodificar(
                                    _hs, _pista or _mpn.ciudad_del_texto(_hs)
                                ) or None
                        if _d and not _d.get("nombre"):
                            _d["nombre"] = _hs
                    if not _d:
                        # Sin destino explicito: se usa el mismo motor que la voz.
                        _tr = _mpn.tramo(_hs or "centro")
                        _o = _o or _tr.get("origen")
                        _d = _d or _tr.get("destino")
                    if not (_o and _d):
                        _r = {"error": "no pude resolver el destino"}
                    else:
                        # A PIE / BICI: ruteo peatonal de OSRM, sin GTFS.
                        _perfil = (_q.get("perfil") or [""])[0].strip().lower()
                        if _perfil in ("foot", "pie", "a pie", "caminando",
                                       "walking"):
                            _navp = _mpn.navegacion(_o, _d, perfil="foot")
                            if _navp:
                                _r = {
                                    "pasos": _navp.get("pasos") or [],
                                    "ruta": _navp.get("ruta") or [],
                                    "km": _navp.get("km"),
                                    "min": _navp.get("min"),
                                    "resumen": _navp.get("resumen"),
                                    "destino": _d,
                                    "origen": _o,
                                    "fuente": "pie",
                                    "perfil": "foot",
                                }
                                self._enviar(200, json.dumps(
                                    _r, ensure_ascii=False))
                                return
                        # PASOS CON CAMINATA + HORARIO DEL GTFS (30/11):
                        # Leandro: *"en pasos agrega ir hacia las paradas y
                        # caminar desde las paradas"* y *"en cuantos minutos
                        # estarian llegando los colectivos"*.
                        # Si hay GTFS se usan ESOS pasos (caminar -> bondi ->
                        # caminar); si no, la ruta en auto de siempre.
                        _pasos_gtfs = None
                        # &linea= fija el colectivo (lo manda el recalculo del
                        # modo GPS para no cambiarte de linea en el camino).
                        _lin_ped = (_q.get("linea") or [""])[0].strip()
                        # &ciudad= FUERZA el GTFS de una ciudad. Sirve para
                        # TESTEAR Madrid aunque el GPS diga Buenos Aires
                        # (Leandro: *"quería testear con los de Madrid"*).
                        _ciudad_ped = (_q.get("ciudad") or [""])[0].strip() \
                            or None
                        try:
                            _pasos_gtfs = _mpn.pasos_viaje(
                                _o, _d, linea=_lin_ped or None,
                                ciudad=_ciudad_ped)
                        except Exception as _epg:  # noqa: BLE001
                            print("  [pasos gtfs] %r" % (_epg,))
                        if _pasos_gtfs and _pasos_gtfs.get("pasos"):
                            def _pasos_json(_lista):
                                return [
                                    {"n": i + 1, "texto": p.get("texto"),
                                     "dist": p.get("dist") or "",
                                     "lat": p.get("lat"), "lon": p.get("lon"),
                                     "tipo": p.get("tipo"),
                                     "linea": p.get("linea") or "",
                                     "ruta": p.get("ruta") or []}
                                    for i, p in enumerate(_lista)
                                ]
                            _nav = {
                                "pasos": _pasos_json(_pasos_gtfs["pasos"]),
                                # TODOS los viajes (una entrada por linea
                                # directa), ya ordenados por duracion. Leandro:
                                # *"los pasos me indica uno solo de los
                                # colectivos, que se pueda poner en todos"*.
                                "viajes": [
                                    {"linea": v.get("linea") or "",
                                     "min": v.get("min_total") or 0,
                                     "espera_min": v.get("espera_min"),
                                     "pasos": _pasos_json(v.get("pasos") or [])}
                                    for v in (_pasos_gtfs.get("viajes") or [])
                                ],
                                "resumen": "%d min en total (linea %s)" % (
                                    _pasos_gtfs.get("min_total") or 0,
                                    _pasos_gtfs.get("linea") or ""),
                                "destino": {"lat": _d["lat"], "lon": _d["lon"],
                                            "nombre": _d.get("nombre") or ""},
                                "km": 0,
                                "min": _pasos_gtfs.get("min_total") or 0,
                                "fuente": "gtfs",
                            }
                            # La geometria del mapa: la union de los tramos.
                            _pts = []
                            for _p in _pasos_gtfs["pasos"]:
                                _pts.extend(_p.get("ruta") or [])
                            _nav["ruta"] = _pts
                        else:
                            _nav = _mpn.navegacion(_o, _d)
                        if not _nav:
                            _r = {"error": "no pude calcular la ruta"}
                        else:
                            # NO PISAR LA RUTA DEL GTFS (30/11). Antes se hacia
                            # `_nav["ruta"] = puntos_ruta(...)`: eso es OSRM, el
                            # servicio VIEJO (ruta en AUTO, 0,4-3,5 s en frio) y
                            # tiraba a la basura la geometria del colectivo que
                            # el GTFS acababa de armar. Leandro: *"el asunto es
                            # que muestre rapido con el gtfs"*.
                            if not _nav.get("ruta"):
                                _nav["ruta"] = _mpn.puntos_ruta(_o, _d)
                            _nav["origen"] = {"lat": _o["lat"], "lon": _o["lon"],
                                              "nombre": _o.get("nombre") or ""}
                            _r = _nav
                    self._enviar(200, _jn.dumps(_r, ensure_ascii=False))
                    return
                elif ruta == "/ruta_dir":
                    # RUTA entre dos DIRECCIONES exactas
                    import mapas as _mpr
                    _o = (_q.get("desde") or [""])[0]
                    _d = (_q.get("hasta") or [""])[0]
                    _rr = _mpr.ruta_entre_direcciones(_o, _d)
                    _r = _rr or {"error": "no pude calcular la ruta"}
                elif ruta == "/geo":
                    # Datos para DIBUJAR: origen, destino, km/min y la ruta.
                    # Sale de mapas.tramo(): el MISMO calculo que usa Vera al
                    # hablar, asi el mapa y la respuesta no pueden diferir.
                    import mapas as _mpgeo
                    # El link de la voz trae las coordenadas YA resueltas
                    # (&olat/&olon/&dlat/&dlon): se usan tal cual para que el
                    # mapa dibuje exactamente el viaje que Vera anuncio.
                    def _coord(n):
                        try:
                            return float((_q.get(n) or [""])[0])
                        except (TypeError, ValueError):
                            return None
                    _olat, _olon = _coord("olat"), _coord("olon")
                    _dlat, _dlon = _coord("dlat"), _coord("dlon")
                    _plat, _plon = _coord("plat"), _coord("plon")
                    _ciudad = _mpgeo.ciudad_del_texto(_txt)
                    _r = {"ciudad": _ciudad}
                    if None not in (_plat, _plon):
                        # UN SOLO punto: no hay recorrido, solo el marcador.
                        _r["punto"] = {"lat": _plat, "lon": _plon,
                                       "nombre": (_mpgeo.que_hay_en(_plat, _plon)
                                                  or _txt)[:120]}
                        self._enviar(200, json.dumps(_r, ensure_ascii=False))
                        return
                    if None not in (_olat, _olon, _dlat, _dlon):
                        # Nombre real de cada punta (geocoding inverso): el
                        # pedido entero como "nombre" rotulaba mal los carteles.
                        _no = _mpgeo.que_hay_en(_olat, _olon) or _txt
                        _no = _rotular_aeropuerto(_txt, _no)
                        _origen = {"lat": _olat, "lon": _olon, "nombre": _no}
                        _des = {"lat": _dlat, "lon": _dlon,
                                "nombre": _mpgeo.que_hay_en(_dlat, _dlon) or _txt}
                        _rr = _mpgeo.ruta(_origen, _des, "driving")
                        # 30/12: precalentar el transporte mientras la pagina pide /geo
                        # (Overpass tarda 10-12 s; asi cuando pregunta ya esta en cache).
                        try:
                            _precalentar_transporte(_origen, _des)
                        except Exception:  # noqa: BLE001
                            pass
                        if _rr:
                            _r["km"] = _rr["km"]
                            _r["min"] = _rr["min"]
                    else:
                        _tr = _mpgeo.tramo(_txt)
                        _origen = _tr.get("origen")
                        _des = _tr.get("destino")
                        if _origen and _des and _tr.get("km"):
                            _r["km"] = _tr["km"]
                            _r["min"] = _tr["min"]
                    if _origen:
                        _r["origen"] = {"lat": _origen["lat"], "lon": _origen["lon"],
                                        "nombre": _origen["nombre"][:120]}
                    if _des:
                        _r["destino"] = {"lat": _des["lat"], "lon": _des["lon"],
                                         "nombre": _des["nombre"][:120]}
                    if _origen and _des:
                        _pts = _mpgeo.puntos_ruta(_origen, _des)
                        if _pts:
                            _r["ruta"] = _pts
                self._enviar(200, json.dumps(_r, ensure_ascii=False))
            except Exception as _exg:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exg)[:300]}))
            return
        if ruta in ("/", "/index.html"):
            try:
                with open(os.path.join(AQUI, "index.html"), "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, json.dumps({"error": "no encuentro la pagina"}))
        elif ruta in ("/llamar", "/llamar.html"):
            # PAGINA-PUENTE para la llamada desde Telegram: al abrirla (dentro de
            # la Mini App) dispara Telegram.WebApp.openLink -> abre la PWA en el
            # NAVEGADOR EXTERNO (Chrome), que recuerda el permiso de microfono.
            try:
                with open(os.path.join(AQUI, "llamar.html"), "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, json.dumps({"error": "no encuentro la pagina"}))
        elif ruta in ("/.well-known/assetlinks.json", "/assetlinks.json"):
            # DIGITAL ASSET LINKS: le dice a Android que ESTA app (el WebAPK que
            # Chrome genera al instalar la PWA) es duena de este dominio. Con esto
            # los links al dominio abren la APP INSTALADA en vez del navegador.
            try:
                with open(os.path.join(AQUI, "assetlinks.json"), "rb") as f:
                    self._enviar(200, f.read(), "application/json; charset=utf-8")
            except OSError:
                self._enviar(404, json.dumps({"error": "no encuentro assetlinks.json"}))
        elif ruta.startswith("/cheq"):
            rel = ruta[len("/cheq"):].lstrip("/") or "index.html"
            try:
                with open(os.path.join(AQUI, "cheq", rel), "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre la pagina")
        elif ruta in ("/ringtone.ogg", "/ringtone.mp3", "/tono.ogg", "/tono.mp3"):
            # Tono servido directo. La Mini App pide /ringtone.ogg (RING de llamada);
            # /tono.* es el aviso de mensaje. Antes solo andaba /ringtone/<archivo>
            # -> la Mini App comia 404 y caia al ring de Web Audio.
            tipo = "audio/ogg" if ruta.endswith(".ogg") else "audio/mpeg"
            try:
                with open(os.path.join(AQUI, ruta.lstrip("/")), "rb") as f:
                    self._enviar(200, f.read(), tipo)
            except OSError:
                self._enviar(404, json.dumps({"error": "no encontre el tono"}))
        elif ruta == "/radio":
            # RADIO EN VIVO: UNA sola URL para VLC.
            #   GET /radio                  -> stream MP3 continuo
            #   GET /radio?poner=clave|url  -> cambia de emisora
            #   GET /radio?silencio=1       -> vuelve al silencio
            #   GET /radio?estado=1         -> que esta sonando (JSON)
            #   GET /radio?precalentar=1    -> abre las conexiones de antemano
            # VLC NO se reconecta: el relay cambia de origen por dentro.
            try:
                import radio_live as _rl
                from urllib.parse import urlparse as _upr, parse_qs as _pqr
                qr = _pqr(_upr(self.path).query)
                if (qr.get("precalentar") or [""])[0]:
                    _rl.precalentar()
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                if (qr.get("estado") or [""])[0]:
                    self._enviar(200, json.dumps(_rl.estado(), ensure_ascii=False))
                    return
                if (qr.get("silencio") or [""])[0]:
                    _rl.silencio()
                    self._enviar(200, json.dumps({"ok": True, "estado": "silencio"}))
                    return
                poner = (qr.get("poner") or [""])[0]
                if poner:
                    ok = _rl.poner(poner, (qr.get("titulo") or [None])[0])
                    self._enviar(200 if ok else 404,
                                 json.dumps({"ok": ok, "estado": _rl.estado()},
                                            ensure_ascii=False))
                    return
                # STREAM
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                for trozo in _rl.stream():
                    self.wfile.write(trozo)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:  # noqa: BLE001
                print("  [radio] fallo: %r" % (exc,))
                try:
                    self._enviar(500, json.dumps({"error": str(exc)[:200]}))
                except Exception:  # noqa: BLE001
                    pass
        elif ruta == "/ia":
            # RADIO DE MUSICA GENERADA POR IA (MusicGen). El puerto 12010 no
            # esta expuesto al exterior; el 12001 si, asi que la radio vive aca.
            #   GET /ia                -> pagina para elegir estacion
            #   GET /ia?est=<clave>    -> stream MP3 continuo
            #   GET /ia?estado=1       -> JSON del estado
            try:
                import sys as _si
                _si.path.insert(0, os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "..", "radios_ia"))
                import radio_ia_core as _riac
                from urllib.parse import urlparse as _up, parse_qs as _pq
                qr = _pq(_up(self.path).query)
                if qr.get("lista"):
                    self._enviar(200, __import__("json").dumps(
                        {"estaciones": [{"clave": k, **v}
                                        for k, v in _riac.ESTACIONES.items()]},
                        ensure_ascii=False))
                    return
                if qr.get("estado"):
                    est = (qr.get("est") or [_riac.estacion_actual()])[0]
                    self._enviar(200, __import__("json").dumps(
                        _riac.estado(est), ensure_ascii=False))
                    return
                est = (qr.get("est") or [""])[0]
                if not est:
                    _pg = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       "..", "radios_ia", "pagina.html")
                    with open(_pg, "rb") as _f:
                        self._enviar(200, _f.read(), "text/html; charset=utf-8")
                    return
                if est not in _riac.ESTACIONES:
                    self._enviar(404, __import__("json").dumps(
                        {"error": "estacion desconocida"}))
                    return
                # STREAM: encadena bloques sin cortar (igual que /radio).
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                for bloque in _riac.stream(est):
                    self.wfile.write(bloque)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:  # noqa: BLE001
                try:
                    self._enviar(500, __import__("json").dumps(
                        {"error": str(exc)[:300]}))
                except Exception:  # noqa: BLE001
                    pass
        elif ruta == "/musica.py":
            # El script Python para bajar en Termux.
            try:
                with open(os.path.join(AQUI, "vera_musica.py"), "rb") as f:
                    self._enviar(200, f.read(), "text/x-python; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre el script")
        elif ruta in ("/radio.mp3", "/radio"):
            # RADIO CONTINUA (SUB/WAVE). El sandbox solo publica 12000 y 12001,
            # asi que el stream de Icecast (127.0.0.1:12000/stream.mp3, Caddy) sale por
            # aca: abris esta URL en VLC/Chrome del celu y escuchas la radio
            # (musica + el DJ hablando entre temas) sin instalar nada.
            try:
                import urllib.request as _urr
                _up = _urr.urlopen("http://127.0.0.1:12000/stream.mp3", timeout=15)
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                while True:
                    _b = _up.read(8192)
                    if not _b:
                        break
                    self.wfile.write(_b)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass          # el cliente corto: normal en un stream
            except Exception as _er:
                try:
                    self._enviar(503, json.dumps({"error": "radio: " + str(_er)[:120]}))
                except Exception:
                    pass
        elif ruta == "/musica.sh":
            # El script bash (sin python) para bajar en Termux.
            try:
                with open(os.path.join(BASE_PROYECTO, "tgbot", "musica_celu.sh"), "rb") as f:
                    self._enviar(200, f.read(), "text/x-shellscript; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre el script")
        elif ruta == "/vlc.sh":
            # Script de musica con VLC Android (streaming, 2do plano).
            try:
                with open(os.path.join(BASE_PROYECTO, "tgbot", "musica_vlc.sh"), "rb") as f:
                    self._enviar(200, f.read(), "text/x-shellscript; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre el script")
        elif ruta == "/fondo.sh":
            # El script que reproduce EN SEGUNDO PLANO (mpv).
            try:
                with open(os.path.join(BASE_PROYECTO, "tgbot", "musica_fondo.sh"), "rb") as f:
                    self._enviar(200, f.read(), "text/x-shellscript; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre el script")
        elif ruta == "/diag_ui.sh":
            try:
                with open(os.path.join(BASE_PROYECTO, "diag_ui.sh"), "rb") as _f:
                    self._enviar(200, _f.read(),
                                 "text/x-shellscript; charset=utf-8")
            except OSError as _eu:
                self._enviar(404, json.dumps({"error": str(_eu)}))
        elif ruta == "/tocar_play.sh":
            try:
                with open(os.path.join(BASE_PROYECTO, "tocar_play.sh"), "rb") as _f:
                    self._enviar(200, _f.read(),
                                 "text/x-shellscript; charset=utf-8")
            except OSError as _et:
                self._enviar(404, json.dumps({"error": str(_et)}))
        elif ruta == "/probar_play.sh":
            try:
                with open(os.path.join(BASE_PROYECTO, "probar_play.sh"), "rb") as _f:
                    self._enviar(200, _f.read(),
                                 "text/x-shellscript; charset=utf-8")
            except OSError as _ep2:
                self._enviar(404, json.dumps({"error": str(_ep2)}))
        elif ruta == "/vera_musica.js":
            try:
                with open(os.path.join(BASE_PROYECTO, "vera_musica.js"), "rb") as _f:
                    self._enviar(200, _f.read(),
                                 "application/javascript; charset=utf-8")
            except OSError as _ej:
                self._enviar(404, json.dumps({"error": str(_ej)}))
        elif ruta == "/riplay-desktop.AppImage":
            # RiPlay de ESCRITORIO (Linux): tambien trae el bridge de Music
            # Assistant (DesktopBridge.kt). Sirve para correr RiPlay en la
            # misma maquina que Music Assistant, sin depender del celu.
            try:
                _pa = os.path.join(BASE_PROYECTO, "apk", "riplay-desktop.AppImage")
                with open(_pa, "rb") as _frd:
                    _datos = _frd.read()
                self._enviar(200, _datos, "application/octet-stream")
            except OSError as _erd:
                self._enviar(404, json.dumps({"error": str(_erd)}))
        elif ruta in ("/levyra-vera.apk.sha256", "/vera.apk.sha256",
                      "/vera-debug.apk.sha256"):
            _nombre = os.path.basename(ruta)
            try:
                with open(os.path.join(BASE_PROYECTO, "apk", _nombre), "rb") as _fh:
                    self._enviar(200, _fh.read(), "text/plain; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre %s" % _nombre)
        elif ruta in ("/levyra-vera.apk", "/levyra-diag.apk", "/vera-player.apk", "/vera.apk", "/vera-debug.apk", "/vera-v2.apk"):
            # LAS APKs DE VERA, servidas desde ACA.
            # POR QUE: el celular no siempre resuelve github.com (red/DNS del
            # momento) y el release pesa 64 MB: bajarlo por GitHub fallaba con
            # "Could not resolve host". El server ya esta arriba y el celu lo
            # alcanza por esta misma URL.
            _nombre = os.path.basename(ruta)
            try:
                with open(os.path.join(BASE_PROYECTO, "apk", _nombre), "rb") as _fa:
                    _datos = _fa.read()
                self._enviar(200, _datos, "application/vnd.android.package-archive")
            except OSError:
                self._enviar(404, "no encontre %s" % _nombre)
        elif ruta == "/riplay-foss.apk":
            # La version FOSS de RiPlay es la UNICA que trae el bridge de
            # Music Assistant (la full no tiene ni el modulo en el classpath).
            try:
                with open(os.path.join(BASE_PROYECTO, "apk", "riplay-foss.apk"), "rb") as _frp:
                    self._enviar(200, _frp.read(), "application/vnd.android.package-archive")
            except OSError as _erp:
                self._enviar(404, json.dumps({"error": str(_erp)}))
        elif ruta == "/termux-x11-release.apk":
            # La APK BUENA. El propio termux-x11 avisa: "you should download
            # termux-x11-universal-debug.apk". La sharedUid que di antes NO le
            # sirve a esta version del paquete.
            try:
                with open(os.path.join(BASE_PROYECTO, "apk", "termux-x11-release.apk"), "rb") as _fr:
                    self._enviar(200, _fr.read(), "application/vnd.android.package-archive")
            except OSError as _er3:
                self._enviar(404, json.dumps({"error": str(_er3)}))
        elif ruta == "/termux-x11.apk":
            # La APK de Termux:X11. Sin ella el paquete termux-x11-nightly NO
            # funciona (hacen falta las dos): Strawberry/Qt falla con
            # "Available platform plugins are: minimal, offscreen... xcb".
            # Es la variante sharedUid (Android le da mas CPU: corre como parte
            # de Termux, que es justo lo que queremos para que no se frene).
            try:
                with open(os.path.join(BASE_PROYECTO, "apk", "termux-x11.apk"), "rb") as _fa:
                    self._enviar(200, _fa.read(), "application/vnd.android.package-archive")
            except OSError as _ea2:
                self._enviar(404, json.dumps({"error": str(_ea2)}))
        elif ruta == "/corregir_temas.py":
            # Tabla de lo que el oido transcribe mal. El script del CELU la baja
            # para corregir la consulta ANTES de buscar en el catalogo.
            try:
                with open(os.path.join(BASE_PROYECTO, "tgbot", "corregir_temas.py"), "rb") as _fct:
                    self._enviar(200, _fct.read(), "text/x-python; charset=utf-8")
            except OSError as _ect:
                self._enviar(404, json.dumps({"error": str(_ect)}))
        elif ruta == "/ver_bajar.py":
            try:
                with open(os.path.join(BASE_PROYECTO, "ver_bajar.py"), "rb") as _f:
                    self._enviar(200, _f.read(), "text/x-python; charset=utf-8")
            except OSError as _eb:
                self._enviar(404, json.dumps({"error": str(_eb)}))
        elif ruta == "/ver_audio_url.py":
            # Resolutor de la URL DIRECTA del audio, para que lo baje/imprima el
            # CELU con su IP (la de googlevideo va firmada para esa IP).
            try:
                with open(os.path.join(BASE_PROYECTO, "ver_audio_url.py"), "rb") as _f:
                    self._enviar(200, _f.read(), "text/x-python; charset=utf-8")
            except OSError as _ea:
                self._enviar(404, json.dumps({"error": str(_ea)}))
        elif ruta == "/ver_resolver.py":
            # El resolver que corre EN EL CELU (busca el ID con la IP del celu).
            # Se sirve desde aca para que el script lo baje y no haya que copiarlo.
            try:
                with open(os.path.join(BASE_PROYECTO, "ver_resolver.py"), "rb") as _f:
                    self._enviar(200, _f.read(), "text/x-python; charset=utf-8")
            except OSError as _ej:
                self._enviar(404, json.dumps({"error": str(_ej)}))
        elif ruta == "/descargar.sh":
            # Descargador robusto para el celu: valida el CONTENIDO (un 502 del
            # proxy puede llegar como 200 con "Bad Gateway" adentro y Node lo
            # intenta ejecutar -> SyntaxError).
            try:
                with open(os.path.join(BASE_PROYECTO, "descargar.sh"), "rb") as _f:
                    self._enviar(200, _f.read(),
                                 "text/x-shellscript; charset=utf-8")
            except OSError as _ed:
                self._enviar(404, json.dumps({"error": str(_ed)}))
        elif ruta == "/diag_riplay.sh":
            try:
                with open(os.path.join(BASE_PROYECTO, "diag_riplay.sh"), "rb") as _f:
                    self._enviar(200, _f.read(),
                                 "text/x-shellscript; charset=utf-8")
            except OSError as _ed:
                self._enviar(404, json.dumps({"error": str(_ed)}))
        elif ruta in ("/despertar_sandbox.sh", "/ver_resolver.py",
                      "/ver_audio_url.py", "/ver_bajar.py",
                      "/guardar_github.sh"):
            # Scripts que el CELU (o un cron externo) tiene que poder bajar.
            # Antes solo se servia termux_musica2.sh y los demas daban 404.
            _nom = ruta.lstrip("/")
            try:
                _p = os.path.join(BASE_PROYECTO, _nom)
                with open(_p, "rb") as _f:
                    _datos = _f.read()
                _tipo = ("text/x-python; charset=utf-8" if _nom.endswith(".py")
                         else "text/x-shellscript; charset=utf-8")
                self._enviar(200, _datos, _tipo)
            except OSError as _exc:
                self._enviar(404, json.dumps({"error": str(_exc)}))
        elif ruta in ("/instalar_apks.sh", "/apks.sh"):
            # El CELU baja este script y lo corre en Termux para instalar las
            # APKs SIN adb (adb no puede conectar al telefono donde corre).
            try:
                _p = os.path.join(BASE_PROYECTO, "instalar_apks.sh")
                with open(_p, "rb") as _f:
                    _datos = _f.read()
                self._enviar(200, _datos, "text/x-shellscript; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre instalar_apks.sh")
        elif ruta == "/termux_musica2.sh":
            # El CELU baja este script y se auto-actualiza con el.
            # Si el sandbox se recicla cambia la URL: el celu tiene que bajarlo
            # UNA vez a mano con la URL nueva (el script no puede adivinarla).
            try:
                _p = os.path.join(BASE_PROYECTO, "termux_musica2.sh")
                with open(_p, "rb") as _f:
                    _datos = _f.read()
                self._enviar(200, _datos, "text/x-shellscript; charset=utf-8")
            except OSError as _exc:
                self._enviar(404, json.dumps({"error": str(_exc)}))
        elif ruta == "/musica2":
            # Cola SOLO de radios (MacroDroid/VLC). No necesita Termux.
            try:
                import sys as _s2
                _s2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import musica2 as _m2
                from urllib.parse import urlparse as _u2, parse_qs as _q2
                qq = _q2(_u2(self.path).query)
                hecho = (qq.get("hecho") or [""])[0].strip()
                if hecho:
                    n = _m2.marcar_hecho(hecho)
                    self._enviar(200, json.dumps({"ok": True, "marcados": n}))
                    return
                self._enviar(200, json.dumps(
                    {"pendientes": _m2.pendientes()}, ensure_ascii=False))
            except Exception as _exc2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exc2)[:200]}))
        elif ruta == "/yt":
            # El SERVIDOR solo busca; el CELU reproduce con el <iframe>.
            #   ?q=<pedido>  -> busca y deja el pendiente
            #   ?estado=1    -> la PWA levanta el pendiente
            #   ?hecho=1     -> ya sono, limpiar
            try:
                import sys as _sy
                _sy.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import ytmusic as _yt
                from urllib.parse import urlparse as _uy, parse_qs as _qy
                qy = _qy(_uy(self.path).query)
                if (qy.get("hecho") or [""])[0]:
                    _YT_PEND.update({"id": None, "titulo": None,
                                     "directo": None, "ts": 0.0})
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                if (qy.get("estado") or [""])[0]:
                    # La PWA consultando = esta viva y puede reproducir. Se anota
                    # en una marca PROPIA (no en presencia.json, que lo escribe
                    # el cliente del celu: se pisarian entre si).
                    import time as _tpwa
                    _PWA_VIDA["ts"] = _tpwa.time()
                    self._enviar(200, json.dumps(
                        {"pendiente": (_YT_PEND
                                       if (_YT_PEND.get("id")
                                           or _YT_PEND.get("directo"))
                                       else None),
                         # modo: si es "riplay", el tema lo toca RiPlay y la PWA
                         # NO tiene que reproducir (si no, suenan los dos).
                         "modo": os.environ.get("MUSICA_MODO",
                                                "termux").strip().lower()},
                        ensure_ascii=False))
                    return
                # URL DIRECTA DE AUDIO: la resuelve EL CELU (su IP) y la manda
                # aca. La PWA la reproduce con un <audio> de verdad, que si
                # sigue sonando cuando la app pasa a segundo plano (un iframe de
                # YouTube SIEMPRE se pausa). El sandbox no puede resolverla: la
                # URL de googlevideo queda firmada para la IP que la pidio.
                _dir = (qy.get("directo") or [""])[0].strip()
                if _dir:
                    import time as _td
                    _YT_PEND.update({"id": _YT_PEND.get("id") or "__directo__",
                                     "titulo": _YT_PEND.get("titulo"),
                                     "directo": _dir, "ts": _td.time()})
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                q = (qy.get("q") or [""])[0].strip()
                if not q:
                    self._enviar(400, json.dumps({"error": "falta q"}))
                    return
                import time as _ty
                # SOLO CANCIONES: se busca y se VERIFICA que venga de un canal
                # "<Artista> - Topic" (track del catalogo). Si no hay cancion,
                # se devuelve 404 en vez de abrir un video: es lo que se pidio
                # ("etiqueta cancion", no "video"). Se puede pedir el
                # comportamiento viejo con ?video=1.
                _solo_cancion = not (qy.get("video") or [""])[0]
                r = _yt.buscar(q, solo_canciones=_solo_cancion)
                if not r and _solo_cancion:
                    self._enviar(404, json.dumps(
                        {"error": "solo hay video de ese tema, no cancion",
                         "solo_cancion": True}, ensure_ascii=False))
                    return
                if not r:
                    self._enviar(404, json.dumps({"error": "no encontre el tema"}))
                    return
                r["url"] = _yt.url_watch(r["id"])
                _YT_PEND.update({"id": r["id"], "titulo": r.get("titulo"),
                                 "ts": _ty.time()})
                self._enviar(200, json.dumps(r, ensure_ascii=False))
            except Exception as _ey:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ey)[:200]}))
        elif ruta == "/micro":
            # La PWA avisa que el reconocimiento esta ESCUCHANDO. Mientras eso
            # pase, Android pausa la musica: el celu reanuda RiPlay por /audio.
            try:
                from urllib.parse import urlparse as _um, parse_qs as _qm
                qm = _qm(_um(self.path).query)
                seg = float((qm.get("seg") or ["6"])[0])
                if (qm.get("off") or [""])[0]:
                    _MICRO_TOMADO["hasta"] = 0.0
                else:
                    _marcar_micro(seg)
                self._enviar(200, json.dumps({"ok": True}))
            except Exception as _em:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_em)[:150]}))
        elif ruta == "/audio":
            # El CELU pregunta esto cada 2 s: si Vera esta hablando, manda play
            # a VLC (le sacaron el audio focus). Ver _marcar_hablando.
            import time as _t
            _falta = max(0.0, _AUDIO_HABLANDO["hasta"] - _t.time())
            _falta_mic = max(0.0, _MICRO_TOMADO["hasta"] - _t.time())
            # LOS DOS ESTADOS SON OPUESTOS (antes iban juntos y RiPlay y Vera se
            # pisaban):
            #   micro=true    -> el celu REANUDA la musica (solo bajo el vol.)
            #   hablando=true -> el celu CALLA la musica (Vera esta sonando)
            self._enviar(200, json.dumps(
                {"hablando": _falta > 0,
                 "micro": _falta_mic > 0,
                 "falta": round(_falta, 2),
                 "falta_micro": round(_falta_mic, 2)}))
        elif ruta == "/mudo.mp3":
            # 30 s de silencio REAL en MP3. El celu lo carga con el mismo intent
            # que la musica y mpv reemplaza el tema (unica forma de parar mpv
            # desde Termux: no se puede matar otra app).
            try:
                # Archivo ya generado (30 s, 32 kbps = 120 KB): codificar 30 s
                # de PCM en vivo costaba ~5 MB de RAM por pedido y el server
                # moria con "Cannot allocate memory: avcodec_send_frame()".
                _fmp3 = os.path.join(BASE_PROYECTO, "voz", "mudo.mp3")
                if os.path.exists(_fmp3):
                    with open(_fmp3, "rb") as _fh:
                        self._enviar(200, _fh.read(), "audio/mpeg")
                    return
                import io as _io
                import av as _av
                import numpy as _np
                _sr = 44100
                _n = _sr * 30
                _buf = _io.BytesIO()
                _out = _av.open(_buf, mode="w", format="mp3")
                _st = _out.add_stream("libmp3lame", rate=_sr)
                _st.bit_rate = 128000
                _st.layout = "mono"
                _pcm = _np.zeros(_n, dtype=_np.int16)
                _fr = _av.AudioFrame.from_ndarray(
                    _pcm.reshape(1, -1), format="s16", layout="mono")
                _fr.sample_rate = _sr
                for _p in _st.encode(_fr):
                    _out.mux(_p)
                for _p in _st.encode(None):
                    _out.mux(_p)
                _out.close()
                self._enviar(200, _buf.getvalue(), "audio/mpeg")
            except Exception as _exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exc)[:200]}))
        elif ruta == "/musica_sse":
            # SSE: UN stream abierto; el server EMPUJA el pedido apenas llega.
            # Lo que menos bateria gasta: no hay polling ni reconexion.
            try:
                import sys as _ss
                _ss.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import musica3 as _ms
                import time as _ts
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                _ult = None
                _fin = _ts.time() + 300      # 5 min por conexion
                while _ts.time() < _fin:
                    _p = _ms.pendientes(1)
                    _clave = (_p[0].get("t") if _p else None)
                    if _clave != _ult:
                        _ult = _clave
                        _cuerpo = json.dumps({"pendientes": _p}, ensure_ascii=False)
                        self.wfile.write(("data: " + _cuerpo + "\n\n").encode())
                        self.wfile.flush()
                    _ts.sleep(1)
                self.wfile.write(b": fin\n\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as _es:  # noqa: BLE001
                print("  [sse] %r" % (_es,))
        elif ruta == "/musica_esperar":
            # LONG-POLLING: UNA conexion abierta hasta 25 s. Contesta apenas
            # hay un pedido nuevo (o vacio al vencer). Ahorra bateria: el celu
            # deja de hacer miles de requests por hora.
            try:
                import sys as _se
                _se.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import musica3 as _me
                import time as _te
                _t0 = _te.time()
                _visto = _me.pendientes(1)
                _n0 = len(_visto)
                while _te.time() - _t0 < 25:
                    _p = _me.pendientes(1)
                    if len(_p) != _n0 or (_p and _p[0].get("t") != (_visto[0].get("t") if _visto else None)):
                        self._enviar(200, json.dumps({"pendientes": _p},
                                                    ensure_ascii=False))
                        return
                    _te.sleep(0.5)
                self._enviar(200, json.dumps({"pendientes": _me.pendientes(1)},
                                            ensure_ascii=False))
            except Exception as _ee:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ee)[:150]}))
        elif ruta == "/musica_control":
            # CONTROL DIRECTO desde la app (29/11): pausar / seguir / silencio.
            # POR QUE NO `/texto`: ese camino pasa por el modelo y el comando
            # "silencio" podia irse al LLM (que contestaba otra cosa) en vez de
            # ejecutarse. Aca se encola el comando y listo.
            try:
                from urllib.parse import urlparse as _upc, parse_qs as _pqc
                _qc = _pqc(_upc(self.path).query)
                _acc = (_qc.get("accion") or [""])[0].strip().lower()
                import sys as _smc
                _smc.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import musica3 as _msc
                _hecho = ""
                if _acc in ("silencio", "parar", "stop"):
                    _ok, _det = _silenciar_todo_seguro()
                    _msc.encolar_parar(_URL_MUDO)
                    _hecho = "silencio (%s)" % _det
                elif _acc in ("pausa", "pausar"):
                    # El script del celu mira `consulta == "__pausa__"` (no el
                    # comando): es la MISMA via que usa la voz.
                    _msc.encolar_comando("", consulta="__pausa__")
                    _hecho = "pausa"
                elif _acc in ("seguir", "reanudar", "play"):
                    _msc.encolar_comando("", consulta="__reanudar__")
                    _hecho = "seguir"
                elif _acc in ("siguiente", "next"):
                    _msc.encolar_comando("", consulta="__reanudar__")
                    _hecho = "siguiente (reanuda la cola)"
                else:
                    self._enviar(400, json.dumps(
                        {"error": "accion invalida: " + _acc}))
                    return
                self._enviar(200, json.dumps({"ok": True, "hecho": _hecho},
                                             ensure_ascii=False))
            except Exception as _excc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_excc)[:200]}))
        elif ruta == "/musica_ahora":
            # QUE SUENA + LA PLAYLIST, para la app del celular (29/11).
            # Todo sale de datos REALES: el celu reporta el video_id al
            # reproducir, la portada es la miniatura publica de YouTube y la
            # cola es `musica3`. Nada inventado.
            try:
                import sys as _sm2
                _sm2.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import musica3 as _ms2
                _dir2 = os.path.join(BASE_PROYECTO, "voz", "memoria")
                _rep2 = {}
                try:
                    with open(os.path.join(_dir2, "reportes.json"),
                              encoding="utf-8") as _fh2:
                        _rep2 = json.load(_fh2)
                except (OSError, ValueError):
                    _rep2 = {}
                _son = _rep2.get("sonando") or {}
                # "<pos>/<dur>/<pausa>" que reporta el celu.
                _pos = [None, None, False]
                _detp = (_rep2.get("posicion") or {}).get("detalle") or ""
                if "/" in _detp:
                    _pp = _detp.split("/")
                    try:
                        _pos[0] = int(float(_pp[0]))
                        _pos[1] = int(float(_pp[1])) if len(_pp) > 1 else None
                        _pos[2] = (len(_pp) > 2 and _pp[2].strip() == "1")
                    except (ValueError, IndexError):
                        pass
                _vid = ""
                _tit = ""
                _det = (_son.get("detalle") or "")
                if "|" in _det:
                    _vid, _tit = _det.split("|", 1)
                elif _det:
                    _vid = _det
                # La cola real (pendientes + lo ultimo que sono).
                _cola = []
                try:
                    for _it in _ms2.pendientes():
                        _cola.append({"titulo": _it.get("titulo")
                                      or _it.get("consulta") or "",
                                      "video_id": _it.get("video_id") or "",
                                      "estado": _it.get("estado") or ""})
                except Exception:  # noqa: BLE001
                    _cola = []
                _r2 = {
                    "titulo": _tit,
                    "video_id": _vid,
                    # Miniatura OFICIAL de YouTube: es una URL publica, no
                    # necesita clave ni sesion.
                    "portada": ("https://i.ytimg.com/vi/%s/hqdefault.jpg" % _vid
                                if _vid else ""),
                    "portada_hd": ("https://i.ytimg.com/vi/%s/maxresdefault.jpg"
                                   % _vid if _vid else ""),
                    "hace_seg": (int(time.time() - _son["t"])
                                 if _son.get("t") else None),
                    # POSICION REAL del tema (29/11): el celu reporta
                    # "<pos>/<dur>/<pausa>" cada 5 s preguntandole a mpv.
                    "pos": _pos[0], "dur": _pos[1], "pausado_mpv": _pos[2],
                    # CUANDO se reporto esa posicion: la app lo usa para NO
                    # resetear el contador si el reporte es el mismo.
                    "pos_t": (_rep2.get("posicion") or {}).get("t") or 0,
                    "playlist": _cola,
                    # PAUSA = ESTADO, no el ultimo evento (29/11).
                    # El celu reporta bajo la clave "pausa" TANTO "pausado..."
                    # COMO "reanudado...". La app leia ese texto crudo y decia
                    # "en pausa" aunque estuviera sonando. Se interpreta:
                    # solo es pausa si el detalle EMPIEZA con "paus".
                    "pausa": _es_pausa(_rep2.get("pausa") or {}),
                }
                # SI CAMBIO EL TEMA, la pausa vieja NO aplica (29/11): el
                # reporte de "pausa" puede ser de hace 20 minutos. Se compara
                # el timestamp: si el tema empezo DESPUES del ultimo reporte de
                # pausa, esta sonando.
                _t_pausa = (_rep2.get("pausa") or {}).get("t") or 0
                _t_son = (_rep2.get("sonando") or {}).get("t") or 0
                if _r2["pausa"] and _t_son > _t_pausa:
                    _r2["pausa"] = False
                # Si mpv mismo dice que esta pausado, esa es la verdad (es la
                # consulta MAS FRESCA: cada 5 s).
                _t_pos = (_rep2.get("posicion") or {}).get("t") or 0
                if _t_pos > max(_t_pausa, _t_son):
                    _r2["pausa"] = bool(_pos[2])
                self._enviar(200, json.dumps(_r2, ensure_ascii=False))
            except Exception as _exc2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exc2)[:200]}))
        elif ruta == "/reporte":
            # EL CELU REPORTA QUE PASO. Sin esto hay que adivinar: los errores de
            # `am` y de la app se pierden en el telefono. El script del celu pega
            # aca en cada paso y el servidor guarda la ultima por tipo.
            #   GET /reporte?que=<paso>&ok=1|0&detalle=<texto>
            #   GET /reportes  -> todo lo ultimo que reporto el celu
            try:
                from urllib.parse import urlparse as _up2, parse_qs as _pq2
                _q2 = _pq2(_up2(self.path).query)
                _dir = os.path.join(BASE_PROYECTO, "voz", "memoria")
                os.makedirs(_dir, exist_ok=True)
                _f = os.path.join(_dir, "reportes.json")
                try:
                    with open(_f, encoding="utf-8") as _fh:
                        _rep = json.load(_fh)
                except (OSError, ValueError):
                    _rep = {}
                _que = (_q2.get("que") or [""])[0].strip()
                if not _que:
                    self._enviar(200, json.dumps(_rep, ensure_ascii=False))
                    return
                _ok_rep = (_q2.get("ok") or [""])[0] == "1"
                _det_rep = (_q2.get("detalle") or [""])[0][:400]
                _rep[_que] = {"t": time.time(), "ok": _ok_rep,
                              "detalle": _det_rep}
                # SI EL CELU NO PUDO SONAR EL TEMA, se anota para que Vera lo
                # avise en el proximo pedido en vez de prometer de nuevo.
                # (Antes _MUSICA_FALLO se leia pero NUNCA se seteaba: Vera
                # siempre decia "dale, ahi va" aunque no sonara nada.)
                if _que in ("tema", "abrir") and not _ok_rep:
                    try:
                        _MUSICA_FALLO.update({"consulta": _det_rep or "?",
                                             "ts": time.time()})
                    except Exception:  # noqa: BLE001
                        pass
                elif _que in ("tema", "abrir") and _ok_rep:
                    try:
                        _MUSICA_FALLO.update({"consulta": None, "ts": 0.0})
                    except Exception:  # noqa: BLE001
                        pass
                with open(_f, "w", encoding="utf-8") as _fh:
                    json.dump(_rep, _fh, ensure_ascii=False, indent=1)
                self._enviar(200, json.dumps({"ok": True}))
            except Exception as _er:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_er)[:200]}))
        elif ruta == "/musica":
            # La COLA de pedidos de musica. El script del celu (Termux) consulta
            # aca cada pocos segundos y ejecuta lo que hay pendiente.
            #   GET /musica            -> lista de pendientes (JSON)
            #   GET /musica?hecho=<url> -> marca ese comando como ejecutado
            try:
                import sys as _sys
                _sys.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                try:
                    import musica3 as _mus      # mpv (decision 23/11)
                except ImportError:
                    import musica as _mus
                from urllib.parse import urlparse as _up, parse_qs as _pq
                q = _pq(_up(self.path).query)
                hecho = (q.get("hecho") or [""])[0].strip()
                if hecho:
                    n = _mus.marcar_hecho(hecho)
                    self._enviar(200, json.dumps({"ok": True, "marcados": n}))
                    return
                # LATIDO DEL CELU: el celu pega aca cada pocos segundos -> es
                # la senal de que esta VIVO y disponible. Asi Vera sabe si te
                # puede llamar (si no late, el celu esta apagado / sin datos).
                try:
                    import presencia as _pre
                    _pre.latir("musica")
                except Exception:  # noqa: BLE001
                    pass
                _p = _mus.pendientes()
                # El comando va LIMPIO (sin las comillas escapadas del JSON):
                # el script del celu lo ejecuta tal cual con eval.
                for _it in _p:
                    if _it.get("comando"):
                        _it["comando"] = _it["comando"].replace(chr(92) + chr(34), chr(34))
                self._enviar(200, json.dumps({"pendientes": _p}, ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
        elif ruta.startswith("/ringtone/") or ruta.startswith("/tono/"):
            tipo = "audio/ogg" if ruta.endswith(".ogg") else "audio/mpeg"
            try:
                with open(os.path.join(AQUI, ruta.lstrip("/")), "rb") as f:
                    self._enviar(200, f.read(), tipo)
            except OSError:
                self._enviar(404, json.dumps({"error": "no encontre el tono"}))
        elif ruta in ("/oido_gpu.js", "/oido_gpu"):
            # El OIDO por WebGPU (Whisper en el navegador). Se sirve como JS.
            try:
                with open(os.path.join(AQUI, "oido_gpu.js"), "rb") as f:
                    self._enviar(200, f.read(), "text/javascript; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre oido_gpu.js")
        elif ruta == "/vivo":
            # LATIDO explicito del celu (y consulta del estado).
            try:
                import sys as _s3
                _s3.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import presencia as _pre
                from urllib.parse import urlparse as _u3, parse_qs as _q3
                _qy = _q3(_u3(self.path).query)
                if "latir" in _qy:
                    _pre.latir((_qy.get("nota") or [""])[0])
                self._enviar(200, json.dumps(_pre.estado(), ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
        elif ruta == "/pensando":
            # Frase CORTA para avisar que va a pensar (generada, no fija).
            # ?texto=... (lo que dijo el usuario) para dar contexto.
            from urllib.parse import urlparse as _up2, parse_qs as _pq2
            _q = _pq2(_up2(self.path).query)
            _t = (_q.get("texto") or [""])[0].strip()
            # ANTI DISCO RAYADO (01/01): si el cliente pide la frase varias
            # veces seguidas, se contesta VACIO. Leandro escucho 12 veces
            # "dame un segundo que lo pienso" en un mismo pedido.
            global _ULTIMO_AVISO
            _ahora_p = time.time()
            if _ahora_p - float(_ULTIMO_AVISO.get("ts") or 0) < 20:
                _ULTIMO_AVISO["pedidos"] = int(_ULTIMO_AVISO.get("pedidos") or 0) + 1
                print("  [pensando] repetido (%d), no digo nada"
                      % (_ULTIMO_AVISO["pedidos"],))
                _f = ""
            else:
                _f = frase_pensando(_t)
                _ULTIMO_AVISO.update({"ts": _ahora_p, "pedidos": 0})
            self._enviar(200, json.dumps({"frase": _f or ""}, ensure_ascii=False))
        elif ruta == "/saludo":
            # Saludo fresco para cuando atendes la llamada (nada hardcodeado).
            # Si viene ?motivo=..., Vera lo menciona.
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(self.path).query)
            motivo = (q.get("motivo") or [""])[0].strip()
            _mid = (q.get("motivo_id") or [""])[0].strip()
            if not motivo and _mid:
                try:
                    _dm = json.load(open("/workspace/.motivos_llamada.json",
                                         encoding="utf-8"))
                    motivo = str((_dm.get(_mid) or {}).get("motivo") or "").strip()
                except (OSError, ValueError):
                    motivo = ""
            # El motivo ya trae el CONTENIDO concreto (el llamador lo armo con
            # 2 cosas); el saludo lo presenta, no lo reemplaza por una
            # generalidad ni lo copia como si fuera un tema.
            if motivo:
                # 30/12: se DICE EL CONTENIDO, no una frase de resumen. Si el
                # motivo ya es contenido (2 o 3 frases) se dice tal cual; si es
                # un TITULO/consigna se genera el contenido antes de hablar.
                _dicho = motivo
                try:
                    import sys as _sys_s
                    _sys_s.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                    import llamar_contenido as _lc_s
                    if _lc_s.es_consigna(motivo):
                        _dicho = _lc_s.contenido_de(motivo) or motivo
                except Exception as _esl:  # noqa: BLE001
                    print("  [saludo] contenido: %r" % (_esl,))
                _dicho = " ".join(str(_dicho).split()).strip().strip('"')
                if _dicho and _dicho[-1] not in ".!?…":
                    _dicho += "."
                s = (("Hola, ¿cómo estás? " + _dicho)
                     if _dicho else "Hola, ¿qué tal? Decime.")
            else:
                s = saludo_dinamico(motivo) or "Hola, ¿qué tal? Decime."
            self._enviar(200, json.dumps({
                "saludo": s or "Hola, ¿qué tal? Decime.",
                "contexto": _contexto(),
            }))
        elif ruta == "/ping":
            # El "ping" del cron-job.org: levanta lo que se haya caido y responde.
            # Dejo REGISTRO de cada ping (asi se puede verificar que el cronjob
            # llega, y cada cuanto). Antes no dejaba rastro y era adivinanza.
            try:
                import datetime as _dt
                try:
                    from zoneinfo import ZoneInfo
                    _ah = _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
                except Exception:  # noqa: BLE001
                    _ah = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=-3)))
                with open(os.path.join(BASE_PROYECTO, "voz", "pings.log"), "a", encoding="utf-8") as _f:
                    _f.write(_ah.strftime("%Y-%m-%d %H:%M:%S") + "\n")
            except Exception:  # noqa: BLE001
                pass
            try:
                import subprocess as _sp
                _sp.Popen(["bash", os.path.join(BASE_PROYECTO, "vigilante.sh")],
                          stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
                self._enviar(200, json.dumps({"ok": True, "ping": "vigilante lanzado"}))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
        elif ruta in ("/manifest.json", "/sw.js", "/icono.png", "/icono-512.png"):
            # PWA: manifest + service worker + icono -> la pagina es INSTALABLE
            # ("Agregar a inicio") y el permiso de microfono se recuerda por ORIGEN.
            _tipos = {".json": "application/manifest+json",
                      ".js": "text/javascript; charset=utf-8",
                      ".png": "image/png"}
            _ext = os.path.splitext(ruta)[1]
            try:
                with open(os.path.join(AQUI, ruta.lstrip("/")), "rb") as f:
                    self._enviar(200, f.read(), _tipos.get(_ext, "application/octet-stream"))
            except OSError:
                self._enviar(404, json.dumps({"error": "no encontre " + ruta}))
        elif ruta == "/perillas":
            # GUI de perillas de la voz (sliders). Se sirve el HTML.
            try:
                with open(os.path.join(AQUI, "perillas.html"), "rb") as f:
                    self._enviar(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                self._enviar(404, "no encontre perillas.html")
        elif ruta == "/ajustes":
            # Estado actual de las perillas (JSON) para la GUI.
            try:
                import ajustes as _aj
                self._enviar(200, json.dumps({"ajustes": _aj.leer(),
                                              "rangos": _aj.RANGOS,
                                              "nombres": _aj.NOMBRES,
                                              "grupos": _aj.GRUPOS,
                                              "def": _aj._DEF},
                                             ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
        elif ruta == "/mi_voz":
            # Las CONCLUSIONES que los goldfish sacaron de MI voz (reglas por silaba).
            try:
                import perfil_voz as _pv
                self._enviar(200, json.dumps({"perfil": _pv.perfil_promedio(),
                                              "reglas": _pv.reglas_silabas(),
                                              "palabras": _pv.reglas_palabras()},
                                             ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
        elif ruta == "/imitar":
            # EL GOLDFISH ABSTRAE LIBREMENTE la receta de imitar tu voz (sin
            # formulas hardcodeadas) y la guarda. Devuelve reglas + receta.
            try:
                import perfil_voz as _pv
                out = _pv.receta_voz()
                # guardo tambien las reglas como leccion.
                try:
                    import mejora as _mej
                    _mej._agregar_leccion("\n".join(
                        f"- (Receta de MI voz) {r}" for r in out.get("reglas", [])))
                except Exception:  # noqa: BLE001
                    pass
                self._enviar(200, json.dumps(out, ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
        elif ruta == "/espectro":
            # La envolvente espectral ACTUAL + la ONDA (osciloscopio) de la frase.
            # ?texto=...  frase a sintetizar
            # ?armonicos=N  cuantos armonicos graficar (bandas del espectro)
            # ?puntos=N   cuantos puntos de la onda en el tiempo
            try:
                from urllib.parse import urlparse as _up, parse_qs as _pq
                q = _pq(_up(self.path).query)
                txt = (q.get("texto") or [""])[0].strip()
                n_arm = int((q.get("armonicos") or ["24"])[0])
                n_arm = max(4, min(64, n_arm))
                n_pts = int((q.get("puntos") or ["600"])[0])
                n_pts = max(100, min(2000, n_pts))
                aj = _ajustes()
                esp = aj.get("espectro") or None
                # reescalo la envolvente al nro de armonicos pedido (interpola).
                puntos = _espectro_actual(esp)
                if not esp:
                    puntos = [{"hz": int(c), "db": 0.0}
                              for c in _bandas_log(n_arm)]
                elif len(esp) != n_arm:
                    import numpy as _np
                    xs = _np.linspace(0, 1, len(esp))
                    ys = _np.interp(_np.linspace(0, 1, n_arm), xs,
                                    [float(x) for x in esp])
                    puntos = [{"hz": int(c), "db": round(float(v), 1)}
                              for c, v in zip(_bandas_log(n_arm), ys)]
                out = {"puntos": puntos, "on": aj.get("espectro_on", 1),
                       "armonicos": n_arm}
                if txt:
                    try:
                        import numpy as _np, io as _io, wave as _w
                        wav = sintetizar_edge(txt)
                        if wav:
                            w2 = _w.open(_io.BytesIO(wav))
                            a = _np.frombuffer(w2.readframes(w2.getnframes()),
                                               dtype=_np.int16).astype(_np.float32) / 32768.0
                            # OSCILOSCOPIO: recorto la onda a n_pts (promediando
                            # para que no se vea como ruido denso).
                            if len(a) > n_pts:
                                k = len(a) // n_pts
                                a2 = a[:k * n_pts].reshape(n_pts, k).mean(axis=1)
                            else:
                                a2 = a
                            mx = float(_np.abs(a2).max()) or 1.0
                            out["onda"] = [round(float(x) / mx, 3) for x in a2]
                            # ESPECTRO: promedio por banda log -> barras.
                            spec = _np.abs(_np.fft.rfft(a))
                            fr = _np.fft.rfftfreq(len(a), 1.0 / 22050)
                            centros = _bandas_log(n_arm)
                            barras = []
                            for i, c in enumerate(centros):
                                lo = centros[i - 1] if i > 0 else c * 0.7
                                hi = centros[i + 1] if i < len(centros) - 1 else c * 1.4
                                m = (fr >= lo) & (fr < hi)
                                v = float(spec[m].mean()) if m.any() else 0.0
                                barras.append(v)
                            mxb = max(barras) or 1.0
                            out["barras"] = [round(b / mxb, 3) for b in barras]
                    except Exception as _ee:  # noqa: BLE001
                        out["error_espectro"] = str(_ee)
                self._enviar(200, json.dumps(out, ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
        elif ruta == "/voz_estado":
            # Que la GUI (y cualquiera) vea como esta la voz ahora.
            self._enviar(200, json.dumps({"estado": _estado_voz(),
                                          "imitador": _ajustes().get("imitador", 0)},
                                         ensure_ascii=False))
        elif ruta == "/audio_url":
            # URL DE AUDIO DIRECTA para que la PWA la reproduzca ELLA MISMA.
            # Con esto la APK de Vera suena sola: no hace falta Termux ni
            # Levyra ni ninguna otra app.
            # OJO: la URL de googlevideo va firmada con la IP del que la pide.
            # Se probo que el server la resuelve bien (el celu la usa tal cual
            # y anda); si alguna vez da 403, se cae al <audio> del celular.
            try:
                from urllib.parse import urlparse as _ua, parse_qs as _qa
                _q_ = _qa(_ua(self.path).query)
                _cons = (_q_.get("q") or [""])[0].strip()
                # `v=<videoId>`: el TELEFONO ya busco (tiene sesion) y mando el
                # id de la CANCION. Aca solo se resuelve la URL de audio.
                _vid = (_q_.get("v") or [""])[0].strip()
                if not _cons and not _vid:
                    self._enviar(400, json.dumps({"error": "falta q o v"}))
                    return
                import sys as _sa
                _sa.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import musica_directa as _md
                if _vid:
                    _r = _md.url_directa("https://music.youtube.com/watch?v=" + _vid)
                else:
                    _r = _md.url_directa(_cons)
                _url = _r[0] if isinstance(_r, tuple) else _r
                _tit = _r[1] if isinstance(_r, tuple) and len(_r) > 1 else ""
                if not _url:
                    self._enviar(404, json.dumps({"error": "no encontre el tema"}))
                    return
                self._enviar(200, json.dumps({"url": _url, "titulo": _tit or _cons},
                                             ensure_ascii=False))
            except Exception as _ea:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ea)[:200]}))
        elif ruta == "/apk_version":
            # QUE VERSION DE APK HAY PUBLICADA (01/01): la pagina la compara
            # con la instalada y avisa si quedo vieja.
            try:
                _v = ""
                try:
                    with open(os.path.join(BASE_PROYECTO, "apk",
                                           "version.txt"),
                              encoding="utf-8") as _fv:
                        _v = _fv.read().strip()
                except OSError:
                    _v = ""
                self._enviar(200, json.dumps({"version": _v},
                                             ensure_ascii=False))
            except Exception as _eV:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_eV)[:120]}))
        elif ruta == "/llamar_ahora":
            # "LLAMO YO": SOLO ABRIR LA APP (01/01).
            # Leandro: *"cuando llamo me llama en lugar de entrar"*. O sea: NO
            # hay que mandarle el ring (eso es cuando llama Vera), solo dejar
            # la marca para que su servicio abra la app sola. Cero clics.
            try:
                _mot = ""
                try:
                    with open("/workspace/.llamada_pendiente.json",
                              encoding="utf-8") as _fa:
                        _mot = (json.load(_fa).get("motivo") or "").strip()
                except (OSError, ValueError):
                    _mot = ""
                with open("/workspace/.llamada_pendiente.json", "w",
                          encoding="utf-8") as _fb:
                    json.dump({"ts": time.time(), "motivo": _mot}, _fb,
                              ensure_ascii=False)
                print("  [abrir_app] marca puesta (sin ring)", flush=True)
                self._enviar(200, json.dumps({"ok": True}))
            except Exception as _eLA:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_eLA)[:150]}))
        elif ruta in ("/radio_sonando", "/radio_pedir", "/radio_skip"):
            # CONTROL DEL DJ (01/01): pedir / ver que suena / saltear.
            try:
                _acc = {"/radio_sonando": "sonando",
                        "/radio_pedir": "pedir",
                        "/radio_skip": "saltear"}[ruta]
                _txt = ""
                if _acc == "pedir":
                    try:
                        _txt = (datos.get("text") or datos.get("texto")
                                or "") if isinstance(datos, dict) else ""
                    except Exception:  # noqa: BLE001
                        _txt = ""
                    if not _txt:
                        from urllib.parse import (urlparse as _urq,
                                                 parse_qs as _pqq)
                        _qq = _pqq(_urq(self.path).query)
                        _txt = (_qq.get("text") or _qq.get("q")
                                or [""])[0]
                self._enviar(200, json.dumps(
                    _radio_subwave(_acc, _txt), ensure_ascii=False))
            except Exception as _eR:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_eR)[:150]}))
        elif ruta == "/celu":
            # CONTROL DEL CELU SIN TERMUX (01/01): la APK pregunta que hacer
            # (tocar, escribir, abrir app, volver) y reporta el resultado.
            # Vera encola con POST /celu {"cmd": "..."}.
            try:
                from urllib.parse import (urlparse as _urc,
                                         parse_qs as _pqc)
                _qc = _pqc(_urc(self.path).query)
                _hecho = (_qc.get("hecho") or [""])[0]
                if _hecho:
                    _CELU.update({"cmd": "", "resultado": _hecho[:300],
                                  "rts": time.time()})
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                # ENCOLAR desde el agente: /celu?cmd=pantalla
                _nuevo = (_qc.get("cmd") or [""])[0].strip()
                if _nuevo:
                    # LIMPIAR EL RESULTADO ANTERIOR: si no, se lee el de la
                    # orden previa (paso real: devolvio el "ok" de abrir).
                    _CELU.update({"cmd": _nuevo[:200], "ts": time.time(),
                                  "resultado": "", "rts": 0.0})
                    self._enviar(200, json.dumps({"ok": True,
                                                 "encolado": _nuevo[:200]},
                                                ensure_ascii=False))
                    return
                _cmd = (_CELU.get("cmd") or "").strip()
                _edad = time.time() - float(_CELU.get("ts") or 0)
                if _cmd and _edad < 60:
                    self._enviar(200, json.dumps({"cmd": _cmd},
                                                 ensure_ascii=False))
                else:
                    self._enviar(200, json.dumps({"cmd": ""}))
            except Exception as _eC:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_eC)[:150]}))
        elif ruta == "/celu_resultado":
            self._enviar(200, json.dumps(
                {"resultado": _CELU.get("resultado") or "",
                 "hace": int(time.time() - float(_CELU.get("rts") or 0))},
                ensure_ascii=False))
        elif ruta == "/llamada_pendiente":
            # LA APK PREGUNTA SI ESTA SONANDO UNA LLAMADA (01/01): si hay una
            # reciente, el servicio de fondo abre la app sola (sin link).
            try:
                from urllib.parse import urlparse as _upl, parse_qs as _pql
                _ql = _pql(_upl(self.path).query)
                if (_ql.get("hecho") or [""])[0] == "1":
                    try:
                        os.remove("/workspace/.llamada_pendiente.json")
                    except OSError:
                        pass
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                _d = {}
                try:
                    with open("/workspace/.llamada_pendiente.json",
                              encoding="utf-8") as _fl:
                        _d = json.load(_fl)
                except (OSError, ValueError):
                    _d = {}
                _edad = time.time() - float(_d.get("ts") or 0)
                _hay = bool(_d) and _edad < 120
                self._enviar(200, json.dumps(
                    {"pendiente": _hay, "edad": int(_edad),
                     "motivo": (_d.get("motivo") or "") if _hay else ""},
                    ensure_ascii=False))
            except Exception as _eL:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_eL)[:150]}))
        elif ruta == "/control":
            # La PWA pregunta si hay una orden de pausa/silencio pendiente.
            #   GET /control            -> {"accion": "pausa"|"silencio"|""}
            #   GET /control?hecho=1    -> la PWA ya la ejecuto, se limpia
            try:
                from urllib.parse import urlparse as _uc, parse_qs as _qc
                _qcc = _qc(_uc(self.path).query)
                if (_qcc.get("hecho") or [""])[0]:
                    _CONTROL_PEND.update({"accion": "", "ts": 0.0})
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                import time as _tcc
                # NO VENCE (01/01): antes la orden caducaba a los 15 s, asi que si
                # el celu no estaba polleando (pantalla apagada, sin red, Doze) el
                # stop se perdia y quedaba "esperando" para siempre. Ahora espera
                # 6 h hasta que el celu la levante (o la pise otra orden).
                _fresco = (_tcc.time() - float(_CONTROL_PEND.get("ts") or 0)) < 21600
                self._enviar(200, json.dumps({
                    "accion": _CONTROL_PEND.get("accion") if _fresco else ""
                }))
            except Exception as _ec:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ec)[:150]}))
        elif ruta == "/directa_pedido":
            #   POST?no: GET /directa_pedido            -> que hay que resolver
            #            GET /directa_pedido?v=<id>      -> pido que lo resuelvan
            try:
                from urllib.parse import urlparse as _ud, parse_qs as _qd
                _qd_ = _qd(_ud(self.path).query)
                _v = (_qd_.get("v") or [""])[0].strip()
                import time as _tdd
                if _v:
                    _DIR_PEDIDO.update({"video_id": _v, "ts": _tdd.time()})
                    self._enviar(200, json.dumps({"ok": True}))
                    return
                _fresco = (_tdd.time() - float(_DIR_PEDIDO.get("ts") or 0)) < 180
                self._enviar(200, json.dumps({
                    "video_id": _DIR_PEDIDO.get("video_id") if _fresco else None
                }))
            except Exception as _ed2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ed2)[:150]}))
        elif ruta == "/version_pwa":
            # Marca de version del HTML, para saber si el celu tiene el codigo
            # nuevo o una copia vieja (el cache del navegador es dificil de ver
            # a la distancia; esto lo hace comprobable en un GET).
            try:
                _ruta = os.path.join(AQUI, "index.html")
                _m = os.path.getmtime(_ruta)
                _n = os.path.getsize(_ruta)
                self._enviar(200, json.dumps({
                    "mtime": _m, "bytes": _n,
                    "tiene_audio": True,
                }))
            except OSError as _ev:
                self._enviar(404, json.dumps({"error": str(_ev)}))
        elif ruta == "/salud":
            # La conversacion del agente puede ROTAR sola cuando se le llena el
            # contexto (ver tgbot/agente_conv.py). Se publica cual esta activa
            # para poder abrir SU chat: si Leandro mira la vieja, ve el historial
            # pero sus pedidos nuevos aparecen en la nueva.
            try:
                import sys as _sag
                _sag.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import agente_conv as _agc
                _agente_conv = _agc.actual()
            except Exception:  # noqa: BLE001
                _agente_conv = ""
            self._enviar(200, json.dumps({
                "ok": True,
                "cerebro": True, "ollama": OLLAMA_MODELO, "cascada": "openhands(chat)->agente(openhands-deepseek)->nvidia->llm7->ollama->openrouter",
                # El flag tiene que reflejar el motor REAL: con VOZ_MOTOR=edge
                # (el default) la voz sale de edge-tts y NO necesita el .onnx de
                # Piper. Mirar solo VOZ_PATH hacia que la PWA dijera "sin voz"
                # mientras Vera hablaba.
                "voz": _voz_disponible(),
                "oido": "whisper-local",
                "cadencia": _resumen_cadencia(),
                "voz_motor": ("edge" if os.environ.get("VOZ_MOTOR", "edge") == "edge"
                              else "piper-local"),
                "agente_cerebro": _cerebros_agente()[0]["model"],
                "agente_conv": _agente_conv,
                # LA IA TIENE QUE DAR CUENTA DE ESTO (pedido de Leandro: *"la ia
                # tiene que dar cuenta de eso"*): si la universidad de goldfish
                # esta activa y cuantos temas estudio. Antes habia que leer
                # universidad.estado a mano y no se sabia si estaba prendida.
                "universidad": _estado_universidad(),
            }))
        else:
            self._enviar(404, json.dumps({"error": "no existe"}))

    def _cuerpo_json(self):
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(largo).decode("utf-8", "replace") or "{}")
        except (ValueError, OSError):
            return {}

    def do_POST(self):
        self._log_pedido("POST")
        ruta = self.path.split("?")[0]

        # /oido va PRIMERO: recibe WAV crudo, no JSON.
        if ruta == "/oido_parcial":
            # TRANSCRIPCION SIMULTANEA: el celu manda el audio GRABADO HASTA
            # AHORA y le devuelvo el texto al toque (sin auditoria ni perfil,
            # para que sea rapido). Asi el texto se ve MIENTRAS habla.
            try:
                largo = int(self.headers.get("Content-Length") or 0)
                wav = self.rfile.read(largo)
            except (ValueError, OSError):
                wav = b""
            txt = ""
            # OJO: con audio MUY CORTO Whisper INVENTA ("gracias por ver el
            # video"...). Solo transcribo si hay >= ~0.6s de audio real.
            if len(wav) >= 4000:
                try:
                    txt = transcribir_rapido(wav) or ""
                except Exception as exc:  # noqa: BLE001
                    log(f"parcial fallo: {exc!r}")
                if txt and _es_alucinacion(txt):
                    txt = ""
            self._enviar(200, json.dumps({"texto": txt}, ensure_ascii=False))
            return
        if ruta == "/oido":
            try:
                largo = int(self.headers.get("Content-Length") or 0)
                wav = self.rfile.read(largo)
            except (ValueError, OSError):
                wav = b""
            if len(wav) < 100:
                self._enviar(400, json.dumps({"error": "audio vacio"}))
                return
            # Saco el PERFIL de la voz del usuario (dB, ritmo, armonicos) de
            # cada charla, para aprender como habla. Con tope, no llena.
            try:
                import perfil_voz as _pv
                # Un archivo POR PEDIDO: el analisis ahora va en un hilo y dos
                # frases seguidas se pisaban el mismo /tmp/oido_perfil.bin.
                _audtmp = "/tmp/oido_perfil_%d.bin" % int(time.time() * 1000)
                open(_audtmp, "wb").write(wav)
                # El ritmo necesita las PALABRAS: analizo DESPUES de transcribir.
                _perfil_pendiente = _audtmp
            except Exception as exc:  # noqa: BLE001
                log(f"perfil: no pude guardar el audio ({exc!r})")
                _perfil_pendiente = None
            try:
                # OIDO + GOLDFISH AUDITIVO: dos escuchas; si el oido "escucho
                # cualquiera", el panel lo rectifica antes de contestar.
                transcripcion, _aud = transcribir_con_auditoria(wav, historial=None)
            except Exception as exc:  # noqa: BLE001
                log(f"oido fallo: {exc!r}")
                transcripcion = None
            # PERFIL DE VOZ EN SEGUNDO PLANO: el analisis (dB, ritmo, silabas,
            # reglas) no hace falta para contestar y le sumaba segundos a cada
            # frase. Va en un hilo, despues de responder.
            if _perfil_pendiente:
                import threading as _th
                _th.Thread(target=_perfilar_en_segundo_plano,
                           args=(_perfil_pendiente, transcripcion),
                           daemon=True).start()
            # Sin voz -> devuelvo vacio (no error): el celu sigue escuchando.
            self._enviar(200, json.dumps({"texto": transcripcion or ""}))
            return

        datos = self._cuerpo_json()
        # /ajustes NO necesita texto: guarda las perillas de la voz.
        if ruta == "/ajustes":
            try:
                import ajustes as _aj
                d = _aj.guardar(datos.get("ajustes") or datos)
                self._enviar(200, json.dumps({"ok": True, "ajustes": d},
                                             ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
            return
        # /imitar NO necesita texto: el goldfish abstrae la receta de tu voz.
        if ruta == "/imitar":
            try:
                import perfil_voz as _pv
                out = _pv.receta_voz()
                try:
                    import mejora as _mej
                    _mej._agregar_leccion("\n".join(
                        f"- (Receta de MI voz) {r}" for r in out.get("reglas", [])))
                except Exception:  # noqa: BLE001
                    pass
                self._enviar(200, json.dumps(out, ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(exc)}))
            return
        elif ruta in ("/mapa", "/buscar", "/quehacer", "/estudiar",
                      "/saber", "/musica_poner", "/silencio"):
            # HERRAMIENTAS PARA EL AGENTE GENERAL (mismo mecanismo que la
            # agenda: el agente corre comandos y usa la SALIDA real).
            # Estos endpoints son los que el agente llama por curl.
            try:
                import sys as _sh
                _sh.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                _r = {}
                if ruta == "/mapa":
                    # MISMO CAMINO QUE EL GET (08/12). Antes el POST usaba
                    # `pistas()`, que devuelve un texto generico: SIN km, SIN
                    # auto y SIN transporte publico. El agente llama por POST,
                    # asi que contestaba "no devolvio lineas de subte" con el
                    # GET funcionando perfecto (bug real: "obelisco a retiro").
                    import mapas as _mp
                    _t = (datos.get("texto") or "").strip()
                    _r = {"datos": _datos_mapa(_t)}
                    # LA HERRAMIENTA ABRE EL MAPA: el agente decidio calcular
                    # una ruta, asi que el pedido queda pendiente para la PWA.
                    # Antes lo abria una REGLA de palabras en el servidor.
                    try:
                        _u_m, _c_m = _abrir_mapa(_t)
                        if _u_m:
                            _MAP_PEND.update({"url": _u_m, "q": _c_m,
                                              "ts": time.time()})
                    except Exception:  # noqa: BLE001
                        pass
                elif ruta == "/quehacer":
                    import mapas as _mp
                    _t = (datos.get("texto") or "").strip()
                    _r = {"datos": _mp.que_hacer(_t) or ""}
                elif ruta == "/buscar":
                    import cerebro as _cb
                    _q = (datos.get("q") or datos.get("texto") or "").strip()
                    _r = {"resultados": _cb.buscar_web(_q) or ""}
                elif ruta == "/estudiar":
                    # HERRAMIENTA DEL AGENTE: el agente manda el pedido, los
                    # goldfish estudian CON LA WEB y devuelve la RESPUESTA
                    # armada (no el volcado crudo del buscador).
                    import universidad as _un
                    _tema = (datos.get("tema") or datos.get("texto") or "").strip()
                    _rp = _un.estudiar_para_responder(_tema)
                    _r = {"departamento": _un.depto_de(_tema),
                          "facultad": _un.titulo(_un.depto_de(_tema)),
                          "tema": _rp.get("tema") or _tema,
                          "respuesta": _rp.get("respuesta") or "",
                          "hechos": (_rp.get("hechos") or [])[:6]}
                elif ruta == "/saber":
                    import universidad as _un
                    from urllib.parse import urlparse as _up, parse_qs as _pq
                    _q = _pq(_up(self.path).query)
                    _tema = (_q.get("tema") or [""])[0]
                    _r = {"apuntes": _un.apuntes_para(_tema or "general")[:8]}
                elif ruta == "/musica_poner":
                    _ped = (datos.get("pedido") or "").strip()
                    _msg, _ok, _org = _musica_encolar_seguro(_ped, datos)
                    _r = {"mensaje": _msg, "ok": bool(_ok), "origen": _org,
                          # la consulta limpia: la app la usa para buscar en
                          # Levyra cuando origen == "app"
                          "consulta": _ped}
                elif ruta == "/silencio":
                    _ok, _det = _silenciar_todo_seguro()
                    # BOTON DE STOP DEL PWA (01/01): misma orden que decir
                    # "silencio" por voz, para que la APK pare y vuelva a 0.0.
                    _marcar_control("silencio")
                    _r = {"ok": bool(_ok), "detalle": _det}
                self._enviar(200, json.dumps(_r, ensure_ascii=False))
            except Exception as _exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exc)[:300]}))
        elif ruta == "/generar_tema":
            # PROMPT DESDE LA PAGINA: la IA compone un tema nuevo con el pedido
            # del usuario y lo deja en la biblioteca de la radio.
            try:
                _texto = (datos.get("texto") or datos.get("prompt") or "").strip()
                if not _texto:
                    self._enviar(400, json.dumps({"error": "falta el prompt"}))
                    return
                import sys as _sgm
                _sgm.path.insert(0, "/workspace")
                import radio_vibe as _rvm
                _rec = _rvm.receta_ia(_texto)
                if not _rec:
                    _rec = _rvm.receta_random()
                    _rec["titulo"] = _texto[:60]
                _arch = _rvm.guardar(_rec, "/workspace/subwave/musica")
                _okr = _rvm.rescan()
                self._enviar(200, json.dumps({
                    "ok": True, "titulo": _rec.get("titulo"),
                    "archivo": os.path.basename(_arch), "rescan": _okr,
                }, ensure_ascii=False))
            except Exception as _egt:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_egt)[:300]}))
        elif ruta == "/generar_playlist":
            # VIBECODING DE LA PLAYLIST (15/12): Leandro: *"en lugar de elegir
            # tema de musica, que pueda elegir por vibecoding la playlist que se
            # va a auto generar radio"*. El texto es la VIBRA; la playlist se
            # arma en segundo plano (N temas) y la pagina sigue el progreso por
            # /playlist_estado. Responde al toque, no cuelga el pedido.
            try:
                _vibe = (datos.get("texto") or datos.get("vibe")
                         or datos.get("prompt") or "").strip()
                _n = int(datos.get("n") or 8)
                _auto = bool(datos.get("auto"))
                import sys as _sgpl2
                _sgpl2.path.insert(0, BASE_PROYECTO)
                import radio_playlist as _rpl2
                _rp = _rpl2.arrancar(_vibe, _n, _auto)
                self._enviar(200, json.dumps(_rp, ensure_ascii=False))
            except Exception as _epl2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_epl2)[:300]}))
        elif ruta == "/generar_cola":
            # COLA PARA LEVYRA (15/12): la IA arma la lista de temas y el celu
            # los va pasando (Levyra no tiene extra de cola: ver radio_levyra).
            try:
                _vc = (datos.get("texto") or datos.get("vibe") or "").strip()
                _nc = int(datos.get("n") or 10)
                import sys as _sgc2
                _sgc2.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlv2
                _rc2 = _rlv2.armar_async(_vc, _nc)
                self._enviar(200, json.dumps(_rc2, ensure_ascii=False))
            except Exception as _ecl2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ecl2)[:300]}))
        elif ruta == "/latido":
            # PRESENCIA (27/12): la app dice si esta en primer plano.
            try:
                import sys as _sgl
                _sgl.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rll
                _rll.reportar_cliente(bool(datos.get("visible")))
                self._enviar(200, json.dumps({"ok": True}))
            except Exception as _ell:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ell)[:150]}))
            return
        elif ruta == "/now_playing":
            # El celular publica que esta sonando (Levyra, Jango, lo que sea).
            try:
                _npt = str(datos.get("titulo") or "").strip()
                # SIN TITULO = solo aviso de "suena/no suena": no se pisa lo
                # que muestra /ahora.
                if _npt or datos.get("app"):
                    _NOW.update({
                        "app": str(datos.get("app") or "")[:60],
                        "titulo": _npt[:120],
                        "artista": str(datos.get("artista") or "")[:120],
                        "ts": time.time()})
                # ACK / SALTEO (23/12): el aviso es la unica verdad de lo que
                # suena. Si es el tema en vuelo se renueva el vencimiento; si es
                # otro de la tanda, ese pasa a estar en vuelo.
                try:
                    import sys as _sgn
                    _sgn.path.insert(0, BASE_PROYECTO)
                    import radio_levyra as _rln
                    # EL SERVER SE GUIA POR "PLAYING" (23/12): el celular dice
                    # si hay musica sonando (isMusicActive / media session) y,
                    # si manda la posicion, se recalcula el fin del tema (mover
                    # la barra). Sin esto el server adivinaba por reloj.
                    if "suena" in datos:
                        _rln.reportar_sonando(datos.get("suena"),
                                              datos.get("pos"),
                                              datos.get("dur"))
                    if datos.get("suena") is False:
                        # TERMINO LA LISTA: entrego la tanda preparada
                        try:
                            _rln.entregar_siguiente()
                        except Exception:  # noqa: BLE001
                            pass
                    _vrn = _rln.confirmar(_npt)
                    if _vrn == "ajeno":
                        # 27/12: Levyra se fue a SU radio. Se deja constancia;
                        # corregir_ajeno() esta APAGADO por defecto (marcaba
                        # como ajeno temas propios y reiniciaba la lista).
                        try:
                            with open("/tmp/levyra_ajenos.log", "a",
                                      encoding="utf-8") as _faj:
                                print("%s %s" % (time.strftime("%F %T"),
                                                 _npt[:90]), file=_faj)
                        except Exception:  # noqa: BLE001
                            pass
                        print("  [cola] AJENO: %r no es de la tanda"
                              % (_npt[:40],), flush=True)
                        try:
                            # BORRAR lo que mando Levyra (pedido 27/12): no queda en la lista.
                            _rln.borrar_ajeno(_npt)
                            if _rln.entregar_siguiente():
                                print("  [cola] sono un tema ajeno: entrego"
                                      " la tanda siguiente de Vera", flush=True)
                        except Exception:  # noqa: BLE001
                            pass
                    if _vrn != "mismo":
                        print("  [cola] now_playing %r -> %s"
                              % (_npt[:40], _vrn), flush=True)
                except Exception as _ecn:  # noqa: BLE001
                    print("  [cola] no pude confirmar: %r" % (_ecn,), flush=True)
                self._enviar(200, json.dumps({"ok": True}))
            except Exception as _enp2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_enp2)[:150]}))
        elif ruta == "/intent_levyra":
            try:
                _ti = str(datos.get("tipo") or "tema").strip()
                _tx = str(datos.get("texto") or "").strip()
                if not _tx:
                    self._enviar(400, json.dumps({"error": "falta texto"}))
                    return
                _INTENTS.append({"tipo": _ti, "texto": _tx})
                self._enviar(200, json.dumps({"ok": True,
                                              "pendientes": len(_INTENTS)}))
            except Exception as _ei2:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ei2)[:150]}))
        elif ruta == "/cola_siguiente":
            # EL PROXIMO TEMA (23/12): el cliente lo pide cuando se le termino
            # el que tenia, asi que el pedido ES el aviso de que el anterior
            # termino: se cierra el vuelo y se entrega el siguiente.
            try:
                import sys as _sgs
                _sgs.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rls
                _rs = _rls.avanzar()
                try:
                    if _rs.get("ok") and _rs.get("q"):
                        _NOW.update({"app": "Vera -> Levyra",
                                     "titulo": _rs["q"], "artista": "",
                                     "ts": time.time()})
                except Exception:  # noqa: BLE001
                    pass
                self._enviar(200, json.dumps(_rs, ensure_ascii=False))
            except Exception as _es:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_es)[:200]}))
        elif ruta == "/log_cliente":
            # LOG DEL CELU: sirve para ver que pasa del lado de la PWA (puente
            # que falta, cola enviada, etc.) sin tener que mirar el logcat.
            try:
                _m = str(datos.get("msg") or "")[:300]
                with open("/tmp/cliente.log", "a", encoding="utf-8") as _f:
                    _f.write("%s  %s\n" % (time.strftime("%H:%M:%S"), _m))
                self._enviar(200, json.dumps({"ok": True}))
            except Exception as _elc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_elc)[:120]}))
        elif ruta == "/saltear":
            # SALTEAR A MANO (23/12): por voz ("poneme otro") o desde el panel.
            try:
                import sys as _sgsj
                _sgsj.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlsj
                self._enviar(200, json.dumps(_rlsj.saltear(),
                                             ensure_ascii=False))
            except Exception as _esj:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_esj)[:200]}))
        elif ruta == "/cola_mas":
            # LA RADIO SIGUE: cuando la cola de Levyra se termina, se piden mas
            # temas de la misma vibra (Leandro: *"que siga encontrando temas con
            # ese prompt cuando completa esos temas"*).
            try:
                _nm = int(datos.get("n") or 6)
                import sys as _sgm2
                _sgm2.path.insert(0, BASE_PROYECTO)
                import radio_levyra as _rlv4
                _rm = _rlv4.mas_async(_nm)
                self._enviar(200, json.dumps(_rm, ensure_ascii=False))
            except Exception as _ecm:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_ecm)[:300]}))
        elif ruta == "/playlist_parar":
            try:
                import sys as _sgpl3
                _sgpl3.path.insert(0, BASE_PROYECTO)
                import radio_playlist as _rpl3
                self._enviar(200, json.dumps(_rpl3.parar(), ensure_ascii=False))
            except Exception as _epl3:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_epl3)[:200]}))
        elif ruta == "/eco":
            # ARBITRO DE ECO CON IA. El cliente lo llama cuando su heuristico
            # duda (eco deformado por el ASR). Ver arbitrar_eco().
            try:
                _d = (datos.get("dicho_ia") or "").strip()
                _o = (datos.get("oido") or "").strip()
                _v = arbitrar_eco(_d, _o)
                self._enviar(200, json.dumps({"veredicto": _v}))
            except Exception as _exc:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_exc)[:200]}))
        elif ruta == "/decir":
            # La lectura del JSON va ACA: antes estaba solo en /texto_stream,
            # que esta mas abajo -> NameError y la voz salia muda.
            texto = (datos.get("texto") or "").strip()
            if not texto:
                self._enviar(400, json.dumps({"error": "falta texto"}))
                return
            wav = None
            # 1) edge-tts: voz ARGENTINA real (Tomas/Elena), gratis, ~0.4s.
            if os.environ.get("VOZ_MOTOR", "edge") == "edge":
                try:
                    wav = sintetizar_edge(texto)
                except Exception as exc:  # noqa: BLE001
                    print(f"edge fallo: {exc!r}")
            # 2) Respaldo: Piper (con efecto ronco si VOZ_RONCA=1).
            if not wav:
                try:
                    wav = sintetizar(texto)
                except Exception as exc:  # noqa: BLE001
                    print(f"piper fallo: {exc!r}")
                    wav = None
            if not wav:
                self._enviar(502, json.dumps({"error": "la voz no responde"}))
                return
            self._enviar(200, wav, "audio/wav")
        elif ruta == "/revisar":
            # GOLDFISH REVISOR: toma lo que Vera YA DIJO y lo revisa con ojos
            # frescos. Si encuentra algo real, devuelve la version CORREGIDA y
            # las criticas; si no, `corregida` vacio (el cliente no cambia nada).
            _txt = (datos.get("texto") or "").strip()
            _resp = (datos.get("respuesta") or "").strip()
            _nueva, _crit = _resp, []
            if _txt and _resp:
                try:
                    import sys as _sr
                    _sr.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                    import egm as _eg
                    _nueva, _crit = _eg.revisar(_txt, _resp)
                except Exception as exc:  # noqa: BLE001
                    print(f"  [revisar] fallo: {exc!r}")
            _nueva = (_nueva or "").strip()
            _cambio = bool(_nueva) and _nueva != _resp
            if _cambio:
                log(f"🐠 goldfish reviso: {len(_crit)} critica(s)")
            self._enviar(200, json.dumps({
                "corregida": _nueva if _cambio else "",
                "criticas": _crit,
            }, ensure_ascii=False))
        elif ruta == "/diario":
            # MEMORIA COMPARTIDA: los ultimos turnos del diario (los escriben
            # TODOS los canales: voz, app, telegram, llamada).
            _n = 25
            try:
                from urllib.parse import urlparse as _up3, parse_qs as _pq3
                _n = int((_pq3(_up3(self.path).query).get("n") or ["25"])[0])
            except Exception:  # noqa: BLE001
                pass
            _t = []
            try:
                import sys as _sd
                _sd.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import cerebro as _ce
                _t = _ce.leer_diario(_n)
            except Exception as exc:  # noqa: BLE001
                print(f"  [diario] {exc!r}")
            self._enviar(200, json.dumps({"turnos": _t}, ensure_ascii=False))
        elif ruta == "/leyes":
            # DESCUBRIR LEYES a pedido (agenda u otro modulo).
            _t = (datos.get("tema") or "").strip()
            _out = "falta tema"
            try:
                import sys as _sly
                _sly.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import leyes as _ly
                if _t:
                    _out = _ly.render(_ly.descubrir(_t, n_paneles=int(datos.get("n_paneles") or 2),
                                                   n_equipo=int(datos.get("n_equipo") or 3)))
            except Exception as _ely:  # noqa: BLE001
                _out = f"leyes fallo: {_ely!r}"
            self._enviar(200, json.dumps({"texto": _out}, ensure_ascii=False))
        elif ruta == "/swarm":
            # SWARM a pedido (la agenda u otro modulo lo pide por HTTP).
            _p = (datos.get("pedido") or "").strip()
            _n = int(datos.get("n") or 3)
            _out = ""
            try:
                import sys as _ssw
                _ssw.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import swarm as _swm
                _out = _swm.render(_swm.swarm(_p, n=_n)) if _p else "falta pedido"
            except Exception as _esw:  # noqa: BLE001
                _out = f"swarm fallo: {_esw!r}"
            self._enviar(200, json.dumps({"texto": _out}, ensure_ascii=False))
        elif ruta == "/log":
            # LOG DEL CLIENTE: el celular manda su log aca (sino no lo puedo ver).
            _m = (datos.get("m") or "").strip()
            if _m:
                try:
                    with open("/tmp/cliente.log", "a", encoding="utf-8") as _f:
                        _f.write(_m + "\n")
                except OSError:
                    pass
            self._enviar(200, json.dumps({"ok": True}))
        elif ruta in ("/playlist/lista", "/playlists/lista"):
            # PLAYLISTS GUARDADAS (24/12): la pagina del reproductor lista
            # (GET /playlists) y borra/usa listas (POST aca). Sin esto el boton
            # "Borrar la lista" contestaba "falta texto".
            try:
                import sys as _sgpl
                _sgpl.path.insert(0, BASE_PROYECTO)
                import radio_playlist as _rpl
                self._enviar(200, json.dumps(_rpl.lista_accion(datos),
                                             ensure_ascii=False))
            except Exception as _epl:  # noqa: BLE001
                self._enviar(500, json.dumps({"error": str(_epl)[:200]}))
        texto = (datos.get("texto") or "").strip()
        if not texto:
            self._enviar(400, json.dumps({"error": "falta texto"}))
            return
        if ruta == "/texto_stream":
            # STREAMING: emite la respuesta POR TROZOS (NDJSON) mientras el
            # modelo la produce. El navegador la va diciendo/escribiendo a
            # medida que se piensa, en vez de esperar toda la respuesta.
            import sys as _ss
            _ss.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            def _chunk(obj):
                # El celu corta el stream todo el tiempo (barge-in, se cierra la
                # app): si el socket ya no esta, se sigue generando la respuesta
                # pero sin escribir, en vez de llenar el log de BrokenPipeError.
                if getattr(self, "_cortado", False):
                    return
                data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
                try:
                    self.wfile.write(("%X" % len(data)).encode() + b"\r\n" + data + b"\r\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    self._cortado = True
            partes = []
            # PEDIDO DE MUSICA DEL TURNO: se limpia al empezar (si no, queda
            # pegado el tema del turno anterior y la app abre Levyra de nuevo).
            try:
                _EXTRA.tema_pedido = ""
                _EXTRA.control_pedido = ""
            except Exception:  # noqa: BLE001
                pass
            # AUDIO JUNTO AL TEXTO: junto los trozos del modelo y, al cerrar una
            # frase, mando el delta CON su audio (`wav` base64) ya sintetizado.
            # Asi el navegador no hace un ida y vuelta extra por cada frase ->
            # texto y voz salen CASI EN SIMULTANEO (era el "escribe, silencio, suena").
            _acum = ""
            import base64 as _b64
            def _cerrar_frase(trozo):
                # Sintetiza el trozo y lo devuelve como WAV base64 ("" si falla).
                try:
                    _w = (sintetizar_edge(trozo) if os.environ.get("VOZ_MOTOR", "edge") == "edge"
                          else sintetizar(trozo))
                    if _w:
                        # FUENTE DEL AUDIO (09/12): se MARCA que Vera va a
                        # hablar durante el largo de este wav. La PWA consulta
                        # /audio -> `hablando` y con eso sabe que el audio que
                        # entra por el micro es ECO (fuente = agente) y no el
                        # usuario. Antes solo se marcaba al sintetizar a archivo,
                        # no en el STREAM, asi que en la llamada nunca se sabia.
                        try:
                            _marcar_hablando(len(_w) / 44100.0 + 0.6)
                        except Exception:  # noqa: BLE001
                            pass
                    return _b64.b64encode(_w).decode("ascii") if _w else ""
                except Exception:  # noqa: BLE001
                    return ""
            try:
                for tz in pensar_stream(texto, datos.get("historial"), datos):
                    if tz in (AVISO_PENSAR, AVISO_REVISAR):
                        _chunk({"delta": tz})   # centinela: NO va a la respuesta
                        continue
                    partes.append(tz)
                    _acum += tz
                    # CORTO SOLO EN PUNTUACION: la pausa (el corte de audio) va
                    # donde va una pausa de verdad (. ? ! , ; : \n), NO en una
                    # parte cualquiera. Antes cortaba a los 40 chars y metia pausa
                    # en medio de una idea.
                    # TOPE de seguridad: si pasa de 180 chars sin puntuacion (un
                    # modelo que se olvida de puntuar), corto en el ultimo espacio
                    # para no quedarme esperando y no perder el "en vivo".
                    _frase = None
                    _corte = None
                    # PRIORIDAD: final de oracion. edge-tts planifica la melodia
                    # de TODO lo que le pasas; cortar en la coma le da pedazos
                    # que arrancan y terminan planos (ritmo mecanico). Solo se
                    # corta en coma si ya hay bastante texto acumulado.
                    for _i in range(len(_acum)-1, -1, -1):
                        if _acum[_i] in ".?!\n":
                            _corte = _i+1
                            break
                    if not _corte and len(_acum) >= 90:
                        for _i in range(len(_acum)-1, -1, -1):
                            if _acum[_i] in ",;:":
                                _corte = _i+1
                                break
                    if _corte:
                        _frase = _acum[:_corte]
                        _acum = _acum[_corte:]
                    elif len(_acum) >= 180:
                        _sp = _acum.rfind(" ")
                        if _sp >= 60:
                            _frase = _acum[:_sp+1]
                            _acum = _acum[_sp+1:]
                    if _frase:
                        _chunk({"delta": _frase, "wav": _cerrar_frase(_frase.strip())})
                if _acum.strip():
                    _chunk({"delta": _acum, "wav": _cerrar_frase(_acum.strip())})
                    _acum = ""
                respuesta = "".join(partes)
                # MUSICA SIN TERMUX: si el turno fue un pedido de musica y el
                # pedido viene de la APK, se le manda la consulta en el `fin`
                # para que ELLA abra Levyra por el puente nativo. La PWA sola
                # no puede lanzar intents a otras apps.
                # EL HARNESS TAMBIEN AUDITA EN EL STREAM (01/01): la PWA usa
                # /texto_stream y la auto-evaluacion solo corria en /texto, asi
                # que las respuestas habladas nunca se revisaban.
                try:
                    _vh = _auditar(texto, respuesta, "voz")
                    if _vh.get("encorseta"):
                        print("  [auditoria] la respuesta hablada encorseto: %s"
                              % ((_vh.get("motivos") or [""])[0],))
                except Exception as _eah:  # noqa: BLE001
                    print("  [auditoria] stream: %r" % (_eah,))
                _fin = {"fin": True, "respuesta": respuesta,
                        "levyra": bool(getattr(_EXTRA, "levyra_cola", False)),
                        "levyraLista": bool(getattr(_EXTRA, "levyra_lista",
                                                    False))}
                try:
                    # CONTROL (pausa/silencio): se deja PENDIENTE en el server
                    # y la PWA lo levanta en su vigia (cada 3 s). Asi funciona
                    # SIN tocar la APK: el server solo avisa, la pagina ejecuta.
                    try:
                        _ctrl = getattr(_EXTRA, "control_pedido", "")
                        if _ctrl:
                            import time as _tc
                            _CONTROL_PEND.update({"accion": _ctrl, "ts": _tc.time()})
                            if _origen_app(datos):
                                _fin["control"] = _ctrl
                    except Exception:  # noqa: BLE001
                        pass
                    if _origen_app(datos) and _EXTRA.tema_pedido:
                        # `tema` = consulta a buscar; `en_app` = la APK la
                        # reproduce ella misma con su <audio>.
                        _fin["tema"] = _EXTRA.tema_pedido
                        _fin["en_app"] = True
                except Exception:  # noqa: BLE001
                    pass
                _chunk(_fin)
                try:
                    _EXTRA.levyra_cola = False
                    _EXTRA.levyra_lista = False
                except Exception:  # noqa: BLE001
                    pass
                # CHAT DEL AGENTE: tambien el camino de VOZ publica el turno.
                _auditar(texto, respuesta, "voz")
                if respuesta and not getattr(_EXTRA, "ya_publicado", False) \
                   and not getattr(_EXTRA, "agente_publico", False):
                    _publicar_en_chat(texto, respuesta, "voz")
                # DIARIO COMPARTIDO: la charla de la APP tambien se guarda, para
                # que la recuerden el bot, la agenda y la proxima llamada.
                if respuesta:
                    try:
                        import sys as _sysd
                        _sysd.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                        import cerebro as _cer
                        _cer.registrar_turno(texto, respuesta, canal="voz")
                    except Exception as exc:  # noqa: BLE001
                        print(f"  [diario stream] {exc!r}")
            except Exception as exc:  # noqa: BLE001
                _chunk({"error": str(exc)})
            try:
                try:
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    self.close_connection = True
            except (BrokenPipeError, ConnectionResetError):
                # El cliente cerro el stream: no es un error.
                self.close_connection = True
            return
        if ruta == "/texto":
            # `sistema` (opcional): instrucciones EXTRA de quien llama (ej: la
            # agenda pide ayuda para ubicar actividades). Se AGREGA a la
            # personalidad de Vera, no la reemplaza.
            resp = pensar(texto, datos.get("historial"), sistema_extra=datos.get("sistema"))
            if resp is None:
                self._enviar(502, json.dumps({"error": "el cerebro no respondio"}))
                return
            # Registrar el turno en el diario COMPARTIDO: el bot APRENDE de las
            # charlas de TODOS los canales (voz, telegram, llamada).
            try:
                import sys as _sys
                _sys.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
                import cerebro as _cerebro
                _cerebro.registrar_turno(texto, resp,
                                         canal=(datos.get("canal") or "voz"))
            except Exception as exc:  # noqa: BLE001
                print(f"  [diario] {exc!r}")
            # CHAT DEL AGENTE: si la respuesta no vino del agente (saludo,
            # musica, comando directo, universidad ya lo hace por su lado),
            # el turno se publica igual. Pedido de Leandro: "que los chats
            # vayan a agente openhands".
            _auditar(texto, resp, datos.get("canal") or "texto")
            if not getattr(_EXTRA, "agente_publico", False) \
               and not getattr(_EXTRA, "ya_publicado", False):
                _publicar_en_chat(texto, resp,
                                  datos.get("canal") or "texto")
            _EXTRA.agente_publico = False
            _EXTRA.ya_publicado = False
            self._enviar(200, json.dumps({"respuesta": resp}))
        elif ruta == "/probar_voz":
            # WAV de prueba con el TEXTO y las perillas ACTUALES (las que manda la
            # GUI, sin guardarlas). Asi el test refleja lo que moves en los sliders.
            wav = None
            _ov = datos.get("ajustes") if isinstance(datos.get("ajustes"), dict) else None
            try:
                wav = (sintetizar_edge(texto, aj_override=_ov)
                       if os.environ.get("VOZ_MOTOR", "edge") == "edge"
                       else sintetizar(texto))
            except Exception:  # noqa: BLE001
                wav = None
            if not wav:
                self._enviar(502, json.dumps({"error": "no pude sintetizar"}))
                return
            self._enviar(200, wav, "audio/wav")
        else:
            self._enviar(404, json.dumps({"error": "no existe"}))


def _voz_disponible():
    """True si el motor de voz ACTUAL puede sintetizar."""
    if os.environ.get("VOZ_MOTOR", "edge") == "edge":
        try:
            import edge_tts  # noqa: F401
            return True
        except Exception:  # noqa: BLE001
            return os.path.isfile(VOZ_PATH)
    return os.path.isfile(VOZ_PATH)


def _wav_de_silencio(seg=1.0):
    """Un WAV de silencio, para precalentar el oido sin transcribir nada util."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(16000 * seg))
    return buf.getvalue()


# PRECARGA GTFS (30/12): el feed de UK rail tarda ~50 s en cargar. Se lanza en
# segundo plano ANTES del loop principal (si va despues de main() no corre).
def _precargar_gtfs():
    try:
        import threading as _thp
        import sys as _syp; _syp.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
        import gtfs as _gtp
        def _cargar_todo():
            f = _gtp.cargar()
            try:
                if f:
                    f._st()   # stop_times para el trazado, fuera del pedido
            except Exception:
                pass
        _thp.Thread(target=_cargar_todo, daemon=True).start()
    except Exception as _epg:  # noqa: BLE001
        print("  [gtfs] precarga fallo: %r" % (_epg,), flush=True)

_precargar_gtfs()

if __name__ == "__main__":
    print(f"voz: http://0.0.0.0:{PUERTO}/  (cerebro={'si' if OPENROUTER_KEY else 'NO'}, "
          f"voz={'si' if os.path.isfile(VOZ_PATH) else 'NO'})", flush=True)
    # NADA de aca puede tumbar el server: si una dependencia se perdio (el
    # reciclado se lleva piper/faster-whisper), el server IGUAL tiene que
    # levantar y responder /salud y /ping. Si no, /ping da 502 y el cronjob
    # no puede levantarlo (circulo vicioso).
    if os.path.isfile(VOZ_PATH):
        try:
            print("precalentando Piper…", flush=True)
            cargar_voz()
            print("Piper listo")
        except Exception as exc:  # noqa: BLE001
            print(f"Piper no se pudo cargar (sigo igual, uso edge-tts): {exc!r}")
    # Precalentar el oido local (Whisper) para que el primer turno no tarde.
    try:
        print("precalentando Whisper local…")
        transcribir_local(_wav_de_silencio())
        print("Whisper listo")
    except Exception as exc:  # noqa: BLE001
        print(f"Whisper no se pudo precalentar: {exc!r}")
    # LLAMADA ESPONTANEA: hilo de fondo que, si hay un lugar guardado y el
    # celu da senales, busca algo en la web y LLAMA con el motivo.
    # Se puede apagar con ESPONTANEA=0.
    if os.environ.get("ESPONTANEA", "1") == "1":
        try:
            import sys as _ssp
            _ssp.path.insert(0, os.path.join(BASE_PROYECTO, "tgbot"))
            import llamada_espontanea as _le
            import threading as _th2
            _th2.Thread(target=_le.bucle, daemon=True).start()
        except Exception as exc:  # noqa: BLE001
            print(f"espontanea no arranco (sigo igual): {exc!r}")

    try:
        ServidorVoz(("0.0.0.0", PUERTO), Handler).serve_forever()
    except OSError as exc:  # noqa: BLE001
        # Si el puerto ya esta tomado hay OTRA instancia viva: salir limpio
        # (codigo 0) para que el supervisor no levante un duplicado ni llene
        # el log con un traceback en cada vuelta.
        if getattr(exc, "errno", None) == 98 or "Address already in use" in str(exc):
            print(f"ya hay una instancia en el puerto {PUERTO}; salgo", flush=True)
            raise SystemExit(0)
        print(f"no pude abrir el puerto {PUERTO}: {exc!r}", flush=True)
        raise
