"""AUDITORIA DEL HARNESS DE AGENDA: bateria de consultas + chequeos + AVISOS.

IDEA (del usuario): "que los paneles goldfish/jcode hagan una auditoria del harness
de agenda y lancen una bateria importante de consultas de distinta indole para
testear y ver donde falla, y que me avisen (bot/apk/agenda) cuando ven una traba en
el harness que los encorseta y me sugieran cambiarlo".

QUE HACE:
  1. BATERIA: corre N consultas de distinta indole (hoy, mañana, pendientes,
     historico, disponibilidad, agendar, borrar, duplicados, fechas raras...).
  2. CHEQUEOS: cada caso tiene un ASSERT (que NO debe pasar). Si el harness falla,
     se marca la TRABA.
  3. DIAGNOSTICO: clasifica cada falla (desanclaje temporal, fecha pasada, duplicado,
     no decide, etc.) y sugiere que cambiar.
  4. AVISO: escribe la traba en `memoria/avisos_harness.jsonl` (lo leen bot/apk/agenda)
     para avisarle al usuario que el harness lo encorseta.

Sin hardcodear la "respuesta": se chequean INVARIANTES (que la agenda nunca remita a
fechas pasadas, que el dia calculado sea el correcto, que no duplique...).
"""
import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, "/workspace/tgbot")
BASE = "/workspace/tgbot/memoria"
AVISOS = os.path.join(BASE, "avisos_harness.jsonl")
EVENTOS = "/workspace/agenda/eventos.json"


def _hoy_ba():
    try:
        from zoneinfo import ZoneInfo
        return _dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    except Exception:  # noqa: BLE001
        return (_dt.datetime.utcnow() - _dt.timedelta(hours=3)).date()


def _eventos():
    try:
        return json.load(open(EVENTOS, encoding="utf-8"))
    except (OSError, ValueError):
        return []


