"""PERILLAS SWARM: los planteles de goldfish REVISAN las perillas de la voz y
AGREGAN las que falten (con su funcion de audio escrita y verificada por jcode).

IDEA (del usuario): "que los planteles revisen perillas y agreguen lo que
necesiten para control total de la voz del agente si necesitan agregar parametros".

COMO FUNCIONA:
  1. Se le pasa a los planteles la LISTA de perillas que ya existen (clave,
     rango, para que sirve).
  2. Panel A propone las perillas que FALTAN para control total de la voz.
  3. Panel B (mismos goldfish) critica y AGREGA las que falten.
  4. Por cada perilla nueva, jcode ESCRIBE la funcion de audio (vibecoding) y se
     VERIFICA de verdad (se corre sobre una senal real). Solo las que pasan se
     guardan en `voz/perillas_extra.json` -> aparecen en la GUI `/perillas` y se
     aplican a la voz del agente.

SIN HARDCODEO: los nombres, rangos y la DSP los propone/implementa el modelo.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, "/workspace/tgbot")
sys.path.insert(0, "/workspace/voz")

JCODE = os.path.expanduser("~/.local/bin/jcode")
RUTA_EXTRA = "/workspace/voz/perillas_extra.json"


def hay_jcode():
    return os.path.isfile(JCODE)


def _ajustes():
    try:
        import ajustes as _aj
        return _aj
    except Exception:  # noqa: BLE001
        return None


# ---------------- 1) LO QUE YA EXISTE ----------------
def _inventario():
    """Texto con las perillas que YA existen (para que el plantel no las repita)."""
    aj = _ajustes()
    if not aj:
        return "(no pude leer las perillas actuales)", []
    defs = aj.leer()
    rangos, nombres, _g = aj.meta()
    lineas, claves = [], []
    for k, v in defs.items():
        if k in ("bandas", "espectro", "osc", "pitch_tramo", "arm_ondas",
                 "arm_dibujos", "arm_amp"):
            continue
        mn, mx, _st = rangos.get(k, (None, None, None))
        lineas.append(f"- {k} ({nombres.get(k, k)}): rango {mn}..{mx}")
        claves.append(k)
    return "\n".join(lineas), claves


# ---------------- 2) LOS PLANTELES PROPONEN ----------------
def _json_de(txt):
    """Saca la lista JSON de un texto del modelo (tolera ```json y prosa)."""
    if not txt:
        return []
    txt = txt.strip()
    m = re.search(r"\[.*\]", txt, re.S)
    if not m:
        return []
    try:
        d = json.loads(m.group(0))
        return d if isinstance(d, list) else []
    except ValueError:
        return []


def _normalizar_prop(p):
    """Valida/limpia una propuesta de perilla. None si no sirve."""
    if not isinstance(p, dict):
        return None
    clave = re.sub(r"[^a-z0-9_]", "", str(p.get("clave") or "").strip().lower())
    if not clave or not clave[0].isalpha():
        return None
    try:
        mn = float(p.get("min", 0.0)); mx = float(p.get("max", 1.0))
    except (TypeError, ValueError):
        return None
    if mx <= mn:
        return None
    try:
        dv = float(p.get("def", (mn + mx) / 2.0))
    except (TypeError, ValueError):
        dv = (mn + mx) / 2.0
    return {
        "clave": clave,
        "nombre": str(p.get("nombre") or clave)[:60],
        "grupo": str(p.get("grupo") or "Nuevas (de los planteles)")[:40],
        "min": mn, "max": mx,
        "paso": round((mx - mn) / 100.0, 4) or 0.01,
        "def": dv,
        "doc": str(p.get("para") or p.get("doc") or "")[:300],
    }


def proponer(n_equipo=4, panel_b=True, timeout=240, pedido=""):
    """Los planteles revisan las perillas actuales y proponen las que FALTAN.

    `pedido` (opcional): lo que pide el usuario ("agregame control de susurro"),
    se le pasa al plantel para orientar las propuestas.
    Devuelve {"equipo":[...], "faltan":[prop,...], "paneles":{...}}.
    """
    import egm as _eg
    inv, claves = _inventario()
    encargo = ("revisar las PERILLAS de la voz de un agente de voz y proponer las "
               "que FALTAN para tener CONTROL TOTAL de como suena (timbre, ritmo, "
               "aire, nasalidad, tension, susurro, edad, emocion, etc.)")
    if pedido:
        encargo += ". El usuario pide: " + pedido
    try:
        import swarm as _sw
        equipo = _sw.plantel(encargo, n=n_equipo)
    except Exception:  # noqa: BLE001
        equipo = [{"nombre": "Ingeniero de Voz", "persona": "DSP y timbre"},
                  {"nombre": "Locutor", "persona": "como suena natural"},
                  {"nombre": "Esceptico", "persona": "que sea medible y no rompa"},
                  {"nombre": "Usuario", "persona": "que quiero controlar"}]

    sistema = ("Sos un equipo que DISENA parametros de sintesis de voz. Contestas "
               "SOLO con una lista JSON, sin explicaciones. Cada item: "
               '{"clave":"snake_case","nombre":"lindo","grupo":"grupo",'
               '"min":0,"max":1,"def":0.5,"para":"que controla"}')
    pedido_txt = (f"PERILLAS QUE YA EXISTEN (NO las repitas):\n{inv}\n\n"
                  + (f"EL USUARIO PIDE: {pedido}\n\n" if pedido else "")
                  + "Proponé ENTRE 2 y 4 perillas NUEVAS y utiles para control "
                  "TOTAL de la voz (que NO esten en la lista). Solo la lista JSON.")

    def _una(etiqueta, extra=""):
        voces = []
        for g in equipo:
            try:
                t = _eg._llm(sistema,
                             f"Sos '{g['nombre']}' ({g['persona']}), panel {etiqueta}. "
                             + pedido_txt + extra, max_tokens=500)
            except Exception:  # noqa: BLE001
                t = ""
            voces.append((g["nombre"], t or ""))
        props = []
        for _n, t in voces:
            for p in _json_de(t):
                np_ = _normalizar_prop(p)
                if np_ and np_["clave"] not in claves:
                    props.append(np_)
        return props, voces

    props_a, voces_a = _una("A")
    props_b, voces_b = ([], [])
    if panel_b:
        visto = json.dumps([{"clave": p["clave"], "nombre": p["nombre"],
                             "para": p["doc"]} for p in props_a], ensure_ascii=False)
        props_b, voces_b = _una(
            "B",
            f"\n\nEl panel A propuso: {visto}\n"
            "CRITICALO y AGREGÁ las perillas que FALTEN (no repitas las de arriba "
            "ni las que ya existen).")

    # merge por clave (el orden importa: A primero, B agrega).
    vistos, faltan = set(claves), []
    for p in props_a + props_b:
        if p["clave"] not in vistos:
            vistos.add(p["clave"])
            faltan.append(p)
    return {"equipo": equipo, "faltan": faltan,
            "paneles": {"A": props_a, "B": props_b,
                        "voces_a": voces_a, "voces_b": voces_b}}


# ---------------- 3) jcode ESCRIBE Y VERIFICA LA DSP ----------------
def _jcode(prompt, timeout=240):
    """Corre jcode y devuelve su texto (mismo patron que leyes.py)."""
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


def _extraer_funcion(txt, clave):
    """Saca el bloque `def p_<clave>(a, sr, valor): ...` de un texto."""
    if not txt:
        return ""
    m = re.search(r"(def\s+p_" + re.escape(clave) + r"\s*\(.*?)(?=\n(?:def |if __name__|print\()|\Z)",
                  txt, re.S)
    if not m:
        m = re.search(r"(def\s+\w+\s*\(a\s*,\s*sr.*?)(?=\n(?:def |if __name__)|\Z)",
                      txt, re.S)
    if not m:
        return ""
    cod = m.group(1).rstrip()
    # corto si se colo el arranque de otro bloque
    cod = cod.split("\nif __name__")[0].rstrip()
    return cod


def _armar_prompt(prop):
    return (
        "Escribi un archivo Python en /tmp/perilla_%s.py que defina EXACTAMENTE esta "
        "funcion (numpy ya esta instalado, importalo como _n):\n\n"
        "def p_%s(a, sr, valor):\n"
        "    # a: numpy float32 MONO, valores -1..1, sample rate `sr` (22050)\n"
        "    # valor: numero en [%s, %s] (default %s)\n"
        "    # devolve el audio MODIFICADO (numpy float32, mismo largo)\n\n"
        "OBJETIVO de la perilla: %s\n\n"
        "IMPORTANTE (nada de placeholders): el efecto tiene que ser REAL y AUDIBLE "
        "en los extremos (RMS del cambio > 0.02), PERO tiene que existir un valor "
        "NEUTRO en el rango en el que la voz quede CASI IGUAL (RMS < 0.01). Ese "
        "valor neutro va a ser el DEFAULT de la perilla (asi, recien agregada, la "
        "voz no cambia). Implementá el efecto de verdad (FFT, filtros, ruido, "
        "modulacion, lo que haga falta).\n\n"
        "Despues, en el MISMO archivo, agrega (la prueba corre sobre VOZ REAL, "
        "no sobre un tono puro):\n"
        "if __name__ == '__main__':\n"
        "    import numpy as _n, wave as _w\n"
        "    _sr=22050\n"
        "    _wf=_w.open('/workspace/voz/respuesta.wav')\n"
        "    _a=_n.frombuffer(_wf.readframes(_wf.getnframes()),dtype=_n.int16).astype(_n.float32)/32768.0\n"
        "    _a=_a[:_sr*2]; _a=(_a/(float(_n.abs(_a).max()) or 1.0)*0.3).astype(_n.float32)\n"
        "    _vs=[%s + (%s-%s)*i/8 for i in range(9)]\n"
        "    _ds=[]\n"
        "    for _v in _vs:\n"
        "        _b=_n.asarray(p_%s(_a,_sr,_v),_n.float32)\n"
        "        assert _b.shape==_a.shape\n"
        "        _ds.append(float(_n.sqrt(_n.mean((_b-_a)**2))))\n"
        "    assert min(_ds)<0.02, 'no hay valor neutro: min %%f'%%min(_ds)\n"
        "    assert max(_ds)>0.02, 'efecto muy debil (placeholder): max %%f'%%max(_ds)\n"
        "    print('PASA')\n\n"
        "EJECUTALO con python3 y guarda la salida en /tmp/perilla_%s.out. "
        "Contestá SOLO con el codigo del archivo, nada mas."
        % (prop["clave"], prop["clave"], prop["min"], prop["max"], prop["def"],
           prop["doc"] or prop["nombre"], prop["min"], prop["max"], prop["min"],
           prop["clave"], prop["clave"]))


def _senal_prueba(sr=22050):
    """Senal de prueba REALISTA: una muestra de VOZ (o, si no hay, una senoidal
    con armonicos). Verificar con una senoidal pura engania: efectos espectrales
    (filtros, densidad) dan RMS=0 sobre un tono puro pero SI cambian la voz."""
    import numpy as _np
    for ruta in ("/workspace/voz/respuesta.wav",):
        try:
            import wave as _w
            with _w.open(ruta) as w:
                if w.getframerate() != sr:
                    continue
                a = _np.frombuffer(w.readframes(w.getnframes()),
                                   dtype=_np.int16).astype(_np.float32) / 32768.0
                if a.size > 2 * sr:
                    a = a[:2 * sr]            # 2 segundos alcanzan
                mx = float(_np.abs(a).max()) or 1.0
                return (a / mx * 0.3).astype(_np.float32)
        except (OSError, ValueError):
            pass
    # Respaldo: senoidal + armonicos (mas realista que un tono puro).
    t = _np.arange(sr) / sr
    a = (0.3 * _np.sin(2 * _np.pi * 150 * t) + 0.12 * _np.sin(2 * _np.pi * 300 * t)
         + 0.06 * _np.sin(2 * _np.pi * 450 * t))
    return a.astype(_np.float32)


def _buffers_prueba():
    """El archivo de VOZ completo + segmentos, para verificar.

    El PRIMER buffer (voz completa) es el que decide si el efecto es audible: es
    representativo. Los segmentos se usan para chequear que el NEUTRO sea estable
    (un segmento corto de baja energia puede no excitar el efecto y enganaria).

    OJO: NO usar tonos sinteticos -> los efectos de voz (sibilantes, articulacion)
    no aparecen en un tono puro y se rechazarian perillas que SI funcionan.
    """
    import numpy as _np
    import wave as _w
    bufs = []
    try:
        with _w.open("/workspace/voz/respuesta.wav") as w:
            a = _np.frombuffer(w.readframes(w.getnframes()),
                               dtype=_np.int16).astype(_np.float32) / 32768.0
        a = a / (float(_np.abs(a).max()) or 1.0) * 0.3
        bufs.append(a.astype(_np.float32))          # [0] = voz completa
        seg = 2 * 22050
        for ini in (0, max(0, len(a) // 2 - seg // 2), max(0, len(a) - seg)):
            trozo = a[ini:ini + seg].astype(_np.float32)
            if trozo.size >= 22050:
                bufs.append(trozo)
    except Exception:  # noqa: BLE001
        pass
    if not bufs:
        t = _np.arange(22050) / 22050
        bufs.append((0.3 * _np.sin(2 * _np.pi * 150 * t)
                     + 0.12 * _np.sin(2 * _np.pi * 300 * t)
                     + 0.06 * _np.sin(2 * _np.pi * 450 * t)).astype(_np.float32))
    return bufs


def _verificar(codigo, clave, mn, mx):
    """Corre la funcion sobre VOZ REAL (por el MISMO camino que la aplicacion) y
    exige un efecto AUDIBLE y SEGURO.

    Usa `perillas_dsp` (subproceso aislado) para que lo verificado sea EXACTAMENTE
    lo que despues se aplica a la voz.

    Criterios, probando 9 valores en [mn, mx]:
      * el EFECTO (RMS > 0.02) se mide en la VOZ COMPLETA (representativa);
      * en TODOS los buffers tiene que haber un valor CASI NEUTRO (RMS < 0.02),
        y ese neutro tiene que ser ESTABLE (asi el default no cambia la voz).
    Devuelve (ok, detalle, valor_neutro).
    """
    if not codigo:
        return False, "sin codigo", None
    try:
        sys.path.insert(0, "/workspace/voz")
        import perillas_dsp as _pd
    except Exception as exc:  # noqa: BLE001
        return False, "no pude importar verificador: " + repr(exc), None
    if not _pd._segura(codigo):
        return False, "rechazada por seguridad (sandbox)", None
    valores = [round(mn + (mx - mn) * i / 8.0, 4) for i in range(9)]
    neutro = None
    for i, a in enumerate(_buffers_prueba()):
        difs = _pd._correr(a, clave, valores, codigo, timeout=60)
        if difs is None:
            return False, "salida invalida o fallo al correr", None
        if len(difs) != len(valores):
            return False, "resultado incompleto", None
        lo, hi = min(difs), max(difs)
        # El efecto audible se exige SOLO en la voz completa (buffer 0).
        if i == 0 and hi <= 0.02:
            return False, "efecto muy debil (placeholder): max %.4f" % hi, None
        if lo >= 0.02:
            return False, "no hay valor neutro (cambia siempre): min %.4f" % lo, None
        if hi - lo <= 0.02 and i == 0:
            return False, "no hay rango util", None
        neu_este = valores[difs.index(lo)]
        if neutro is None:
            neutro = neu_este
        elif abs(neutro - neu_este) > 0.06:
            return False, ("neutro inestable entre senales: %.3f vs %.3f"
                           % (neutro, neu_este)), None
    return True, "ok", neutro


def _funcion_para(prop, timeout=240, intentos=3):
    """Consigue la DSP de una perilla: jcode primero; si no, la pido al modelo y
    la verifico yo (mismo codigo, distinto autor).

    REINTENTA con el ERROR como feedback (los generadores suelen fallar a la
    primera y corregir con el mensaje del assert). Devuelve (codigo, metodo, neutro).
    """
    clave, mn, mx = prop["clave"], prop["min"], prop["max"]
    # 1) jcode (vibecoding): escribe el archivo, lo corre y deja el veredicto.
    if hay_jcode():
        prompt = _armar_prompt(prop)
        for _ in range(intentos):
            _jcode(prompt, timeout=timeout)
            try:
                cod = _extraer_funcion(open(f"/tmp/perilla_{clave}.py",
                                            encoding="utf-8").read(), clave)
            except OSError:
                cod = ""
            if cod:
                ok, det, neu = _verificar(cod, clave, mn, mx)
                if ok:
                    return cod, "jcode (escribio y corrio el test)", neu
                prompt = (_armar_prompt(prop)
                          + "\n\nOJO: tu version anterior NO paso la verificacion: "
                          + det[-300:] + "\nCorregila.")
    # 2) Respaldo: el modelo escribe la funcion y la verifico yo (reintentando).
    _ult = "no se pudo"
    for _ in range(intentos):
        try:
            import egm as _eg
            txt = _eg._llm(
                "Escribis funciones de audio en Python con numpy. Contestá SOLO con "
                "el codigo de la funcion, sin explicaciones ni ```. El efecto tiene "
                "que ser REAL y audible, pero debe EXISTIR un valor (el neutro) en el "
                "que el audio quede IGUAL (nada de placeholders).",
                f"def p_{clave}(a, sr, valor):  # {prop['doc'] or prop['nombre']}\n"
                f"# rango de valor: {mn}..{mx}. Devolve el audio modificado (numpy "
                f"float32 mono). En algun valor del rango la voz NO debe cambiar.",
                max_tokens=500)
            cod = _extraer_funcion(txt or "", clave)
            ok, det, neu = _verificar(cod, clave, mn, mx)
            if ok:
                return cod, "modelo + verificacion propia", neu
            _ult = det
        except Exception as exc:  # noqa: BLE001
            _ult = repr(exc)
    return "", ("no se pudo: " + str(_ult)[-200:]), None


