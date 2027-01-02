"""LLAMADA ESPONTANEA: Vera te llama ella sola cuando encuentra algo.

IDEA (de Leandro): "que pueda llamarme espontaneamente por telefono tipo che
ahora que estas en Edimburgo, ahi vi en web un lugar".

COMO FUNCIONA:
  1. Se le dice a Vera DONDE estas ("estoy en Edimburgo"). Se guarda en
     memoria/lugar_actual.json con la hora.
  2. Un hilo de fondo, cada tanto, BUSCA EN LA WEB algo relevante para ese
     lugar (un lugar para visitar, un evento, un aviso) y decide si vale la
     pena llamarte.
  3. Si vale, LLAMA (llamar.llamar) con el MOTIVO ya armado: la llamada suena
     y Vera te cuenta lo que encontro.

REGLAS PARA NO SER PESADO (todas verificables):
  - Solo si hay un LUGAR guardado y es reciente (< 24 h).
  - Solo si el celu dio senales (presencia): no llamar al vacio.
  - Un minimo entre llamadas (ANTI_SPAM_SEG) y un maximo por dia.
  - Si el texto encontrado no aporta nada NUEVO, no llama.
  - Nunca llama de madrugada (silencio nocturno configurable).
"""
import json
import os
import time

BASE = os.path.dirname(os.path.abspath(__file__))
MEM = os.path.join(BASE, "memoria")
ARCH_LUGAR = os.path.join(MEM, "lugar_actual.json")
ARCH_LLAMADAS = os.path.join(MEM, "llamadas_espontaneas.jsonl")

# Ajustes (se pueden pisar por entorno)
CADA_SEG = int(os.environ.get("ESPONTANEA_CADA", "1800"))     # mira cada 30 min
ANTI_SPAM_SEG = int(os.environ.get("ESPONTANEA_ANTI_SPAM", "7200"))  # 2 h
MAX_POR_DIA = int(os.environ.get("ESPONTANEA_MAX_DIA", "3"))
LUGAR_VENCE_SEG = int(os.environ.get("ESPONTANEA_LUGAR_VENCE", "86400"))  # 24 h
HORA_DESDE = int(os.environ.get("ESPONTANEA_HORA_DESDE", "9"))
HORA_HASTA = int(os.environ.get("ESPONTANEA_HORA_HASTA", "22"))


