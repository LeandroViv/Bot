"""OÍDO DEL NAVEGADOR: corrige el dictado y APRENDE de las correcciones.

El reconocimiento del navegador (Web Speech) entiende mal nombres propios,
jerga rioplatense y números. Acá:

1. `corregir(texto)` aplica lo aprendido (frases y palabras) + arreglos fijos.
   Es instantáneo y sin LLM.
2. `aprender(crudo, corregido)` guarda el par. Si la diferencia es de una o dos
   palabras, además guarda el reemplazo palabra->palabra, así la próxima vez se
   corrige solo.
3. `corregir_con_ia(texto)` (opcional) le pide al cerebro que normalice cuando
   no hay coincidencia conocida; lo que devuelve también se aprende.

Archivo: tgbot/memoria/oido_correcciones.jsonl
"""
import difflib
import json
import os
import re
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(AQUI, "memoria", "oido_correcciones.jsonl")

# Arreglos fijos del español rioplatense hablado (baratos y seguros).
FIJOS = [
    (r"\bberdad\b", "verdad"),
    (r"\bhaber\b(?= que)", "a ver"),
    (r"\bhaiga\b", "haya"),
    (r"\bvinistes\b", "viniste"),
    (r"\bsabes que\b", "sabés que"),
    (r"\bmas\b(?= o menos)", "más"),
    (r"\bporque si\b", "porque sí"),
    (r"\bde que\b(?= [a-z])", "que"),
]


def _plano(texto):
    t = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower().strip()


def _leer():
    filas = []
    try:
        with open(ARCHIVO, encoding="utf-8") as fh:
            for linea in fh:
                linea = linea.strip()
                if linea:
                    try:
                        filas.append(json.loads(linea))
                    except ValueError:
                        pass
    except OSError:
        pass
    return filas


def _guardar(filas):
    os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)
    tmp = ARCHIVO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for f in filas:
            fh.write(json.dumps(f, ensure_ascii=False) + "\n")
    os.replace(tmp, ARCHIVO)


def _pares():
    """(frases, palabras) aprendidas."""
    frases, palabras = {}, {}
    for f in _leer():
        crudo = (f.get("crudo") or "").strip()
        corregido = (f.get("corregido") or "").strip()
        if not crudo or not corregido or crudo == corregido:
            continue
        if f.get("tipo") == "palabra":
            palabras[_plano(crudo)] = corregido
        else:
            frases[_plano(crudo)] = corregido
    return frases, palabras


def corregir(texto):
    """Aplica lo aprendido. Devuelve (texto_corregido, cambios)."""
    original = (texto or "").strip()
    if not original:
        return original, []
    frases, palabras = _pares()
    salida = original
    cambios = []
    # 1) Frases aprendidas (las más largas primero, para no pisarse).
    for crudo in sorted(frases, key=len, reverse=True):
        if len(crudo) < 4:
            continue
        patron = re.compile(re.escape(crudo), re.IGNORECASE)
        if patron.search(_plano(salida)):
            nuevo = patron.sub(frases[crudo], salida, count=1)
            if nuevo != salida:
                cambios.append("%s -> %s" % (crudo, frases[crudo]))
                salida = nuevo
    # 2) Palabras aprendidas.
    for crudo, bien in palabras.items():
        if not crudo or len(crudo) < 3:
            continue
        patron = re.compile(r"\b%s\b" % re.escape(crudo), re.IGNORECASE)
        if patron.search(_plano(salida)):
            nuevo = patron.sub(bien, salida)
            if nuevo != salida:
                cambios.append("%s -> %s" % (crudo, bien))
                salida = nuevo
    # 3) Arreglos fijos.
    for patron, rep in FIJOS:
        nuevo = re.sub(patron, rep, salida, flags=re.IGNORECASE)
        if nuevo != salida:
            cambios.append("fijo: %s" % rep)
            salida = nuevo
    return salida, cambios


def aprender(crudo, corregido):
    """Guarda el par y, si es de pocas palabras, el reemplazo palabra a palabra."""
    crudo = (crudo or "").strip()
    corregido = (corregido or "").strip()
    if not crudo or not corregido or crudo == corregido:
        return None
    filas = _leer()
    for f in filas:
        if _plano(f.get("crudo") or "") == _plano(crudo) and f.get("corregido") == corregido:
            return f
    fila = {"crudo": crudo[:400], "corregido": corregido[:400], "tipo": "frase",
            "cuando": __import__("time").strftime("%Y-%m-%dT%H:%M:%S")}
    filas.append(fila)
    # Diferencia chica -> aprender palabras sueltas.
    a, b = crudo.split(), corregido.split()
    if len(a) == len(b) and 1 <= len(a) <= 8:
        for x, y in zip(a, b):
            if _plano(x) != _plano(y) and len(x) >= 3:
                filas.append({"crudo": x, "corregido": y, "tipo": "palabra",
                              "cuando": fila["cuando"]})
    _guardar(filas)
    return fila


def sugerir(crudo):
    """Corrección con IA cuando lo aprendido no alcanza (opcional)."""
    try:
        import sys
        raiz = os.path.dirname(AQUI)
        if raiz not in sys.path:
            sys.path.insert(0, raiz)
        from tgbot import cerebro_llm  # type: ignore
    except Exception:  # noqa: BLE001
        return ""
    return cerebro_llm.responder(
        "Corregí este texto dictado por voz: arreglá ortografía y palabras mal "
        "reconocidas, SIN cambiar el sentido ni agregar nada. Devolvé SOLO el "
        "texto corregido.\n\nTEXTO: " + crudo) or ""


def estado():
    filas = _leer()
    return {"total": len(filas),
            "frases": sum(1 for f in filas if f.get("tipo") == "frase"),
            "palabras": sum(1 for f in filas if f.get("tipo") == "palabra")}


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2:
        print(aprender(sys.argv[1], sys.argv[2]))
    print(corregir(" ".join(sys.argv[1:]) or "hola che"))
