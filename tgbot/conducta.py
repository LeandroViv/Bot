"""CONDUCTA: la constitucion PERSONAL de Leandro (aparte de la republica).

La republica (`politica.py`) simula instituciones. Esto es otra cosa: como
conducirse con SUS cosas. Leandro va incorporando elementos (proyectos, metas,
restricciones, preferencias, temas) y de ahi salen REGLAS PERSONALES que se
aplican cuando pide consejo o cuando la dinamica politica decide.

Archivos:
  tgbot/memoria/conducta/elementos.jsonl
  tgbot/memoria/conducta/reglas.jsonl
  CONDUCTA.md (raiz) + tgbot/memoria/conducta/conducta.md
"""
import json
import os
import re
import time
import unicodedata
import uuid

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(RAIZ, "tgbot", "memoria", "conducta")
ELEMENTOS = os.path.join(BASE, "elementos.jsonl")
REGLAS = os.path.join(BASE, "reglas.jsonl")
MD = os.path.join(BASE, "conducta.md")
MD_RAIZ = os.path.join(RAIZ, "_versiones_respaldo", "harness-20261227",
                       "CONDUCTA.md")

CATEGORIAS = ("proyecto", "meta", "restriccion", "preferencia", "tema")

EJES = ("orden", "cambio", "tecnica", "libertad", "igualdad")
CLAVES_EJE = {
    "orden": ("orden", "seguridad", "rutina", "estabilidad", "control"),
    "cambio": ("cambio", "nuevo", "experimentar", "innovar", "mudanza"),
    "tecnica": ("verificar", "eficiencia", "datos", "medir", "optimizar",
                "codigo", "precision"),
    "libertad": ("libertad", "independencia", "propio", "autonomia", "solo"),
    "igualdad": ("salud", "familia", "amigos", "equidad", "compartir",
                 "descanso", "bienestar"),
}


def _plano(texto):
    t = unicodedata.normalize("NFKD", texto or "")
    t = t.encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as fh:
            return [json.loads(l) for l in fh if l.strip()]
    except (OSError, ValueError):
        return []


def _anotar(ruta, fila):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")


def _reescribir(ruta, filas):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as fh:
        for fila in filas:
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
    os.replace(ruta + ".tmp", ruta)


def elementos(estado=None):
    filas = _leer(ELEMENTOS)
    if estado:
        filas = [f for f in filas if f.get("estado") == estado]
    return filas


def reglas():
    return _leer(REGLAS)


def _regla_de(elemento):
    texto = elemento["texto"].strip().rstrip(".")
    categoria = elemento["categoria"]
    if categoria == "restriccion":
        return "Evitar: %s." % texto
    if categoria == "meta":
        return "Para la meta «%s»: pasos chicos, medibles y con fecha." % texto
    if categoria == "proyecto":
        return "Proyecto «%s»: definir el proximo paso concreto antes de sumar otro." % texto
    if categoria == "preferencia":
        return "Preferir: %s." % texto
    return "Antes de decidir sobre «%s»: juntar datos y verificar fuentes." % texto


