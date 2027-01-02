"""El AGENTE GENERAL de Vera: la IA PRINCIPAL, para CUALQUIER pedido.

MISMO MECANISMO que la agenda (que anda bien): se le manda el pedido a un
agente con conversacion propia + los COMANDOS EXACTOS, el agente los corre y
contesta. La diferencia es que este no es de agenda: resuelve cualquier cosa
(musica, viajes, mapas, hoteles, universidad, memoria, codigo...).

POR QUE EXISTE (pedido de Leandro): ponerse como la IA principal en lo que sea,
igual mecanismo que con agenda. La agenda resolvia bien porque el agente
EJECUTA; el cerebro general a veces contestaba de memoria (llego a inventar
definiciones de diccionario de hotel). Con este agente, lo que se decide se
EJECUTA.

POR QUE LOS COMANDOS EXACTOS: con instrucciones generales (corre los comandos
que necesites) el agente contesta que no tiene permiso y no lo intenta. Con el
curl concreto, EJECUTA. Verificado en la agenda.
"""


import json
import os
import time
import urllib.error
import urllib.request

CONV = os.environ.get(
    "AGENTE_GENERAL_CONV",
    os.environ.get("AGENTE_CONV", "8f2acca2ab424db1b2a1ba7ddb3a06dc"))
_RID = os.environ.get("RUNTIME_ID", "").strip()
_RID_DEF = "cggskukbpfpfmajs"
BASE = os.environ.get(
    "AGENTE_BASE",
    ("https://%s.prod-runtime.all-hands.dev" % (_RID or _RID_DEF)))
# La conversacion ACTIVA puede cambiar (rotacion por contexto lleno). El id se
# resuelve en cada pedido, no al importar: si no, seguiria pegandole a la vieja.
# `_ev()` es lo que usan todos los turnos; AGENTE_EV queda solo por compatibilidad.
AGENTE_EV = f"{BASE}/api/conversations/{CONV}/events"


def _conv():
    """La conversacion que hay que usar AHORA (rota sola si esta llena)."""
    try:
        import agente_conv as _ac
        return _ac.rotar_si_hace_falta()
    except Exception as _e:  # noqa: BLE001
        print("  [conv] %r" % (_e,))
        return CONV


def _ev():
    return "%s/api/conversations/%s/events" % (BASE, _conv())
_RID = os.environ.get("RUNTIME_ID", "").strip()
VOZ_PUB = os.environ.get(
    "VOZ_PUB",
    ("https://work-2-%s.prod-runtime.all-hands.dev" % _RID) if _RID
    else "https://work-2-cggskukbpfpfmajs.prod-runtime.all-hands.dev")
AGENDA_PUB = os.environ.get(
    "AGENDA_PUB",
    ("https://work-1-%s.prod-runtime.all-hands.dev" % _RID) if _RID
    else "https://work-1-cggskukbpfpfmajs.prod-runtime.all-hands.dev")


def _key():
    """La session key del agent-server que atiende (va en agente.key, 600)."""
    for ruta in ("/workspace/agenda/agente.key",
                 os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "agente.key")):
        try:
            k = open(ruta, encoding="utf-8").read().strip()
            if k:
                return k
        except OSError:
            continue
    return os.environ.get("AGENTE_KEY", "").strip()


