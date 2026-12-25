"""Ingesta del material semilla: texto, archivo o URL, y troceado.

En MiroFish el `text_processor` parte el documento en fragmentos que despues
alimentan al grafo. Aca se acepta texto pegado, archivos locales y URLs.
"""
import html
import json
import os
import re
import urllib.parse
import urllib.request
import zipfile

TOPE_TROZO = 1200
SOLAPE = 200


def _sin_html(crudo):
    crudo = re.sub(r"(?is)<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", crudo)
    crudo = re.sub(r"(?s)<[^>]+>", " ", crudo)
    return re.sub(r"[ \t\r\f\v]+", " ", html.unescape(crudo)).strip()


def _pdf(ruta):
    try:
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(ruta).pages)
    except Exception:
        pass
    try:
        import subprocess
        return subprocess.run(["pdftotext", "-layout", ruta, "-"],
                              capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return ""


def _docx(ruta):
    try:
        with zipfile.ZipFile(ruta) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))
    except Exception:
        return ""


def desde_archivo(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".pdf":
        cuerpo = _pdf(ruta)
    elif ext in (".docx", ".doc"):
        cuerpo = _docx(ruta)
    elif ext in (".html", ".htm"):
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            cuerpo = _sin_html(fh.read())
    elif ext in (".json", ".jsonl"):
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            crudo = fh.read()
        try:
            cuerpo = json.dumps(json.loads(crudo), ensure_ascii=False, indent=1)
        except ValueError:
            cuerpo = crudo
    else:
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            cuerpo = fh.read()
    return {"titulo": os.path.basename(ruta), "texto": cuerpo.strip(),
            "origen": os.path.abspath(ruta)}


def desde_url(url):
    pedido = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; Vera-MiroFish/1.0)"})
    with urllib.request.urlopen(pedido, timeout=45) as r:
        crudo = r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")
        tipo = (r.headers.get("Content-Type") or "").lower()
    cuerpo = _sin_html(crudo) if "html" in tipo or "<html" in crudo[:500].lower() else crudo
    nombre = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1] or url
    return {"titulo": nombre, "texto": cuerpo.strip(), "origen": url}


def desde_texto(texto, titulo="material"):
    return {"titulo": titulo, "texto": (texto or "").strip(), "origen": "texto"}


def cargar(fuente):
    """Acepta texto, ruta de archivo o URL."""
    fuente = (fuente or "").strip()
    if not fuente:
        return desde_texto("")
    if re.match(r"^https?://", fuente, re.I):
        try:
            return desde_url(fuente)
        except Exception:
            return desde_texto(fuente, "url")
    if os.path.isfile(fuente):
        return desde_archivo(fuente)
    return desde_texto(fuente)


def trocear(texto, tope=TOPE_TROZO, solape=SOLAPE):
    """Parte por parrafos y corta los que se pasan, con solape para no perder contexto."""
    texto = re.sub(r"\n{3,}", "\n\n", (texto or "").strip())
    if not texto:
        return []
    trozos, actual = [], ""
    for parrafo in texto.split("\n\n"):
        parrafo = parrafo.strip()
        if not parrafo:
            continue
        while len(parrafo) > tope:
            corte = parrafo.rfind(". ", 0, tope)
            corte = corte + 1 if corte > tope // 2 else tope
            trozos.append((actual + "\n" + parrafo[:corte]).strip())
            actual = parrafo[max(0, corte - solape):corte]
            parrafo = parrafo[corte:]
        if actual and len(actual) + len(parrafo) > tope:
            trozos.append(actual.strip())
            actual = actual[-solape:] if solape else ""
        actual = (actual + "\n" + parrafo).strip()
    if actual:
        trozos.append(actual.strip())
    return [t for t in trozos if len(t) > 40]