# ---------------- 4) APLICAR: guardar las perillas nuevas ----------------
def aplicar(propuestas, timeout=240, max_nuevas=4):
    """Por cada propuesta: consigue+verifica la DSP y la GUARDA como perilla nueva.

    El DEFAULT de la perilla es su valor NEUTRO (el que deja la voz igual), asi
    agregar perillas NUNCA degrada la voz hasta que el usuario las mueva.
    Devuelve {"agregadas":[...], "rechazadas":[...]}.
    """
    aj = _ajustes()
    if not aj:
        return {"error": "no pude importar ajustes"}
    agregadas, rechazadas = [], []
    for p in (propuestas or [])[:max_nuevas]:
        cod, metodo, neutro = _funcion_para(p, timeout=timeout)
        if not cod:
            rechazadas.append({**p, "motivo": metodo})
            continue
        # El default es el NEUTRO (voz sin cambios); si no se detecto, el del panel.
        p = {**p, "def": neutro if neutro is not None else p["def"]}
        # Guardo la definicion + la DSP (asi el server la aplica en la sintesis).
        aj.guardar_extra({"perillas": {p["clave"]: {
            "nombre": p["nombre"], "grupo": p["grupo"],
            "min": p["min"], "max": p["max"], "paso": p["paso"],
            "def": p["def"], "doc": p["doc"], "dsp": cod, "metodo": metodo}}})
        # Le doy el valor neutro como inicial (asi la voz no cambia al agregarla).
        try:
            actual = aj.leer()
            actual[p["clave"]] = p["def"]
            aj.guardar(actual)
        except Exception:  # noqa: BLE001
            pass
        agregadas.append({**p, "metodo": metodo})
    return {"agregadas": agregadas, "rechazadas": rechazadas}