def _leer_json(p, defecto=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto if defecto is not None else {}


def _escribir_json(p, d):
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        return True
    except OSError:
        return False


def guardar_lugar(lugar):
    """Guarda DONDE esta el usuario ('Edimburgo'). Devuelve True si pudo."""
    lugar = (lugar or "").strip()
    if not lugar:
        return False
    return _escribir_json(ARCH_LUGAR, {"lugar": lugar, "t": time.time()})


def lugar_actual():
    """(lugar, segundos_desde_que_se_guardo) o ("", None) si no hay/viejo."""
    d = _leer_json(ARCH_LUGAR, {})
    lugar = str(d.get("lugar") or "").strip()
    t = float(d.get("t") or 0)
    if not lugar or not t:
        return "", None
    edad = time.time() - t
    if edad > LUGAR_VENCE_SEG:
        return lugar, None      # existe pero viejo
    return lugar, edad


def _hora_ok():
    h = time.localtime().tm_hour
    return HORA_DESDE <= h < HORA_HASTA


def _llamadas_hoy():
    hoy = time.strftime("%Y-%m-%d")
    n = 0
    ultima = 0.0
    try:
        for l in open(ARCH_LLAMADAS, encoding="utf-8"):
            if not l.strip():
                continue
            d = json.loads(l)
            if str(d.get("dia")) == hoy:
                n += 1
            ultima = max(ultima, float(d.get("t") or 0))
    except (OSError, ValueError):
        pass
    return n, ultima


def _anotar_llamada(motivo, lugar):
    try:
        os.makedirs(MEM, exist_ok=True)
        with open(ARCH_LLAMADAS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(),
                                "dia": time.strftime("%Y-%m-%d"),
                                "lugar": lugar, "motivo": motivo},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def _ya_dicho(texto):
    """True si ese texto (o muy parecido) ya se uso en una llamada."""
    t = (texto or "").lower()[:80]
    try:
        for l in open(ARCH_LLAMADAS, encoding="utf-8"):
            if not l.strip():
                continue
            d = json.loads(l)
            if t and t in str(d.get("motivo") or "").lower():
                return True
    except (OSError, ValueError):
        pass
    return False


def buscar_algo_interesante(lugar):
    """Busca en la web algo que valga la pena contarle. Devuelve texto o ''."""
    try:
        import cerebro as _cer
        import datetime as _dt
        mes = _dt.datetime.now().strftime("%B")
        # Se busca algo CONCRETO y con fecha: eventos y lugares para visitar.
        consultas = [
            f"que hacer en {lugar} este mes {mes} eventos",
            f"lugares para visitar en {lugar} recomendados",
        ]
        for q in consultas:
            r = _cer.buscar_web(q)
            if r and len(r) > 120:
                return r
    except Exception as exc:  # noqa: BLE001
        print(f"  [espontanea] busqueda fallo: {exc!r}")
    return ""


def _armar_motivo(lugar, material):
    """Un motivo CORTO y concreto para la llamada (es lo que Vera dice)."""
    try:
        import egm as _eg
        r = _eg._llm(
            "Sos Vera, argentina, rioplatense. Le vas a dejar un mensaje de voz "
            "a Leandro porque encontraste algo para el lugar donde esta. "
            "Escribi UNA sola frase corta (maximo 25 palabras) que empiece "
            "mencionando que estas pensando en eso, con UN dato CONCRETO de los "
            "que encontraste. Nada de listas ni markdown.",
            f"LUGAR DONDE ESTA: {lugar}\nLO QUE ENCONTRE:\n{material[:700]}",
            max_tokens=120)
        r = (r or "").strip()
        if r:
            return r
    except Exception:  # noqa: BLE001
        pass
    return f"Che, estuve viendo cosas de {lugar} y encontre algo que te puede servir."


def intentar_llamada(seco=False):
    """Un intento. Devuelve dict con lo que hizo (para /salud y logs)."""
    lugar, edad = lugar_actual()
    if not lugar:
        return {"ok": False, "motivo": "no hay lugar guardado"}
    if edad is None:
        return {"ok": False, "motivo": "el lugar guardado es viejo (>24 h)"}
    if not _hora_ok():
        return {"ok": False, "motivo": "silencio nocturno"}
    n_hoy, ultima = _llamadas_hoy()
    if n_hoy >= MAX_POR_DIA:
        return {"ok": False, "motivo": f"ya llame {n_hoy} veces hoy"}
    if ultima and (time.time() - ultima) < ANTI_SPAM_SEG:
        falta = int((ANTI_SPAM_SEG - (time.time() - ultima)) / 60)
        return {"ok": False, "motivo": f"anti-spam: faltan {falta} min"}

    # PRESENCIA: OPCIONAL. La llamada sale por TELEGRAM (ring + boton), asi que
    # NO hace falta Termux ni que el celu este latiendo: Telegram le llega
    # igual. Solo se exige si ESPONTANEA_EXIGIR_CELU=1 (para no llamar cuando
    # sabes que esta apagado).
    if os.environ.get("ESPONTANEA_EXIGIR_CELU") == "1":
        try:
            import presencia as _pre
            _e = _pre.estado()
            if not (_e.get("esta") and not _e.get("nunca")):
                return {"ok": False, "motivo": "el celu no da senales"}
        except Exception:  # noqa: BLE001
            pass

    material = buscar_algo_interesante(lugar)
    if not material:
        return {"ok": False, "motivo": "no encontre nada nuevo"}

    motivo = _armar_motivo(lugar, material)
    if _ya_dicho(motivo):
        return {"ok": False, "motivo": "eso ya te lo dije"}

    if seco:
        return {"ok": True, "seco": True, "lugar": lugar, "motivo": motivo}

    try:
        import llamar as _ll
        hecho = _ll.llamar(motivo=motivo)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "motivo": f"no pude llamar: {exc!r}"}
    if hecho:
        _anotar_llamada(motivo, lugar)
        return {"ok": True, "lugar": lugar, "motivo": motivo}
    return {"ok": False, "motivo": "la llamada no salio (celu o config)"}


def bucle(parar=None):
    """Hilo de fondo: intenta cada CADA_SEG. `parar` es un threading.Event."""
    print(f"  [espontanea] vigilante cada {CADA_SEG}s "
          f"(max {MAX_POR_DIA}/dia, anti-spam {ANTI_SPAM_SEG}s)")
    while not (parar and parar.is_set()):
        try:
            # VENTANAS (01/01): "en estos dos dias llamame con X" -> sin hora
            # fija; aca se elige el momento.
            try:
                import pedidos_ventana as _pv
                _pv.revisar()
            except Exception as _ev:  # noqa: BLE001
                print("  [ventana] %r" % (_ev,))
            r = intentar_llamada()
            if r.get("ok"):
                print(f"  [espontanea] LLAME: {r.get('motivo')}")
            elif r.get("motivo"):
                print(f"  [espontanea] no: {r['motivo']}")
        except Exception as exc:  # noqa: BLE001
            print(f"  [espontanea] error: {exc!r}")
        for _ in range(CADA_SEG):
            if parar and parar.is_set():
                break
            time.sleep(1)


def estado():
    """Para /salud: lugar, edad, llamadas de hoy."""
    lugar, edad = lugar_actual()
    n_hoy, ultima = _llamadas_hoy()
    return {"lugar": lugar,
            "edad_min": int(edad / 60) if edad else None,
            "llamadas_hoy": n_hoy,
            "ultima_hace_min": int((time.time() - ultima) / 60) if ultima else None,
            "hora_ok": _hora_ok()}