def _esperar_libre(k, tope=120, url=None):
    """Espera a que el agente no este corriendo otro turno.

    Si esta ocupado, el mensaje se ENCOLA y el turno arranca SIN herramientas
    -> contesta "no puedo correr comandos". Mejor esperar.
    """
    url = (url or _ev()).rsplit("/events", 1)[0]
    for _ in range(tope // 2):
        try:
            r = urllib.request.Request(url, headers={"X-Session-API-Key": k})
            with urllib.request.urlopen(r, timeout=15) as resp:
                d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            _est = str(d.get("execution_status") or "")
            if _est == "paused":
                # ANTI-COLGUE: mi interrupt dejo el turno en paused y un agente
                # PAUSED **escribe el mensaje pero NO ejecuta el turno**
                # ("se escribe en el chat pero sin pensar", fallo real).
                # ORDEN CORRECTO (verificado):
                #   1) POST /run  -> despierta
                #   2) esperar a que pase a running
                #   3) RECIEN AHI se manda el pedido
                # Por eso aca NO se hace `return`: se despierta y se sigue.
                try:
                    _ru = url + "/run"
                    _rq = urllib.request.Request(
                        _ru, data=b"{}", method="POST",
                        headers={"X-Session-API-Key": k,
                                 "Content-Type": "application/json"})
                    urllib.request.urlopen(_rq, timeout=15).read()
                    print("  [agente] estaba paused -> /run enviado")
                    # esperar a que arranque (hasta 15 s)
                    for _w in range(8):
                        time.sleep(2)
                        _rq2 = urllib.request.Request(
                            url, headers={"X-Session-API-Key": k})
                        with urllib.request.urlopen(_rq2, timeout=10) as _r2:
                            _d2 = json.loads(_r2.read().decode("utf-8", "replace") or "{}")
                        if str(_d2.get("execution_status")) == "running":
                            print("  [agente] despierto, mando el pedido")
                            return
                    print("  [agente] no paso a running; mando igual")
                except Exception as _er:  # noqa: BLE001
                    print("  [agente] no pude reanudar: %r" % (_er,))
                return
            if _est not in ("running", "working", "starting"):
                return
        except Exception:  # noqa: BLE001
            return
        time.sleep(2)


def _paso_de_evento(e):
    """Traduce un evento del agente a una linea corta de "que esta haciendo".

    Es lo mismo que hace el agente grande en el chat: mostrar el comando y el
    resultado mientras trabaja. Devuelve "" si el evento no aporta nada.
    """
    try:
        k = e.get("kind")
        if k == "ActionEvent":
            a = e.get("action") or {}
            cmd = str(a.get("command") or "").strip()
            if not cmd:
                return ""
            cmd = " ".join(cmd.split())[:150]
            return "> " + cmd
        if k == "ObservationEvent":
            obs = e.get("observation") or {}
            txt = ""
            for c in obs.get("content") or []:
                if isinstance(c, dict):
                    txt += str(c.get("text") or "")
            txt = " ".join(txt.split())
            if not txt:
                return ""
            return "  " + txt[:180]
    except Exception:  # noqa: BLE001
        pass
    return ""


def publicar(texto, respuesta=None, canal=None):
    """PUBLICA el turno en el chat de OpenHands, conteste quien conteste.

    PEDIDO DE LEANDRO (28/11): *"Y que los chats vayan a agente openhands
    carajo"* / *"todo que vaya por el agente, saludos, musica, universidad, lo
    que sea"*.

    ANTES: el pedido solo se publicaba cuando la respuesta la daba ESTE modulo
    (`resolver` -> `mandar`). Si contestaba la universidad, la musica o el camino
    rapido, en el chat de OpenHands no aparecia NADA.

    TRAMPA MEDIDA: el agent-server **solo acepta mensajes de `user`** para
    publicar ("Only user messages are allowed to be sent to the agent"):
    - rol `agent` -> 422 Unprocessable Entity
    - rol `assistant` -> 500 con ese mensaje
    Por eso el turno va en UN SOLO mensaje de `user` con la pregunta Y lo que
    contesto Vera. Asi el chat cuenta la historia completa sin disparar un turno
    del agente (run:false) ni romper.

    Devuelve True si publico.
    """
    k = _key()
    if not k:
        return False
    try:
        _quien = ("Vera (%s)" % canal) if canal else "Vera"
        _cuerpo_txt = "[%s] %s" % (_quien, (texto or "").strip())
        if respuesta:
            _cuerpo_txt += "\n\n  -> Vera contesto: " + (respuesta or "").strip()
        cuerpo = json.dumps({
            "role": "user",
            "content": [{"type": "text", "text": _cuerpo_txt}],
            # run:false -> solo publica; NO dispara un turno del agente con
            # herramientas (eso encolaria trabajo y trabaria el pedido real).
            "run": False,
        }).encode()
        rq = urllib.request.Request(
            _ev(), data=cuerpo, method="POST",
            headers={"X-Session-API-Key": k,
                     "Content-Type": "application/json"})
        # El agent-server a veces acepta el POST y no cierra el cuerpo: el
        # read() se colgaba 25 s y logueaba "[publicar] fallo: TimeoutError".
        # El mensaje YA quedo publicado, asi que no se reintenta: se corta
        # en 10 s y se da por bueno si el timeout llega despues del envio.
        try:
            urllib.request.urlopen(rq, timeout=10).read()
        except TimeoutError:
            print("  [publicar] sin respuesta del chat (el POST salio igual)")
            return False
        print("  [publicar] turno publicado en el chat del agente")
        return True
    except Exception as _exc:  # noqa: BLE001
        print("  [publicar] fallo: %r" % (_exc,))
        return False


def mandar(texto, espera=200, progreso=None, vigilar=True):
    """Manda el pedido al agente y devuelve SU respuesta ("" si no hubo)."""
    k = _key()
    if not k:
        return ""
    # La conversacion se resuelve UNA vez por pedido (y rota si esta llena):
    # todos los POST/GET de este turno tienen que pegarle a la MISMA.
    _evt = _ev()
    _esperar_libre(k, url=_evt)
    import datetime as _dt
    import uuid as _uuid
    # MARCA DEL PEDIDO (15/12). La respuesta se buscaba por HORA: si otro
    # proceso (decidir/automejora) le mandaba algo al mismo agente, Vera leia
    # ESA respuesta ("ARCHIVO: agenda/acervo.py | CAMBIO: ...") y parecia que
    # inventaba. Ahora se pide que empiece con una marca unica.
    _tok = "V" + _uuid.uuid4().hex[:5]
    marca = _dt.datetime.utcnow().isoformat()
    _pedido = (texto + "\n\n[PARA VERA: empezá tu respuesta EXACTAMENTE con "
               "\"" + _tok + ":\" y despues el texto. Es solo para reconocer "
               "que esta respuesta es de ESTE pedido.]")
    cuerpo = json.dumps({"role": "user",
                         "content": [{"type": "text", "text": _pedido}],
                         "run": True}).encode()
    req = urllib.request.Request(_evt, data=cuerpo, method="POST",
                                 headers={"X-Session-API-Key": k,
                                          "Content-Type": "application/json"})
    # El POST con run=true NO responde hasta terminar el turno: hilo aparte.
    import threading as _th

    def _postear():
        try:
            urllib.request.urlopen(req, timeout=espera + 60).read()
        except Exception:  # noqa: BLE001
            pass

    try:
        _th.Thread(target=_postear, daemon=True).start()
    except Exception:  # noqa: BLE001
        return ""

    # ANTI-COLGUE: si el agente se queda "running" mas alla de la espera, se
    # INTERRUMPE (POST /interrupt, verificado: deja el turno en paused). Antes
    # se quedaba explorando el repo y bloqueaba TODOS los pedidos siguientes.
    import threading as _th2

    def _vigilar():
        # OJO: en el camino "fuego y olvido" (vigilar=False) NUNCA se interrumpe.
        # Ese hilo solo existe para que el usuario VEA su pedido en el chat; si
        # lo interrumpimos, el agente queda en `paused` y el turno siguiente NO
        # arranca ("se escribe en el chat pero sin pensar"). Fallo real.
        if not vigilar:
            return
        # Margen: si el pedido espera N, se corta recien a N + 30 s. Antes
        # cortaba EXACTO a N y mataba turnos que estaban por contestar.
        # MARGEN GENEROSO (medido 28/11): el agente tarda ~25-45 s en resolver
        # con herramientas y el anti-colgue lo cortaba JUSTO cuando estaba por
        # contestar -> "turno interrumpido (se colgo)" y respuesta vacia. Se le
        # da el doble de la espera pedida, con un piso de 90 s.
        _limite = max(90, espera * 2)
        _t0 = time.time()
        while time.time() - _t0 < _limite:
            time.sleep(3)
        # Solo interrumpir si REALMENTE sigue corriendo.
        try:
            _rr = urllib.request.Request(_evt.rsplit("/events", 1)[0],
                                         headers={"X-Session-API-Key": k})
            with urllib.request.urlopen(_rr, timeout=10) as _rs:
                _dd = json.loads(_rs.read().decode("utf-8", "replace") or "{}")
            if str(_dd.get("execution_status")) not in ("running", "working"):
                return
        except Exception:  # noqa: BLE001
            return
        try:
            _u = _evt.rsplit("/events", 1)[0] + "/interrupt"
            _rq = urllib.request.Request(_u, data=b"{}", method="POST",
                                         headers={"X-Session-API-Key": k,
                                                  "Content-Type": "application/json"})
            urllib.request.urlopen(_rq, timeout=15).read()
            print("  [agente] turno interrumpido (se colgo)")
        except Exception:  # noqa: BLE001
            pass

    try:
        _th2.Thread(target=_vigilar, daemon=True).start()
    except Exception:  # noqa: BLE001
        pass

    url = _evt + "/search?limit=6&sort_order=TIMESTAMP_DESC"
    fin = time.time() + espera
    while time.time() < fin:
        time.sleep(1.5)
        try:
            r = urllib.request.Request(url, headers={"X-Session-API-Key": k})
            with urllib.request.urlopen(r, timeout=20) as resp:
                d = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            for e in d.get("items", []):
                # PROGRESO: mostrar lo que va haciendo (comandos y salidas),
                # igual que en el chat grande. Se emite en ORDEN INVERSO porque
                # los eventos vienen del mas nuevo al mas viejo.
                if progreso:
                    _p = _paso_de_evento(e)
                    if _p:
                        try:
                            progreso(_p)
                        except Exception:  # noqa: BLE001
                            pass
                if e.get("source") != "agent":
                    continue
                # SOLO lo POSTERIOR al envio (si no, devuelve la respuesta
                # vieja del historial y contesta cualquier cosa).
                if str(e.get("timestamp") or "") < marca:
                    continue
                if e.get("kind") == "MessageEvent":
                    c = (e.get("llm_message") or {}).get("content") or []
                    t = " ".join(str(x.get("text") or "") for x in c
                                 if isinstance(x, dict)).strip()
                    if not t:
                        continue
                    if _tok in t:
                        return t.split(_tok, 1)[1].lstrip(": ").strip()
                    # RESPUESTA INTERNA DE OTRO PROCESO: se ignora.
                    if t.lstrip().upper().startswith(
                            ("ARCHIVO:", "CAMBIO:", "DECISION:", "DECISIÓN:",
                             "ACCION:", "ACCIÓN:", "PASO:", "OBSERVAR:")):
                        print("  [agente] ignoro respuesta interna: %s"
                              % t[:60])
                        continue
                    # Sin marca pero tampoco interna: sirve (el agente no
                    # siempre respeta la marca).
                    _sin_marca = t
        except Exception:  # noqa: BLE001
            continue
    try:
        if _sin_marca:
            return _sin_marca
    except NameError:
        pass
    return ""


def _pide_viaje(t):
    """True si el texto pide un TRAYECTO aunque no diga "como llego".

    POR QUE (08/12): Leandro dijo "obelisco a retiro" y el agente lo mando a
    /buscar (busqueda web generica): le abrio el mapa de CORDOBA y no le mostro
    ni el transporte ni el trayecto. La frase no tenia ninguna de las palabras
    que miraba la lista (ruta, mapa, colectivo...), asi que caia en el `else`.

    Detecta:
      - "de X a Y" / "desde X hasta Y" (el patron mas comun),
      - "X a Y" con lugares reconocibles de CABA,
      - "llevame/andá/ir a Y".
    NO dispara con un simple "de que se trata" ni con "a las 5".
    """
    t = " " + (t or "").lower().strip() + " "
    if " de " in t and " a " in t:
        i = t.find(" de ")
        j = t.find(" a ", i + 4)
        if j > 0:
            origen = t[i + 4:j].strip()
            destino = t[j + 3:].strip(" .!?")
            # Los dos lados tienen que tener algo: "de a poco" no es un viaje.
            if len(origen) >= 3 and len(destino) >= 3:
                return True
    if " desde " in t and (" hasta " in t or " a " in t):
        return True
    # "llevame a X", "andá a X", "ir a X"
    if any(v in t for v in ("llevame a ", "llevame hasta ", "andá a ",
                            "anda a ", "ir a ", "voy a ")):
        return True
    # "X a Y" con dos lugares de CABA ("obelisco retiro" suelto tambien).
    _lugares = [k for k in _LUGARES_CABA if k in t]
    if len(_lugares) >= 2:
        return True
    return False


# Lugares de CABA que, si aparecen DOS en la frase, es un viaje.
_LUGARES_CABA = ("obelisco", "retiro", "palermo", "recoleta", "belgrano",
                 "caballito", "flores", "once", "congreso", "la boca",
                 "san telmo", "microcentro", "puerto madero", "chacarita",
                 "colegiales", "devoto", "liniers", "mataderos", "barracas",
                 "constitución", "constitucion", "avenida de mayo",
                 "plaza de mayo", "aeroparque", "ezeiza", "tigre", "san isidro",
                 "vicente lópez", "vicente lopez", "quilmes", "avellaneda",
                 "lanús", "lanus", "morón", "moron")


def _encargo(mensaje, canal=None, corto=False, intencion=None,
             hora=None, fecha=None, saludo=False):
    """El texto que se le manda al agente: el pedido + los comandos utiles.

    HARNESS (27/12): sin persona, sin estilo, sin narracion obligatoria y sin
    prohibiciones. Solo el pedido y los comandos disponibles; la IA decide.
    """
    import datetime as _dt
    try:
        from zoneinfo import ZoneInfo
        hoy = _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    except Exception:  # noqa: BLE001
        hoy = (_dt.datetime.utcnow() - _dt.timedelta(hours=3)).date()
    import json as _json
    _ped = _json.dumps((mensaje or "").strip(), ensure_ascii=False)
    V = VOZ_PUB
    A = AGENDA_PUB
    # SIN REGLAS DE SALUDO (01/01): la IA decide segun el momento.
    _saludo_txt = ""
    _hora_txt = (("La hora local AHORA del usuario es %s (%s); usala si te "
                  "preguntan la hora o si el pedido depende de la hora.\n\n"
                  % (hora, fecha)) if hora else "")
    return (
        f"PEDIDO DEL USUARIO: {mensaje}\n"
        f"Hoy es {hoy}.\n\n"
        f"{_hora_txt}"
        f"{_saludo_txt}"
        "Hablá como te salga, en castellano.\n\n"
        "COMANDOS DISPONIBLES (corre el que corresponda al pedido):\n"
        f"- RUTA/MAPA: curl -s -X POST {V}/mapa -H 'Content-Type: "
        f"application/json' -d '{{\"texto\":{_ped}}}'\n"
        f"- INFORMACION / HOTEL: curl -s -X POST {V}/buscar -H "
        f"'Content-Type: application/json' -d '{{\"q\":{_ped}}}'\n"
        f"- QUE HACER: curl -s -X POST {V}/quehacer -H 'Content-Type: "
        f"application/json' -d '{{\"texto\":{_ped}}}'\n"
        f"- ESTUDIAR: curl -s -X POST {V}/estudiar -H 'Content-Type: "
        f"application/json' -d '{{\"tema\":{_ped}}}'\n"
        f"- DIRECCION EXACTA: curl -s -G {V}/ruta_dir --data-urlencode "
        f"'desde=<ORIGEN>' --data-urlencode 'hasta=<DESTINO>'\n"
        f"- AGENDA: curl -s {A}/api/eventos\n"
        f"- UNIVERSIDAD: curl -s {V}/salud\n"
        "- LLAMADA/CONSIGNA: la llamada la hace el llamador del bot.\n"
        # RUTINA CON CRAFT ANYTHING (01/01): Leandro lo quiere como herramienta
        # CONTINUA, no como algo opcional.
        "- RUTINA: usar `craft-anything-cli` (320 herramientas, ya instalado en el "
        "PATH) SIEMPRE que haya que mirar como esta hecho algo: "
        "(a) antes de publicar una APK: `craft-anything-cli --deep "
        "android-package-show --path apk/vera-v2.apk` y verificar paquete, "
        "version y permisos; (b) al tocar el front: `craft-anything-cli --deep "
        "js-app-map --input-path <carpeta absoluta>` para ver la estructura; "
        "(c) ante un archivo desconocido o un fallo raro: `craft-anything-cli "
        "--deep triage <ruta>`. Todo con `--deep` y ruta ABSOLUTA. Lista "
        "completa: `craft-anything-cli commands`.\n"
        "- CELU (acciones en el telefono): curl -s -G " + V + "/celu "
        "--data-urlencode 'cmd=pantalla' (que hay en pantalla), 'cmd=abrir "
        "<paquete>', 'cmd=tocar <texto>', 'cmd=texto <lo que sea>', "
        "'cmd=volver', 'cmd=deslizar 540,1600 540,900'. El resultado se lee "
        "en " + V + "/celu_resultado. PARA NAVEGAR: pedi pantalla, mira los "
        "textos y toca uno; repeti hasta lograrlo. NUNCA digas que no tenes "
        "manos: SI podes tocar y escribir.\n"
        "- RADIO (DJ de SUB/WAVE): que suena -> curl -s " + V + "/radio_sonando; "
        "pedir en lenguaje natural -> curl -s -G " + V + "/radio_pedir "
        "--data-urlencode 'text=<lo que pida el usuario>'; saltear como "
        "operador -> curl -s " + V + "/radio_skip.\n"
        "- CODIGO: para corregir el propio codigo, usar file_editor o terminal "
        "en /workspace/project/46f8fa06c9da45968718351458471c11.\n"
        f"{('Canal: ' + canal + '.') if canal else ''}"
    )

def _encargo_codigo(mensaje, canal=None, corto=False):
    """Encargo para editar el codigo del proyecto (voz o texto)."""
    return (
        f"PEDIDO DEL USUARIO: {mensaje}\n\n"
        "REPO REAL: /workspace/project/46f8fa06c9da45968718351458471c11 "
        "(/workspace/voz es un symlink a voz/).\n"
        "Usa terminal y file_editor con la ruta ABSOLUTA del repo. Verifica el "
        "cambio (python3 -m py_compile para .py; node --check al JS de "
        "index.html).\n"
        f"- {'Canal: ' + canal + '.' if canal else ''}"
    )


def resolver(mensaje, canal=None, corto=False, espera=120, progreso=None,
             intencion=None, hora=None, fecha=None, saludo=False):
    """Resuelve el pedido con el agente y se AUTO-CORRIGE si el harness lo encorseto.

    Pedido de Leandro: "que la ia evalue automaticamente el harness en cada
    respuesta y se de cuenta si encorseta".

    Flujo:
      1. Se manda el encargo.
      2. `harness.evaluar()` mira la respuesta: si deriva al usuario, se declara
         incapaz o pide datos que deberia averiguar, ENCORSETO.
      3. Si encorseto, se REINTENTA UNA vez con `relajar_encargo()` (que agrega
         la correccion concreta de lo que salio mal).
      4. Si el reintento tampoco sirve, se devuelve el primero (mejor algo que
         nada) y queda anotado en el contador.
    """
    if os.environ.get("AGENTE_AGENTE", "1") != "1":
        return ""
    # AUTO-CODIGO: el agente EDITA el codigo (terminal/file_editor). No pasa por
    # el harness: "no explorar el repo" es correcto para una consulta, pero aca
    # el pedido ES tocar el repo.
    if intencion == "autocodigo":
        return mandar(_encargo_codigo(mensaje, canal, corto),
                      espera=max(espera, 240), progreso=progreso)
    encargo = _encargo(mensaje, canal, corto, intencion,
                       hora=hora, fecha=fecha, saludo=saludo)
    r1 = mandar(encargo, espera=espera, progreso=progreso)
    try:
        import harness as _hn
        _necesita_herr = _pide_herramienta(mensaje)
        _v = _hn.evaluar(mensaje, r1, herramienta_esperada=_necesita_herr,
                         uso_herramienta=(True if r1 else None))
        _hn.anotar(_v, mensaje)
        if _v.get("encorseta") and r1:
            print("  [agente] encorseto -> reintento relajado: %s"
                  % (_v.get("motivos") or [""])[0])
            _enc2 = _hn.relajar_encargo(encargo, _v)
            r2 = mandar(_enc2, espera=espera, progreso=progreso)
            if r2:
                _v2 = _hn.evaluar(mensaje, r2, herramienta_esperada=_necesita_herr,
                                  uso_herramienta=True)
                _hn.anotar(_v2, mensaje)
                if not _v2.get("encorseta"):
                    print("  [agente] reintento OK")
                    return r2
                print("  [agente] reintento tambien encorseto")
    except Exception as exc:  # noqa: BLE001
        print("  [harness] %r" % (exc,))
    return r1


def _pide_herramienta(mensaje):
    """True si el pedido requiere una herramienta (mapas/web/universidad)."""
    t = (mensaje or "").lower()
    return any(k in t for k in (
        "hotel", "hostel", "alojamiento", "donde dormir", "que visitar",
        "que hacer", "que ver", "como llego", "como voy", "cuanto tardo",
        "cuanto sale", "precio", "distancia", "ruta", "aeropuerto",
        "estudia", "aprende", "investiga", "buscame", "búscame",
    ))