def revisar_y_agregar(n_equipo=4, timeout=240, max_nuevas=4, pedido=""):
    """El flujo completo: los planteles revisan, proponen y se AGREGAN."""
    r = proponer(n_equipo=n_equipo, timeout=timeout, pedido=pedido)
    ap = aplicar(r.get("faltan") or [], timeout=timeout, max_nuevas=max_nuevas)
    return {**r, **ap}


def render(r, canal="texto"):
    """Texto legible para el bot."""
    if not r:
        return "no pude revisar las perillas"
    eq = ", ".join(g["nombre"] for g in r.get("equipo", []))
    out = [f"🎚️ PLANTELES REVISAN PERILLAS  (equipo: {eq})"]
    p = r.get("paneles") or {}
    out.append(f"Panel A propuso: {len(p.get('A') or [])} · "
               f"Panel B agrego: {len(p.get('B') or [])}")
    ag = r.get("agregadas") or []
    rc = r.get("rechazadas") or []
    if ag:
        out.append(f"\n✅ AGREGADAS ({len(ag)}) — ya estan en /perillas y suenan:")
        for a in ag:
            out.append(f"  • {a['clave']} ({a['nombre']}) {a['min']}..{a['max']} "
                       f"→ {a['doc']}  [{a.get('metodo')}]")
    if rc:
        out.append(f"\n❌ RECHAZADAS ({len(rc)}) (no pasaron la verificacion):")
        for x in rc:
            out.append(f"  • {x['clave']}: {x.get('motivo')}")
    if not ag and not rc:
        out.append("\n(no propuso perillas nuevas)")
    return "\n".join(out)


if __name__ == "__main__":
    print(render(revisar_y_agregar()))
