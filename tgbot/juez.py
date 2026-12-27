"""Juez de decisiones de Vera.

El harness decide (intencion + herramientas) y este modulo revisa ESA decision
contra lo que pidio el usuario, en todos los turnos.

Orden de trabajo:
  1. chequeos locales instantaneos (sin red, sin LLM);
  2. solo si hay duda, se le pregunta al agente que ya tiene Vera (egm._agente_llm);
  3. si no hay acuerdo, se responde "no te entendi, repetilo" y cero acciones.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

INTENCIONES_VALIDAS = {
    "agenda",
    "musica",
    "clima",
    "llamar",
    "mensaje",
    "mapa",
    "buscar_web",
    "delegar_ia",
    "charla",
    "pedir_dato",
    "aclarar",
}

ACLARACION = "No te entendí, repetilo."

# herramienta -> (intencion a la que sirve, slots obligatorios, prueba del slot)
HERRAMIENTAS: dict[str, dict[str, Any]] = {
    "abrir_mapa": {"intencion": "mapa", "slots": {"lugar": "ubicacion"}},
    "como_llego": {"intencion": "mapa", "slots": {"lugar": "ubicacion"}},
    "calendario_crear": {"intencion": "agenda", "slots": {"fecha": "fecha"}},
    "calendario_borrar": {"intencion": "agenda", "slots": {"fecha": "fecha"}},
    "radio_play": {"intencion": "musica", "slots": {}},
    "radio_stop": {"intencion": "musica", "slots": {}},
    "llamar": {"intencion": "llamar", "slots": {"contacto": "contacto"}},
    "mandar_mensaje": {"intencion": "mensaje", "slots": {"destinatario": "contacto"}},
    "buscar_web": {"intencion": "buscar_web", "slots": {}},
    "cotizacion": {"intencion": "buscar_web", "slots": {"moneda": "plata"}},
    "agente_ia": {"intencion": "delegar_ia", "slots": {}},
}

ALIAS_HERRAMIENTA = {
    "mapa": "abrir_mapa",
    "ubicacion": "abrir_mapa",
    "ver_mapa": "abrir_mapa",
    "agendar": "calendario_crear",
    "crear_evento": "calendario_crear",
    "musica": "radio_play",
    "play_musica": "radio_play",
    "poner_musica": "radio_play",
    "telefonear": "llamar",
    "whatsapp": "mandar_mensaje",
    "enviar_mensaje": "mandar_mensaje",
    "web_search": "buscar_web",
    "dolar": "cotizacion",
    "precio_dolar": "cotizacion",
}

# intencion -> palabras que la respaldan en el pedido del usuario
SOPORTE: dict[str, tuple[str, ...]] = {
    "agenda": ("agend", "anot", "record", "reunion", "turno", "cita", "calendario", "evento", "clase"),
    "musica": ("musica", "tema", "cancion", "radio", "playlist", "lista", "reproduc",
               "que suene", "dale play", "arranque", "levyra", "blues", "rock", "cumbia",
               "jazz", "tango", "cuarteto", "salsa", "folklore", "reggaeton", "pop"),
    "clima": ("clima", "llov", "lluvia", "temperatura", "frio", "calor", "pronostico"),
    "llamar": ("llam", "telefone", "marcar", "discar"),
    "mensaje": ("mensaje", "escribile", "whatsapp", "mandale", "avisa"),
    "mapa": ("mapa", "ubicacion", "como llego", "donde queda", "llegar", "direccion",
             "me llev", "ir a", "ir de", "mejor manera", "queda en"),
    "buscar_web": ("busca", "google", "averigua", "que es", "quien", "cuanto", "precio",
                   "cotiza", "dolar", "valor", "noticia", "internet"),
    "delegar_ia": ("la ia", "interceda", "intervenga", "delega", "que decida", "que resuelva", "consulta a la ia"),
}

PRONOMBRES = {
    "dale", "hacelo", "hace", "eso", "esto", "si", "ok", "oka", "bien", "listo",
    "dejalo", "asi", "vos", "sabes", "y", "bueno", "perfecto", "genial", "claro",
}

RE_UBICACION = re.compile(
    r"(\bmi ubicacion\b|\bdonde estoy\b|\bac[aá]\b|\baqui\b|"
    r"\b(en|desde|cerca de|hacia|por)\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+|"
    r"\b(mapa|planito)\s+(de|del|para)\b|\bcalle\b|\bavenida\b|\bbarrio\b|"
    r"\b(a|hasta|para|en|desde)\s+(la|el|las|los|mi)\s+[a-záéíóúñ]{3,})"
)
RE_FECHA = re.compile(
    r"(\bhoy\b|\bmanana\b|\bpasado manana\b|\blunes\b|\bmartes\b|\bmiercoles\b|"
    r"\bjueves\b|\bviernes\b|\bsabado\b|\bdomingo\b|\b\d{1,2}/\d{1,2}\b|"
    r"\bel \d{1,2}\b|\b\d{1,2} de \w+|\bproximo\b|\bproxima\b|\bsemana que viene\b|"
    r"\ba las \d{1,2}\b|\b\d{1,2}:\d{2}\b|\b\d{1,2}\s?(hs|am|pm)\b|"
    r"\bmediodia\b|\bmedianoche\b|\bmanana a la\b|\besta (tarde|noche)\b|"
    r"\bal? (mediodia|tarde|noche)\b)"
)
RE_TELEFONO = re.compile(r"(\d{6,}|\+?\d{2,4}[\s-]?\d{3,4}[\s-]?\d{3,4}|\ba\s+[A-ZÁÉÍÓÚÑ][\w]+)")
RE_PLATA = re.compile(
    r"(\bpesos?\b|\bdolar(es)?\b|\busd\b|\bars\b|\beuros?\b|\bplata\b|\bmonto\b|\d{2,}|\bgratis\b)"
)

PRUEBAS: dict[str, Callable[[str, str], bool]] = {
    "ubicacion": lambda orig, norm: bool(RE_UBICACION.search(orig)),
    "fecha": lambda orig, norm: bool(RE_FECHA.search(norm)),
    "contacto": lambda orig, norm: bool(RE_TELEFONO.search(orig)),
    "plata": lambda orig, norm: bool(RE_PLATA.search(norm)),
}

NOMBRE_SLOT = {
    "lugar": "la ubicación",
    "fecha": "la fecha",
    "contacto": "a quién",
    "destinatario": "a quién",
    "moneda": "la moneda",
}

PREGUNTA_SLOT = {
    "lugar": "¿Dónde es?",
    "fecha": "¿Para qué día y hora?",
    "contacto": "¿A quién?",
    "destinatario": "¿A quién le mando el mensaje?",
    "moneda": "¿En qué moneda?",
}

RE_NIEGA = re.compile(r"\bno (me |le |lo |la )?(llam|agend|anot|mand|escrib|abras|busques|pongas)")

# pide la ruta/trayecto en vez de un mapa
RE_RUTA = re.compile(
    r"(mejor (manera|forma|opcion) (de|para) ir|como (ir|llego|llegar|voy)|"
    r"cuanto (tarda|se tarda)|que (tren|colectivo|bus|vuelo) (tomo|me conviene)|"
    r"ruta (de|desde|entre|hasta)|como llegar)"
)
RE_IR_A_MAPA = re.compile(r"(abri|abrime|mostra|mostrame|mostrar|tira)[a-z ]{0,14}mapa")
RE_PEDIDO = re.compile(
    r"(poneme|pone|pon|abri|abrime|mostra|decime|anota|agenda|agendame|llama a|telefonea|"
    r"mandale|manda un|busca|averigua|que suene|dale play|arranque|reproduc|lista|"
    r"playlist|quiero escuchar|pasame)"
)
SALUDOS = {"charla", "saludo", "saludo_generico"}
PEDIDOS_FUERTES = {"musica", "agenda", "llamar", "mensaje"}
PRIORITARIOS = ("pregunta_ruta_con_mapa", "niega_la_accion", "arg_inventado_")
NO_LISTA = {"en", "de", "y", "que", "para", "generes", "play", "pongo", "pones",
            "empiece", "arranque", "suene", "inicio", "tema", "quiero", "che"}
GENEROS = ("blues", "rock", "cumbia", "jazz", "tango", "cuarteto", "salsa", "folklore", "reggaeton", "pop")


def normalizar(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sin_tildes).strip()


def _canonico(nombre: str) -> str:
    clave = normalizar(str(nombre)).replace(" ", "_")
    return ALIAS_HERRAMIENTA.get(clave, clave)


@dataclass
class Decision:
    intencion: str = "charla"
    herramientas: list[dict[str, Any]] = field(default_factory=list)
    respuesta: str = ""

    @classmethod
    def from_any(cls, crudo: Any) -> "Decision":
        if isinstance(crudo, cls):
            return crudo
        if isinstance(crudo, str):
            return cls(intencion="charla", respuesta=crudo)
        if isinstance(crudo, dict):
            herramientas = []
            for h in crudo.get("herramientas") or crudo.get("tools") or []:
                herramientas.append(h if isinstance(h, dict) else {"nombre": str(h), "args": {}})
            intencion = crudo.get("intencion") or crudo.get("intent") or "charla"
            return cls(
                intencion=normalizar(str(intencion)).replace(" ", "_"),
                herramientas=herramientas,
                respuesta=str(crudo.get("respuesta") or crudo.get("texto") or ""),
            )
        intencion = getattr(crudo, "intencion", None) or getattr(crudo, "intent", None) or "charla"
        return cls(
            intencion=normalizar(str(intencion)).replace(" ", "_"),
            herramientas=list(getattr(crudo, "herramientas", None) or getattr(crudo, "tools", None) or []),
            respuesta=str(getattr(crudo, "respuesta", "") or ""),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"intencion": self.intencion, "herramientas": self.herramientas, "respuesta": self.respuesta}

    def nombres(self) -> list[str]:
        return [_canonico(h.get("nombre", "") if isinstance(h, dict) else h) for h in self.herramientas]


@dataclass
class Hallazgo:
    codigo: str
    motivo: str
    duda: bool = False
    arreglo: str = ""


@dataclass
class Veredicto:
    ok: bool
    decision: Decision
    origen: str
    corrigio: bool
    motivos: list[str]
    detalle: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "origen": self.origen,
            "corrigio": self.corrigio,
            "motivos": self.motivos,
            "detalle": self.detalle,
            "decision": self.decision.to_dict(),
        }


class Juez:
    def __init__(self, agente_llm: Any = None, contexto: dict[str, Any] | None = None):
        self.agente_llm = agente_llm
        self.contexto = contexto or {}
        self.llamadas_llm = 0

    # ------------------------------------------------------------------ API

    def revisar(self, pedido: str, decision: Any) -> Veredicto:
        antes = self.llamadas_llm
        dec = Decision.from_any(decision)
        hallazgos = self._chequeos_locales(pedido, dec)
        base = {
            "pedido": pedido,
            "decision_harness": dec.to_dict(),
            "hallazgos": [h.codigo for h in hallazgos],
        }

        if not hallazgos:
            dec, ajustes = self._ajustar_musica(pedido, dec)
            return Veredicto(
                ok=True, decision=dec, origen="local", corrigio=False,
                motivos=["sin hallazgos locales"], detalle={**base, "ajustes": ajustes, "llamadas_llm": 0},
            )

        seguros = [h for h in hallazgos if not h.duda]
        dudosos = [h for h in hallazgos if h.duda]

        if any(h.codigo.startswith(PRIORITARIOS) for h in seguros):
            dudosos = []

        if not dudosos:
            final, arreglo = self._corregir_local(pedido, dec, seguros)
            return Veredicto(
                ok=False, decision=final, origen="local", corrigio=True,
                motivos=[h.motivo for h in seguros],
                detalle={**base, "arreglo": arreglo, "llamadas_llm": 0},
            )

        propuesta = self._consultar_agente(pedido, dec, hallazgos)
        detalle = {**base, "llamadas_llm": self.llamadas_llm - antes, "respuesta_agente": propuesta}

        if propuesta is None:
            return self._aclarar(detalle, "el agente no contestó nada usable")

        if propuesta.get("acuerdo") is True:
            return self._aclarar(detalle, "el agente dice que está bien pero los chequeos locales marcan error")

        nueva = self._desde_agente(propuesta)
        if nueva is None:
            return self._aclarar(detalle, "el agente propuso una intención o herramienta fuera de la lista")

        restantes = self._chequeos_locales(pedido, nueva)
        if restantes:
            return self._aclarar(
                {**detalle, "restantes": [h.codigo for h in restantes]},
                "la propuesta del agente sigue sin cerrar con lo que pidió el usuario",
            )

        return Veredicto(
            ok=False, decision=nueva, origen="agente", corrigio=True,
            motivos=[propuesta.get("motivo") or "el agente corrigió la decisión"],
            detalle={**detalle, "reescritura": propuesta.get("reescritura", "")},
        )

    # -------------------------------------------------------- chequeos locales

    def _chequeos_locales(self, pedido: str, dec: Decision) -> list[Hallazgo]:
        norm = normalizar(pedido)
        hallazgos: list[Hallazgo] = []

        palabras = [p for p in re.findall(r"[\wáéíóúñ]+", norm)]
        soportes = {i: sum(1 for k in ks if k in norm) for i, ks in SOPORTE.items()}
        soportes = {i: n for i, n in soportes.items() if n}
        ambiguo = (
            (len(palabras) <= 4 and all(p in PRONOMBRES for p in palabras))
            or (not soportes and len(palabras) <= 3)
        )

        for h in dec.herramientas:
            nombre = _canonico(h.get("nombre", "") if isinstance(h, dict) else h)
            spec = HERRAMIENTAS.get(nombre)
            if spec is None:
                hallazgos.append(Hallazgo(
                    "herramienta_desconocida",
                    f"la herramienta '{nombre}' no está habilitada",
                    duda=False,
                    arreglo=f"sacar '{nombre}' de la decisión",
                ))
                continue
            args = (h.get("args") or {}) if isinstance(h, dict) else {}
            for slot, prueba in spec["slots"].items():
                if self._slot_ok(slot, prueba, args, pedido, norm):
                    continue
                duda = slot == "fecha" and ambiguo
                hallazgos.append(Hallazgo(
                    f"pide_{slot}",
                    f"'{nombre}' necesita {NOMBRE_SLOT[slot]} y el pedido no lo trae",
                    duda=duda,
                    arreglo=f"no pidas {NOMBRE_SLOT[slot]}: preguntá o contestá con lo que sabés",
                ))

        if dec.intencion in SALUDOS and soportes:
            rival = max(soportes, key=soportes.get)
            hallazgos.append(Hallazgo(
                "saludo_con_pedido",
                f"el usuario pidió '{rival}' y la decisión saluda",
                duda=not (rival in PEDIDOS_FUERTES and RE_PEDIDO.search(norm)),
                arreglo=f"atender '{rival}' en vez de saludar",
            ))

        if dec.intencion == "mapa" or any(n in ("abrir_mapa", "como_llego") for n in dec.nombres()):
            if RE_RUTA.search(norm) and not RE_IR_A_MAPA.search(norm):
                hallazgos.append(Hallazgo(
                    "pregunta_ruta_con_mapa",
                    "el usuario preguntó cómo ir y la decisión abre un mapa",
                    duda=False,
                    arreglo="no abras el mapa: buscá o explicá el trayecto",
                ))

        for h in dec.herramientas:
            nombre = _canonico(h.get("nombre", "") if isinstance(h, dict) else h)
            args = (h.get("args") or {}) if isinstance(h, dict) else {}
            for clave in ("lugar", "contacto", "destinatario", "moneda"):
                valor = str(args.get(clave, "") or "")
                if valor and self._arg_inventado(valor, norm):
                    hallazgos.append(Hallazgo(
                        f"arg_inventado_{clave}",
                        f"'{nombre}' trae '{valor[:45]}' y el pedido no dice eso",
                        duda=False,
                        arreglo="usar solo los datos que dio el usuario",
                    ))

        if RE_NIEGA.search(norm) and dec.herramientas:
            hallazgos.append(Hallazgo(
                "niega_la_accion",
                "el usuario dijo que no y la decisión igual dispara una herramienta",
                duda=False,
                arreglo="no ejecutar nada y confirmar en palabras",
            ))

        if ambiguo and dec.herramientas:
            hallazgos.append(Hallazgo(
                "pedido_ambiguo",
                "el pedido no dice qué hacer y la decisión elige una acción igual",
                duda=True,
                arreglo="pedir aclaración antes de actuar",
            ))

        if dec.intencion in SOPORTE and not any(k in norm for k in SOPORTE[dec.intencion]):
            rival = max(soportes, key=soportes.get) if soportes else None
            if rival is None and not dec.herramientas:
                return hallazgos
            hallazgos.append(Hallazgo(
                "intencion_contradice",
                f"la intención '{dec.intencion}' no tiene respaldo en el texto"
                + (f"; el texto apunta a '{rival}'" if rival else ""),
                duda=rival is None,
                arreglo=(f"usar la intención '{rival}'" if rival else "preguntar qué quiso decir"),
            ))

        if "delegar_ia" in soportes and dec.herramientas:
            for h in dec.nombres():
                if HERRAMIENTAS.get(h, {}).get("intencion") != "delegar_ia":
                    codigo = "pide_ubicacion" if h in ("abrir_mapa", "como_llego") else "accion_no_pedida"
                    if any(x.codigo == codigo for x in hallazgos):
                        continue
                    hallazgos.append(Hallazgo(
                        codigo,
                        f"pidió que interceda la IA y la decisión dispara '{h}'",
                        duda=False,
                        arreglo="no pedir datos ni abrir herramientas: contestar con lo que sabe",
                    ))
                    break

        return hallazgos

    @staticmethod
    def _slot_ok(slot: str, prueba: str, args: dict, orig: str, norm: str) -> bool:
        valor = str(args.get(slot, "") or "").strip()
        if valor and len(valor) >= 3:
            pedazos = [p for p in re.findall(r"[\wáéíóúñ]+", normalizar(valor)) if len(p) >= 4]
            if not pedazos or any(p in norm for p in pedazos):
                return True
        return PRUEBAS[prueba](orig, norm)

    @staticmethod
    def _arg_inventado(valor: str, norm: str) -> bool:
        tokens = [t for t in re.findall(r"[\wáéíóúñ]+", normalizar(valor)) if len(t) >= 4]
        if len(tokens) < 3:
            return False
        presentes = sum(1 for t in tokens if t in norm)
        return presentes / len(tokens) < 0.5

    # ------------------------------------------------------------- correcciones

    def _corregir_local(self, pedido: str, dec: Decision, hallazgos: list[Hallazgo]) -> tuple[Decision, str]:
        norm = normalizar(pedido)
        codigos = {h.codigo for h in hallazgos}
        soportes = {i: sum(1 for k in ks if k in norm) for i, ks in SOPORTE.items()}
        objetivo = max(soportes, key=soportes.get) if any(soportes.values()) else None

        if "pregunta_ruta_con_mapa" in codigos:
            return Decision(
                intencion="buscar_web",
                herramientas=[{"nombre": "buscar_web", "args": {"q": pedido}}],
                respuesta="Te averiguo la mejor manera de ir.",
            ), "cambiar mapa por búsqueda del trayecto"

        if objetivo is None:
            return Decision(intencion="aclarar", herramientas=[], respuesta=ACLARACION), "pedir aclaración"

        if "niega_la_accion" in codigos:
            return Decision(
                intencion="charla", herramientas=[], respuesta="Listo, no hago nada."
            ), "no ejecutar nada"

        if objetivo == "musica":
            return self._decision_musica(pedido, dec), "poner la lista a sonar desde el tema de inicio"

        quedan = [h for h in dec.herramientas
                  if HERRAMIENTAS.get(_canonico(h.get("nombre", "") if isinstance(h, dict) else h), {})
                  .get("intencion") == objetivo]
        faltantes = [
            c.split("_", 1)[2] if c.startswith("arg_inventado_") else c.split("_", 1)[1]
            for c in codigos if c.startswith("pide_") or c.startswith("arg_inventado_")
        ]
        faltantes = [s for s in faltantes if self._sigue_faltando(s, quedan, pedido)]
        if faltantes:
            return Decision(
                intencion="pedir_dato",
                herramientas=[],
                respuesta=PREGUNTA_SLOT[faltantes[0]],
            ), "; ".join(h.arreglo for h in hallazgos)

        respuesta = dec.respuesta
        if objetivo == "delegar_ia" and not respuesta:
            respuesta = "Te contesto con lo que ya sé, no necesito la ubicación."
        return Decision(
            intencion=objetivo, herramientas=quedan, respuesta=respuesta
        ), f"reescribir a '{objetivo}' sin herramientas que pidan datos que no dio"

    def _lista_de(self, norm: str) -> str:
        m = re.search(r"(?:lista|playlist)\s+(?:de\s+)?([a-z]+)", norm)
        if m and m.group(1) not in NO_LISTA:
            return m.group(1)
        for genero in GENEROS:
            if re.search(rf"\b{genero}\b", norm):
                return genero
        return ""

    def _decision_musica(self, pedido: str, dec: Decision) -> Decision:
        norm = normalizar(pedido)
        lista = self._lista_de(norm)
        arranque = any(k in norm for k in ("lista", "playlist", "tema de inicio",
                                           "que arranque", "que empiece", "dale play", "suene"))
        args: dict[str, Any] = {}
        for h in dec.herramientas:
            if _canonico(h.get("nombre", "") if isinstance(h, dict) else h) == "radio_play":
                args.update((h.get("args") or {}) if isinstance(h, dict) else {})
        if lista:
            args["lista"] = lista
        if arranque:
            args["arranque"] = "tema_inicio"

        destino = f"la lista {lista}" if lista else "la música"
        donde = " en Levyra" if "levyra" in norm else ""
        cola = ", arrancando con el tema de inicio" if arranque else ""
        return Decision(
            intencion="musica",
            herramientas=[{"nombre": "radio_play", "args": args}],
            respuesta=f"Ahí va {destino}{donde}{cola}.",
        )

    def _ajustar_musica(self, pedido: str, dec: Decision) -> tuple[Decision, list[str]]:
        if dec.intencion != "musica" or "radio_play" not in dec.nombres():
            return dec, []
        norm = normalizar(pedido)
        if not any(k in norm for k in ("lista", "playlist", "tema de inicio")):
            return dec, []
        if any("arranque" in (h.get("args") or {}) for h in dec.herramientas if isinstance(h, dict)):
            return dec, []
        herramientas = []
        for h in dec.herramientas:
            if isinstance(h, dict) and _canonico(h.get("nombre", "")) == "radio_play":
                herramientas.append({"nombre": "radio_play",
                                    "args": {**(h.get("args") or {}), "arranque": "tema_inicio"}})
            else:
                herramientas.append(h)
        return Decision(dec.intencion, herramientas, dec.respuesta), ["arranque=tema_inicio"]

    def _sigue_faltando(self, slot: str, herramientas: list[dict], pedido: str) -> bool:
        if not herramientas:
            return False
        norm = normalizar(pedido)
        for h in herramientas:
            nombre = _canonico(h.get("nombre", "") if isinstance(h, dict) else h)
            spec = HERRAMIENTAS.get(nombre, {})
            if slot not in spec.get("slots", {}):
                continue
            args = (h.get("args") or {}) if isinstance(h, dict) else {}
            if not self._slot_ok(slot, spec["slots"][slot], args, pedido, norm):
                return True
        return False

    def _aclarar(self, detalle: dict, porque: str) -> Veredicto:
        return Veredicto(
            ok=False,
            decision=Decision(intencion="aclarar", herramientas=[], respuesta=ACLARACION),
            origen="aclaracion",
            corrigio=True,
            motivos=[porque],
            detalle={**detalle, "aclaracion": ACLARACION},
        )

    # --------------------------------------------------------------- agente

    def _consultar_agente(self, pedido: str, dec: Decision, hallazgos: list[Hallazgo]) -> dict | None:
        if self.agente_llm is None:
            return None
        prompt = self._armar_prompt(pedido, dec, hallazgos)
        texto = self._llamar_agente(prompt)
        if not texto:
            return None
        return _json_de(texto)

    def _armar_prompt(self, pedido: str, dec: Decision, hallazgos: list[Hallazgo]) -> str:
        return (
            "Sos el juez de Vera. Revisá la decisión del harness contra el pedido del usuario.\n"
            f"PEDIDO: {pedido}\n"
            f"DECISION: {json.dumps(dec.to_dict(), ensure_ascii=False)}\n"
            f"HALLAZGOS: {json.dumps([h.motivo for h in hallazgos], ensure_ascii=False)}\n"
            f"INTENCIONES: {sorted(INTENCIONES_VALIDAS)}\n"
            f"HERRAMIENTAS: {sorted(HERRAMIENTAS)}\n"
            'Contestá SOLO JSON: {"acuerdo": bool, "intencion": str, "herramientas": '
            '[{"nombre": str, "args": {}}], "motivo": str, "reescritura": str}. '
            "Si el pedido no alcanza para decidir, devolvé acuerdo=false e intencion=\"aclarar\"."
        )

    def _llamar_agente(self, prompt: str) -> str | None:
        agente = self.agente_llm
        llamada = None
        if callable(agente):
            llamada = agente
        else:
            for nombre in ("responder", "preguntar", "chat", "completar", "complete", "generate"):
                fn = getattr(agente, nombre, None)
                if callable(fn):
                    llamada = fn
                    break
        if llamada is None:
            return None

        self.llamadas_llm += 1
        for args in ((prompt,), ([{"role": "user", "content": prompt}],)):
            try:
                salida = llamada(*args)
            except TypeError:
                continue
            except Exception:
                return None
            return salida if isinstance(salida, str) else str(
                getattr(salida, "content", None) or getattr(salida, "text", None)
                or getattr(salida, "respuesta", None) or salida
            )
        return None

    @staticmethod
    def _desde_agente(propuesta: dict) -> Decision | None:
        intencion = normalizar(str(propuesta.get("intencion") or "charla")).replace(" ", "_")
        if intencion not in INTENCIONES_VALIDAS:
            return None
        herramientas = []
        for h in propuesta.get("herramientas") or []:
            nombre = _canonico(h.get("nombre", "") if isinstance(h, dict) else h)
            if nombre not in HERRAMIENTAS:
                return None
            herramientas.append({"nombre": nombre, "args": (h.get("args") or {}) if isinstance(h, dict) else {}})
        return Decision(
            intencion=intencion,
            herramientas=herramientas,
            respuesta=str(propuesta.get("reescritura") or propuesta.get("respuesta") or ""),
        )


def _json_de(texto: str) -> dict | None:
    limpio = re.sub(r"^```(?:json)?|```$", "", texto.strip(), flags=re.M).strip()
    match = re.search(r"\{.*\}", limpio, flags=re.S)
    if not match:
        return None
    try:
        dato = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return dato if isinstance(dato, dict) else None


# ---------------------------------------------------------------- instalación


def desde_egm(egm: Any, contexto: dict[str, Any] | None = None) -> Juez:
    agente = getattr(egm, "_agente_llm", None)
    if agente is None:
        raise ValueError("egm._agente_llm no existe: el juez no puede consultar sin agente")
    return Juez(agente_llm=agente, contexto=contexto)


def instalar(egm: Any, attr: str = "decidir", juez: Juez | None = None) -> Juez:
    """Envuelve el paso de decisión del harness: el juez revisa todos los turnos."""
    juez = juez or desde_egm(egm)
    original = getattr(egm, attr, None)
    if not callable(original):
        raise AttributeError(f"egm.{attr} no es llamable; indicá el método que decide")

    def envuelto(pedido: str, *args: Any, **kwargs: Any) -> Decision:
        decision = original(pedido, *args, **kwargs)
        veredicto = juez.revisar(pedido, decision)
        egm.ultimo_veredicto = veredicto
        return veredicto.decision

    setattr(egm, attr, envuelto)
    egm.juez = juez
    return juez


def revisar_turno(egm: Any, pedido: str, decision: Any) -> Veredicto:
    juez = getattr(egm, "juez", None) or desde_egm(egm)
    return juez.revisar(pedido, decision)


def iterar_herramientas(decision: Decision) -> Iterable[str]:
    return decision.nombres()
