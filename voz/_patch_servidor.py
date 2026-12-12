import sys
S='/workspace/project/46f8fa06c9da45968718351458471c11/voz/servidor.py'
s=open(S,encoding='utf-8').read()
n0=len(s)

def rep(old,new):
    global s
    c=s.count(old)
    assert c==1, ('ocurrencias=%d' % c, old[:90])
    s=s.replace(old,new,1)

# 1) etiquetas nuevas
rep(r'''    "viaje",        # ir de un lugar a otro / como llego / que colectivo
    "mapa",         # mostrar un mapa o un punto en el mapa
''', r'''    "viaje",        # TRASLADARSE o como llegar de un lugar a otro
    "mapa",         # mostrar un mapa o un punto en el mapa
    "hotel",        # buscar alojamiento / donde dormir
    "quehacer",     # que visitar / que hacer en un lugar
    "direccion",    # ruta entre dos direcciones (calle + numero)
''')

# 2) prompt del clasificador
rep(r'''            "\nReglas: si insulta o charla sin pedir nada, es 'charla'. Si "
            "nombra dos lugares para ir de uno a otro, es 'viaje'. Si pide ver "
            "algo en pantalla, es 'mapa'. Si pide que VOS cambies TU PROPIO "
            "codigo o te corrijas sola, es 'autocodigo'. Ante la duda, "
            "'pedido'. Contesta solo la etiqueta."
''', r'''            "\nReglas: si insulta o charla sin pedir nada, es 'charla'. Es "
            "'viaje' SOLO si pide TRASLADARSE o saber COMO LLEGAR de un lugar "
            "a otro; si pregunta tramites, requisitos, documentacion, que "
            "llevar o cualquier dato de un viaje, es 'pedido'. Es 'mapa' solo "
            "si pide VER un mapa. 'hotel' si busca donde dormir; 'quehacer' si "
            "pregunta que visitar o hacer; 'direccion' si da dos calles con "
            "altura. Si pide que VOS cambies TU PROPIO codigo o te corrijas "
            "sola, es 'autocodigo'. Ante la duda, 'pedido'. Contesta solo la "
            "etiqueta."
''')

# 3) el mapa NO se abre por "viaje": solo por pedido explicito de mapa
rep(r'''    # 1) LA INTENCION (una sola clasificacion para todo el turno).
    _i = _intencion(t)
    if _i is not None:
        _si = _i in ("viaje", "mapa")
        print("  [intencion] %r -> %s (mapa=%s)" % (t[:32], _i, _si))
        return _si
    # 2) RESPALDO sin modelo: lo minimo indispensable.
    import re as _re_pv
    import unicodedata as _ud
    _p = "".join(c for c in _ud.normalize("NFD", t.lower())
                 if _ud.category(c) != "Mn")
    if _re_pv.search(r"(\bde|\bdesde)\s+\S.{1,60}?\s+(a|al|hasta|hacia)\s+"
                     r"(el|la|los|las|un|una)?\s*\S", _p):
        return True
    return (any(v in _p for v in ("mostra", "abri", "abre", "dibuja", "traza",
                                  "pasame", "como llego", "como voy",
                                  "que colectivo", "que bondi"))
            and any(x in _p for x in ("mapa", "ruta", "recorrido", "trayecto")))
''', r'''    # LA INTENCION la decide la IA (una sola clasificacion, cacheada).
    _i = _intencion(t)
    if _i is not None:
        # SOLO "mapa" (pedido EXPLICITO de ver el mapa). Antes "viaje" tambien
        # abria el mapa: una pregunta por los TRAMITES de un viaje (que nombra
        # dos lugares) se clasificaba "viaje" y abria una ruta que nadie pidio.
        # El mapa de una ruta lo abre la HERRAMIENTA /mapa cuando el agente la
        # usa; aca solo queda el pedido explicito.
        _si = _i == "mapa"
        print("  [intencion] %r -> %s (mapa=%s)" % (t[:32], _i, _si))
        return _si
    # RESPALDO sin modelo: pedido explicito de mapa.
    import unicodedata as _ud
    _p = "".join(c for c in _ud.normalize("NFD", t.lower())
                 if _ud.category(c) != "Mn")
    return (any(v in _p for v in ("mostra", "abri", "abre", "dibuja", "traza",
                                  "pasame"))
            and any(x in _p for x in ("mapa", "ruta", "recorrido", "trayecto")))
''')

# 4) la HERRAMIENTA /mapa deja el mapa pendiente para la PWA
rep(r'''                    import mapas as _mp
                    _t = (datos.get("texto") or "").strip()
                    _r = {"datos": _datos_mapa(_t)}
''', r'''                    import mapas as _mp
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
''')

# 5) voz: no reabrir el mapa si la herramienta ya lo dejo pendiente
rep(r'''            _rag0 = _agente_general(texto, canal="voz", corto=True)
''', r'''            _mapa_antes = _MAP_PEND.get("ts", 0.0)
            _rag0 = _agente_general(texto, canal="voz", corto=True)
''')
rep(r'''                    if _pide_ver_mapa(texto):
                        _u0, _c0 = _abrir_mapa(texto)
''', r'''                    if (_MAP_PEND.get("ts", 0.0) == _mapa_antes
                            and _pide_ver_mapa(texto)):
                        _u0, _c0 = _abrir_mapa(texto)
''')

# 6) texto: idem
rep(r'''            _rag = _agente_general(texto, canal=canal or "texto", corto=True)
''', r'''            _mapa_antes_t = _MAP_PEND.get("ts", 0.0)
            _rag = _agente_general(texto, canal=canal or "texto", corto=True)
''')
rep(r'''                    if _pide_ver_mapa(texto):
                        _u0t, _c0t = _abrir_mapa(texto)
''', r'''                    if (_MAP_PEND.get("ts", 0.0) == _mapa_antes_t
                            and _pide_ver_mapa(texto)):
                        _u0t, _c0t = _abrir_mapa(texto)
''')

# 7) pasar la INTENCION al agente (para que el encargo lo decida la IA)
rep(r'''        _r = _ag.resolver(texto, canal=canal, corto=corto, espera=espera)
''', r'''        _r = _ag.resolver(texto, canal=canal, corto=corto, espera=espera,
                          intencion=_intencion(texto))
''')
rep(r'''            _rc = _agc.resolver(texto, canal="voz", corto=True, espera=45)
''', r'''            _rc = _agc.resolver(texto, canal="voz", corto=True, espera=45,
                                intencion=_intencion(texto))
''')

open(S,'w',encoding='utf-8').write(s)
print('servidor.py OK: %d -> %d bytes' % (n0, len(s)))
