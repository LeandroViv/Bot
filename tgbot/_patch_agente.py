A='/workspace/project/46f8fa06c9da45968718351458471c11/tgbot/agente_general.py'
s=open(A,encoding='utf-8').read()
n0=len(s)

def rep(old,new):
    global s
    c=s.count(old)
    assert c==1, ('ocurrencias=%d' % c, old[:90])
    s=s.replace(old,new,1)

# firma de _encargo
rep('def _encargo(mensaje, canal=None, corto=False):',
    'def _encargo(mensaje, canal=None, corto=False, intencion=None):')

# la intencion manda; las listas quedan de respaldo
rep(r'''    import json as _json
    _ped = _json.dumps((mensaje or "").strip(), ensure_ascii=False)
''', r'''    import json as _json
    _ped = _json.dumps((mensaje or "").strip(), ensure_ascii=False)
    # LA INTENCION la decide la IA (voz/servidor._intencion, cacheada). Las
    # listas de palabras quedan SOLO como respaldo si no hubo modelo. Antes las
    # listas decididaban: "tramites ... en ezeiza ... viaje a Madrid" caia en
    # el comando /mapa y abria una ruta que nadie habia pedido.
    _i = intencion
''')

rep(r'''    if any(k in t for k in ("hotel", "hostel", "alojamiento", "donde dormir",
                            "donde quedarme", "hospedaje", "hostal")):
''', r'''    if _i == "hotel" or (_i is None and any(k in t for k in (
            "hotel", "hostel", "alojamiento", "donde dormir",
            "donde quedarme", "hospedaje", "hostal"))):
''')

rep(r'''    elif any(k in t for k in ("que visitar", "que hacer", "que ver",
                              "lugares", "imperdible")):
''', r'''    elif _i == "quehacer" or (_i is None and any(k in t for k in (
            "que visitar", "que hacer", "que ver", "lugares", "imperdible"))):
''')

rep(r'''    elif any(k in t for k in ("estudia", "estudiá", "estudien", "aprende",
                              "aprendan", "investiga", "averigua",
                              "universidad", "facultad", "goldfish")):
''', r'''    elif _i == "estudiar" or (_i is None and any(k in t for k in (
            "estudia", "estudiá", "estudien", "aprende", "aprendan",
            "investiga", "averigua", "universidad", "facultad", "goldfish"))):
''')

rep(r'''    elif any(k in t for k in ("calle", "avenida", "avda", "direccion",
                              "dirección", "ruta_dir")):
''', r'''    elif _i == "direccion" or (_i is None and any(k in t for k in (
            "calle", "avenida", "avda", "direccion", "dirección",
            "ruta_dir"))):
''')

rep(r'''    elif any(k in t for k in ("aeropuerto", "como llego", "como voy",
                              "cuanto tardo", "distancia", "ruta", "uber",
                              "taxi", "colectivo", "bus", "tren", "mapa")):
''', r'''    elif _i in ("viaje", "mapa") or (_i is None and any(k in t for k in (
            "aeropuerto", "como llego", "como voy", "cuanto tardo",
            "distancia", "ruta", "uber", "taxi", "colectivo", "bus", "tren",
            "mapa"))):
''')

rep('    elif _pide_viaje(t):', '    elif _i is None and _pide_viaje(t):')

rep(r'''    elif any(k in t for k in ("agenda", "agendame", "anotame", "que tengo",
                              "mis eventos", "turno")):
''', r'''    elif _i == "agenda" or (_i is None and any(k in t for k in (
            "agenda", "agendame", "anotame", "que tengo", "mis eventos",
            "turno"))):
''')

# encargo de CODIGO + rama en resolver
rep('''def resolver(mensaje, canal=None, corto=False, espera=200, progreso=None):''',
r'''def _encargo_codigo(mensaje, canal=None, corto=False):
    """Encargo para que el AGENTE EDITE EL CODIGO del proyecto (voz o texto).

    El agente general vive en OTRO workspace (`/workspace/project/<conv>`), asi
    que se le da la ruta ABSOLUTA del repo real. Tiene terminal y file_editor.
    """
    return (
        f"PEDIDO DEL USUARIO: {mensaje}\n\n"
        "SOS EL PROGRAMADOR DE VERA. Cumpli el pedido EDITANDO EL CODIGO del "
        "proyecto; no contestes de memoria ni pidas permiso.\n"
        "REPO REAL: /workspace/project/46f8fa06c9da45968718351458471c11 "
        "(/workspace/voz es un symlink a voz/). Tu workspace es otro: usa "
        "SIEMPRE la ruta absoluta del repo.\n"
        "Usa terminal y file_editor: ubica el archivo, hace el cambio MINIMO, "
        "verifica (python3 -m py_compile para .py; node --check al JS de "
        "index.html) y contesta en 1-2 frases que cambiaste. NO reinicies "
        "servicios.\n"
        f"- {'Canal: ' + canal + '.' if canal else ''}"
    )


def resolver(mensaje, canal=None, corto=False, espera=200, progreso=None,
             intencion=None):''')

rep(r'''    if os.environ.get("AGENTE_AGENTE", "1") != "1":
        return ""
    encargo = _encargo(mensaje, canal, corto)
''', r'''    if os.environ.get("AGENTE_AGENTE", "1") != "1":
        return ""
    # AUTO-CODIGO: el agente EDITA el codigo (terminal/file_editor). No pasa por
    # el harness: "no explorar el repo" es correcto para una consulta, pero aca
    # el pedido ES tocar el repo.
    if intencion == "autocodigo":
        return mandar(_encargo_codigo(mensaje, canal, corto),
                      espera=max(espera, 240), progreso=progreso)
    encargo = _encargo(mensaje, canal, corto, intencion)
''')

open(A,'w',encoding='utf-8').write(s)
print('agente_general.py OK: %d -> %d bytes' % (n0, len(s)))