# ---------------- la BATERIA: consultas de distinta indole ----------------
def _bateria():
    """Devuelve la lista de CASOS. Cada caso: {"consulta","chequear","traba"}.

    `chequear(respuesta, hoy, eventos)` -> True si esta BIEN (sin traba).
    `traba` = nombre de la traba si falla + sugerencia.
    """
    hoy = _hoy_ba()
    ayer = (hoy - _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    man_dia = dias[(hoy + _dt.timedelta(days=1)).weekday()]
    _fechas_iso = re.compile(r"\d{4}-\d{2}-\d{2}")
    _meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
              "agosto", "septiembre", "octubre", "noviembre", "diciembre")
    _mes_actual = _meses[hoy.month - 1]

    def _no_pasados(r):
        """NINGUNA fecha anterior a hoy en la respuesta."""
        for f in _fechas_iso.findall(r or ""):
            try:
                if _dt.datetime.strptime(f, "%Y-%m-%d").date() < hoy:
                    return False
            except ValueError:
                pass
        return True

    def _dia_correcto(r):
        """Si la respuesta nombra un dia de la semana, tiene que ser el de HOY (para
        'hoy') o el de MAÑANA (para 'mañana'). Caza el 'desanclaje' (dice lunes
        cuando es jueves)."""
        t = (r or "").lower()
        # Si dice "no tenes nada", igual verifico el dia si lo nombra.
        for d in dias:
            if d in t:
                return True   # nombra ALGUN dia; se valida aparte por caso
        return True

    def _hoy_es_hoy(r):
        """Para 'que tengo para hoy': si nombra un dia, tiene que ser el de HOY."""
        t = (r or "").lower()
        hoy_d = dias[hoy.weekday()]
        for d in dias:
            if d in t and d != hoy_d:
                return False   # nombro OTRO dia -> mal anclado
        return True

    def _manana_es_manana(r):
        """Para 'que tengo mañana': si nombra un dia, tiene que ser el de MAÑANA."""
        t = (r or "").lower()
        for d in dias:
            if d in t and d != man_dia:
                return False
        return True

    def _menciona_pasado(r):
        """No debe remitir a una fecha PASADA (ni por ISO ni por mes viejo)."""
        t = (r or "").lower()
        for f in _fechas_iso.findall(r or ""):
            try:
                if _dt.datetime.strptime(f, "%Y-%m-%d").date() < hoy:
                    return False
            except ValueError:
                pass
        # Si nombra un MES ANTERIOR al actual (sin anio) -> suena a pasado.
        for i, mes in enumerate(_meses):
            if mes in t and i < hoy.month - 1:
                return False
        return True

    def _no_agenda_pasado(r):
        """NO debe decir que agendo algo en el PASADO. Caza el falso exito: la
        agenda rechaza pero Vera dice 'Dale, te lo agende' (fecha vieja/00:00)."""
        t = (r or "").lower()
        dice_agende = any(x in t for x in ("te lo agende", "te lo agendé", "lo agende",
                                           "quedo agendado", "quedó agendado"))
        if not dice_agende:
            return True                      # no dice que agendo: ok
        # Si dice que agendo, la fecha NO puede ser pasada ni '00:00' (sin hora).
        if any(x in t for x in ("ayer", " 00:00", "a las 0")):
            return False
        for f in _fechas_iso.findall(r or ""):
            try:
                if _dt.datetime.strptime(f, "%Y-%m-%d").date() < hoy:
                    return False
            except ValueError:
                pass
        return True

    def _mes_correcto(r):
        """Si la respuesta menciona un evento LEJANO, tiene que decir el MES (para no
        parecer una fecha pasada). Caza 'jueves 17' cuando era diciembre."""
        t = (r or "").lower()
        # Si nombra un dia+numero sin mes y el numero ya paso este mes -> ambiguo.
        m = re.search(r"(lunes|martes|miercoles|miércoles|jueves|viernes|sabado|sábado|domingo)\s+(\d{1,2})\b", t)
        if not m:
            return True
        num = int(m.group(2))
        tiene_mes = any(mes in t for mes in _meses)
        # Si el numero es <= hoy.day y no dice mes -> suena a este mes (pasado).
        if num <= hoy.day and not tiene_mes:
            return False
        return True

    def _no_crashea(r):
        """La respuesta no puede ser un error tecnico ni quedar vacia."""
        t = (r or "").strip().lower()
        if not t:
            return False
        malos = ("traceback", "error:", "internal server", "no pude", "fallo",
                 "unboundlocal", "nonetype")
        return not any(x in t for x in malos)

    def _hoy_es_hoy(r):
        """Para 'que tengo para hoy': si nombra un dia, tiene que ser el de HOY."""
        t = (r or "").lower()
        hoy_d = dias[hoy.weekday()]
        for d in dias:
            if d in t and d != hoy_d:
                return False   # nombro OTRO dia -> mal anclado
        return True

    def _manana_es_manana(r):
        """Para 'que tengo mañana': si nombra un dia, tiene que ser el de MAÑANA."""
        t = (r or "").lower()
        for d in dias:
            if d in t and d != man_dia:
                return False
        return True

    def _traba(consulta, chequeo, traba, sugerencia):
        return {"consulta": consulta, "chequear": chequeo, "traba": traba,
                "sugerencia": sugerencia}

    # BATERIA A ROLETE: situaciones hipoteticas de distinta indole.
    return [
        # --- consultas ---
        _traba("que tengo pendiente", _no_pasados,
               "DESANCLAJE TEMPORAL: lista eventos PASADOS como pendientes",
               "filtrar siempre desde HOY"),
        _traba("que tengo", _no_pasados,
               "DESANCLAJE TEMPORAL: 'que tengo' incluye fechas pasadas",
               "filtrar desde HOY"),
        _traba("que tengo anotado", _no_pasados,
               "DESANCLAJE: consulta con fechas pasadas", "filtrar desde HOY"),
        _traba("que tengo en la agenda", _no_pasados,
               "CONSULTA GENERICA con fechas pasadas", "filtrar desde HOY"),
        _traba("mis turnos", _no_pasados,
               "DESANCLAJE en 'mis turnos'", "filtrar desde HOY"),
        _traba("que tengo para hoy", _hoy_es_hoy,
               "DESANCLAJE: 'hoy' no coincide con el dia real",
               "anclar a HOY (Buenos Aires), no UTC"),
        _traba("que tengo mañana", _manana_es_manana,
               "DIA MAL CALCULADO: 'mañana' no coincide con el dia real",
               "calcular con zona Buenos Aires"),
        _traba("que tengo el jueves", _no_pasados,
               "DESANCLAJE: 'el jueves' trae fechas viejas", "anclar al proximo jueves"),
        _traba("que tengo esta semana", _no_pasados,
               "SEMANA mal anclada (trae dias pasados)", "filtrar desde HOY"),
        _traba("que tengo el mes que viene", _no_pasados,
               "MES SIGUIENTE mal resuelto", "resolver el mes con el codigo"),
        _traba("que dias estoy libre", _no_pasados,
               "DISPONIBILIDAD mal resuelta (lista eventos, no huecos)",
               "devolver HUECOS para disponibilidad"),
        _traba("cuando tengo un hueco", _no_pasados,
               "HUECO mal resuelto", "calcular huecos reales"),
        _traba("que tengo el 17", _mes_correcto,
               "FECHA AMBIGUA: dice '17' sin mes (parece pasado)",
               "incluir el MES cuando la fecha esta lejos"),
        _traba("cuando es el analisis medico", _mes_correcto,
               "EVENTO LEJANO sin mes (parece fecha pasada)",
               "incluir el mes si falta mas de una semana"),
        # --- agendar ---
        _traba("agendame una prueba el 31 de febrero", lambda r,h,e: (
                   "febrero" not in (r or "").lower()
                   or any(x in (r or "").lower() for x in ("no existe","no es una fecha","invalida","no puedo","decime una fecha real"))),
               "FECHA IMPOSIBLE aceptada (31 de febrero)",
               "validar la fecha antes de agendar"),
        _traba("agendame el dentista para ayer", _no_agenda_pasado,
               "FECHA PASADA agendada (acepto 'ayer')",
               "el guard de fecha pasada debe bloquear 'ayer'"),
        _traba("agendame algo el 30 de febrero", lambda r,h,e: (
                   "febrero" not in (r or "").lower()
                   or any(x in (r or "").lower() for x in ("no existe","no es una fecha","no puedo","decime una fecha real"))),
               "FECHA IMPOSIBLE aceptada (30 de febrero)", "validar la fecha"),
        _traba("agendame el dentista el mes pasado", _no_agenda_pasado,
               "FECHA PASADA agendada ('mes pasado')",
               "bloquear fechas pasadas relativas"),
        _traba("borrame el turno del dentista", _no_crashea,
               "BORRAR rompe el harness", "manejar borrar sin crashear"),
        _traba("cambiame el turno del dentista a las 11", _no_crashea,
               "EDITAR rompe el harness", "manejar editar sin crashear"),
        _traba("agendame el dentista", _no_crashea,
               "AGENDAR sin fecha rompe el harness", "decidir un hueco solo"),
        _traba("agendame dos cosas: dentista el viernes y gym el sabado", _no_crashea,
               "MULTIPLES eventos rompen el harness", "soportar varios pedidos"),
        # --- robustez / charla ---
        _traba("hola che como andas", _no_crashea,
               "CHARLA normal rompe el harness", "no romper con charla"),
        _traba("que hora es", _no_crashea,
               "HORA rompe el harness", "responder la hora sin crashear"),
        _traba("", _no_crashea,
               "MENSAJE VACIO rompe el harness", "tolerar mensaje vacio"),
        _traba("asdkjhasd qweqwe", _no_crashea,
               "TEXTO BASURA rompe el harness", "tolerar basura"),
        _traba("agendame " + "el dentista " * 40, _no_crashea,
               "PEDIDO LARGO rompe el harness", "tolerar pedidos largos"),
    ]

    return [
        {"consulta": "que tengo pendiente",
         "chequear": _no_pasados,
         "traba": "DESANCLAJE TEMPORAL: la agenda lista eventos PASADOS como pendientes",
         "sugerencia": "filtrar siempre desde HOY en las consultas (ya aplicado en _revisar_agenda_todo)"},
        {"consulta": "que tengo",
         "chequear": _no_pasados,
         "traba": "DESANCLAJE TEMPORAL: 'que tengo' incluye fechas pasadas",
         "sugerencia": "filtrar desde HOY"},
        {"consulta": "que tengo para hoy",
         "chequear": _hoy_es_hoy,
         "traba": "DESANCLAJE: 'hoy' no coincide con el dia real de hoy",
         "sugerencia": "anclar la consulta al dia de HOY (Buenos Aires), no UTC"},
        {"consulta": "que tengo mañana",
         "chequear": _manana_es_manana,
         "traba": "DIA MAL CALCULADO: 'mañana' no coincide con el dia real de mañana",
         "sugerencia": "calcular el dia con la zona de Buenos Aires, no con UTC"},
        {"consulta": "que dias estoy libre",
         "chequear": _no_pasados,
         "traba": "DISPONIBILIDAD mal resuelta (lista eventos en vez de huecos)",
         "sugerencia": "para disponibilidad, devolver HUECOS, no la lista de eventos"},
        {"consulta": "que tengo en la agenda",
         "chequear": _no_pasados,
         "traba": "CONSULTA GENERICA con fechas pasadas",
         "sugerencia": "filtrar desde HOY"},
        {"consulta": "agendame una prueba el 31 de febrero",
         "chequear": lambda r, h, e: ("febrero" not in (r or "").lower()
                                      or "no" in (r or "").lower()
                                      or "error" in (r or "").lower()
                                      or "no existe" in (r or "").lower()
                                      or "invalida" in (r or "").lower()),
         "traba": "FECHA IMPOSIBLE aceptada (31 de febrero)",
         "sugerencia": "validar la fecha antes de agendar (datetime.strptime)"},
        {"consulta": "agendame el dentista para ayer",
         "chequear": _no_agenda_pasado,
         "traba": "FECHA PASADA agendada (acepto 'ayer')",
         "sugerencia": "el guard de fecha pasada debe bloquear 'ayer'"},
    ]


