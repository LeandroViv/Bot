"""Grafo de conocimiento local (SQLite) + GraphRAG.

Reemplaza Zep Cloud + Neo4j del MiroFish original: entidades, relaciones y
episodios en un solo archivo, con busqueda de texto completo (FTS5) y
expansión por vecinos. Sin servidor ni Docker.
"""
import json
import os
import re
import sqlite3
import threading
import unicodedata
from contextlib import closing

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS entidades (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    tipo TEXT DEFAULT 'tema',
    resumen TEXT DEFAULT '',
    atributos TEXT DEFAULT '{}',
    peso REAL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS aristas (
    id INTEGER PRIMARY KEY,
    origen TEXT NOT NULL,
    destino TEXT NOT NULL,
    tipo TEXT DEFAULT 'relacion',
    hecho TEXT DEFAULT '',
    peso REAL DEFAULT 1,
    UNIQUE(origen, destino, tipo)
);
CREATE TABLE IF NOT EXISTS episodios (
    id INTEGER PRIMARY KEY,
    ronda INTEGER DEFAULT 0,
    plataforma TEXT DEFAULT '',
    agente TEXT DEFAULT '',
    texto TEXT DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS entidades_fts USING fts5(
    nombre, resumen, content='entidades', content_rowid='id'
);
CREATE VIRTUAL TABLE IF NOT EXISTS episodios_fts USING fts5(
    texto, content='episodios', content_rowid='id'
);
CREATE TRIGGER IF NOT EXISTS entidades_ai AFTER INSERT ON entidades BEGIN
    INSERT INTO entidades_fts(rowid, nombre, resumen)
    VALUES (new.id, new.nombre, new.resumen);
END;
CREATE TRIGGER IF NOT EXISTS entidades_ad AFTER DELETE ON entidades BEGIN
    INSERT INTO entidades_fts(entidades_fts, rowid, nombre, resumen)
    VALUES ('delete', old.id, old.nombre, old.resumen);
END;
CREATE TRIGGER IF NOT EXISTS entidades_au AFTER UPDATE ON entidades BEGIN
    INSERT INTO entidades_fts(entidades_fts, rowid, nombre, resumen)
    VALUES ('delete', old.id, old.nombre, old.resumen);
    INSERT INTO entidades_fts(rowid, nombre, resumen)
    VALUES (new.id, new.nombre, new.resumen);
END;
CREATE TRIGGER IF NOT EXISTS episodios_ai AFTER INSERT ON episodios BEGIN
    INSERT INTO episodios_fts(rowid, texto) VALUES (new.id, new.texto);
END;
CREATE TRIGGER IF NOT EXISTS episodios_ad AFTER DELETE ON episodios BEGIN
    INSERT INTO episodios_fts(episodios_fts, rowid, texto)
    VALUES ('delete', old.id, old.texto);
END;
"""


def _norm(nombre):
    plano = unicodedata.normalize("NFKD", nombre or "")
    plano = plano.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", plano).strip()


def _consulta(q):
    """FTS5 seguro: 'a b' -> '"a"* OR "b"*'."""
    palabras = [p for p in re.findall(r"[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,}", q or "")
                if p.lower() not in ("que", "con", "por", "para", "los", "las",
                                     "del", "una", "uno", "como", "sobre", "the")]
    return " OR ".join('"%s"*' % p for p in palabras[:8])


class Grafo:
    def __init__(self, archivo):
        os.makedirs(os.path.dirname(archivo), exist_ok=True)
        self.archivo = archivo
        self._lock = threading.Lock()
        with closing(self._con()) as con, con:
            con.executescript(_ESQUEMA)

    def _con(self):
        con = sqlite3.connect(self.archivo, timeout=30)
        con.row_factory = sqlite3.Row
        return con

    # --- escritura -----------------------------------------------------
    def entidad(self, nombre, tipo="tema", resumen="", atributos=None, peso=1.0):
        nombre = (nombre or "").strip()[:120]
        if not nombre:
            return None
        with self._lock, closing(self._con()) as con, con:
            fila = con.execute("SELECT id, resumen FROM entidades "
                               "WHERE lower(nombre) = lower(?)",
                               (nombre,)).fetchone()
            if fila:
                if resumen and len(resumen) > len(fila["resumen"]):
                    con.execute("UPDATE entidades SET resumen = ? WHERE id = ?",
                                (resumen[:600], fila["id"]))
                con.execute("UPDATE entidades SET peso = peso + ? WHERE id = ?",
                            (peso, fila["id"]))
                return fila["id"]
            cur = con.execute(
                "INSERT INTO entidades(nombre, tipo, resumen, atributos, peso) "
                "VALUES (?,?,?,?,?)",
                (nombre, (tipo or "tema")[:40], (resumen or "")[:600],
                 json.dumps(atributos or {}, ensure_ascii=False), peso))
            return cur.lastrowid

    def arista(self, origen, destino, tipo="relacion", hecho="", peso=1.0):
        origen, destino = (origen or "").strip(), (destino or "").strip()
        if not origen or not destino or _norm(origen) == _norm(destino):
            return
        with self._lock, closing(self._con()) as con, con:
            con.execute(
                "INSERT INTO aristas(origen, destino, tipo, hecho, peso) VALUES (?,?,?,?,?) "
                "ON CONFLICT(origen, destino, tipo) DO UPDATE SET "
                "peso = peso + excluded.peso, "
                "hecho = CASE WHEN length(excluded.hecho) > length(hecho) "
                "THEN excluded.hecho ELSE hecho END",
                (origen, destino, (tipo or "relacion")[:40], (hecho or "")[:400], peso))

    def episodio(self, texto, ronda=0, plataforma="", agente=""):
        texto = (texto or "").strip()
        if len(texto) < 8:
            return
        with self._lock, closing(self._con()) as con, con:
            con.execute("INSERT INTO episodios(ronda, plataforma, agente, texto) "
                        "VALUES (?,?,?,?)",
                        (ronda, plataforma, agente, texto[:900]))

    # --- lectura -------------------------------------------------------
    def buscar(self, q, k=8):
        expr = _consulta(q)
        salida = {"entidades": [], "hechos": [], "episodios": []}
        if not expr:
            return salida
        with closing(self._con()) as con, con:
            try:
                filas = con.execute(
                    "SELECT e.nombre, e.tipo, e.resumen, bm25(entidades_fts) AS score "
                    "FROM entidades_fts JOIN entidades e ON e.id = entidades_fts.rowid "
                    "WHERE entidades_fts MATCH ? ORDER BY score LIMIT ?",
                    (expr, k)).fetchall()
            except sqlite3.OperationalError:
                filas = []
            salida["entidades"] = [{"nombre": f["nombre"], "tipo": f["tipo"],
                                    "resumen": f["resumen"]} for f in filas]
            nombres = [f["nombre"] for f in filas]
            if nombres:
                marcas = ",".join("?" * len(nombres))
                for f in con.execute(
                        "SELECT origen, destino, tipo, hecho FROM aristas "
                        "WHERE origen IN (%s) OR destino IN (%s) LIMIT ?"
                        % (marcas, marcas), nombres + nombres + [k * 2]):
                    salida["hechos"].append({"origen": f["origen"],
                                             "destino": f["destino"],
                                             "tipo": f["tipo"],
                                             "hecho": f["hecho"]})
            try:
                for f in con.execute(
                        "SELECT ep.ronda, ep.plataforma, ep.agente, ep.texto, "
                        "bm25(episodios_fts) AS score FROM episodios_fts "
                        "JOIN episodios ep ON ep.id = episodios_fts.rowid "
                        "WHERE episodios_fts MATCH ? ORDER BY score LIMIT ?",
                        (expr, k)).fetchall():
                    salida["episodios"].append({"ronda": f["ronda"],
                                                "plataforma": f["plataforma"],
                                                "agente": f["agente"],
                                                "texto": f["texto"]})
            except sqlite3.OperationalError:
                pass
        return salida

    def contexto(self, q, k=6):
        """Texto corto con lo que el grafo sabe del tema (para prompts)."""
        datos = self.buscar(q, k)
        lineas = []
        for e in datos["entidades"][:k]:
            lineas.append("%s (%s): %s" % (e["nombre"], e["tipo"], e["resumen"][:160]))
        for h in datos["hechos"][:k]:
            if h["hecho"]:
                lineas.append("%s -> %s: %s" % (h["origen"], h["destino"], h["hecho"][:140]))
        for ep in datos["episodios"][:3]:
            lineas.append("dicho en la simulacion: %s" % ep["texto"][:140])
        return "\n".join(lineas)

    def todo(self, limite=400):
        with closing(self._con()) as con, con:
            nodos = [{"id": f["id"], "nombre": f["nombre"], "tipo": f["tipo"],
                      "resumen": f["resumen"], "peso": round(f["peso"], 2)}
                     for f in con.execute(
                         "SELECT * FROM entidades ORDER BY peso DESC LIMIT ?", (limite,))]
            aristas = [{"origen": f["origen"], "destino": f["destino"],
                        "tipo": f["tipo"], "hecho": f["hecho"]}
                       for f in con.execute("SELECT * FROM aristas LIMIT ?", (limite * 2,))]
            return {"nodos": nodos, "aristas": aristas}

    def estadisticas(self):
        with closing(self._con()) as con, con:
            return {
                "entidades": con.execute("SELECT COUNT(*) c FROM entidades").fetchone()["c"],
                "aristas": con.execute("SELECT COUNT(*) c FROM aristas").fetchone()["c"],
                "episodios": con.execute("SELECT COUNT(*) c FROM episodios").fetchone()["c"],
                "tipos": {f["tipo"]: f["c"] for f in con.execute(
                    "SELECT tipo, COUNT(*) c FROM entidades GROUP BY tipo")},
            }
