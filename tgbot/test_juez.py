"""Casos reales del juez, con entrada y salida a la vista.

El agente LLM de Vera (llama.cpp / remoto) no corre en este runtime, asi que se
usa un agente falso que devuelve exactamente lo que contestaria: el parseo,
la validacion y la decision son las rutas reales de juez.py.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tgbot.juez import ACLARACION, Juez, instalar  # noqa: E402


class AgenteFalso:
    """Respuestas guionadas, en el mismo formato que devuelve el agente de Vera."""

    def __init__(self, respuestas: list[str | None]):
        self.respuestas = list(respuestas)
        self.prompts: list[str] = []

    def responder(self, prompt: str):
        self.prompts.append(prompt)
        if not self.respuestas:
            return None
        return self.respuestas.pop(0)


def mostrar(titulo: str, pedido: str, decision: dict, veredicto, extra: str = "") -> None:
    print("=" * 78)
    print(f"CASO: {titulo}")
    print("-" * 78)
    print(f"ENTRADA usuario : {pedido}")
    print(f"ENTRADA harness : {json.dumps(decision, ensure_ascii=False)}")
    print(f"SALIDA  juez    : {veredicto.origen} | corrigio={veredicto.corrigio} | "
          f"llamadas_llm={veredicto.detalle.get('llamadas_llm', 0)}")
    print(f"SALIDA  decision: {json.dumps(veredicto.decision.to_dict(), ensure_ascii=False)}")
    print(f"SALIDA  motivos : {veredicto.motivos}")
    if extra:
        print(f"SALIDA  extra   : {extra}")
    print()


def caso_1():
    pedido = "que interceda la IA"
    decision = {
        "intencion": "mapa",
        "herramientas": [{"nombre": "abrir_mapa", "args": {"lugar": ""}}],
        "respuesta": "",
    }
    agente = AgenteFalso([])
    juez = Juez(agente_llm=agente)
    veredicto = juez.revisar(pedido, decision)
    mostrar("1) 'que interceda la IA' (no debe pedir mapa)", pedido, decision, veredicto,
            extra=f"herramientas finales={veredicto.decision.nombres()}")

    assert veredicto.decision.intencion == "delegar_ia"
    assert veredicto.decision.nombres() == []
    assert juez.llamadas_llm == 0, "el chequeo local no debe llamar al LLM"
    assert agente.prompts == []
    return veredicto


def caso_2():
    pedido = "agendame una reunion con Marcela el jueves a las 15"
    decision = {
        "intencion": "agenda",
        "herramientas": [{"nombre": "calendario_crear",
                          "args": {"fecha": "jueves 15:00", "titulo": "reunion con Marcela"}}],
        "respuesta": "",
    }
    agente = AgenteFalso([])
    veredicto = Juez(agente_llm=agente).revisar(pedido, decision)
    mostrar("2) pedido normal de agenda", pedido, decision, veredicto,
            extra="decision intacta, cero consultas al LLM")

    assert veredicto.ok and veredicto.origen == "local"
    assert veredicto.decision.nombres() == ["calendario_crear"]
    assert agente.prompts == []
    return veredicto


def caso_3():
    pedido = "poneme un tema de los Beatles en la radio"
    decision = {
        "intencion": "musica",
        "herramientas": [{"nombre": "radio_play", "args": {"tema": "los Beatles"}}],
        "respuesta": "",
    }
    agente = AgenteFalso([])
    veredicto = Juez(agente_llm=agente).revisar(pedido, decision)
    mostrar("3) pedido de musica", pedido, decision, veredicto,
            extra="decision intacta, cero consultas al LLM")

    assert veredicto.ok and veredicto.decision.nombres() == ["radio_play"]
    assert agente.prompts == []
    return veredicto


def caso_4():
    pedido = "dale, hacelo"
    decision = {"intencion": "agenda", "herramientas": [{"nombre": "calendario_crear", "args": {}}]}
    agente = AgenteFalso([
        json.dumps({"acuerdo": False, "intencion": "aclarar", "herramientas": [],
                    "motivo": "no dice que hacer ni cuando",
                    "reescritura": ACLARACION}, ensure_ascii=False)
    ])
    juez = Juez(agente_llm=agente)
    veredicto = juez.revisar(pedido, decision)
    mostrar("4) pedido ambiguo", pedido, decision, veredicto,
            extra=f"le pregunto al agente de Vera ({juez.llamadas_llm} consulta)")

    assert juez.llamadas_llm == 1, "la duda si va al agente"
    assert "dale" in agente.prompts[0]
    assert veredicto.decision.intencion == "aclarar"
    assert veredicto.decision.respuesta == ACLARACION
    assert veredicto.decision.nombres() == []
    return veredicto


def caso_extra_musica_mal_clasificada():
    pedido = "poneme cumbia en la radio"
    decision = {"intencion": "agenda", "herramientas": [{"nombre": "calendario_crear", "args": {}}]}
    juez = Juez(agente_llm=AgenteFalso([]))
    veredicto = juez.revisar(pedido, decision)
    mostrar("extra) musica mal clasificada por el harness", pedido, decision, veredicto,
            extra="se cae la agenda y queda radio_play con la lista, sin preguntar nada")

    assert veredicto.decision.intencion == "musica"
    assert veredicto.decision.nombres() == ["radio_play"]
    assert veredicto.decision.respuesta != "¿Para qué día y hora?"
    assert juez.llamadas_llm == 0
    return veredicto


def caso_extra_desacuerdo():
    pedido = "hacelo para el jueves"
    decision = {"intencion": "agenda", "herramientas": [{"nombre": "calendario_crear", "args": {}}]}
    agente = AgenteFalso([json.dumps({"acuerdo": True, "intencion": "agenda",
                                      "herramientas": decision["herramientas"]})])
    juez = Juez(agente_llm=agente)
    veredicto = juez.revisar(pedido, decision)
    mostrar("extra) juez y agente no se ponen de acuerdo", pedido, decision, veredicto,
            extra="el agente dice 'esta bien', el juez local dice 'falta contexto'")

    assert veredicto.origen == "aclaracion"
    assert veredicto.decision.respuesta == ACLARACION
    assert veredicto.decision.nombres() == []
    return veredicto


class HarnessFalso:
    def __init__(self, decisiones: list[dict]):
        self.decisiones = list(decisiones)
        self._agente_llm = AgenteFalso([])

    def decidir(self, pedido: str):
        return self.decisiones.pop(0)


REGRESION = [
    ("llamá a Marcela", {"intencion": "llamar", "herramientas": [{"nombre": "llamar", "args": {"contacto": "Marcela"}}]}, "local", "llamar"),
    ("no me llames todavía", {"intencion": "llamar", "herramientas": [{"nombre": "llamar", "args": {"contacto": "Marcela"}}]}, "local", "charla"),
    ("abrí el mapa del centro", {"intencion": "mapa", "herramientas": [{"nombre": "abrir_mapa", "args": {"lugar": "centro"}}]}, "local", "mapa"),
    ("abrime el mapa", {"intencion": "mapa", "herramientas": [{"nombre": "abrir_mapa", "args": {"lugar": "Palermo"}}]}, "local", "pedir_dato"),
    ("¿cuánto está el dólar blue?", {"intencion": "buscar_web", "herramientas": [{"nombre": "cotizacion", "args": {"moneda": "blue"}}]}, "local", "buscar_web"),
    ("agendame algo", {"intencion": "agenda", "herramientas": [{"nombre": "calendario_crear", "args": {}}]}, "local", "pedir_dato"),
    ("hola Vera, ¿cómo andás?", {"intencion": "charla", "herramientas": []}, "local", "charla"),
    ("¿va a llover mañana?", {"intencion": "clima", "herramientas": []}, "local", "clima"),
    ("mandale un mensaje a Marcela", {"intencion": "mensaje", "herramientas": [{"nombre": "mandar_mensaje", "args": {"destinatario": "Marcela"}}]}, "local", "mensaje"),
    ("buscá en internet quién ganó", {"intencion": "buscar_web", "herramientas": [{"nombre": "buscar_web", "args": {"q": "quien gano"}}]}, "local", "buscar_web"),
]


def caso_regresion():
    print("=" * 78)
    print("CASO: tabla de regresión (sin agente disponible)")
    print("-" * 78)
    for pedido, decision, origen, intencion in REGRESION:
        veredicto = Juez().revisar(pedido, decision)
        print(f"{pedido:32} -> {veredicto.origen:11} {veredicto.decision.intencion:10} "
              f"{veredicto.decision.nombres()} {veredicto.decision.respuesta[:36]!r}")
        assert veredicto.origen == origen, (pedido, veredicto.origen)
        assert veredicto.decision.intencion == intencion, (pedido, veredicto.decision.intencion)
    print()


PANEL = [
    ("Poneme lista blues en levyra",
     {"intencion": "charla", "herramientas": [], "respuesta": "Hola, ¿qué tal?"},
     "musica", ["radio_play"], {"lista": "blues", "arranque": "tema_inicio"}),
    ("Poneme lista blues en levyra y que empiece a sonar",
     {"intencion": "charla", "herramientas": [], "respuesta": "Buenas, ¿en qué puedo ayudarte hoy?"},
     "musica", ["radio_play"], {"lista": "blues", "arranque": "tema_inicio"}),
    ("Poneme el tema de inicio y que siga la playlist",
     {"intencion": "charla", "herramientas": [], "respuesta": "Hola, ¿puedo ayudarte?"},
     "musica", ["radio_play"], {"arranque": "tema_inicio"}),
    ("Decime cuál es la mejor manera de ir de Edimburgo a sterling",
     {"intencion": "mapa", "herramientas": [{"nombre": "abrir_mapa", "args": {"lugar": "City of Edinburgh a Stirling"}}]},
     "buscar_web", ["buscar_web"], {}),
    ("te consultó cuál es la mejor manera para ir a Sterling desde Edimburgo",
     {"intencion": "mapa", "herramientas": [{"nombre": "abrir_mapa", "args": {
         "lugar": "Hotel Sterling, 29-31, Calle de San Bernardo, Malasaña, Universidad, Centro, Madrid"}}]},
     "buscar_web", ["buscar_web"], {}),
    ("de estar limpio averiguaste",
     {"intencion": "charla", "herramientas": [], "respuesta": "Hola, ¿qué tal?"},
     "aclarar", [], {}),
    ("abrime el mapa de Edimburgo",
     {"intencion": "mapa", "herramientas": [{"nombre": "abrir_mapa", "args": {"lugar": "Edimburgo"}}]},
     "mapa", ["abrir_mapa"], {}),
]


def caso_panel():
    print("=" * 78)
    print("CASO: fallas reales del panel (lista de blues / Sterling-Escocia)")
    print("-" * 78)
    for pedido, decision, intencion, nombres, args in PANEL:
        veredicto = Juez().revisar(pedido, decision)
        salida = veredicto.decision.to_dict()
        print(f"ENTRADA usuario : {pedido}")
        print(f"ENTRADA harness : {json.dumps(decision, ensure_ascii=False)}")
        print(f"SALIDA  juez    : {json.dumps(salida, ensure_ascii=False)}")
        print(f"SALIDA  motivos : {veredicto.motivos}")
        print()
        assert veredicto.decision.intencion == intencion, pedido
        assert veredicto.decision.nombres() == nombres, pedido
        if args:
            assert veredicto.decision.herramientas[0]["args"] == args, (pedido, salida)


def caso_instalacion():
    print("=" * 78)
    print("CASO: instalado en el harness, revisa TODOS los turnos")
    print("-" * 78)
    egm = HarnessFalso([
        {"intencion": "mapa", "herramientas": [{"nombre": "abrir_mapa", "args": {}}]},
        {"intencion": "musica", "herramientas": [{"nombre": "radio_play", "args": {}}]},
    ])
    instalar(egm)

    for pedido in ("que interceda la IA", "poneme musica"):
        salida = egm.decidir(pedido).to_dict()
        print(f"ENTRADA : {pedido}")
        print(f"SALIDA  : {json.dumps(salida, ensure_ascii=False)} "
              f"(revisado={egm.ultimo_veredicto.detalle.get('pedido')!r})")
    print()

    assert egm.decidir.__name__ == "envuelto"


def main() -> int:
    caso_1()
    caso_2()
    caso_3()
    caso_4()
    caso_extra_musica_mal_clasificada()
    caso_extra_desacuerdo()
    caso_regresion()
    caso_panel()
    caso_instalacion()
    print("TODOS LOS CASOS PASARON")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