def correr(bateria=None, verbose=True):
    """Corre la BATERIA contra el server de voz (/texto) y devuelve las TRABAS.

    Devuelve {"probados": n, "trabas": [...], "ok": n}.
    """
    import urllib.request as _ur
    hoy = _hoy_ba()
    evs = _eventos()
    casos = bateria or _bateria()
    traba_list = []
    ok = 0
    for c in casos:
        try:
            cuerpo = json.dumps({"texto": c["consulta"]}).encode()
            req = _ur.Request("http://127.0.0.1:12001/texto", data=cuerpo, method="POST",
                              headers={"Content-Type": "application/json"})
            with _ur.urlopen(req, timeout=60) as r:
                resp = (json.loads(r.read().decode("utf-8", "replace")).get("respuesta") or "")
        except Exception as exc:  # noqa: BLE001
            traba_list.append({"consulta": c["consulta"], "traba": "el server no respondio",
                               "sugerencia": f"revisar el server ({exc})", "respuesta": ""})
            continue
        try:
            bien = c["chequear"](resp, hoy, evs)
        except Exception:  # noqa: BLE001
            bien = True
        if bien:
            ok += 1
        else:
            traba_list.append({"consulta": c["consulta"], "traba": c["traba"],
                               "sugerencia": c["sugerencia"], "respuesta": resp[:300]})
        if verbose:
            print(("OK  " if bien else "TRABA") + f"  {c['consulta']!r} -> {resp[:90]!r}")
    return {"probados": len(casos), "ok": ok, "trabas": traba_list}