def agregar(texto, categoria="proyecto", prioridad=3):
    texto = (texto or "").strip()
    if len(texto) < 3:
        return {"error": "falta el elemento"}
    categoria = (categoria or "proyecto").lower()
    if categoria not in CATEGORIAS:
        categoria = "proyecto"
    elemento = {
        "id": "el-" + uuid.uuid4().hex[:6], "texto": texto[:400],
        "categoria": categoria, "prioridad": max(1, min(5, int(prioridad or 3))),
        "estado": "activo", "creado": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    _anotar(ELEMENTOS, elemento)
    _derivar_una(elemento)
    texto_md()
    return elemento


def _derivar_una(elemento):
    regla = _regla_de(elemento)
    existentes = {r.get("texto") for r in reglas()}
    if regla in existentes:
        return None
    fila = {"id": "reg-" + uuid.uuid4().hex[:6], "texto": regla,
            "origen": elemento["id"], "prioridad": elemento["prioridad"],
            "creado": time.strftime("%Y-%m-%dT%H:%M:%S")}
    _anotar(REGLAS, fila)
    return fila


def derivar():
    """Saca reglas de todos los elementos activos que todavia no tengan."""
    hechas = {r.get("origen") for r in reglas()}
    nuevas = []
    for elemento in elementos("activo"):
        if elemento["id"] in hechas:
            continue
        regla = _derivar_una(elemento)
        if regla:
            nuevas.append(regla)
    if nuevas:
        texto_md()
    return nuevas


def prioridades():
    """Ejes personales (0..1) que salen de los elementos activos."""
    base = {eje: 0.5 for eje in EJES}
    cuenta = {eje: 0 for eje in EJES}
    for elemento in elementos("activo"):
        texto = _plano(elemento["texto"])
        peso = float(elemento.get("prioridad") or 3) / 5.0
        for eje, claves in CLAVES_EJE.items():
            if any(clave in texto for clave in claves):
                base[eje] += 0.12 * peso
                cuenta[eje] += 1
    return {eje: round(max(0.0, min(1.0, valor)), 2)
            for eje, valor in base.items()}


def evaluar(pedido):
    """Choques y consejos de las reglas personales para un pedido."""
    texto = _plano(pedido)
    palabras = {p for p in texto.split() if len(p) > 3}
    choques, consejos = [], []
    for regla in reglas():
        contenido = _plano(regla.get("texto"))
        if len(palabras & set(contenido.split())) >= 2:
            if contenido.startswith("evitar"):
                choques.append(regla["texto"])
            else:
                consejos.append(regla["texto"])
    return {"choques": choques[:5], "consejos": consejos[:6],
            "elementos": [e["texto"] for e in elementos("activo")
                          if len(palabras & set(_plano(e["texto"]).split())) >= 1][:5],
            "prioridades": prioridades()}


def influir(partidos):
    """Ajusta la ideologia de los partidos hacia las prioridades personales."""
    pri = prioridades()
    for partido in partidos:
        ideologia = dict(partido.get("ideologia") or {})
        for eje in EJES:
            if eje in ideologia:
                ideologia[eje] = round(
                    max(0.0, min(1.0, float(ideologia[eje]) * 0.85
                                   + pri[eje] * 0.15)), 2)
        partido["ideologia"] = ideologia
    return partidos


def estado():
    filas = elementos()
    por_categoria = {}
    for fila in filas:
        por_categoria[fila["categoria"]] = por_categoria.get(fila["categoria"], 0) + 1
    return {"total": len(filas), "activos": len(elementos("activo")),
            "por_categoria": por_categoria, "reglas": len(reglas()),
            "prioridades": prioridades(), "archivo": MD_RAIZ}


def texto_md():
    lineas = ["# Conducta de Leandro", "",
              "Esto es aparte de la republica: son tus cosas y las reglas que "
              "salen de ellas.", ""]
    lineas += ["## Elementos", ""]
    for elemento in elementos():
        lineas.append("- [%s] (%s, prioridad %s, %s) %s" % (
            elemento["id"], elemento["categoria"], elemento["prioridad"],
            elemento["estado"], elemento["texto"]))
    if not elementos():
        lineas.append("(todavia no cargaste elementos)")
    lineas += ["", "## Reglas personales", ""]
    for regla in reglas():
        lineas.append("- %s" % regla["texto"])
    if not reglas():
        lineas.append("(sin reglas todavia)")
    lineas += ["", "## Prioridades", ""]
    for eje, valor in prioridades().items():
        lineas.append("- %s: %s" % (eje, valor))
    texto = "\n".join(lineas) + "\n"
    for ruta in (MD, MD_RAIZ):
        try:
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "w", encoding="utf-8") as fh:
                fh.write(texto)
        except OSError:
            pass
    return texto


def render(evaluacion):
    lineas = []
    if evaluacion.get("choques"):
        lineas.append("Ojo con tus reglas:")
        lineas += ["- " + c for c in evaluacion["choques"]]
    if evaluacion.get("consejos"):
        lineas.append("Tus reglas para esto:")
        lineas += ["- " + c for c in evaluacion["consejos"]]
    if not lineas:
        lineas.append("No hay reglas personales que choquen con esto.")
    return "\n".join(lineas)
