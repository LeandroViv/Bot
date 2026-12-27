#!/usr/bin/env python3
"""Deploy del JUEZ + cascada con el agente OpenHands al frente.

IDEMPOTENTE: se puede correr las veces que haga falta. Restaura todo lo del
27/12 sobre un checkout de Vera (o sobre el sandbox, que es lo normal):

  $ python3 tgbot/deploy_juez.py                 # sandbox real
  $ VERA_RAIZ=/tmp/verabak python3 tgbot/deploy_juez.py

QUE HACE
  1. copia tgbot/juez.py y tgbot/test_juez.py al proyecto.
  2. cerebro_llm.py: agrega `_ollama` (ultimo recurso local) y mete `agente`
     PRIMERO en la cascada -> "agente,openhands,nvidia,ollama".
  3. cerebro_llm.py: `_agente` llamaba a `agente_general.pedir()`, que NO
     existe (AttributeError silencioso -> el cerebro saltaba a ollama).
     Se usa `resolver()`. Igual `quien_contesta()` miraba `_clave()`
     (tampoco existe): ahora mira `_key()`.
  4. voz/servidor.py: engancha el juez en `_clasificar_todo` para que revise
     la decision (intencion + herramienta) en TODOS los turnos.

POR QUE (27/12): `cerebro_llm.quien_contesta()` devolvia [] (nvidia con slugs
muertos 404/410/429, sin clave del proxy) y Vera contestaba "Hola, ¿qué tal?"
en loop aunque ollama estaba arriba. Medido despues del deploy: el agente
contesta en 3.2 s y el cerebro reporta `disponibles: ['agente', 'ollama']`.
"""
import os
import shutil
import sys

RAIZ = os.environ.get("VERA_RAIZ") or "/workspace/project/46f8fa06c9da45968718351458471c11"
AQUI = os.path.dirname(os.path.abspath(__file__))
MARCA = "# JUEZ-27/12"

OLLAMA = '''OLLAMA_URL = os.environ.get("OLLAMA_URL") or "http://127.0.0.1:11434"


def _ollama(texto, historial):
    """ULTIMO RECURSO: el modelo local (ollama). No gasta cuota ni claves."""
    modelo = os.environ.get("VOZ_OLLAMA_MODELO") or "llama3.2:3b"
    msgs = ([{"role": "system", "content": SISTEMA}] + list(historial or [])
            + [{"role": "user", "content": texto}])
    try:
        req = urllib.request.Request(
            OLLAMA_URL + "/api/chat",
            data=json.dumps({"model": modelo, "stream": False, "messages": msgs,
                             "options": {"num_predict": 220,
                                         "temperature": 0.6}}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            d = json.load(resp)
        return ((d.get("message") or {}).get("content") or "").strip()
    except Exception as exc:  # noqa: BLE001
        print("  [cerebro] ollama fallo: %r" % (exc,), flush=True)
        return ""


'''

HOOK = '''    ''' + MARCA + ''': el juez revisa la decision contra lo que pidio el usuario.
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
'''


def cerebro():
    ruta = os.path.join(RAIZ, "tgbot", "cerebro_llm.py")
    s = open(ruta, encoding="utf-8").read()
    antes = s
    if "def _ollama(" not in s:
        s = s.replace("def _contexto_reglas(texto):", OLLAMA + "def _contexto_reglas(texto):", 1)
        s = s.replace('''        elif paso == "nvidia":
            salida = _nvidia(texto, historial)
        else:''', '''        elif paso == "nvidia":
            salida = _nvidia(texto, historial)
        elif paso == "ollama":
            salida = _ollama(texto, historial)
        else:''', 1)
        s = s.replace('''        disponibles.append("nvidia")
    return disponibles''', '''        disponibles.append("nvidia")
    try:
        urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=2)
        disponibles.append("ollama")
    except Exception:  # noqa: BLE001
        pass
    return disponibles''', 1)
    s = s.replace('or "openhands,nvidia")', 'or "agente,openhands,nvidia,ollama")')
    s = s.replace('or "openhands,agente,nvidia,ollama")', 'or "agente,openhands,nvidia,ollama")')
    s = s.replace("agente_general.pedir(pedido, espera=90)", "agente_general.resolver(pedido, espera=90)")
    s = s.replace("agente_general._clave()", "agente_general._key()")
    if s != antes:
        open(ruta, "w", encoding="utf-8").write(s)
    print("cerebro:", "actualizado" if s != antes else "ya estaba")


def servidor():
    ruta = os.path.join(RAIZ, "voz", "servidor.py")
    s = open(ruta, encoding="utf-8").read()
    if MARCA in s:
        print("servidor: ya estaba")
        return
    ancla = '''    _CLASIF_ULT["txt"], _CLASIF_ULT["v"] = t, _v
    if _v["intencion"]:'''
    if ancla not in s:
        print("servidor: NO encontre el ancla (no toco nada)")
        return
    s = s.replace(ancla, HOOK + ancla, 1)
    s = s.replace('"cascada": "openhands(deepseek)->nvidia->llm7->ollama->openrouter"',
                  '"cascada": "agente(openhands-deepseek)->openhands->nvidia->llm7->ollama->openrouter"')
    open(ruta, "w", encoding="utf-8").write(s)
    print("servidor: enganchado")


def main():
    if not os.path.isdir(os.path.join(RAIZ, "tgbot")):
        print("no encuentro %s/tgbot" % RAIZ)
        return 1
    for nombre in ("juez.py", "test_juez.py"):
        origen = os.path.join(AQUI, nombre)
        if os.path.abspath(origen) == os.path.abspath(os.path.join(RAIZ, "tgbot", nombre)):
            continue
        shutil.copy(origen, os.path.join(RAIZ, "tgbot", nombre))
        print("copiado:", nombre)
    cerebro()
    servidor()
    return 0


if __name__ == "__main__":
    sys.exit(main())