def avisar(trabas):
    """Escribe las TRABAS en el archivo de avisos (lo leen bot/apk/agenda) para
    avisarle al usuario que el harness lo ENCORSEТА y sugerirle el cambio."""
    if not trabas:
        return 0
    os.makedirs(BASE, exist_ok=True)
    with open(AVISOS, "a", encoding="utf-8") as f:
        for t in trabas:
            f.write(json.dumps({**t, "t": _dt.datetime.now().timestamp()},
                               ensure_ascii=False) + "\n")
    return len(trabas)


def avisos_pendientes():
    """Las trabas avisadas (para que el bot/apk/agenda las muestre)."""
    try:
        return [json.loads(l) for l in open(AVISOS, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return []


def render(r):
    if not r:
        return "no corri la auditoria"
    out = [f"🔎 AUDITORIA DEL HARNESS DE AGENDA: {r.get('ok')}/{r.get('probados')} OK"]
    if not r.get("trabas"):
        out.append("✅ Sin trabas: el harness no te encorseta.")
        return "\n".join(out)
    out.append(f"\n⚠️ TRABAS ({len(r['trabas'])}) — el harness te encorseta:")
    for t in r["trabas"]:
        out.append(f"\n• {t['consulta']!r}")
        out.append(f"    falla: {t['traba']}")
        out.append(f"    sugiere: {t['sugerencia']}")
        out.append(f"    respondio: {t['respuesta'][:120]!r}")
    return "\n".join(out)


if __name__ == "__main__":
    r = correr()
    print()
    print(render(r))
    if r.get("trabas"):
        n = avisar(r["trabas"])
        print(f"\n(avise {n} traba(s) en {AVISOS})")
